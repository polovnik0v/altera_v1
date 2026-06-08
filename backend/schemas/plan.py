from pydantic import BaseModel
from typing import Dict, List, Literal, Optional


class Preference(BaseModel):
    about: Optional[str] = None
    occupation: Optional[str] = None
    constraints: Optional[List[str]] = None
    long_term_goals: Optional[List[str]] = None
    current_focus: Optional[List[str]] = None
    wake_time: Optional[str] = None
    sleep_time: Optional[str] = None
    work_windows: Optional[List[str]] = None
    focus_limit_min: Optional[int] = None
    goals: Optional[List[str]] = None


class PlanRequest(BaseModel):
    tg_id: Optional[str] = None
    date: str
    preferences: Preference
    tasks: List[Dict]
    history: Optional[List[Dict]] = None


class PlanGenerateRequest(BaseModel):
    tg_id: str
    date: Optional[str] = None


class PlanBlock(BaseModel):
    start: str
    end: str
    title: str
    task_ids: List[int] = []
    type: str


class PlanResponse(BaseModel):
    date: str
    blocks: List[PlanBlock]
    questions: List[str]
    rationale: List[str]
    assumptions: List[str]
    confidence: float


PlanPeriod = Literal["day", "week", "month", "year"]


class DateRange(BaseModel):
    start: str
    end: str


class PeriodPlanRequest(BaseModel):
    tg_id: str
    period: PlanPeriod
    start_date: Optional[str] = None


class PlanEditRequest(BaseModel):
    tg_id: str
    current_plan: Dict
    instruction: str


class PlanUpsertRequest(BaseModel):
    tg_id: str
    plan: Dict


class PeriodPlanResponse(BaseModel):
    period: PlanPeriod
    date_range: DateRange
    blocks: List[Dict]
    selected_task_ids: List[int]
    not_selected_task_ids: List[int]
    goal_ids: List[int]
    rationale: List[str]
    risks: List[str]
    fallback_plan: List[str]
    questions: List[str]
    confidence: float
