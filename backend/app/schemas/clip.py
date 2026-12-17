from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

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
    model_config = ConfigDict(from_attributes=True)

    id: str
    match_id: str
    user_id: str
    clip_type: ClipTypeEnum
    declared_landed: Optional[bool] = None
    video_url: str = ""  # a playback link, made fresh for each response
    duration_seconds: float
    trick_name: Optional[str] = None
    is_highlight: bool
    recorded_at: datetime
    uploaded_at: datetime


class ClipListResponse(BaseModel):
    clips: list[ClipResponse]
    total: int
