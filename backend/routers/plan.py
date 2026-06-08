from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models.plan import Plan
from backend.models.task import Task, TaskStatus
from backend.schemas.plan import DateRange, PeriodPlanRequest, PeriodPlanResponse, PlanEditRequest, PlanGenerateRequest, PlanRequest, PlanResponse, PlanUpsertRequest, Preference
from backend.services.period_planner import build_period_plan, edit_period_plan
from backend.services.planner import build_plan
from backend.services.users import get_or_create_user

router = APIRouter()


@router.post("", response_model=PlanResponse)
async def generate_plan(payload: PlanGenerateRequest, session: Session = Depends(get_db)):
    try:
        period_response = await build_period_plan(
            session,
            PeriodPlanRequest(tg_id=payload.tg_id, period="day", start_date=payload.date),
        )
        return PlanResponse(
            date=period_response.date_range.start,
            blocks=[
                {
                    "start": block.get("start") or "09:00",
                    "end": block.get("end") or "10:00",
                    "title": block.get("title") or "Плановый блок",
                    "task_ids": block.get("task_ids") or [],
                    "type": block.get("type") or "focus",
                }
                for block in period_response.blocks
            ],
            questions=period_response.questions,
            rationale=period_response.rationale,
            assumptions=period_response.risks,
            confidence=period_response.confidence,
        )
    except Exception:
        return await _generate_legacy_day_plan(payload, session)


@router.post("/day", response_model=PeriodPlanResponse)
async def generate_day_plan(payload: PlanGenerateRequest, session: Session = Depends(get_db)):
    return await build_period_plan(
        session,
        PeriodPlanRequest(tg_id=payload.tg_id, period="day", start_date=payload.date),
    )


@router.post("/week", response_model=PeriodPlanResponse)
async def generate_week_plan(payload: PlanGenerateRequest, session: Session = Depends(get_db)):
    return await build_period_plan(
        session,
        PeriodPlanRequest(tg_id=payload.tg_id, period="week", start_date=payload.date),
    )


@router.post("/month", response_model=PeriodPlanResponse)
async def generate_month_plan(payload: PlanGenerateRequest, session: Session = Depends(get_db)):
    return await build_period_plan(
        session,
        PeriodPlanRequest(tg_id=payload.tg_id, period="month", start_date=payload.date),
    )


@router.post("/year", response_model=PeriodPlanResponse)
async def generate_year_plan(payload: PlanGenerateRequest, session: Session = Depends(get_db)):
    return await build_period_plan(
        session,
        PeriodPlanRequest(tg_id=payload.tg_id, period="year", start_date=payload.date),
    )


@router.post("/legacy", response_model=PlanResponse)
async def generate_legacy_plan(payload: PlanGenerateRequest, session: Session = Depends(get_db)):
    return await _generate_legacy_day_plan(payload, session)


async def _generate_legacy_day_plan(payload: PlanGenerateRequest, session: Session) -> PlanResponse:
    user = get_or_create_user(session, payload.tg_id)
    target_date = payload.date or (date.today() + timedelta(days=1)).isoformat()
    tasks = (
        session.query(Task)
        .filter(Task.user_id == user.id, Task.status == TaskStatus.backlog)
        .order_by(Task.priority.desc(), Task.id.asc())
        .all()
    )
    plan_payload = PlanRequest(
        tg_id=payload.tg_id,
        date=target_date,
        preferences=Preference(**(user.preferences or {})),
        tasks=[
            {
                "id": task.id,
                "text": task.text,
                "category": task.category,
                "estimate_min": task.estimate_min,
                "priority": task.priority,
                "deadline": task.deadline.isoformat() if task.deadline else None,
            }
            for task in tasks
        ],
        history=[],
    )
    response = await build_plan(plan_payload)
    session.add(
        Plan(
            user_id=user.id,
            date=datetime.strptime(target_date, "%Y-%m-%d").date(),
            plan_json=response.model_dump(),
            rationale=response.rationale,
            created_at=datetime.utcnow().isoformat(),
        )
    )
    for task in tasks:
        task.status = TaskStatus.scheduled
    session.commit()
    return response


@router.post("/upsert")
async def upsert_plan(payload: PlanUpsertRequest, session: Session = Depends(get_db)):
    """Persist a (possibly edited) plan to DB, replacing any existing plan for the same week."""
    user = get_or_create_user(session, payload.tg_id)
    plan_dict = payload.plan
    try:
        start_str = plan_dict["date_range"]["start"]
        start_date = datetime.strptime(start_str, "%Y-%m-%d").date()
    except (KeyError, ValueError):
        start_date = date.today()

    existing = (
        session.query(Plan)
        .filter(Plan.user_id == user.id, Plan.date == start_date)
        .order_by(Plan.id.desc())
        .first()
    )
    if existing:
        existing.plan_json = plan_dict
        existing.rationale = plan_dict.get("rationale") or []
    else:
        session.add(Plan(
            user_id=user.id,
            date=start_date,
            plan_json=plan_dict,
            rationale=plan_dict.get("rationale") or [],
            created_at=datetime.utcnow().isoformat(),
        ))
    session.commit()
    return {"saved": True}


@router.post("/edit", response_model=PeriodPlanResponse)
async def edit_plan(payload: PlanEditRequest):
    """Edit an existing plan via LLM instruction. No DB writes."""
    modified = await edit_period_plan(payload.current_plan, payload.instruction)
    date_range_raw = modified.get("date_range") or {"start": "2026-01-01", "end": "2026-01-07"}
    return PeriodPlanResponse(
        period=modified.get("period", "week"),
        date_range=DateRange(**date_range_raw),
        blocks=modified.get("blocks") or [],
        selected_task_ids=modified.get("selected_task_ids") or [],
        not_selected_task_ids=modified.get("not_selected_task_ids") or [],
        goal_ids=modified.get("goal_ids") or [],
        rationale=modified.get("rationale") or [],
        risks=modified.get("risks") or [],
        fallback_plan=modified.get("fallback_plan") or [],
        questions=[],
        confidence=float(modified.get("confidence", 0.7)),
    )


@router.post("/raw", response_model=PlanResponse)
async def generate_plan_from_payload(payload: PlanRequest):
    return await build_plan(payload)
