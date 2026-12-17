from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from app.api.deps import get_db, get_current_user
from app.core.config import settings
from app.core.clock import utcnow
from app.models.user import User
from app.models.match import Match, MatchStatusEnum
from app.models.clip import Clip, ClipTypeEnum
from app.schemas.clip import (
    ClipUploadRequest, ClipUploadResponse, ClipComplete,
    ClipResponse, ClipListResponse,
)
from app.models.moderation import Block
from app.schemas.match import MatchResponse
from app.api.v1.matches import match_out
from app.services.game_service import GameService
from app.services.storage_service import StorageService, StorageUnavailable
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

    # Lock so two simultaneous requests can't both create a clip
    match = await GameService.lock_match(db, match.id)
    GameService.validate_turn(match, current_user.id)

    # One clip per turn. Asking again (failed upload, app restart) hands back the
    # same one, so nobody can stockpile spare takes.
    result = await db.execute(select(Clip).where(and_(
        Clip.match_id == match.id,
        Clip.user_id == current_user.id,
        Clip.upload_complete.is_(False),
        Clip.recorded_at >= GameService.turn_started(match),
    )).order_by(Clip.recorded_at.asc()).limit(1))
    clip = result.scalar_one_or_none()

    if clip is None:
        clip = Clip(
            match_id=match.id,
            user_id=current_user.id,
            clip_type=(ClipTypeEnum.TRICK_SET if match.current_set_clip_id is None
                       else ClipTypeEnum.TRICK_MATCH),
            recorded_at=utcnow(),
            video_url="",
        )
        db.add(clip)
    clip.duration_seconds = upload_request.duration_seconds
    clip.file_size_bytes = upload_request.file_size_bytes
    clip.trick_name = upload_request.trick_name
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

    match = await GameService.lock_match(db, clip.match_id)
    # Hard clock: if time is up, the turn is forfeited no matter what was filmed
    if await GameService.expire_if_timed_out(db, match):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Time's up: match forfeited")
    GameService.validate_turn(match, current_user.id)

    await db.refresh(clip)  # re-read under the lock (double-tap protection)
    if clip.upload_complete:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Clip already submitted")
    if clip.recorded_at < GameService.turn_started(match):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Clip is from an earlier turn")

    try:
        size = await StorageService.get_uploaded_size(clip.id)
    except StorageUnavailable:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Video storage unavailable, try again")
    if not size:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No video uploaded for this clip")
    if size > settings.MAX_CLIP_SIZE_MB * 1024 * 1024:
        await StorageService.delete_clip(clip.id)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"File too large: max {settings.MAX_CLIP_SIZE_MB}MB")

    try:
        size = await StorageService.publish_clip(clip.id)
    except StorageUnavailable:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail="Video storage unavailable, try again")
    if size > settings.MAX_CLIP_SIZE_MB * 1024 * 1024:  # swapped between the check and the copy
        await StorageService.delete_clip(clip.id)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail=f"File too large: max {settings.MAX_CLIP_SIZE_MB}MB")

    clip.file_size_bytes = size
    clip.video_url = StorageService.clip_key(clip.id)  # signed or public URL is built per response
    clip.upload_complete = True
    if declaration.trick_name:
        clip.trick_name = declaration.trick_name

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

    return await match_out(db, match)


def clip_out(clip: Clip) -> ClipResponse:
    resp = ClipResponse.model_validate(clip)
    resp.video_url = StorageService.playback_url(clip.id)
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

    blocked = await db.execute(select(Block).where(
        (Block.blocker_id == current_user.id) | (Block.blocked_id == current_user.id)))
    hidden = {b.blocked_id if b.blocker_id == current_user.id else b.blocker_id
              for b in blocked.scalars().all()}
    result = await db.execute(
        select(Clip).where(and_(
            Clip.match_id == match_id, Clip.upload_complete.is_(True), Clip.removed_at.is_(None),
        )).order_by(Clip.uploaded_at.asc())
    )
    clips = [clip_out(c) for c in result.scalars().all() if c.user_id not in hidden]
    return ClipListResponse(clips=clips, total=len(clips))


async def _own_clip(db: AsyncSession, clip_id: str, user_id: str) -> Clip:
    clip = await db.get(Clip, clip_id)
    if not clip or clip.user_id != user_id or not clip.upload_complete or clip.removed_at:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found")
    return clip


@router.post("/{clip_id}/highlight", response_model=ClipResponse)
async def pin_highlight(
    clip_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Pin one of your clips to your profile highlights."""
    clip = await _own_clip(db, clip_id, current_user.id)
    clip.is_highlight = True
    await db.commit()
    await db.refresh(clip)
    return clip_out(clip)


@router.delete("/{clip_id}/highlight", response_model=ClipResponse)
async def unpin_highlight(
    clip_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await _own_clip(db, clip_id, current_user.id)
    clip.is_highlight = False
    await db.commit()
    await db.refresh(clip)
    return clip_out(clip)
