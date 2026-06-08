from enum import Enum


class AgentState(str, Enum):
    ONBOARDING = "ONBOARDING"
    COLLECT_TASKS = "COLLECT_TASKS"
    PLAN_DAY = "PLAN_DAY"
    EXECUTION = "EXECUTION"
    RETRO = "RETRO"


def next_state(current: AgentState, event: str) -> AgentState:
    # TODO: flesh out transition logic
    if current == AgentState.ONBOARDING:
        return AgentState.COLLECT_TASKS
    if current == AgentState.COLLECT_TASKS and event == "PLAN":
        return AgentState.PLAN_DAY
    return current
