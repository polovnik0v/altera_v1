"""
Seed script: inserts a realistic failure-pattern history for a Telegram user.

Usage (inside backend container):
    python scripts/seed_failure_pattern.py <tg_id>

Example:
    docker exec smart-planning-backend-1 python scripts/seed_failure_pattern.py 123456789

What it does:
  1. Finds or creates the user with the given tg_id.
  2. Inserts 5 cancelled events spread across the last 7 days — all before 10:00,
     all with reason "tired".  This is enough for the LLM to detect the morning-fatigue
     pattern and return a pattern_insight on the next retro call.
  3. Creates 3 backlog tasks (if the user has none) so the next day plan has material.
  4. Prints a summary of what was seeded.

Run retro after seeding to see the 🔍 Замечен паттерн card in the bot.
"""

import os
import sys
from datetime import datetime, timedelta, time as dt_time

# ── bootstrap ─────────────────────────────────────────────────────────────────
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./smart_planning.db")
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False}
                       if DATABASE_URL.startswith("sqlite") else {})
Session = sessionmaker(bind=engine)

from backend.models import Base
from backend.models.user import User
from backend.models.event import Event
from backend.models.task import Task, TaskStatus

Base.metadata.create_all(bind=engine)

# ── helpers ───────────────────────────────────────────────────────────────────

_SAMPLE_TASKS = [
    ("подготовить демо для инвесторов", "work"),
    ("написать pitch deck", "work"),
    ("сходить на тренировку", "health"),
]

_FAILURE_TITLES = [
    "подготовить демо",
    "написать тех. документацию",
    "созвон с командой",
    "подготовить демо",
    "написать pitch deck",
]

_FAILURE_TIMES = ["08:30", "09:15", "08:00", "09:45", "08:50"]


def _get_or_create_user(session, tg_id: str) -> User:
    user = session.query(User).filter(User.tg_id == tg_id).one_or_none()
    if user is None:
        user = User(tg_id=tg_id, onboarding_done=True, preferences={
            "about": "Тестовый пользователь для отладки паттернов",
            "wake_time": "08:00",
            "sleep_time": "23:00",
            "work_windows": ["10:00-18:00"],
        })
        session.add(user)
        session.flush()
        print(f"  + Создан новый пользователь tg_id={tg_id}")
    else:
        print(f"  ok Найден существующий пользователь tg_id={tg_id} (id={user.id})")
    return user


def _seed_cancelled_events(session, user_id: int) -> int:
    """Insert 5 cancelled events spread over the last 7 days, all before 10:00."""
    now = datetime.utcnow()
    inserted = 0
    for i, (title, planned_time) in enumerate(zip(_FAILURE_TITLES, _FAILURE_TIMES)):
        # Spread events: 6, 5, 3, 2, 1 days ago
        days_ago = [6, 5, 3, 2, 1][i]
        event_dt = now - timedelta(days=days_ago)
        # Set a realistic morning time
        h, m = map(int, planned_time.split(":"))
        event_dt = event_dt.replace(hour=h, minute=m, second=0, microsecond=0)

        session.add(Event(
            user_id=user_id,
            ts=event_dt,
            type="cancelled",
            payload={
                "task_id": None,
                "title": title,
                "category": "work",
                "reason": "tired",
                "planned_time": planned_time,
                "_seeded": True,
            },
        ))
        inserted += 1
        print(f"  + cancelled · {event_dt.strftime('%d.%m %H:%M')} · «{title}» · tired")

    return inserted


def _seed_tasks_if_empty(session, user_id: int) -> int:
    existing = session.query(Task).filter(
        Task.user_id == user_id,
        Task.status == TaskStatus.backlog,
    ).count()
    if existing > 0:
        print(f"  ok Уже есть {existing} задач в бэклоге — пропускаем создание")
        return 0

    created = 0
    for text, category in _SAMPLE_TASKS:
        session.add(Task(
            user_id=user_id,
            text=text,
            category=category,
            estimate_min=60,
            priority=1,
            status=TaskStatus.backlog,
            source="agent",
        ))
        created += 1
        print(f"  + задача · «{text}» [{category}]")
    return created


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Использование: python scripts/seed_failure_pattern.py <tg_id>")
        print("Пример:        python scripts/seed_failure_pattern.py 123456789")
        sys.exit(1)

    tg_id = sys.argv[1].strip()
    print(f"\n[seed] failure-pattern для tg_id={tg_id}\n")

    with Session() as session:
        user = _get_or_create_user(session, tg_id)
        events_added = _seed_cancelled_events(session, user.id)
        tasks_added = _seed_tasks_if_empty(session, user.id)
        session.commit()

    print(f"\n[ok] Готово: +{events_added} событий, +{tasks_added} задач")
    print("\nДалее в боте:")
    print("  1. [кнопка] Ретро дня  ->  должна появиться карточка 'Замечен паттерн'")
    print("  2. Нажать 'Перестроить план на завтра'")
    print("  3. [кнопка] На неделю  ->  убедиться что утренние слоты не перегружены")


if __name__ == "__main__":
    main()
