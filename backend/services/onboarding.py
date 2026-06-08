import json
import re
from typing import Dict, List

from backend.schemas.plan import Preference
from backend.schemas.onboarding import OnboardingRequest, OnboardingResponse
import httpx

from backend.services.llm import get_llm_client, LLMRequest, ChatMessage

llm_client = get_llm_client()

_PROMPT = (
    "Ты извлекаешь данные онбординга из текста пользователя. "
    "Верни только JSON объект с полями: "
    "wake_time (HH:MM), sleep_time (HH:MM), "
    "work_windows (список строк HH:MM-HH:MM), "
    "focus_limit_min (целое число минут), goals (список строк). "
    "Если поля не упомянуты, ставь null. "
    "Не добавляй пояснений, только JSON."
)

_PROFILE_PROMPT = (
    "Ты помогаешь настроить AI-планировщик. "
    "Пользователь одним текстом рассказывает о себе, режиме дня, долгосрочных целях и текущих задачах. "
    "Верни только JSON объект без markdown.\n\n"
    "ВАЖНО — поле work_windows:\n"
    "work_windows = часы, когда пользователь ЗАНЯТ на работе у работодателя (офис, удалёнка на компанию) "
    "и НЕ может делать личные/сторонние задачи.\n"
    "Если пользователь говорит 'работаю 10:00–18:00' — это его рабочий день у работодателя, "
    "в эти часы планировщик НЕ должен ставить личные задачи.\n"
    "Если человек фрилансер или работает над своим проектом без фиксированного расписания — "
    "work_windows = [].\n\n"
    "Категории задач (current_tasks.category):\n"
    "- 'work': задачи по основной работе/проекту (можно делать в рабочее время)\n"
    "- 'personal': личные дела, обучение, хобби (только вне рабочих часов)\n"
    "- 'health': спорт, здоровье, сон (только вне рабочих часов)\n\n"
    "Схема ответа: {\"profile\": {\"about\": string|null, \"occupation\": string|null, "
    "\"wake_time\": \"HH:MM\"|null, \"sleep_time\": \"HH:MM\"|null, "
    "\"work_windows\": [\"HH:MM-HH:MM\"], \"focus_limit_min\": int|null, "
    "\"constraints\": [string], \"long_term_goals\": [string], \"current_focus\": [string]}, "
    "\"current_tasks\": [{\"text\": string, \"category\": \"work\"|\"personal\"|\"health\", "
    "\"estimate_min\": int|null, \"priority\": int|null, \"deadline\": \"YYYY-MM-DD\"|null}], "
    "\"summary\": string}. "
    "current_tasks — конкретные действия для трекинга. "
    "long_term_goals — цели, не задачи. Не выдумывай даты."
)

_QUESTIONS = {
    "wake_time": "Во сколько ты обычно встаешь?",
    "sleep_time": "Во сколько обычно ложишься спать?",
    "work_windows": "Какие рабочие окна у тебя есть? Например 10:00-13:00, 15:00-18:00.",
    "focus_limit_min": "Сколько фокусных блоков в день комфортно? (например 2 по 60-90 минут)",
    "goals": "Какие 2-3 цели на неделю хочешь держать в фокусе?",
}

_onboarding_state: Dict[str, Preference] = {}


def _extract_json(raw: str) -> dict:
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found")
    return json.loads(raw[start : end + 1])


def _merge_preferences(current: Preference, update: dict) -> Preference:
    data = current.model_dump()
    for key in ("wake_time", "sleep_time", "work_windows", "focus_limit_min", "goals"):
        if key in update and update[key] is not None:
            data[key] = update[key]
    return Preference(**data)


def _normalize_time(raw: str) -> str | None:
    match = re.search(r"\b(\d{1,2})(?::(\d{2}))?\b", raw)
    if not match:
        return None
    hours = int(match.group(1))
    minutes = int(match.group(2) or "00")
    if hours > 23 or minutes > 59:
        return None
    return f"{hours:02d}:{minutes:02d}"


def _extract_time_after(raw: str, keywords: list[str]) -> str | None:
    pattern = r"(?:%s)\D{0,10}(\d{1,2}(?::\d{2})?)" % "|".join(keywords)
    match = re.search(pattern, raw, flags=re.IGNORECASE)
    if not match:
        return None
    return _normalize_time(match.group(1))


def _extract_time_ranges(raw: str) -> list[str]:
    ranges: list[str] = []
    pattern = re.compile(
        r"(?:с\s*)?(\d{1,2})(?::(\d{2}))?\s*(?:-|до|–)\s*(\d{1,2})(?::(\d{2}))?"
    )
    for match in pattern.finditer(raw):
        start_h = int(match.group(1))
        start_m = int(match.group(2) or "00")
        end_h = int(match.group(3))
        end_m = int(match.group(4) or "00")
        if start_h > 23 or end_h > 23 or start_m > 59 or end_m > 59:
            continue
        ranges.append(f"{start_h:02d}:{start_m:02d}-{end_h:02d}:{end_m:02d}")
    return ranges


def _extract_focus_limit(raw: str) -> int | None:
    if not re.search(r"фокус|блок", raw, flags=re.IGNORECASE):
        return None

    blocks_match = re.search(r"(\d+)\s*блок", raw, flags=re.IGNORECASE)
    minutes_match = re.search(r"по\s*(\d+)\s*мин", raw, flags=re.IGNORECASE)
    if blocks_match and minutes_match:
        return int(blocks_match.group(1)) * int(minutes_match.group(1))

    minutes_simple = re.search(r"(\d+)\s*мин", raw, flags=re.IGNORECASE)
    if minutes_simple:
        return int(minutes_simple.group(1))

    return None


def _extract_goals(raw: str) -> list[str] | None:
    match = re.search(r"цели?\s*[:\-]\s*(.+)$", raw, flags=re.IGNORECASE)
    if not match:
        return None
    goals_raw = match.group(1)
    parts = re.split(r"[,;]|\s+и\s+", goals_raw)
    goals = [part.strip() for part in parts if part.strip()]
    return goals or None


def _heuristic_update(current: Preference, message: str) -> dict:
    update: dict = {}

    wake_time = _extract_time_after(message, ["встаю", "просып", "подъем", "встаем", "встаёт", "встает"])
    sleep_time = _extract_time_after(message, ["ложусь", "сплю", "сон", "засыпаю"])

    if wake_time and not current.wake_time:
        update["wake_time"] = wake_time
    if sleep_time and not current.sleep_time:
        update["sleep_time"] = sleep_time

    if not current.work_windows:
        windows = _extract_time_ranges(message)
        if windows:
            update["work_windows"] = windows

    if current.focus_limit_min is None:
        focus_limit = _extract_focus_limit(message)
        if focus_limit is not None:
            update["focus_limit_min"] = focus_limit

    if not current.goals:
        goals = _extract_goals(message)
        if goals:
            update["goals"] = goals

    return update


def _missing_fields(pref: Preference) -> List[str]:
    missing = []
    if not pref.wake_time:
        missing.append("wake_time")
    if not pref.sleep_time:
        missing.append("sleep_time")
    if not pref.work_windows:
        missing.append("work_windows")
    if pref.focus_limit_min is None:
        missing.append("focus_limit_min")
    if not pref.goals:
        missing.append("goals")
    return missing


async def parse_full_onboarding(message: str) -> dict:
    """Call LLM to fully parse onboarding message. Returns dict with preferences, tasks, summary."""
    raw = await llm_client.generate(
        LLMRequest(
            messages=[
                ChatMessage(role="system", content=_PROFILE_PROMPT),
                ChatMessage(role="user", content=message),
            ],
            max_tokens=1000,
            temperature=0.0,
        )
    )
    data = _extract_json(raw)
    profile = data.get("profile", {})
    tasks_raw = data.get("current_tasks", [])
    summary = data.get("summary", "")

    preferences = Preference(
        about=profile.get("about"),
        occupation=profile.get("occupation"),
        wake_time=profile.get("wake_time"),
        sleep_time=profile.get("sleep_time"),
        work_windows=profile.get("work_windows") or [],
        focus_limit_min=profile.get("focus_limit_min"),
        constraints=profile.get("constraints") or [],
        long_term_goals=profile.get("long_term_goals") or profile.get("current_focus") or [],
        goals=profile.get("long_term_goals") or profile.get("current_focus") or [],
    )

    tasks = []
    for t in tasks_raw:
        tasks.append({
            "text": t.get("text", ""),
            "category": t.get("category", "personal"),
            "estimate_min": t.get("estimate_min"),
            "priority": t.get("priority") or 1,
            "deadline": t.get("deadline"),
        })

    return {"preferences": preferences, "tasks": tasks, "summary": summary}


async def handle_onboarding(payload: OnboardingRequest) -> OnboardingResponse:
    """Collect onboarding preferences using LLM parsing and deterministic questions."""
    current = _onboarding_state.get(payload.tg_id, Preference())
    message = (payload.message or "").strip()

    if message:
        user_payload = {
            "current": current.model_dump(),
            "message": message,
        }
        try:
            heuristic = _heuristic_update(current, message)
            if heuristic:
                current = _merge_preferences(current, heuristic)

            raw = await llm_client.generate(
                LLMRequest(
                    messages=[
                        ChatMessage(role="system", content=_PROMPT),
                        ChatMessage(role="user", content=json.dumps(user_payload, ensure_ascii=False)),
                    ],
                    max_tokens=300,
                    temperature=0.0,
                )
            )
            update = _extract_json(raw)
            current = _merge_preferences(current, update)
        except httpx.HTTPStatusError:
            pass
        except Exception:
            pass

    _onboarding_state[payload.tg_id] = current
    missing = _missing_fields(current)
    done = len(missing) == 0
    questions = [] if done else [_QUESTIONS[missing[0]]]

    return OnboardingResponse(
        preferences=current,
        missing=missing,
        questions=questions,
        done=done,
    )
