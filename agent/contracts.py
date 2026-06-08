from pydantic import BaseModel
from typing import List, Optional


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


class RetroFail(BaseModel):
    task_id: Optional[int]
    reason: str
    pattern_hint: Optional[str] = None


class RetroResponse(BaseModel):
    wins: List[str]
    fails: List[RetroFail]
    adjustments_for_tomorrow: List[str]
    one_small_rule: str
