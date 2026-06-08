import json
from datetime import datetime
from typing import List, Optional

from backend.schemas.retro import RetroFail, RetroRequest, RetroResponse
from backend.services.llm import ChatMessage, LLMRequest, get_llm_client

llm_client = get_llm_client()

_RETRO_PROMPT = (
    "Ты аналитик производительности. Анализируешь итоги дня и ищешь паттерны срывов за последние 14 дней.\n"
    "Всегда отвечай строго на русском языке.\n"
    "Не осуждай пользователя — срыв это сигнал для адаптации плана, не провал.\n\n"
    "Тебе передаётся JSON с полями:\n"
    "- today.done: задачи, выполненные сегодня (с title и category)\n"
    "- today.cancelled: задачи, сорванные сегодня (с title, reason, category)\n"
    "- history_14d.done_count: сколько задач выполнено за 14 дней\n"
    "- history_14d.cancelled_count: сколько сорвано\n"
    "- history_14d.cancelled_titles: заголовки сорванных задач\n"
    "- history_14d.cancelled_reasons: причины срывов\n"
    "- current_pattern: текущий паттерн из предыдущих ретро (может быть пустым)\n"
    "- user_notes: заметки пользователя\n\n"
    "Правило pattern_insight: заполняй ТОЛЬКО если есть явный повторяющийся паттерн "
    "(≥3 похожих срыва за 14 дней). Иначе — null.\n"
    "heuristics — машиночитаемые правила для следующего планировщика. "
    "Примеры ключей: avoid_time_before (строка HH:MM), max_tasks_per_day (число), "
    "preferred_time_window (строка), skip_categories (список).\n\n"
    "Верни только валидный JSON без markdown:\n"
    "{\n"
    "  \"wins\": [\"строка\"],\n"
    "  \"fails\": [{\"task_id\": null, \"reason\": \"строка\"}],\n"
    "  \"adjustments_for_tomorrow\": [\"строка\"],\n"
    "  \"one_small_rule\": \"строка\",\n"
    "  \"pattern_insight\": \"строка или null\",\n"
    "  \"plan_adjustment\": \"строка или null\",\n"
    "  \"heuristics\": {\"ключ\": \"значение\"} или null\n"
    "}"
)


def _build_context(payload: RetroRequest, events: list, current_pattern) -> dict:
    today = datetime.utcnow().date()
    today_events = [e for e in events if e.ts.date() == today]
    history_events = events

    return {
        "today": {
            "done": [e.payload for e in today_events if e.type == "done"],
            "cancelled": [e.payload for e in today_events if e.type == "cancelled"],
        },
        "history_14d": {
            "done_count": sum(1 for e in history_events if e.type == "done"),
            "cancelled_count": sum(1 for e in history_events if e.type == "cancelled"),
            "cancelled_titles": [
                e.payload.get("title", "")
                for e in history_events
                if e.type == "cancelled" and e.payload.get("title")
            ],
            "cancelled_reasons": [
                e.payload.get("reason", "")
                for e in history_events
                if e.type == "cancelled" and e.payload.get("reason")
            ],
        },
        "current_pattern": {
            "summary": current_pattern.last_summary if current_pattern else None,
            "heuristics": current_pattern.heuristics if current_pattern else {},
        },
        "user_notes": payload.notes or [],
    }


def _parse_response(raw: str) -> RetroResponse:
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("no JSON")
    data = json.loads(raw[start:end + 1])

    fails_raw = data.get("fails") or []
    fails = []
    for f in fails_raw:
        if isinstance(f, dict):
            fails.append(RetroFail(
                task_id=f.get("task_id"),
                reason=f.get("reason") or "нет причины",
                pattern_hint=f.get("pattern_hint"),
            ))
        else:
            fails.append(RetroFail(reason=str(f)))

    return RetroResponse(
        wins=data.get("wins") or [],
        fails=fails,
        adjustments_for_tomorrow=data.get("adjustments_for_tomorrow") or [],
        one_small_rule=data.get("one_small_rule") or "",
        pattern_insight=data.get("pattern_insight") or None,
        plan_adjustment=data.get("plan_adjustment") or None,
        heuristics=data.get("heuristics") or None,
    )


def _fallback(context: dict) -> RetroResponse:
    done_count = len(context["today"]["done"])
    cancelled_count = len(context["today"]["cancelled"])
    wins = [f"Выполнено задач за день: {done_count}"] if done_count else ["Данных за сегодня нет."]
    fails = [RetroFail(task_id=None, reason=c.get("reason") or "нет причины")
             for c in context["today"]["cancelled"]]
    if not fails and cancelled_count == 0:
        fails = []
    return RetroResponse(
        wins=wins,
        fails=fails,
        adjustments_for_tomorrow=["Начать с одного короткого фокусного блока."],
        one_small_rule="Планировать не больше трёх обязательных задач в день.",
    )


async def analyze_retro(
    payload: RetroRequest,
    events: Optional[List] = None,
    current_pattern=None,
) -> RetroResponse:
    context = _build_context(payload, events or [], current_pattern)
    raw = await llm_client.generate(
        LLMRequest(
            messages=[
                ChatMessage(role="system", content=_RETRO_PROMPT),
                ChatMessage(role="user", content=json.dumps(context, ensure_ascii=False)),
            ],
            max_tokens=800,
            temperature=0.2,
        )
    )
    try:
        return _parse_response(raw)
    except Exception:
        return _fallback(context)
