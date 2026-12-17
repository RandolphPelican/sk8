from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, delete, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.core.clock import utcnow
from app.core.config import settings
from app.models.match import Match, MatchModeEnum, MatchStatusEnum
from app.models.queue import QueueEntry
from app.models.user import User
from app.schemas.match import (
    MatchListResponse, MatchResponse, OpenGameCreate, OpenGameListResponse,
    OpenGameResponse, QueueJoin, QueueStatus,
)
from app.services.blocks import blocked_either_way, hidden_from
from app.services.game_service import GameService
from app.services.push_service import PushService

router = APIRouter()


async def match_out(db: AsyncSession, match: Match) -> MatchResponse:
    resp = MatchResponse.model_validate(match)
    if match.status == MatchStatusEnum.ACTIVE and match.current_turn_user_id:
        left = (GameService.turn_deadline(match) - utcnow()).total_seconds()
        resp.turn_seconds_left = max(0, int(left))
    for player_id, field in ((match.player1_id, "player1_username"), (match.player2_id, "player2_username")):
        if player_id:
            player = await db.get(User, player_id)
            setattr(resp, field, player.username if player else None)
    return resp


# ---------------------------------------------------------------- live queue

MATCHMAKING_LOCK = 5348  # arbitrary, just has to be the same for every worker


async def _lock_matchmaking(db: AsyncSession) -> None:
    """Pair one player at a time, so two joiners can't deadlock on each other.
    Released at commit. SQLite already serializes writes."""
    if db.get_bind().dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": MATCHMAKING_LOCK})


@router.post("/queue/join", response_model=QueueStatus)
async def join_queue(
    payload: QueueJoin,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Enter the live queue. If someone compatible is already waiting,
    you're matched instantly (coin flip decides who sets first).
    Otherwise you wait; poll /queue/status as your heartbeat.
    """
    target = payload.target_letters
    await _lock_matchmaking(db)
    now = utcnow()
    fresh_after = now - timedelta(seconds=settings.QUEUE_STALE_SECONDS)

    # Refresh or create my entry
    mine = await db.scalar(select(QueueEntry).where(QueueEntry.user_id == current_user.id))
    if mine:
        mine.heartbeat_at = now
        mine.target_letters = target
        if mine.matched_match_id:
            match_id = mine.matched_match_id
            await db.delete(mine)
            await db.commit()
            return QueueStatus(in_queue=False, match_id=match_id)
    else:
        mine = QueueEntry(user_id=current_user.id, target_letters=target, joined_at=now, heartbeat_at=now)
        db.add(mine)
    await db.flush()  # no commit yet: that would release the matchmaking lock

    # The oldest fresh, unmatched opponent who wants the same game and isn't blocked
    hidden = await hidden_from(db, current_user.id)
    result = await db.execute(
        select(QueueEntry)
        .where(and_(
            QueueEntry.user_id != current_user.id,
            QueueEntry.target_letters == target,
            QueueEntry.matched_match_id.is_(None),
            QueueEntry.heartbeat_at >= fresh_after,
        ))
        .order_by(QueueEntry.joined_at.asc())
        .with_for_update(skip_locked=True)
    )
    opponent_entry = next((e for e in result.scalars().all() if e.user_id not in hidden), None)
    if opponent_entry is None:
        await db.commit()
        return QueueStatus(in_queue=True, queued_for_seconds=int((now - mine.joined_at).total_seconds()))

    match = Match(
        player1_id=opponent_entry.user_id,
        player2_id=current_user.id,
        mode=MatchModeEnum.NORMAL,
        status=MatchStatusEnum.ACTIVE,
        target_letters=target,
        current_turn_user_id=GameService.coin_flip(current_user.id, opponent_entry.user_id),
        started_at=now,
        last_activity=now,
    )
    db.add(match)
    await db.flush()
    opponent_entry.matched_match_id = match.id  # they pick it up on their next poll
    await db.delete(mine)
    await db.commit()

    PushService.match_found(await db.get(User, opponent_entry.user_id), current_user.username, match.id)
    return QueueStatus(in_queue=False, match_id=match.id)


@router.get("/queue/status", response_model=QueueStatus)
async def queue_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Poll while waiting. Doubles as the heartbeat."""
    mine = await db.scalar(select(QueueEntry).where(QueueEntry.user_id == current_user.id))
    if not mine:
        return QueueStatus(in_queue=False)
    if mine.matched_match_id:
        match_id = mine.matched_match_id
        await db.delete(mine)
        await db.commit()
        return QueueStatus(in_queue=False, match_id=match_id)
    now = utcnow()
    mine.heartbeat_at = now
    await db.commit()
    return QueueStatus(in_queue=True, queued_for_seconds=int((now - mine.joined_at).total_seconds()))


@router.post("/queue/leave", response_model=QueueStatus)
async def leave_queue(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(delete(QueueEntry).where(QueueEntry.user_id == current_user.id))
    await db.commit()
    return QueueStatus(in_queue=False)


# ---------------------------------------------------------------- open games (async backstop)

@router.post("/open/create", response_model=MatchResponse)
async def create_open_game(
    payload: OpenGameCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Queue's dry? Leave an open game anyone can pick up later.
    One per game length: asking again hands back the one already waiting."""
    match = await db.scalar(select(Match).where(and_(
        Match.player1_id == current_user.id,
        Match.status == MatchStatusEnum.PENDING,
        Match.target_letters == payload.target_letters,
    )).limit(1))
    if match is None:
        match = Match(
            player1_id=current_user.id,
            mode=MatchModeEnum.LONG,
            status=MatchStatusEnum.PENDING,
            target_letters=payload.target_letters,
        )
        db.add(match)
        await db.commit()
        await db.refresh(match)
    return await match_out(db, match)


@router.get("/open/list", response_model=OpenGameListResponse)
async def list_open_games(
    limit: int = Query(20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    hidden = await hidden_from(db, current_user.id)
    query = (
        select(Match, User)
        .join(User, Match.player1_id == User.id)
        .where(and_(Match.status == MatchStatusEnum.PENDING, Match.player1_id != current_user.id))
        .order_by(Match.created_at.desc())
        .limit(limit)
    )
    if hidden:
        query = query.where(Match.player1_id.not_in(hidden))
    games = [
        OpenGameResponse(
            id=match.id,
            player1_id=creator.id,
            player1_username=creator.username,
            player1_stance=creator.stance.value,
            target_letters=match.target_letters,
            created_at=match.created_at,
        )
        for match, creator in (await db.execute(query)).all()
    ]
    return OpenGameListResponse(games=games, total=len(games))


@router.post("/open/{match_id}/join", response_model=MatchResponse)
async def join_open_game(
    match_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    match = await GameService.lock_match(db, match_id)
    if not match or match.status != MatchStatusEnum.PENDING:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Open game not found or already taken")
    if match.player1_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot join your own game")
    if await blocked_either_way(db, current_user.id, match.player1_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Open game not found or already taken")

    now = utcnow()
    match.player2_id = current_user.id
    match.status = MatchStatusEnum.ACTIVE
    match.current_turn_user_id = GameService.coin_flip(match.player1_id, current_user.id)
    match.started_at = now
    match.last_activity = now
    await db.commit()
    await db.refresh(match)

    PushService.match_found(await db.get(User, match.player1_id), current_user.username, match.id)
    return await match_out(db, match)


@router.delete("/open/{match_id}", response_model=dict)
async def cancel_open_game(
    match_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    match = await GameService.lock_match(db, match_id)
    if not match or match.player1_id != current_user.id or match.status != MatchStatusEnum.PENDING:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Open game not found")
    match.status = MatchStatusEnum.ABANDONED
    await db.commit()
    return {"cancelled": match_id}


# ---------------------------------------------------------------- matches

@router.get("/active", response_model=MatchListResponse)
async def get_active_matches(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Match).where(and_(
            or_(Match.player1_id == current_user.id, Match.player2_id == current_user.id),
            Match.status.in_([MatchStatusEnum.ACTIVE, MatchStatusEnum.PENDING]),
        )).order_by(Match.last_activity.desc())
    )
    out = []
    for match in result.scalars().all():
        await GameService.expire_if_timed_out(db, match)  # lazy hard clock
        out.append(await match_out(db, match))
    return MatchListResponse(matches=out, total=len(out))


@router.get("/history", response_model=MatchListResponse)
async def get_match_history(
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Match).where(and_(
            or_(Match.player1_id == current_user.id, Match.player2_id == current_user.id),
            Match.status == MatchStatusEnum.COMPLETED,
        )).order_by(Match.completed_at.desc()).limit(limit).offset(offset)
    )
    out = [await match_out(db, m) for m in result.scalars().all()]
    return MatchListResponse(matches=out, total=len(out))


@router.get("/{match_id}", response_model=MatchResponse)
async def get_match(
    match_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    match = await db.get(Match, match_id)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    if current_user.id not in [match.player1_id, match.player2_id]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a player in this match")
    await GameService.expire_if_timed_out(db, match)
    return await match_out(db, match)


@router.post("/{match_id}/forfeit", response_model=MatchResponse)
async def forfeit_match(
    match_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    match = await GameService.lock_match(db, match_id)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    match = await GameService.forfeit_match(db, match, current_user.id)
    PushService.match_over(await db.get(User, match.winner_id), True, match.id)
    return await match_out(db, match)
