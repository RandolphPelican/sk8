from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.clip import Clip
from app.models.moderation import Block
from app.schemas.user import PublicProfile, PushTokenUpdate, UserResponse
from app.schemas.clip import ClipListResponse
from app.api.v1.clips import clip_out

router = APIRouter()


@router.post("/push-token", response_model=UserResponse)
async def register_push_token(
    payload: PushTokenUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Register this device's Expo push token."""
    current_user.expo_push_token = payload.expo_push_token
    await db.commit()
    await db.refresh(current_user)
    return current_user


async def _visible_user(db: AsyncSession, username: str, viewer_id: str) -> User:
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user and user.is_active:
        blocked = await db.execute(select(Block).where(
            ((Block.blocker_id == viewer_id) & (Block.blocked_id == user.id)) |
            ((Block.blocker_id == user.id) & (Block.blocked_id == viewer_id))
        ))
        if not blocked.scalars().first():  # blocked either way -> invisible
            return user
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")


@router.get("/{username}", response_model=PublicProfile)
async def get_public_profile(
    username: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _visible_user(db, username, current_user.id)


@router.get("/{username}/highlights", response_model=ClipListResponse)
async def get_highlights(
    username: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user = await _visible_user(db, username, current_user.id)
    result = await db.execute(
        select(Clip).where(and_(
            Clip.user_id == user.id,
            Clip.is_highlight.is_(True),
            Clip.upload_complete.is_(True),
            Clip.removed_at.is_(None),
        )).order_by(Clip.uploaded_at.desc())
    )
    clips = [clip_out(c) for c in result.scalars().all()]
    return ClipListResponse(clips=clips, total=len(clips))
