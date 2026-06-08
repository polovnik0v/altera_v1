from agent.contracts import PlanResponse, RetroResponse


class AgentLLM:
    """Bridge to LLM provider with structured outputs."""

    async def plan(self, prompt: str) -> PlanResponse:
        raise NotImplementedError

    async def retro(self, prompt: str) -> RetroResponse:
        raise NotImplementedError
