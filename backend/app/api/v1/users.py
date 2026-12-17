from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.api.v1.clips import clip_out
from app.models.clip import Clip
from app.models.user import User
from app.schemas.clip import ClipListResponse
from app.schemas.user import PublicProfile, PushTokenUpdate
from app.services.blocks import blocked_either_way

router = APIRouter()


@router.post("/push-token", status_code=status.HTTP_204_NO_CONTENT)
async def register_push_token(
    payload: PushTokenUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """This phone now gets this account's notifications, and no other account's."""
    await db.execute(update(User).where(and_(
        User.expo_push_token == payload.expo_push_token, User.id != current_user.id,
    )).values(expo_push_token=None))
    current_user.expo_push_token = payload.expo_push_token
    current_user.language = payload.language
    await db.commit()


@router.delete("/push-token", status_code=status.HTTP_204_NO_CONTENT)
async def forget_push_token(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Logging out: stop sending this account's notifications to the phone."""
    current_user.expo_push_token = None
    await db.commit()


async def _visible_user(db: AsyncSession, username: str, viewer_id: str) -> User:
    user = await db.scalar(select(User).where(User.username == username))
    if not user or not user.is_active or await blocked_either_way(db, viewer_id, user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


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
