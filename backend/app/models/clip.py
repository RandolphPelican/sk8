from sqlalchemy import Column, String, Integer, Float, Boolean, Enum, ForeignKey, JSON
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
    __tablename__ = "clips"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))

    # Relationships
    match_id = Column(String, ForeignKey("matches.id"), nullable=False, index=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False, index=True)

    # Clip Info
    clip_type = Column(Enum(ClipTypeEnum, native_enum=False), nullable=False)
    declared_landed = Column(Boolean, nullable=True)  # honor declaration; null until upload completed

    # Video Storage
    video_url = Column(String, nullable=False, default="")
    thumbnail_url = Column(String)
    duration_seconds = Column(Float, nullable=False)
    file_size_bytes = Column(Integer, nullable=False)
    upload_complete = Column(Boolean, default=False, nullable=False)

    # Trick Description
    trick_name = Column(String(200))
    trick_description = Column(String(500))

    # Taken down by moderation
    removed_at = Column(UTCDateTime)

    # Profile highlights
    is_highlight = Column(Boolean, default=False, nullable=False)

    # Timestamps
    recorded_at = Column(UTCDateTime, nullable=False)
    uploaded_at = Column(UTCDateTime, server_default=func.now(), nullable=False)

    # Extra data (renamed from 'metadata' to avoid SQLAlchemy conflict)
    extra_data = Column(JSON)

    # Relationships
    match = relationship("Match", back_populates="clips")
    user = relationship("User", back_populates="clips")

    def __repr__(self):
        return f"<Clip {self.id[:8]} {self.clip_type.value} landed={self.declared_landed}>"
