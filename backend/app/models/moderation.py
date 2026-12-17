from sqlalchemy import Column, String, ForeignKey, UniqueConstraint
from sqlalchemy.sql import func
from app.core.database import Base
from app.core.clock import UTCDateTime
import uuid


class Report(Base):
    """User report of a player or clip (Play Store UGC requirement)."""
    __tablename__ = "reports"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    reporter_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    reported_user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    clip_id = Column(String, ForeignKey("clips.id"), nullable=True)
    reason = Column(String(1000), nullable=False)
    created_at = Column(UTCDateTime, server_default=func.now(), nullable=False)


class Block(Base):
    """Blocker never gets matched with / sees content from blocked user."""
    __tablename__ = "blocks"
    __table_args__ = (UniqueConstraint("blocker_id", "blocked_id", name="uq_block_pair"),)

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    blocker_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    blocked_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)
    created_at = Column(UTCDateTime, server_default=func.now(), nullable=False)
