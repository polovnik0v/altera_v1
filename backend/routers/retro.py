from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.db import get_db
from backend.models.event import Event
from backend.models.pattern import Pattern
from backend.schemas.retro import RetroRequest, RetroResponse
from backend.services.retro import analyze_retro
from backend.services.users import get_or_create_user

router = APIRouter()


@router.post("", response_model=RetroResponse)
async def retro(payload: RetroRequest, session: Session = Depends(get_db)):
    user = get_or_create_user(session, payload.tg_id) if payload.tg_id else None

    events = []
    current_pattern = None
    if user:
        from_date = datetime.utcnow() - timedelta(days=14)
        events = (
            session.query(Event)
            .filter(
                Event.user_id == user.id,
                Event.ts >= from_date,
                Event.type.in_(["done", "cancelled"]),
            )
            .order_by(Event.ts.asc())
            .all()
        )
        current_pattern = (
            session.query(Pattern)
            .filter(Pattern.user_id == user.id)
            .one_or_none()
        )

    response = await analyze_retro(payload, events, current_pattern)

    if user:
        session.add(
            Event(
                user_id=user.id,
                ts=datetime.utcnow(),
                type="retro",
                payload={"response": response.model_dump()},
            )
        )

        if response.heuristics:
            if current_pattern:
                current_pattern.heuristics = response.heuristics
                current_pattern.last_summary = response.pattern_insight
                session.add(current_pattern)
            else:
                session.add(Pattern(
                    user_id=user.id,
                    last_summary=response.pattern_insight,
                    heuristics=response.heuristics,
                ))

        session.commit()

    return response
