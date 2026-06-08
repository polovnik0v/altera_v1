from sqlalchemy import Column, Integer, String, ForeignKey, Date, Enum
from sqlalchemy.orm import relationship
from backend.models import Base
import enum


class TaskStatus(str, enum.Enum):
    backlog = "backlog"
    scheduled = "scheduled"
    done = "done"
    cancelled = "cancelled"


class Task(Base):
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    text = Column(String, nullable=False)
    category = Column(String, nullable=True)
    estimate_min = Column(Integer, nullable=True)
    priority = Column(Integer, nullable=True)
    deadline = Column(Date, nullable=True)
    status = Column(Enum(TaskStatus), default=TaskStatus.backlog)
    source = Column(String, default="manual")

    user = relationship("User", backref="tasks")
