from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class ReportCreate(BaseModel):
    reported_user_id: str
    clip_id: Optional[str] = None
    reason: str = Field(..., min_length=3, max_length=1000)


class BlockResponse(BaseModel):
    blocked_id: str
    blocked_username: str
    created_at: datetime


class BlockListResponse(BaseModel):
    blocks: list[BlockResponse]
    total: int
