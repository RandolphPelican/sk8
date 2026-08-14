from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.clip import Clip
from app.models.moderation import Block
from app.schemas.user import PublicProfile, PushTokenUpdate, UserResponse
from app.schemas.clip import ClipListResponse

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


@router.get("/{username}", response_model=PublicProfile)
async def get_public_profile(
    username: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # Blocked either way -> invisible
    blocked = await db.execute(select(Block).where(
        ((Block.blocker_id == current_user.id) & (Block.blocked_id == user.id)) |
        ((Block.blocker_id == user.id) & (Block.blocked_id == current_user.id))
    ))
    if blocked.scalars().first():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    return user


@router.get("/{username}/highlights", response_model=ClipListResponse)
async def get_highlights(
    username: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    result = await db.execute(
        select(Clip).where(and_(
            Clip.user_id == user.id,
            Clip.is_highlight.is_(True),
            Clip.upload_complete.is_(True),
        )).order_by(Clip.uploaded_at.desc())
    )
    clips = result.scalars().all()
    return ClipListResponse(clips=clips, total=len(clips))
