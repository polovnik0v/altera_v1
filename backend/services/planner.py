import json
from typing import List

from backend.schemas.plan import PlanBlock, PlanRequest, PlanResponse
from backend.services.llm import ChatMessage, LLMRequest, get_llm_client

llm_client = get_llm_client()


async def build_plan(payload: PlanRequest) -> PlanResponse:
    prompt = (
        "Сгенерируй план дня в формате PlanResponse JSON. "
        "Учитывай режим пользователя, задачи и историю срывов. "
        "Верни только валидный JSON без пояснений."
    )
    user_payload = {
        "date": payload.date,
        "preferences": payload.preferences.model_dump(),
        "tasks": payload.tasks,
        "history": payload.history or [],
    }

    raw = await llm_client.generate(
        LLMRequest(
            messages=[
                ChatMessage(role="system", content=prompt),
                ChatMessage(role="user", content=json.dumps(user_payload, ensure_ascii=False)),
            ],
            max_tokens=800,
            temperature=0.2,
        )
    )

    try:
        return PlanResponse.model_validate_json(raw)
    except Exception:
        return _fallback_plan(payload)


def _fallback_plan(payload: PlanRequest) -> PlanResponse:
    tasks = payload.tasks[:3]
    focus_limit = payload.preferences.focus_limit_min or 90
    block_minutes = min(max(focus_limit, 45), 90)
    start_hour = 9
    blocks: List[PlanBlock] = []

    for index, task in enumerate(tasks):
        start = f"{start_hour + index * 2:02d}:00"
        end_hour = start_hour + index * 2 + block_minutes // 60
        end_min = block_minutes % 60
        end = f"{end_hour:02d}:{end_min:02d}"
        blocks.append(
            PlanBlock(
                start=start,
                end=end,
                title=task.get("text") or "Фокусная задача",
                task_ids=[task["id"]] if task.get("id") else [],
                type="focus",
            )
        )
        blocks.append(
            PlanBlock(
                start=end,
                end=f"{end_hour:02d}:{min(end_min + 20, 59):02d}",
                title="Пауза",
                task_ids=[],
                type="break",
            )
        )

    if not blocks:
        blocks.append(
            PlanBlock(
                start="09:00",
                end="09:30",
                title="Собрать задачи на день",
                task_ids=[],
                type="planning",
            )
        )

    return PlanResponse(
        date=payload.date,
        blocks=blocks,
        questions=["Есть ли жесткие дедлайны, которые нужно учесть?"],
        rationale=[
            "Использован локальный шаблон: сначала самые приоритетные задачи, затем паузы.",
            "Сложные задачи ограничены фокусными блоками, чтобы план было проще выполнить.",
        ],
        assumptions=["Если рабочее окно не указано, план начинается с 09:00."],
        confidence=0.55 if tasks else 0.3,
    )
