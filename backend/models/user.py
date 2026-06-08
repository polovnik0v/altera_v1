from sqlalchemy import Column, Integer, String, Boolean, JSON
from backend.models import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    tg_id = Column(String, unique=True, index=True, nullable=False)
    timezone = Column(String, default="UTC")
    onboarding_done = Column(Boolean, default=False)
    preferences = Column(JSON, default=dict)
