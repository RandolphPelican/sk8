from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models.match import MatchModeEnum, MatchStatusEnum

GameLength = Literal[3, 5]  # 3 = SK8, 5 = SKATE


class QueueJoin(BaseModel):
    """Join the live matchmaking queue"""
    target_letters: GameLength = Field(5, description="3 = SK8, 5 = SKATE")


class QueueStatus(BaseModel):
    in_queue: bool
    match_id: Optional[str] = None
    queued_for_seconds: Optional[int] = None


class OpenGameCreate(BaseModel):
    """Leave an open game for anyone to pick up (async backstop)"""
    target_letters: GameLength = Field(5, description="3 = SK8, 5 = SKATE")


class MatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    player1_id: str
    player2_id: Optional[str] = None
    player1_username: Optional[str] = None
    player2_username: Optional[str] = None
    mode: MatchModeEnum
    status: MatchStatusEnum
    target_letters: int
    current_turn_user_id: Optional[str] = None
    current_set_clip_id: Optional[str] = None
    player1_letters: int
    player2_letters: int
    winner_id: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    last_activity: datetime
    turn_seconds_left: Optional[int] = None  # counted by the server, so phone clocks don't matter


class MatchListResponse(BaseModel):
    matches: list[MatchResponse]
    total: int


class OpenGameResponse(BaseModel):
    id: str
    player1_id: str
    player1_username: str
    player1_stance: str
    target_letters: int
    created_at: datetime


class OpenGameListResponse(BaseModel):
    games: list[OpenGameResponse]
    total: int
