from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional
from app.models.clip import ClipTypeEnum


class ClipUploadRequest(BaseModel):
    """Initiate a one-take upload. Server decides set vs attempt from match state."""
    match_id: str
    duration_seconds: float = Field(..., gt=0, le=60)
    file_size_bytes: int = Field(..., gt=0)
    trick_name: Optional[str] = Field(None, max_length=200)


class ClipUploadResponse(BaseModel):
    clip_id: str
    upload_url: str
    expires_in: int


class ClipComplete(BaseModel):
    """The honor declaration, sent when the upload finishes."""
    landed: bool
    trick_name: Optional[str] = Field(None, max_length=200)


class ClipResponse(BaseModel):
    id: str
    match_id: str
    user_id: str
    clip_type: ClipTypeEnum
    declared_landed: Optional[bool] = None
    video_url: str
    thumbnail_url: Optional[str] = None
    duration_seconds: float
    file_size_bytes: int
    trick_name: Optional[str] = None
    is_highlight: bool
    recorded_at: datetime
    uploaded_at: datetime

    class Config:
        from_attributes = True


class ClipListResponse(BaseModel):
    clips: list[ClipResponse]
    total: int
