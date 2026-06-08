from backend.schemas.plan import PlanRequest, PlanResponse
from backend.schemas.retro import RetroRequest, RetroResponse


class AgentClient:
    """Adapter to the agent service (LLM + state machine)."""

    async def plan_day(self, payload: PlanRequest) -> PlanResponse:
        raise NotImplementedError

    async def retro(self, payload: RetroRequest) -> RetroResponse:
        raise NotImplementedError
