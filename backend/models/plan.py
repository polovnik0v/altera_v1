from sqlalchemy import Column, Integer, ForeignKey, Date, JSON, Text
from sqlalchemy.orm import relationship
from backend.models import Base


class Plan(Base):
    __tablename__ = "plans"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    date = Column(Date, nullable=False)
    plan_json = Column(JSON, nullable=False)
    rationale = Column(JSON, nullable=True)
    created_at = Column(Text, nullable=True)

    user = relationship("User", backref="plans")
