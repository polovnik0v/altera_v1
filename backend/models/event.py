from sqlalchemy import Column, Integer, ForeignKey, DateTime, String, JSON
from sqlalchemy.orm import relationship
from backend.models import Base


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    ts = Column(DateTime, nullable=False)
    type = Column(String, nullable=False)
    payload = Column(JSON, default=dict)

    user = relationship("User", backref="events")
