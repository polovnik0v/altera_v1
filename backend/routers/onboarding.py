from datetime import datetime, time

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.db import SessionLocal, get_db
from backend.models.profile import AvailabilityWindow, Goal, GoalHorizon, GoalStatus, UserProfile, WindowKind
from backend.models.task import Task, TaskStatus
from backend.schemas.onboarding import (
    OnboardingCompleteRequest,
    OnboardingCompleteResponse,
    OnboardingConfirmRequest,
    OnboardingConfirmResponse,
    OnboardingParseRequest,
    OnboardingParseResponse,
    OnboardingSaveRequest,
    OnboardingRequest,
    OnboardingResponse,
    OnboardingStatusResponse,
    OnboardingTaskPreview,
)
from backend.schemas.tasks import TaskOut
from backend.services.onboarding import handle_onboarding, parse_full_onboarding
from backend.services.users import get_or_create_user

router = APIRouter()


def _task_out(task: Task) -> TaskOut:
    return TaskOut(
        id=task.id,
        text=task.text,
        category=task.category,
        estimate_min=task.estimate_min,
        priority=task.priority,
        deadline=task.deadline.isoformat() if task.deadline else None,
        status=task.status.value if isinstance(task.status, TaskStatus) else task.status,
        source=task.source,
    )


def _parse_deadline(raw):
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_time(raw):
    if not raw:
        return None
    try:
        hours, minutes = raw.split(":", 1)
        return time(hour=int(hours), minute=int(minutes))
    except (TypeError, ValueError):
        return None


def _parse_window(raw):
    if not raw or "-" not in raw:
        return None
    start_raw, end_raw = raw.split("-", 1)
    start = _parse_time(start_raw.strip())
    end = _parse_time(end_raw.strip())
    if not start or not end:
        return None
    return start, end


def _upsert_profile_data(session: Session, user, preferences, raw_onboarding: str) -> None:
    now = datetime.utcnow()
    profile = session.query(UserProfile).filter(UserProfile.user_id == user.id).one_or_none()
    if profile is None:
        profile = UserProfile(user_id=user.id, created_at=now)

    profile.about = preferences.about
    profile.occupation = preferences.occupation
    profile.timezone = user.timezone
    profile.wake_time = preferences.wake_time
    profile.sleep_time = preferences.sleep_time
    profile.focus_capacity_min = preferences.focus_limit_min
    profile.constraints = preferences.constraints or []
    profile.raw_onboarding = raw_onboarding
    profile.updated_at = now
    session.add(profile)

    session.query(AvailabilityWindow).filter(AvailabilityWindow.user_id == user.id).delete()
    for window in preferences.work_windows or []:
        parsed = _parse_window(window)
        if not parsed:
            continue
        start, end = parsed
        session.add(
            AvailabilityWindow(
                user_id=user.id,
                day_of_week=None,
                start_time=start,
                end_time=end,
                kind=WindowKind.busy,
                label="Рабочее время",
            )
        )

    for title in preferences.long_term_goals or preferences.goals or []:
        exists = (
            session.query(Goal)
            .filter(Goal.user_id == user.id, Goal.title == title, Goal.status == GoalStatus.active)
            .one_or_none()
        )
        if exists:
            continue
        session.add(
            Goal(
                user_id=user.id,
                title=title,
                horizon=GoalHorizon.long_term,
                status=GoalStatus.active,
                priority=1,
                created_at=now,
                updated_at=now,
            )
        )


@router.get("/status/{tg_id}", response_model=OnboardingStatusResponse)
async def onboarding_status(tg_id: str, session: Session = Depends(get_db)):
    user = get_or_create_user(session, tg_id)
    response = OnboardingStatusResponse(
        tg_id=tg_id,
        onboarding_done=bool(user.onboarding_done),
        preferences=user.preferences or {},
    )
    session.commit()
    return response


@router.post("/complete", response_model=OnboardingCompleteResponse)
async def onboarding_complete(payload: OnboardingCompleteRequest, session: Session = Depends(get_db)):
    user = get_or_create_user(session, payload.tg_id)
    parsed = await parse_full_onboarding(payload.message)
    preferences = parsed["preferences"]

    user.preferences = preferences.model_dump()
    user.onboarding_done = True
    session.add(user)
    session.flush()
    _upsert_profile_data(session, user, preferences, payload.message)

    created = []
    for item in parsed["tasks"]:
        task = Task(
            user_id=user.id,
            text=item["text"],
            category=item.get("category") or "personal",
            estimate_min=item.get("estimate_min") or 60,
            priority=item.get("priority") if item.get("priority") is not None else 1,
            deadline=_parse_deadline(item.get("deadline")),
            status=TaskStatus.backlog,
            source="agent",
        )
        session.add(task)
        created.append(task)

    session.commit()
    for task in created:
        session.refresh(task)

    return OnboardingCompleteResponse(
        saved=True,
        preferences=preferences,
        tasks_created=[_task_out(task) for task in created],
        summary=parsed["summary"],
    )


@router.post("/parse", response_model=OnboardingParseResponse)
async def onboarding_parse(payload: OnboardingParseRequest):
    """Parse onboarding text via LLM, no DB writes."""
    parsed = await parse_full_onboarding(payload.message)
    return OnboardingParseResponse(
        preferences=parsed["preferences"],
        tasks=[OnboardingTaskPreview(**t) for t in parsed["tasks"]],
        summary=parsed["summary"],
    )


@router.post("/save", response_model=OnboardingCompleteResponse)
async def onboarding_save(payload: OnboardingSaveRequest, session: Session = Depends(get_db)):
    """Save pre-parsed profile and tasks, no LLM call."""
    user = get_or_create_user(session, payload.tg_id)
    preferences = payload.preferences

    user.preferences = preferences.model_dump()
    user.onboarding_done = True
    session.add(user)
    session.flush()
    _upsert_profile_data(session, user, preferences, payload.raw_message or "")

    # Delete stale onboarding tasks to avoid duplicates across re-onboardings
    session.query(Task).filter(
        Task.user_id == user.id,
        Task.source == "agent",
        Task.status == TaskStatus.backlog,
    ).delete()

    created = []
    for item in payload.tasks:
        task = Task(
            user_id=user.id,
            text=item.text,
            category=item.category or "personal",
            estimate_min=item.estimate_min or 60,
            priority=item.priority if item.priority is not None else 1,
            deadline=_parse_deadline(item.deadline),
            status=TaskStatus.backlog,
            source="agent",
        )
        session.add(task)
        created.append(task)

    session.commit()
    for task in created:
        session.refresh(task)

    return OnboardingCompleteResponse(
        saved=True,
        preferences=preferences,
        tasks_created=[_task_out(task) for task in created],
        summary="Профиль и задачи сохранены.",
    )


@router.post("", response_model=OnboardingResponse)
async def onboarding_step(payload: OnboardingRequest):
    return await handle_onboarding(payload)


@router.post("/confirm", response_model=OnboardingConfirmResponse)
async def onboarding_confirm(payload: OnboardingConfirmRequest):
    with SessionLocal() as session:
        user = get_or_create_user(session, payload.tg_id)
        user.preferences = payload.preferences.model_dump()
        user.onboarding_done = True
        session.add(user)
        session.commit()
    return OnboardingConfirmResponse(saved=True)
