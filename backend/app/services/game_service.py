"""Core game logic for honor-system SKATE matches.

Flow:
- current_set_clip_id is None  -> the current-turn player films a SET.
    declared landed -> trick is on the table; opponent must attempt it.
    declared failed -> no letter; turn passes, opponent sets.
- current_set_clip_id is set   -> the current-turn player films an ATTEMPT.
    declared landed -> they matched it; they now set the next trick.
    declared failed -> they give themselves a letter; setter keeps offense.
First to target_letters (3 = SK8, 5 = SKATE) loses. Honor system all the way down.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException, status
from datetime import datetime, timedelta
import secrets

from app.models.match import Match, MatchStatusEnum, MatchModeEnum
from app.models.clip import Clip, ClipTypeEnum
from app.models.user import User
from app.core.config import settings


class GameService:

    @staticmethod
    def other_player(match: Match, user_id: str) -> str:
        return match.player2_id if user_id == match.player1_id else match.player1_id

    @staticmethod
    def coin_flip(a_id: str, b_id: str) -> str:
        """Returns the id of whoever sets first."""
        return secrets.choice([a_id, b_id])

    @staticmethod
    def turn_deadline(match: Match) -> datetime:
        base = match.last_activity or match.started_at or match.created_at
        if match.mode == MatchModeEnum.NORMAL:
            return base + timedelta(minutes=settings.NORMAL_MODE_TIMEOUT_MINUTES)
        return base + timedelta(hours=settings.LONG_MODE_TIMEOUT_HOURS)

    @staticmethod
    async def expire_if_timed_out(db: AsyncSession, match: Match) -> bool:
        """Lazy timeout check on read. Clock ran out -> current player forfeits."""
        if match.status != MatchStatusEnum.ACTIVE:
            return False
        if not match.current_turn_user_id:
            return False
        if datetime.utcnow() > GameService.turn_deadline(match).replace(tzinfo=None):
            await GameService.forfeit_match(db, match, match.current_turn_user_id)
            return True
        return False

    @staticmethod
    def validate_turn(match: Match, user_id: str) -> None:
        if match.status != MatchStatusEnum.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Match is {match.status.value}, cannot submit clips"
            )
        if user_id not in [match.player1_id, match.player2_id]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not a player in this match"
            )
        if match.current_turn_user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not your turn"
            )

    @staticmethod
    async def submit_clip(
        db: AsyncSession,
        match: Match,
        user_id: str,
        clip: Clip,
        declared_landed: bool,
    ) -> Match:
        """Process a completed one-take upload with its honor declaration."""
        GameService.validate_turn(match, user_id)
        clip.declared_landed = declared_landed
        opponent_id = GameService.other_player(match, user_id)

        if match.current_set_clip_id is None:
            # This clip is a SET
            clip.clip_type = ClipTypeEnum.TRICK_SET
            if declared_landed:
                match.current_set_clip_id = clip.id      # trick on the table
            # landed or failed, the turn passes to the opponent:
            # landed -> they attempt; failed -> they set
            match.current_turn_user_id = opponent_id
        else:
            # This clip is an ATTEMPT at the trick on the table
            clip.clip_type = ClipTypeEnum.TRICK_MATCH
            match.current_set_clip_id = None
            if declared_landed:
                # Matched it — attempter takes offense, sets next
                match.current_turn_user_id = user_id
            else:
                # Honor letter — setter keeps offense
                if user_id == match.player1_id:
                    match.player1_letters += 1
                else:
                    match.player2_letters += 1
                match.current_turn_user_id = opponent_id

        match.last_activity = datetime.utcnow()

        # Check for game over
        if match.player1_letters >= match.target_letters:
            await GameService._complete(db, match, winner_id=match.player2_id)
        elif match.player2_letters >= match.target_letters:
            await GameService._complete(db, match, winner_id=match.player1_id)

        await db.commit()
        await db.refresh(match)
        return match

    @staticmethod
    async def _complete(db: AsyncSession, match: Match, winner_id: str) -> None:
        match.status = MatchStatusEnum.COMPLETED
        match.winner_id = winner_id
        match.current_turn_user_id = None
        match.completed_at = datetime.utcnow()
        await GameService.update_player_stats(db, match)

    @staticmethod
    async def forfeit_match(db: AsyncSession, match: Match, forfeiting_user_id: str) -> Match:
        if match.status != MatchStatusEnum.ACTIVE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Match already {match.status.value}"
            )
        if forfeiting_user_id not in [match.player1_id, match.player2_id]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not a player in this match"
            )
        winner_id = GameService.other_player(match, forfeiting_user_id)
        await GameService._complete(db, match, winner_id=winner_id)
        await db.commit()
        await db.refresh(match)
        return match

    @staticmethod
    async def update_player_stats(db: AsyncSession, match: Match) -> None:
        if not match.winner_id:
            return
        winner = await db.get(User, match.winner_id)
        loser_id = GameService.other_player(match, match.winner_id)
        loser = await db.get(User, loser_id)
        if winner:
            winner.wins += 1
            winner.current_streak += 1
        if loser:
            loser.losses += 1
            loser.current_streak = 0
