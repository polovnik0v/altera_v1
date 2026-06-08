from sqlalchemy.orm import Session

from backend.models.user import User


def get_or_create_user(session: Session, tg_id: str) -> User:
    user = session.query(User).filter(User.tg_id == tg_id).one_or_none()
    if user is not None:
        return user

    user = User(tg_id=tg_id, preferences={})
    session.add(user)
    session.flush()
    return user
