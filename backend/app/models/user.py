from sqlalchemy import Column, String, Integer, Boolean, Enum, Index, func
from sqlalchemy.orm import relationship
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
    email = Column(String(255), unique=True, nullable=False, index=True)  # stored lowercase
    hashed_password = Column(String, nullable=False)
    stance = Column(Enum(StanceEnum, native_enum=False), nullable=False)

    # Record
    wins = Column(Integer, default=0, nullable=False)
    losses = Column(Integer, default=0, nullable=False)
    current_streak = Column(Integer, default=0, nullable=False)

    # Push notifications go to one phone, in the language that phone uses
    expo_push_token = Column(String, nullable=True)
    language = Column(String(5))

    # Terms acceptance and account removal
    terms_version = Column(String(20))
    terms_accepted_at = Column(UTCDateTime)
    deleted_at = Column(UTCDateTime)

    is_active = Column(Boolean, default=True, nullable=False)  # False = banned or deleted

    created_at = Column(UTCDateTime, server_default=func.now(), nullable=False)
    updated_at = Column(UTCDateTime, onupdate=func.now())

    matches_as_p1 = relationship("Match", foreign_keys="Match.player1_id", back_populates="player1")
    matches_as_p2 = relationship("Match", foreign_keys="Match.player2_id", back_populates="player2")
    clips = relationship("Clip", back_populates="user")

    def __repr__(self):
        return f"<User {self.username} ({self.stance.value})>"


# "Tony" and "tony" are the same player: nobody can register a look-alike name.
Index("uq_users_username_lower", func.lower(User.username), unique=True)
