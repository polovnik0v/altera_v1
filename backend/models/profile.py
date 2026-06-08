import enum

from sqlalchemy import Column, Date, DateTime, Enum, ForeignKey, Integer, JSON, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import relationship

from backend.models import Base


class WindowKind(str, enum.Enum):
    free = "free"
    busy = "busy"
    focus = "focus"


class GoalHorizon(str, enum.Enum):
    current = "current"
    week = "week"
    month = "month"
    quarter = "quarter"
    year = "year"
    long_term = "long_term"


class GoalStatus(str, enum.Enum):
    active = "active"
    done = "done"
    paused = "paused"
    cancelled = "cancelled"


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, unique=True)
    display_name = Column(String, nullable=True)
    about = Column(Text, nullable=True)
    occupation = Column(String, nullable=True)
    employment_type = Column(String, nullable=True)
    timezone = Column(String, nullable=True)
    wake_time = Column(String, nullable=True)
    sleep_time = Column(String, nullable=True)
    focus_capacity_min = Column(Integer, nullable=True)
    constraints = Column(JSON, default=list)
    raw_onboarding = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=True)

    user = relationship("User", backref="profile")


class AvailabilityWindow(Base):
    __tablename__ = "availability_windows"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    day_of_week = Column(Integer, nullable=True)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    kind = Column(Enum(WindowKind), default=WindowKind.free, nullable=False)
    label = Column(String, nullable=True)

    user = relationship("User", backref="availability_windows")


class Goal(Base):
    __tablename__ = "goals"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    horizon = Column(Enum(GoalHorizon), default=GoalHorizon.long_term, nullable=False)
    status = Column(Enum(GoalStatus), default=GoalStatus.active, nullable=False)
    target_date = Column(Date, nullable=True)
    priority = Column(Integer, nullable=True)
    success_metric = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=True)
    updated_at = Column(DateTime, nullable=True)

    user = relationship("User", backref="goals")


class GoalProgress(Base):
    __tablename__ = "goal_progress"

    id = Column(Integer, primary_key=True, index=True)
    goal_id = Column(Integer, ForeignKey("goals.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    ts = Column(DateTime, nullable=False)
    value = Column(Integer, nullable=True)
    note = Column(Text, nullable=True)
    payload = Column(JSON, default=dict)

    goal = relationship("Goal", backref="progress")
    user = relationship("User", backref="goal_progress")


class TaskGoal(Base):
    __tablename__ = "task_goals"
    __table_args__ = (UniqueConstraint("task_id", "goal_id", name="uq_task_goal"),)

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(Integer, ForeignKey("tasks.id"), nullable=False)
    goal_id = Column(Integer, ForeignKey("goals.id"), nullable=False)

    task = relationship("Task", backref="task_goals")
    goal = relationship("Goal", backref="task_goals")
