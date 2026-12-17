from sqlalchemy import Column, String, Integer, Boolean, Enum
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base
from app.core.clock import UTCDateTime
import enum
import uuid


class StanceEnum(str, enum.Enum):
    REGULAR = "regular"
    GOOFY = "goofy"


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)

    # Skater Identity
    stance = Column(Enum(StanceEnum, native_enum=False), nullable=False)

    # Stats
    wins = Column(Integer, default=0, nullable=False)
    losses = Column(Integer, default=0, nullable=False)
    current_streak = Column(Integer, default=0, nullable=False)

    # Profile
    display_name = Column(String(100))
    bio = Column(String(500))
    avatar_url = Column(String)

    # Push notifications
    expo_push_token = Column(String, nullable=True)

    # Terms acceptance and account removal
    terms_version = Column(String(20))
    terms_accepted_at = Column(UTCDateTime)
    deleted_at = Column(UTCDateTime)

    # Account Status
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)

    # Timestamps
    created_at = Column(UTCDateTime, server_default=func.now(), nullable=False)
    updated_at = Column(UTCDateTime, onupdate=func.now())
    last_active = Column(UTCDateTime)

    # Relationships
    matches_as_p1 = relationship("Match", foreign_keys="Match.player1_id", back_populates="player1")
    matches_as_p2 = relationship("Match", foreign_keys="Match.player2_id", back_populates="player2")
    clips = relationship("Clip", back_populates="user")

    def __repr__(self):
        return f"<User {self.username} ({self.stance.value})>"
