from sqlalchemy import Column, String, Integer, Float, Boolean, Enum, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base
from app.core.clock import UTCDateTime
import enum
import uuid


class ClipTypeEnum(str, enum.Enum):
    TRICK_SET = "trick_set"      # setting a trick
    TRICK_MATCH = "trick_match"  # attempting to match the set trick


class Clip(Base):
    """One take. The video itself lives in storage under a key made from the id."""
    __tablename__ = "clips"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    match_id = Column(String, ForeignKey("matches.id"), nullable=False, index=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)

    clip_type = Column(Enum(ClipTypeEnum, native_enum=False), nullable=False)
    declared_landed = Column(Boolean, nullable=True)  # honor declaration; null until submitted
    trick_name = Column(String(200))

    duration_seconds = Column(Float, nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    upload_complete = Column(Boolean, default=False, nullable=False)

    removed_at = Column(UTCDateTime)  # taken down by moderation
    is_highlight = Column(Boolean, default=False, nullable=False)

    recorded_at = Column(UTCDateTime, nullable=False)  # when the upload was started
    uploaded_at = Column(UTCDateTime, server_default=func.now(), nullable=False)  # when it was submitted

    match = relationship("Match", back_populates="clips")
    user = relationship("User", back_populates="clips")

    def __repr__(self):
        return f"<Clip {self.id[:8]} {self.clip_type.value} landed={self.declared_landed}>"
