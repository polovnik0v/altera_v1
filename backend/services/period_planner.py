import json
from datetime import date, datetime, time, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.models.event import Event
from backend.models.pattern import Pattern
from backend.models.plan import Plan
from backend.models.profile import AvailabilityWindow, Goal, GoalStatus, UserProfile, WindowKind
from backend.models.task import Task, TaskStatus
from backend.schemas.plan import DateRange, PeriodPlanRequest, PeriodPlanResponse
from backend.services.llm import ChatMessage, LLMRequest, get_llm_client
from backend.services.users import get_or_create_user

llm_client = get_llm_client()

_PERIOD_PROMPT = (
    "You are a planning agent for a personal productivity bot. "
    "Always respond in Russian for all text fields (title, rationale, risks, fallback_plan, questions). "
    "Return only valid JSON without markdown. "
    "Use the provided task ids and goal ids exactly. Do not invent deadlines or tasks. "
    "Prefer fewer tasks and plans that can actually be completed. "
    "\n\nAVAILABILITY RULES (strictly follow):\n"
    "- 'availability' contains windows with 'kind': "
    "'busy' = user has work/job commitments, CANNOT do personal tasks during this time; "
    "'free'/'focus' = available for tasks.\n"
    "- 'free_slots' contains the ONLY time ranges where tasks should be scheduled "
    "(computed as wake-to-sleep minus busy windows).\n"
    "- For day plans: place ALL time blocks strictly inside 'free_slots' ranges. "
    "Never create a block that overlaps with a 'busy' window.\n"
    "- For week plans: apply the same free_slots pattern to each day. "
    "Distribute tasks across DIFFERENT days — aim for 1-3 blocks per day, not all on one day.\n"
    "- If free_slots are short (< 2 hours total), select fewer tasks and note the constraint in rationale.\n"
    "\nBLOCK FORMAT:\n"
    "- For DAY plans: {\"start\":\"HH:MM\",\"end\":\"HH:MM\",\"title\":\"...\",\"task_ids\":[1],\"type\":\"...\"}\n"
    "- For WEEK/MONTH plans: EACH block MUST include \"date\":\"YYYY-MM-DD\" (the specific calendar day). "
    "Example: {\"date\":\"2026-06-02\",\"start\":\"08:00\",\"end\":\"09:00\",\"title\":\"...\",\"task_ids\":[1],\"type\":\"focus\"}\n"
    "\nOutput schema: {"
    "\"period\":\"day|week|month|year\","
    "\"date_range\":{\"start\":\"YYYY-MM-DD\",\"end\":\"YYYY-MM-DD\"},"
    "\"blocks\":[{\"date\":\"YYYY-MM-DD\",\"start\":\"HH:MM\",\"end\":\"HH:MM\",\"title\":\"string\","
    "\"task_ids\":[1],\"type\":\"focus|admin|break|recovery|planning|milestone\"}],"
    "\"selected_task_ids\":[1],\"not_selected_task_ids\":[2],\"goal_ids\":[1],"
    "\"rationale\":[\"string\"],\"risks\":[\"string\"],\"fallback_plan\":[\"string\"],"
    "\"questions\":[\"string\"],\"confidence\":0.7}. "
    "For month and year plans, focus on goals, milestones, constraints and capacity."
)

_EDIT_PROMPT = (
    "You are editing a weekly productivity plan. "
    "The user wants to make a specific change. "
    "Modify only what the instruction says — keep all other blocks unchanged. "
    "Return only valid JSON without markdown: "
    "{\"blocks\":[{\"date\":\"YYYY-MM-DD\",\"start\":\"HH:MM\",\"end\":\"HH:MM\","
    "\"title\":\"string\",\"task_ids\":[],\"type\":\"focus\"}],"
    "\"rationale\":[\"one-line reason for the change\"]}. "
    "Keep all existing blocks that were not modified. "
    "Dates must stay within the plan's date_range. "
    "Times must be realistic (no overlaps on the same day)."
)


def _parse_date(raw: str) -> date:
    return datetime.strptime(raw, "%Y-%m-%d").date()


def _period_range(period: str, start_raw: str = None) -> Tuple[date, date]:
    start = _parse_date(start_raw) if start_raw else date.today()
    if period == "day":
        return start, start
    if period == "week":
        week_start = start - timedelta(days=start.weekday())
        return week_start, week_start + timedelta(days=6)
    if period == "month":
        month_start = start.replace(day=1)
        next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        return month_start, next_month - timedelta(days=1)
    if period == "year":
        return start.replace(month=1, day=1), start.replace(month=12, day=31)
    raise ValueError("unsupported period")


def _minutes_between(start: time, end: time) -> int:
    start_minutes = start.hour * 60 + start.minute
    end_minutes = end.hour * 60 + end.minute
    if end_minutes <= start_minutes:
        return 0
    return end_minutes - start_minutes


def _parse_hhmm(s: Optional[str]) -> Optional[int]:
    if not s:
        return None
    try:
        parts = str(s).split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except (ValueError, IndexError):
        return None


def _min_to_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _compute_free_slots(profile: Optional[UserProfile], windows: List[AvailabilityWindow]) -> List[Dict]:
    """Вычисляет свободные окна = (от подъёма до сна) минус busy-окна."""
    wake_min = _parse_hhmm(profile.wake_time if profile else None) or 8 * 60
    sleep_min = _parse_hhmm(profile.sleep_time if profile else None) or 23 * 60
    if sleep_min <= wake_min:
        sleep_min = wake_min + 8 * 60

    # Собираем busy-интервалы, обрезаем по wake-sleep
    busy: List[Tuple[int, int]] = []
    for w in windows:
        if w.kind == WindowKind.busy:
            b_start = w.start_time.hour * 60 + w.start_time.minute
            b_end = w.end_time.hour * 60 + w.end_time.minute
            b_start = max(b_start, wake_min)
            b_end = min(b_end, sleep_min)
            if b_end > b_start:
                busy.append((b_start, b_end))

    # Сортируем и мёрджим пересекающиеся busy-интервалы
    busy.sort()
    merged: List[Tuple[int, int]] = []
    for b_start, b_end in busy:
        if merged and b_start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b_end))
        else:
            merged.append((b_start, b_end))

    # Вычисляем свободные слоты
    free: List[Dict] = []
    cursor = wake_min
    for b_start, b_end in merged:
        if cursor < b_start:
            free.append({
                "start": _min_to_hhmm(cursor),
                "end": _min_to_hhmm(b_start),
                "duration_min": b_start - cursor,
            })
        cursor = max(cursor, b_end)

    if cursor < sleep_min:
        free.append({
            "start": _min_to_hhmm(cursor),
            "end": _min_to_hhmm(sleep_min),
            "duration_min": sleep_min - cursor,
        })

    # Если нет свободного времени — хотя бы минимальный слот утром
    if not free:
        free.append({"start": _min_to_hhmm(wake_min), "end": _min_to_hhmm(wake_min + 60), "duration_min": 60})

    return free


def _estimate_capacity(period: str, profile: Optional[UserProfile], windows: List[AvailabilityWindow], start: date, end: date) -> Dict:
    # Лимит из профиля (что комфортно пользователю)
    focus_limit = profile.focus_capacity_min if profile and profile.focus_capacity_min else 180

    # Реально свободное время (вне рабочих/занятых окон)
    free_slots = _compute_free_slots(profile, windows)
    free_daily = sum(s["duration_min"] for s in free_slots)

    # Дневная ёмкость = min(что хочет пользователь, сколько реально свободно)
    daily_focus = min(focus_limit, free_daily) if free_daily else focus_limit

    days = max((end - start).days + 1, 1)
    if period == "day":
        total = daily_focus
    elif period == "week":
        total = daily_focus * min(days, 5)
    elif period == "month":
        total = daily_focus * 20
    else:
        total = daily_focus * 220

    buffer_ratio = 0.3 if period in {"day", "week"} else 0.2
    usable = int(total * (1 - buffer_ratio))
    return {
        "daily_focus_min": daily_focus,
        "free_daily_min": free_daily,
        "total_focus_min": total,
        "usable_focus_min": usable,
        "buffer_ratio": buffer_ratio,
    }


def _task_dict(task: Task) -> Dict:
    return {
        "id": task.id,
        "text": task.text,
        "category": task.category,
        "estimate_min": task.estimate_min or 60,
        "priority": task.priority if task.priority is not None else 1,
        "deadline": task.deadline.isoformat() if task.deadline else None,
        "status": task.status.value if isinstance(task.status, TaskStatus) else task.status,
    }


def _goal_dict(goal: Goal) -> Dict:
    return {
        "id": goal.id,
        "title": goal.title,
        "description": goal.description,
        "horizon": goal.horizon.value if hasattr(goal.horizon, "value") else goal.horizon,
        "status": goal.status.value if hasattr(goal.status, "value") else goal.status,
        "target_date": goal.target_date.isoformat() if goal.target_date else None,
        "priority": goal.priority,
        "success_metric": goal.success_metric,
    }


def _window_dict(window: AvailabilityWindow) -> Dict:
    return {
        "day_of_week": window.day_of_week,
        "start_time": window.start_time.strftime("%H:%M"),
        "end_time": window.end_time.strftime("%H:%M"),
        "kind": window.kind.value if hasattr(window.kind, "value") else window.kind,
        "label": window.label,
    }


def _event_dict(event: Event) -> Dict:
    return {
        "ts": event.ts.isoformat() if event.ts else None,
        "type": event.type,
        "payload": event.payload or {},
    }


def _build_context(session: Session, payload: PeriodPlanRequest) -> Dict:
    user = get_or_create_user(session, payload.tg_id)
    start, end = _period_range(payload.period, payload.start_date)
    profile = None
    windows = []
    goals = []

    try:
        profile = session.query(UserProfile).filter(UserProfile.user_id == user.id).one_or_none()
        windows = session.query(AvailabilityWindow).filter(AvailabilityWindow.user_id == user.id).all()
        goals = (
            session.query(Goal)
            .filter(Goal.user_id == user.id, Goal.status == GoalStatus.active)
            .order_by(Goal.priority.desc(), Goal.id.asc())
            .all()
        )
    except SQLAlchemyError:
        session.rollback()

    tasks = (
        session.query(Task)
        .filter(Task.user_id == user.id, Task.status.in_([TaskStatus.backlog, TaskStatus.scheduled]))
        .order_by(Task.priority.desc(), Task.deadline.asc(), Task.id.asc())
        .all()
    )
    recent_from = datetime.combine(start - timedelta(days=21), time.min)
    events = (
        session.query(Event)
        .filter(Event.user_id == user.id, Event.ts >= recent_from)
        .order_by(Event.ts.desc())
        .limit(50)
        .all()
    )
    try:
        patterns = session.query(Pattern).filter(Pattern.user_id == user.id).all()
    except SQLAlchemyError:
        session.rollback()
        patterns = []
    profile_payload = user.preferences or {}
    if profile:
        profile_payload.update(
            {
                "about": profile.about,
                "occupation": profile.occupation,
                "wake_time": profile.wake_time,
                "sleep_time": profile.sleep_time,
                "focus_capacity_min": profile.focus_capacity_min,
                "constraints": profile.constraints or [],
            }
        )

    capacity = _estimate_capacity(payload.period, profile, windows, start, end)
    free_slots = _compute_free_slots(profile, windows)
    return {
        "user": user,
        "start": start,
        "end": end,
        "packet": {
            "period": payload.period,
            "date_range": {"start": start.isoformat(), "end": end.isoformat()},
            "profile": profile_payload,
            "capacity": capacity,
            "availability": [_window_dict(window) for window in windows],
            "free_slots": free_slots,
            "goals": [_goal_dict(goal) for goal in goals],
            "candidate_tasks": [_task_dict(task) for task in tasks],
            "recent_events": [_event_dict(event) for event in events],
            "patterns": [
                {"last_summary": pattern.last_summary, "heuristics": pattern.heuristics or {}}
                for pattern in patterns
            ],
        },
        "tasks": tasks,
        "goals": goals,
        "free_slots": free_slots,
    }


def _find_week_plan_for_date(session: Session, user_id: int, target_date: date):
    """Return the saved week plan JSON that covers target_date, or None."""
    monday = target_date - timedelta(days=target_date.weekday())
    plan = (
        session.query(Plan)
        .filter(Plan.user_id == user_id, Plan.date == monday)
        .order_by(Plan.id.desc())
        .first()
    )
    if plan and plan.plan_json and plan.plan_json.get("period") == "week":
        return plan.plan_json
    return None


def _extract_json(raw: str) -> Dict:
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("No JSON object found")
    return json.loads(raw[start : end + 1])


def _fallback_response(packet: Dict) -> Dict:
    period = packet["period"]
    tasks = packet["candidate_tasks"]
    goals = packet["goals"]
    usable = packet["capacity"]["usable_focus_min"]
    free_slots = packet.get("free_slots") or []
    selected = []
    used = 0
    for task in tasks:
        estimate = task.get("estimate_min") or 60
        if used + estimate > usable and selected:
            continue
        selected.append(task)
        used += estimate
        if period == "day" and len(selected) >= 3:
            break
        if period == "week" and len(selected) >= 10:
            break

    selected_ids = [task["id"] for task in selected]
    not_selected_ids = [task["id"] for task in tasks if task["id"] not in selected_ids]
    if period == "day":
        blocks = _day_blocks(selected, free_slots)
    elif period == "week":
        blocks = _week_blocks(selected, packet["date_range"]["start"], free_slots)
    else:
        blocks = _horizon_blocks(period, goals, packet["date_range"])

    rationale = [
        "План собран консервативно: сначала задачи с высоким приоритетом и дедлайнами.",
        "Часть ёмкости оставлена буфером.",
    ]
    if free_slots:
        windows_str = ", ".join(f"{s['start']}–{s['end']}" for s in free_slots[:3])
        rationale.append(f"Свободное время: {windows_str}.")

    return {
        "period": period,
        "date_range": packet["date_range"],
        "blocks": blocks,
        "selected_task_ids": selected_ids,
        "not_selected_task_ids": not_selected_ids,
        "goal_ids": [goal["id"] for goal in goals[:5]],
        "rationale": rationale,
        "risks": ["Оценки времени могут быть неточными, если задачи добавлены без estimate."],
        "fallback_plan": ["Если день сорвётся, выполни только первую выбранную задачу."],
        "questions": [],
        "confidence": 0.55 if selected or goals else 0.3,
    }


def _day_blocks(tasks: List[Dict], free_slots: Optional[List[Dict]] = None) -> List[Dict]:
    """Расставляет задачи по тайм-блокам строго внутри свободных окон."""
    if not free_slots:
        free_slots = [{"start": "09:00", "end": "18:00", "duration_min": 540}]

    def slot_start(s: Dict) -> int:
        h, m = s["start"].split(":")
        return int(h) * 60 + int(m)

    def slot_end(s: Dict) -> int:
        h, m = s["end"].split(":")
        return int(h) * 60 + int(m)

    blocks = []
    slot_idx = 0
    cursor = slot_start(free_slots[0])

    for task in tasks:
        estimate = min(max(task.get("estimate_min") or 60, 30), 120)

        # Ищем слот с достаточным местом
        placed = False
        while slot_idx < len(free_slots):
            end_avail = slot_end(free_slots[slot_idx])
            if cursor + estimate <= end_avail:
                blocks.append({
                    "start": _min_to_hhmm(cursor),
                    "end": _min_to_hhmm(cursor + estimate),
                    "title": task["text"],
                    "task_ids": [task["id"]],
                    "type": "focus",
                })
                cursor += estimate + 15  # 15 мин между блоками
                placed = True
                break
            # Этот слот заполнен — переходим к следующему
            slot_idx += 1
            if slot_idx < len(free_slots):
                cursor = slot_start(free_slots[slot_idx])

        if not placed:
            break

    if not blocks:
        start_str = free_slots[0]["start"]
        h, m = start_str.split(":")
        end_min = int(h) * 60 + int(m) + 30
        blocks.append({"start": start_str, "end": _min_to_hhmm(end_min),
                        "title": "Собрать задачи", "task_ids": [], "type": "planning"})
    return blocks


def _week_blocks(tasks: List[Dict], start_raw: str, free_slots: Optional[List[Dict]] = None) -> List[Dict]:
    start = _parse_date(start_raw)
    if not free_slots:
        free_slots = [{"start": "09:00", "end": "18:00", "duration_min": 540}]

    def slot_start_min(s: Dict) -> int:
        h, m = s["start"].split(":")
        return int(h) * 60 + int(m)

    first_slot = free_slots[0]["start"]

    blocks = []
    # Track per-day cursor (minutes from midnight) to avoid overlaps
    day_cursors: Dict[str, int] = {}

    for index, task in enumerate(tasks):
        day = start + timedelta(days=index % 5)
        day_str = day.isoformat()
        estimate = min(max(task.get("estimate_min") or 60, 30), 120)

        if day_str not in day_cursors:
            day_cursors[day_str] = slot_start_min(free_slots[0])
        cursor = day_cursors[day_str]

        blocks.append({
            "date": day_str,
            "start": _min_to_hhmm(cursor),
            "end": _min_to_hhmm(cursor + estimate),
            "title": task["text"],
            "task_ids": [task["id"]],
            "type": "focus",
        })
        day_cursors[day_str] = cursor + estimate + 15  # 15-min gap

    return blocks


def _horizon_blocks(period: str, goals: List[Dict], date_range: Dict) -> List[Dict]:
    blocks = []
    for goal in goals[:7]:
        blocks.append(
            {
                "start": date_range["start"],
                "end": date_range["end"],
                "title": goal["title"],
                "task_ids": [],
                "type": "milestone",
            }
        )
    if not blocks:
        blocks.append(
            {
                "start": date_range["start"],
                "end": date_range["end"],
                "title": f"Определить фокус на {period}",
                "task_ids": [],
                "type": "planning",
            }
        )
    return blocks


def _normalize_response(raw: Dict, packet: Dict) -> PeriodPlanResponse:
    task_ids = {task["id"] for task in packet["candidate_tasks"]}
    goal_ids = {goal["id"] for goal in packet["goals"]}
    selected = [task_id for task_id in raw.get("selected_task_ids", []) if task_id in task_ids]
    not_selected = [task_id for task_id in raw.get("not_selected_task_ids", []) if task_id in task_ids and task_id not in selected]
    if not not_selected:
        not_selected = [task_id for task_id in task_ids if task_id not in selected]

    blocks = []
    for block in raw.get("blocks", []):
        block_task_ids = [task_id for task_id in block.get("task_ids", []) if task_id in task_ids]
        entry = {
            "start": block.get("start"),
            "end": block.get("end"),
            "title": block.get("title") or "Плановый блок",
            "task_ids": block_task_ids,
            "type": block.get("type") or "focus",
        }
        if block.get("date"):
            entry["date"] = block["date"]
        blocks.append(entry)

    if not blocks:
        blocks = _fallback_response(packet)["blocks"]

    return PeriodPlanResponse(
        period=packet["period"],
        date_range=DateRange(**packet["date_range"]),
        blocks=blocks,
        selected_task_ids=selected,
        not_selected_task_ids=not_selected,
        goal_ids=[goal_id for goal_id in raw.get("goal_ids", []) if goal_id in goal_ids],
        rationale=[str(item) for item in raw.get("rationale", [])],
        risks=[str(item) for item in raw.get("risks", [])],
        fallback_plan=[str(item) for item in raw.get("fallback_plan", [])],
        questions=[str(item) for item in raw.get("questions", [])],
        confidence=float(raw.get("confidence", 0.5)),
    )


async def build_period_plan(session: Session, payload: PeriodPlanRequest) -> PeriodPlanResponse:
    context = _build_context(session, payload)

    # For week plans: return approved plan from DB if available
    if payload.period == "week":
        target_date = context["start"]
        week_json = _find_week_plan_for_date(session, context["user"].id, target_date)
        if week_json:
            return PeriodPlanResponse(
                period="week",
                date_range=DateRange(**week_json["date_range"]),
                blocks=week_json.get("blocks") or [],
                selected_task_ids=week_json.get("selected_task_ids") or [],
                not_selected_task_ids=week_json.get("not_selected_task_ids") or [],
                goal_ids=week_json.get("goal_ids") or [],
                rationale=week_json.get("rationale") or [],
                risks=week_json.get("risks") or [],
                fallback_plan=week_json.get("fallback_plan") or [],
                questions=[],
                confidence=float(week_json.get("confidence") or 0.9),
            )

    # For day plans: serve blocks directly from approved week plan when available
    if payload.period == "day":
        target_date = context["start"]
        week_json = _find_week_plan_for_date(session, context["user"].id, target_date)
        if week_json:
            day_blocks = [b for b in week_json.get("blocks") or [] if b.get("date") == target_date.isoformat()]
            # Strip "date" key — it's a day plan now
            clean_blocks = [{k: v for k, v in b.items() if k != "date"} for b in day_blocks]
            if not clean_blocks:
                rationale = [f"На {target_date.strftime('%d.%m')} задач в недельном плане нет — можешь отдохнуть или добавить задачи вручную."]
            else:
                rationale = ["План на день взят из утверждённого недельного плана."]
            return PeriodPlanResponse(
                period="day",
                date_range=DateRange(start=target_date.isoformat(), end=target_date.isoformat()),
                blocks=clean_blocks,
                selected_task_ids=week_json.get("selected_task_ids") or [],
                not_selected_task_ids=week_json.get("not_selected_task_ids") or [],
                goal_ids=week_json.get("goal_ids") or [],
                rationale=rationale,
                risks=[],
                fallback_plan=[],
                questions=[],
                confidence=0.9,
            )

    packet = context["packet"]
    try:
        raw = await llm_client.generate(
            LLMRequest(
                messages=[
                    ChatMessage(role="system", content=_PERIOD_PROMPT),
                    ChatMessage(role="user", content=json.dumps(packet, ensure_ascii=False)),
                ],
                max_tokens=1200,
                temperature=0.2,
            )
        )
        response = _normalize_response(_extract_json(raw), packet)
    except Exception:
        response = _normalize_response(_fallback_response(packet), packet)

    session.add(
        Plan(
            user_id=context["user"].id,
            date=context["start"],
            plan_json=response.model_dump(),
            rationale=response.rationale,
            created_at=datetime.utcnow().isoformat(),
        )
    )

    if payload.period == "day":
        for task in context["tasks"]:
            if task.id in response.selected_task_ids:
                task.status = TaskStatus.scheduled

    session.commit()
    return response


async def edit_period_plan(current_plan: Dict, instruction: str) -> Dict:
    """Call LLM to edit an existing plan based on a user instruction."""
    payload = {
        "current_plan": current_plan,
        "instruction": instruction,
    }
    raw = await llm_client.generate(
        LLMRequest(
            messages=[
                ChatMessage(role="system", content=_EDIT_PROMPT),
                ChatMessage(role="user", content=json.dumps(payload, ensure_ascii=False)),
            ],
            max_tokens=1200,
            temperature=0.2,
        )
    )
    modified = _extract_json(raw)
    # Merge edited blocks back into the existing plan, keep other metadata
    result = dict(current_plan)
    if modified.get("blocks"):
        result["blocks"] = modified["blocks"]
    if modified.get("rationale"):
        result["rationale"] = modified["rationale"]
    return result
