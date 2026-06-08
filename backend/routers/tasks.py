from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models.event import Event
from backend.models.task import Task, TaskStatus
from backend.schemas.tasks import TaskCreate, TaskOut, TaskUpdateStatus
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


def _parse_deadline(raw: Optional[str]):
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="deadline must be YYYY-MM-DD") from exc


@router.post("", response_model=TaskOut)
async def create_task(task: TaskCreate, session: Session = Depends(get_db)):
    user = get_or_create_user(session, task.tg_id)
    db_task = Task(
        user_id=user.id,
        text=task.text,
        category=task.category or "personal",
        estimate_min=task.estimate_min or 60,
        priority=task.priority if task.priority is not None else 1,
        deadline=_parse_deadline(task.deadline),
        status=TaskStatus.backlog,
        source="manual",
    )
    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    return _task_out(db_task)


@router.get("/{tg_id}", response_model=List[TaskOut])
async def list_tasks(tg_id: str, session: Session = Depends(get_db)):
    user = get_or_create_user(session, tg_id)
    tasks = (
        session.query(Task)
        .filter(Task.user_id == user.id)
        .order_by(Task.id.desc())
        .all()
    )
    session.commit()
    return [_task_out(task) for task in tasks]


@router.post("/{task_id}/status", response_model=TaskOut)
async def update_status(task_id: int, payload: TaskUpdateStatus, session: Session = Depends(get_db)):
    user = get_or_create_user(session, payload.tg_id)
    task = session.query(Task).filter(Task.id == task_id, Task.user_id == user.id).one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")

    task.status = TaskStatus(payload.status)
    session.add(
        Event(
            user_id=user.id,
            ts=datetime.utcnow(),
            type=payload.status,
            payload={
                "task_id": task.id,
                "title": task.text,
                "category": task.category,
                "reason": payload.reason,
            },
        )
    )
    session.commit()
    session.refresh(task)
    return _task_out(task)
