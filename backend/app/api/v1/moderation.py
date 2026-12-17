from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, delete

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.models.clip import Clip
from app.models.moderation import Report, Block
from app.services.account_service import AccountService
from app.schemas.moderation import ReportCreate, BlockResponse, BlockListResponse

router = APIRouter()


@router.post("/report", response_model=dict, status_code=status.HTTP_201_CREATED)
async def report(
    payload: ReportCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Report a player or clip (Play Store UGC requirement)."""
    target = await db.get(User, payload.reported_user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot report yourself")
    if payload.clip_id:
        clip = await db.get(Clip, payload.clip_id)
        if not clip or clip.user_id != target.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found")
    r = Report(
        reporter_id=current_user.id,
        reported_user_id=payload.reported_user_id,
        clip_id=payload.clip_id,
        reason=payload.reason,
    )
    db.add(r)
    await db.commit()
    return {"reported": True}


@router.post("/block/{user_id}", response_model=dict, status_code=status.HTTP_201_CREATED)
async def block_user(
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot block yourself")
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    existing = await db.execute(select(Block).where(and_(
        Block.blocker_id == current_user.id, Block.blocked_id == user_id
    )))
    if not existing.scalars().first():
        db.add(Block(blocker_id=current_user.id, blocked_id=user_id))
        await db.commit()
    await AccountService.abandon_matches_between(db, current_user.id, user_id)
    return {"blocked": user_id}


@router.delete("/block/{user_id}", response_model=dict)
async def unblock_user(
    user_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(delete(Block).where(and_(
        Block.blocker_id == current_user.id, Block.blocked_id == user_id
    )))
    await db.commit()
    return {"unblocked": user_id}


@router.get("/blocks", response_model=BlockListResponse)
async def list_blocks(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Block, User).join(User, Block.blocked_id == User.id)
        .where(Block.blocker_id == current_user.id)
        .order_by(Block.created_at.desc())
    )
    blocks = [
        BlockResponse(blocked_id=block.blocked_id, blocked_username=user.username, created_at=block.created_at)
        for block, user in result.all()
    ]
    return BlockListResponse(blocks=blocks, total=len(blocks))
