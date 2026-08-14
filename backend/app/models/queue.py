from sqlalchemy import Column, String, Integer, DateTime, ForeignKey
from sqlalchemy.sql import func
from app.core.database import Base
import uuid


class QueueEntry(Base):
    """A player waiting in the live matchmaking queue."""
    __tablename__ = "queue_entries"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, ForeignKey("users.id"), nullable=False, unique=True, index=True)
    target_letters = Column(Integer, nullable=False, default=5)  # 3 = SK8, 5 = SKATE

    joined_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    heartbeat_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    # Set when this entry gets paired; the entry's owner picks it up on next poll
    matched_match_id = Column(String, ForeignKey("matches.id"), nullable=True)
