"""
Tests for Fix 2 + Fix 3: Retro reads events from DB and writes Pattern.

Verifies:
- POST /retro with tg_id reads done/cancelled events from DB (last 14 days)
  and passes them to the LLM service instead of receiving them from the bot.
- POST /retro ignores events older than 14 days.
- When LLM returns heuristics, a Pattern row is created/updated in DB.
- Retro response always contains the required schema fields.
- Pattern is updated (not duplicated) on a second retro call.
"""
import json
from datetime import datetime, timedelta

import pytest

from backend.models.event import Event
from backend.models.pattern import Pattern
from backend.models.user import User
from backend.services import retro as retro_service


TG_ID = "retro_test_user"

# ── helpers ───────────────────────────────────────────────────────────────────

def _get_or_create_user(db, tg_id=TG_ID):
    user = db.query(User).filter(User.tg_id == tg_id).one_or_none()
    if not user:
        user = User(tg_id=tg_id, onboarding_done=True)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def _add_event(db, user_id, event_type, days_ago=0, title="тест", reason=None):
    db.add(Event(
        user_id=user_id,
        ts=datetime.utcnow() - timedelta(days=days_ago),
        type=event_type,
        payload={"task_id": 1, "title": title, "category": "work", "reason": reason},
    ))
    db.commit()


def _mock_retro_llm(monkeypatch, response_override=None):
    """Patch the module-level llm_client so tests don't hit OpenAI."""
    default_response = {
        "wins": ["Выполнена одна задача"],
        "fails": [],
        "adjustments_for_tomorrow": ["Продолжать в том же духе"],
        "one_small_rule": "Одна задача за раз",
        "pattern_insight": None,
        "plan_adjustment": None,
        "heuristics": None,
    }
    payload = json.dumps(response_override or default_response)

    async def mock_generate(request):
        return payload

    monkeypatch.setattr(retro_service.llm_client, "generate", mock_generate)


def _mock_retro_llm_with_pattern(monkeypatch):
    """LLM returns a detected pattern + heuristics."""
    response = {
        "wins": [],
        "fails": [{"task_id": None, "reason": "недосып"}],
        "adjustments_for_tomorrow": ["Не планировать важное до 11:00"],
        "one_small_rule": "Первая задача после 11:00",
        "pattern_insight": "Ты уже 4 раза подряд срывал задачи до 10:00 — скорее всего из-за недосыпа.",
        "plan_adjustment": "Не ставить важное до 11:00, пока паттерн не сломается.",
        "heuristics": {"avoid_time_before": "11:00", "max_morning_tasks": 0},
    }
    payload = json.dumps(response)

    async def mock_generate(request):
        return payload

    monkeypatch.setattr(retro_service.llm_client, "generate", mock_generate)


# ── schema tests ──────────────────────────────────────────────────────────────

def test_retro_response_has_required_fields(setup, monkeypatch):
    client, db = setup
    _mock_retro_llm(monkeypatch)

    resp = client.post("/retro", json={"tg_id": TG_ID})
    assert resp.status_code == 200
    data = resp.json()

    assert "wins" in data
    assert "fails" in data
    assert "adjustments_for_tomorrow" in data
    assert "one_small_rule" in data
    assert "pattern_insight" in data
    assert "plan_adjustment" in data
    assert "heuristics" in data


# ── reads events from DB ──────────────────────────────────────────────────────

def test_retro_llm_receives_todays_done_events(setup, monkeypatch):
    """LLM context must contain today's done events from DB."""
    client, db = setup
    user = _get_or_create_user(db)
    _add_event(db, user.id, "done", days_ago=0, title="написать pitch deck")

    captured = {}

    async def mock_generate(request):
        # The user message is the serialized context JSON
        captured["context"] = json.loads(request.messages[-1].content)
        return json.dumps({
            "wins": [], "fails": [], "adjustments_for_tomorrow": [],
            "one_small_rule": "", "pattern_insight": None,
            "plan_adjustment": None, "heuristics": None,
        })

    monkeypatch.setattr(retro_service.llm_client, "generate", mock_generate)
    client.post("/retro", json={"tg_id": TG_ID})

    today_done = captured["context"]["today"]["done"]
    assert any(e.get("title") == "написать pitch deck" for e in today_done)


def test_retro_llm_receives_todays_cancelled_events(setup, monkeypatch):
    client, db = setup
    user = _get_or_create_user(db)
    _add_event(db, user.id, "cancelled", days_ago=0, title="сходить на тренировку", reason="tired")

    captured = {}

    async def mock_generate(request):
        captured["context"] = json.loads(request.messages[-1].content)
        return json.dumps({
            "wins": [], "fails": [], "adjustments_for_tomorrow": [],
            "one_small_rule": "", "pattern_insight": None,
            "plan_adjustment": None, "heuristics": None,
        })

    monkeypatch.setattr(retro_service.llm_client, "generate", mock_generate)
    client.post("/retro", json={"tg_id": TG_ID})

    today_cancelled = captured["context"]["today"]["cancelled"]
    assert any(e.get("title") == "сходить на тренировку" for e in today_cancelled)
    assert any(e.get("reason") == "tired" for e in today_cancelled)


def test_retro_ignores_events_older_than_14_days(setup, monkeypatch):
    client, db = setup
    user = _get_or_create_user(db)
    _add_event(db, user.id, "done", days_ago=15, title="старая задача")
    _add_event(db, user.id, "done", days_ago=0, title="свежая задача")

    captured = {}

    async def mock_generate(request):
        captured["context"] = json.loads(request.messages[-1].content)
        return json.dumps({
            "wins": [], "fails": [], "adjustments_for_tomorrow": [],
            "one_small_rule": "", "pattern_insight": None,
            "plan_adjustment": None, "heuristics": None,
        })

    monkeypatch.setattr(retro_service.llm_client, "generate", mock_generate)
    client.post("/retro", json={"tg_id": TG_ID})

    history_titles = captured["context"]["history_14d"]["cancelled_titles"] + \
                     [e.get("title") for e in captured["context"]["today"]["done"]]
    assert "свежая задача" in history_titles or \
           captured["context"]["history_14d"]["done_count"] >= 1
    # "старая задача" must not appear in today's context
    assert not any(
        e.get("title") == "старая задача"
        for e in captured["context"]["today"]["done"]
    )


# ── pattern written to DB ─────────────────────────────────────────────────────

def test_retro_writes_pattern_when_heuristics_returned(setup, monkeypatch):
    client, db = setup
    _get_or_create_user(db)
    _mock_retro_llm_with_pattern(monkeypatch)

    resp = client.post("/retro", json={"tg_id": TG_ID})
    assert resp.status_code == 200

    user = db.query(User).filter(User.tg_id == TG_ID).one()
    pattern = db.query(Pattern).filter(Pattern.user_id == user.id).one_or_none()

    assert pattern is not None
    assert pattern.heuristics == {"avoid_time_before": "11:00", "max_morning_tasks": 0}
    assert pattern.last_summary  # non-empty — content matches the LLM mock


def test_retro_does_not_write_pattern_when_no_heuristics(setup, monkeypatch):
    client, db = setup
    _get_or_create_user(db)
    _mock_retro_llm(monkeypatch)  # returns heuristics=None

    client.post("/retro", json={"tg_id": TG_ID})

    user = db.query(User).filter(User.tg_id == TG_ID).one()
    count = db.query(Pattern).filter(Pattern.user_id == user.id).count()
    assert count == 0


def test_retro_updates_existing_pattern_not_duplicates(setup, monkeypatch):
    client, db = setup
    _get_or_create_user(db)
    _mock_retro_llm_with_pattern(monkeypatch)

    client.post("/retro", json={"tg_id": TG_ID})
    client.post("/retro", json={"tg_id": TG_ID})

    user = db.query(User).filter(User.tg_id == TG_ID).one()
    count = db.query(Pattern).filter(Pattern.user_id == user.id).count()
    assert count == 1


# ── pattern insight in response ───────────────────────────────────────────────

def test_retro_response_includes_pattern_insight(setup, monkeypatch):
    client, db = setup
    _get_or_create_user(db)
    _mock_retro_llm_with_pattern(monkeypatch)

    resp = client.post("/retro", json={"tg_id": TG_ID})
    data = resp.json()

    assert data["pattern_insight"] is not None
    assert "11:00" in data["pattern_insight"] or "до 10:00" in data["pattern_insight"]
    assert data["plan_adjustment"] is not None
    assert data["heuristics"] == {"avoid_time_before": "11:00", "max_morning_tasks": 0}
