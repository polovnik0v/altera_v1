from sqlalchemy import Column, Integer, ForeignKey, JSON, Text
from sqlalchemy.orm import relationship
from backend.models import Base


class Pattern(Base):
    __tablename__ = "patterns"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    last_summary = Column(Text, nullable=True)
    heuristics = Column(JSON, default=dict)

    user = relationship("User", backref="patterns")
