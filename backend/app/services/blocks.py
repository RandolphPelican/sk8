"""Blocks work both ways: once either player blocks, neither sees the other."""
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.moderation import Block


async def hidden_from(db: AsyncSession, user_id: str) -> set[str]:
    """Everyone this player blocked or was blocked by."""
    rows = await db.execute(select(Block.blocker_id, Block.blocked_id).where(
        or_(Block.blocker_id == user_id, Block.blocked_id == user_id)))
    return {blocked if blocker == user_id else blocker for blocker, blocked in rows.all()}


async def blocked_either_way(db: AsyncSession, a: str, b: str) -> bool:
    found = await db.scalar(select(Block.id).where(or_(
        and_(Block.blocker_id == a, Block.blocked_id == b),
        and_(Block.blocker_id == b, Block.blocked_id == a),
    )).limit(1))
    return found is not None
