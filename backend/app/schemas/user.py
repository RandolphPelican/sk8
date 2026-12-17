import re

from pydantic import BaseModel, EmailStr, Field, field_validator
from datetime import datetime
from typing import Optional
from app.models.user import StanceEnum


# Base schema
class UserBase(BaseModel):
    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50)
    stance: StanceEnum


# Schema for user registration
class UserCreate(UserBase):
    username: str = Field(..., min_length=3, max_length=20)
    password: str = Field(..., min_length=8, max_length=100)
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


# Schema for user login
class UserLogin(BaseModel):
    username: str
    password: str


class AccountDelete(BaseModel):
    password: str


# Schema for user response (what we send back)
class UserResponse(UserBase):
    id: str
    display_name: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    wins: int
    losses: int
    current_streak: int
    is_active: bool
    is_verified: bool
    created_at: datetime
    last_active: Optional[datetime] = None

    class Config:
        from_attributes = True


# Schema for token response
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class TokenData(BaseModel):
    user_id: Optional[str] = None


class PushTokenUpdate(BaseModel):
    expo_push_token: str = Field(..., max_length=200)


class PublicProfile(BaseModel):
    """What other players see"""
    id: str
    username: str
    display_name: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    stance: StanceEnum
    wins: int
    losses: int
    current_streak: int
    created_at: datetime

    class Config:
        from_attributes = True
