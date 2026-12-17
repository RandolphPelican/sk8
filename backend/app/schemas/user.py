import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.user import StanceEnum


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=20)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=100)
    stance: StanceEnum
    accept_terms: bool = False

    @field_validator("username")
    @classmethod
    def clean_username(cls, name: str) -> str:
        # \w covers Japanese too; no spaces or slashes (names go in URLs)
        if not re.fullmatch(r"[\w.\-]+", name):
            raise ValueError("Letters, numbers, _ . - only")
        if name.lower().startswith("deleted_"):
            raise ValueError("That name is reserved")
        return name

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, email: str) -> str:
        return email.lower()  # one account per mailbox, however it is typed


class UserLogin(BaseModel):
    username: str = Field(..., max_length=50)
    password: str = Field(..., max_length=100)


class AccountDelete(BaseModel):
    password: str = Field(..., max_length=100)


class UserResponse(BaseModel):
    """You, as the app sees you."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    email: str
    stance: StanceEnum
    wins: int
    losses: int
    current_streak: int
    created_at: datetime


class PublicProfile(BaseModel):
    """What other players see."""
    model_config = ConfigDict(from_attributes=True)

    id: str
    username: str
    stance: StanceEnum
    wins: int
    losses: int
    current_streak: int
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class PushTokenUpdate(BaseModel):
    expo_push_token: str = Field(..., max_length=200)
    language: Literal["en", "ja"] = "en"
