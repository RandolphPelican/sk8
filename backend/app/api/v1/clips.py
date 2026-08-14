from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from datetime import datetime

from app.api.deps import get_db, get_current_user
from app.core.config import settings
from app.models.user import User
from app.models.match import Match, MatchStatusEnum
from app.models.clip import Clip, ClipTypeEnum
from app.schemas.clip import (
    ClipUploadRequest, ClipUploadResponse, ClipComplete,
    ClipResponse, ClipListResponse,
)
from app.schemas.match import MatchResponse
from app.services.game_service import GameService
from app.services.storage_service import StorageService
from app.services.push_service import PushService

router = APIRouter()


@router.post("/upload/init", response_model=ClipUploadResponse)
async def init_clip_upload(
    upload_request: ClipUploadRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Start a one-take upload — returns a presigned URL for direct-to-storage upload.
    Server decides whether this is a set or an attempt from match state.
    """
    match = await db.get(Match, upload_request.match_id)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")

    await GameService.expire_if_timed_out(db, match)
    GameService.validate_turn(match, current_user.id)

    # Integrity: one-take must fit the camera window (+ slack for encoding variance)
    if upload_request.duration_seconds > settings.CAMERA_RECORD_SECONDS + 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Clip too long: max {settings.CAMERA_RECORD_SECONDS}s one-take",
        )
    if upload_request.file_size_bytes > settings.MAX_CLIP_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large: max {settings.MAX_CLIP_SIZE_MB}MB",
        )

    clip_type = ClipTypeEnum.TRICK_SET if match.current_set_clip_id is None else ClipTypeEnum.TRICK_MATCH

    clip = Clip(
        match_id=match.id,
        user_id=current_user.id,
        clip_type=clip_type,
        duration_seconds=upload_request.duration_seconds,
        file_size_bytes=upload_request.file_size_bytes,
        trick_name=upload_request.trick_name,
        recorded_at=datetime.utcnow(),
        video_url="",
    )
    db.add(clip)
    await db.commit()
    await db.refresh(clip)

    upload_url = await StorageService.generate_upload_url(
        clip_id=clip.id, file_size=upload_request.file_size_bytes
    )
    return ClipUploadResponse(clip_id=clip.id, upload_url=upload_url, expires_in=300)


@router.post("/upload/complete/{clip_id}", response_model=MatchResponse)
async def complete_clip_upload(
    clip_id: str,
    declaration: ClipComplete,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload finished + honor declaration: landed or failed.
    This is where letters get assigned and turns change hands.
    """
    clip = await db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found")
    if clip.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your clip")
    if clip.upload_complete:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Clip already submitted")

    clip.video_url = await StorageService.get_clip_url(clip.id)
    clip.upload_complete = True

    match = await db.get(Match, clip.match_id)
    match = await GameService.submit_clip(
        db, match, current_user.id, clip, declared_landed=declaration.landed
    )

    # Notify whoever's up (or the winner if that ended it)
    if match.status == MatchStatusEnum.COMPLETED and match.winner_id:
        winner = await db.get(User, match.winner_id)
        loser = await db.get(User, GameService.other_player(match, match.winner_id))
        if winner:
            await PushService.notify_match_over(winner.expo_push_token, won=True, match_id=match.id)
        if loser:
            await PushService.notify_match_over(loser.expo_push_token, won=False, match_id=match.id)
    elif match.current_turn_user_id and match.current_turn_user_id != current_user.id:
        opponent = await db.get(User, match.current_turn_user_id)
        if opponent:
            await PushService.notify_your_turn(opponent.expo_push_token, current_user.username, match.id)

    return await _match_with_names(db, match)


async def _match_with_names(db: AsyncSession, match: Match) -> MatchResponse:
    resp = MatchResponse.model_validate(match)
    p1 = await db.get(User, match.player1_id)
    p2 = await db.get(User, match.player2_id) if match.player2_id else None
    if p1:
        resp.player1_username = p1.username
    if p2:
        resp.player2_username = p2.username
    return resp


@router.get("/match/{match_id}", response_model=ClipListResponse)
async def get_match_clips(
    match_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    match = await db.get(Match, match_id)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    if current_user.id not in [match.player1_id, match.player2_id]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a player in this match")

    result = await db.execute(
        select(Clip).where(and_(Clip.match_id == match_id, Clip.upload_complete.is_(True)))
        .order_by(Clip.uploaded_at.asc())
    )
    clips = result.scalars().all()
    return ClipListResponse(clips=clips, total=len(clips))


@router.post("/{clip_id}/highlight", response_model=ClipResponse)
async def pin_highlight(
    clip_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Pin one of your clips to your profile highlights."""
    clip = await db.get(Clip, clip_id)
    if not clip or clip.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found")
    clip.is_highlight = True
    await db.commit()
    await db.refresh(clip)
    return clip


@router.delete("/{clip_id}/highlight", response_model=ClipResponse)
async def unpin_highlight(
    clip_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if not clip or clip.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found")
    clip.is_highlight = False
    await db.commit()
    await db.refresh(clip)
    return clip
