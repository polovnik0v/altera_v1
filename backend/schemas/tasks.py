from pydantic import BaseModel
from typing import Literal, Optional


class TaskCreate(BaseModel):
    tg_id: str
    text: str
    category: Optional[Literal["work", "personal", "health"]] = None
    estimate_min: Optional[int] = None
    priority: Optional[int] = None
    deadline: Optional[str] = None


class TaskUpdateStatus(BaseModel):
    tg_id: str
    status: Literal["backlog", "scheduled", "done", "cancelled"]
    reason: Optional[str] = None


class TaskOut(BaseModel):
    id: int
    text: str
    category: Optional[Literal["work", "personal", "health"]] = None
    estimate_min: Optional[int] = None
    priority: Optional[int] = None
    deadline: Optional[str] = None
    status: Literal["backlog", "scheduled", "done", "cancelled"] = "backlog"
    source: Literal["manual", "agent"] = "manual"
