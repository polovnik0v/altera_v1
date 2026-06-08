from typing import List, Optional

from pydantic import BaseModel

from backend.schemas.plan import Preference
from backend.schemas.tasks import TaskOut


class OnboardingTaskPreview(BaseModel):
    text: str
    category: str = "personal"
    estimate_min: Optional[int] = None
    priority: Optional[int] = 1
    deadline: Optional[str] = None


class OnboardingParseRequest(BaseModel):
    message: str


class OnboardingParseResponse(BaseModel):
    preferences: Preference
    tasks: List[OnboardingTaskPreview]
    summary: str


class OnboardingSaveRequest(BaseModel):
    tg_id: str
    preferences: Preference
    tasks: List[OnboardingTaskPreview]
    raw_message: Optional[str] = ""


class OnboardingRequest(BaseModel):
    tg_id: str
    message: Optional[str] = None


class OnboardingResponse(BaseModel):
    preferences: Preference
    missing: List[str]
    questions: List[str]
    done: bool


class OnboardingConfirmRequest(BaseModel):
    tg_id: str
    preferences: Preference


class OnboardingConfirmResponse(BaseModel):
    saved: bool


class OnboardingStatusResponse(BaseModel):
    tg_id: str
    onboarding_done: bool
    preferences: Preference


class OnboardingCompleteRequest(BaseModel):
    tg_id: str
    message: str


class OnboardingCompleteResponse(BaseModel):
    saved: bool
    preferences: Preference
    tasks_created: List[TaskOut]
    summary: str
