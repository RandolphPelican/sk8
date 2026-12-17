"""Removing an account, banning, and ending matches between two people."""
from sqlalchemy import select, delete, update, or_, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.models.clip import Clip
from app.models.match import Match, MatchStatusEnum
from app.models.moderation import Report, Block
from app.models.queue import QueueEntry
from app.models.user import User
from app.services.game_service import GameService
from app.services.storage_service import StorageService, StorageUnavailable

OPEN_STATES = [MatchStatusEnum.PENDING, MatchStatusEnum.ACTIVE]


class AccountService:

    @staticmethod
    async def leave_all_matches(db: AsyncSession, user_id: str) -> None:
        """Forfeit live matches, cancel open ones, drop out of the queue."""
        result = await db.execute(select(Match.id).where(and_(
            or_(Match.player1_id == user_id, Match.player2_id == user_id),
            Match.status.in_(OPEN_STATES),
        )))
        for match_id in result.scalars().all():
            match = await GameService.lock_match(db, match_id)
            if match.status == MatchStatusEnum.ACTIVE:
                await GameService.forfeit_match(db, match, user_id)
                await GameService.notify_result(db, match)
            elif match.status == MatchStatusEnum.PENDING:
                match.status = MatchStatusEnum.ABANDONED
                await db.commit()
        await db.execute(delete(QueueEntry).where(QueueEntry.user_id == user_id))
        await db.commit()

    @staticmethod
    async def abandon_matches_between(db: AsyncSession, a: str, b: str) -> None:
        """Used by block: the match just ends, nobody gets a win or a loss."""
        result = await db.execute(select(Match.id).where(and_(
            or_(and_(Match.player1_id == a, Match.player2_id == b),
                and_(Match.player1_id == b, Match.player2_id == a)),
            Match.status.in_(OPEN_STATES),
        )))
        for match_id in result.scalars().all():
            match = await GameService.lock_match(db, match_id)
            if match.status in OPEN_STATES:
                match.status = MatchStatusEnum.ABANDONED
                match.current_turn_user_id = None
                match.completed_at = utcnow()
            await db.commit()

    @staticmethod
    async def delete_account(db: AsyncSession, user: User) -> None:
        """Videos, clips and personal details go. An empty placeholder row stays
        so opponents' match history (and any safety reports) still make sense."""
        user_id = user.id
        await AccountService.leave_all_matches(db, user_id)

        result = await db.execute(select(Clip.id).where(Clip.user_id == user_id))
        clip_ids = result.scalars().all()
        for clip_id in clip_ids:
            if not await StorageService.delete_clip(clip_id):
                raise StorageUnavailable("could not delete videos")  # nothing lost: retry
        if clip_ids:
            await db.execute(update(Report).where(Report.clip_id.in_(clip_ids)).values(clip_id=None))
            await db.execute(update(Match).where(Match.current_set_clip_id.in_(clip_ids))
                             .values(current_set_clip_id=None))
            await db.execute(delete(Clip).where(Clip.user_id == user_id))
        await db.execute(delete(Block).where(or_(Block.blocker_id == user_id, Block.blocked_id == user_id)))

        user = await db.get(User, user_id)
        user.username = f"deleted_{user_id.replace('-', '')[:12]}"
        user.email = f"{user_id}@deleted.invalid"
        user.hashed_password = ""
        user.display_name = user.bio = user.avatar_url = user.expo_push_token = None
        user.last_active = None
        user.is_active = False
        user.deleted_at = utcnow()
        await db.commit()
