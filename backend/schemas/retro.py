from pydantic import BaseModel
from typing import List, Optional


class RetroFail(BaseModel):
    task_id: Optional[int] = None
    reason: str
    pattern_hint: Optional[str] = None


class RetroRequest(BaseModel):
    tg_id: Optional[str] = None
    plan_id: Optional[int] = None
    done: List[int] = []
    skipped: List[RetroFail] = []
    notes: Optional[List[str]] = None


class RetroResponse(BaseModel):
    wins: List[str]
    fails: List[RetroFail]
    adjustments_for_tomorrow: List[str]
    one_small_rule: str
    pattern_insight: Optional[str] = None
    plan_adjustment: Optional[str] = None
    heuristics: Optional[dict] = None
