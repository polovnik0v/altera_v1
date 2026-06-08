"""
Tests for Fix 1: Events written with full payload on task status change.

Verifies:
- POST /tasks/{id}/status with status=done  → Event row exists with type="done",
  payload contains task_id, title, category.
- POST /tasks/{id}/status with status=cancelled + reason → Event payload contains reason.
- Each status change writes exactly one new event (no duplicates).
"""
from backend.models.event import Event


def _create_task(client, tg_id="test_user_1"):
    resp = client.post("/tasks", json={
        "tg_id": tg_id,
        "text": "подготовить демо",
        "category": "work",
        "estimate_min": 60,
    })
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


# ── done ─────────────────────────────────────────────────────────────────────

def test_done_event_written(setup):
    client, db = setup
    task_id = _create_task(client)

    resp = client.post(f"/tasks/{task_id}/status", json={
        "tg_id": "test_user_1",
        "status": "done",
    })
    assert resp.status_code == 200

    events = db.query(Event).filter(Event.type == "done").all()
    assert len(events) == 1

    payload = events[0].payload
    assert payload["task_id"] == task_id
    assert payload["title"] == "подготовить демо"
    assert payload["category"] == "work"
    assert payload["reason"] is None


def test_done_event_status_reflected_in_task(setup):
    client, db = setup
    task_id = _create_task(client)

    resp = client.post(f"/tasks/{task_id}/status", json={
        "tg_id": "test_user_1",
        "status": "done",
    })
    assert resp.status_code == 200
    assert resp.json()["status"] == "done"


# ── cancelled (skip) ─────────────────────────────────────────────────────────

def test_skip_event_written_with_reason(setup):
    client, db = setup
    task_id = _create_task(client)

    resp = client.post(f"/tasks/{task_id}/status", json={
        "tg_id": "test_user_1",
        "status": "cancelled",
        "reason": "tired",
    })
    assert resp.status_code == 200

    events = db.query(Event).filter(Event.type == "cancelled").all()
    assert len(events) == 1

    payload = events[0].payload
    assert payload["task_id"] == task_id
    assert payload["title"] == "подготовить демо"
    assert payload["category"] == "work"
    assert payload["reason"] == "tired"


def test_skip_event_without_reason(setup):
    client, db = setup
    task_id = _create_task(client)

    client.post(f"/tasks/{task_id}/status", json={
        "tg_id": "test_user_1",
        "status": "cancelled",
    })

    events = db.query(Event).filter(Event.type == "cancelled").all()
    assert len(events) == 1
    assert events[0].payload["reason"] is None


# ── exactly one event per call ────────────────────────────────────────────────

def test_each_status_change_writes_one_event(setup):
    client, db = setup
    task_id = _create_task(client)

    client.post(f"/tasks/{task_id}/status", json={"tg_id": "test_user_1", "status": "done"})
    client.post(f"/tasks/{task_id}/status", json={"tg_id": "test_user_1", "status": "cancelled"})

    events = db.query(Event).filter(Event.type.in_(["done", "cancelled"])).all()
    assert len(events) == 2


# ── unknown task returns 404 ──────────────────────────────────────────────────

def test_status_update_unknown_task_returns_404(setup):
    client, _ = setup
    resp = client.post("/tasks/999999/status", json={
        "tg_id": "test_user_1",
        "status": "done",
    })
    assert resp.status_code == 404
