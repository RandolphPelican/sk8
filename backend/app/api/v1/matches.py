from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_, and_, delete, text
from datetime import timedelta

from app.api.deps import get_db, get_current_user
from app.core.config import settings
from app.core.clock import utcnow
from app.models.user import User
from app.models.match import Match, MatchStatusEnum, MatchModeEnum
from app.models.queue import QueueEntry
from app.models.moderation import Block
from app.schemas.match import (
    QueueJoin, QueueStatus, OpenGameCreate,
    MatchResponse, MatchListResponse,
    OpenGameResponse, OpenGameListResponse,
)
from app.services.game_service import GameService
from app.services.push_service import PushService

router = APIRouter()


def _match_response(match: Match, p1: User | None = None, p2: User | None = None) -> MatchResponse:
    resp = MatchResponse.model_validate(match)
    if match.status == MatchStatusEnum.ACTIVE and match.current_turn_user_id:
        left = (GameService.turn_deadline(match) - utcnow()).total_seconds()
        resp.turn_seconds_left = max(0, int(left))
    if p1:
        resp.player1_username = p1.username
    if p2:
        resp.player2_username = p2.username
    return resp


async def match_out(db: AsyncSession, match: Match) -> MatchResponse:
    p1 = await db.get(User, match.player1_id) if match.player1_id else None
    p2 = await db.get(User, match.player2_id) if match.player2_id else None
    return _match_response(match, p1, p2)


async def _blocked_pair(db: AsyncSession, a: str, b: str) -> bool:
    result = await db.execute(
        select(Block).where(or_(
            and_(Block.blocker_id == a, Block.blocked_id == b),
            and_(Block.blocker_id == b, Block.blocked_id == a),
        ))
    )
    return result.scalars().first() is not None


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
    target = 3 if payload.target_letters == 3 else 5
    await _lock_matchmaking(db)
    now = utcnow()
    fresh_after = now - timedelta(seconds=settings.QUEUE_STALE_SECONDS)

    # Refresh or create my entry
    result = await db.execute(select(QueueEntry).where(QueueEntry.user_id == current_user.id))
    mine = result.scalar_one_or_none()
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

    # Look for the oldest fresh, unmatched, compatible opponent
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
    for opponent_entry in result.scalars().all():
        if await _blocked_pair(db, current_user.id, opponent_entry.user_id):
            continue

        first = GameService.coin_flip(current_user.id, opponent_entry.user_id)
        match = Match(
            player1_id=opponent_entry.user_id,
            player2_id=current_user.id,
            mode=MatchModeEnum.NORMAL,
            status=MatchStatusEnum.ACTIVE,
            target_letters=target,
            current_turn_user_id=first,
            started_at=now,
            last_activity=now,
        )
        db.add(match)
        await db.flush()

        opponent_entry.matched_match_id = match.id  # they pick it up on next poll
        await db.delete(mine)
        await db.commit()

        opponent = await db.get(User, opponent_entry.user_id)
        if opponent:
            await PushService.notify_match_found(opponent.expo_push_token, current_user.username, match.id)
        return QueueStatus(in_queue=False, match_id=match.id)

    await db.commit()
    return QueueStatus(in_queue=True, queued_for_seconds=int((now - mine.joined_at).total_seconds()))


@router.get("/queue/status", response_model=QueueStatus)
async def queue_status(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Poll while waiting. Doubles as the heartbeat."""
    result = await db.execute(select(QueueEntry).where(QueueEntry.user_id == current_user.id))
    mine = result.scalar_one_or_none()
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
    """Queue's dry? Leave an open game anyone can pick up later."""
    match = Match(
        player1_id=current_user.id,
        player2_id=None,
        mode=MatchModeEnum.LONG,
        status=MatchStatusEnum.PENDING,
        target_letters=3 if payload.target_letters == 3 else 5,
    )
    db.add(match)
    await db.commit()
    await db.refresh(match)
    return await match_out(db, match)


@router.get("/open/list", response_model=OpenGameListResponse)
async def list_open_games(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Match, User)
        .join(User, Match.player1_id == User.id)
        .where(and_(
            Match.status == MatchStatusEnum.PENDING,
            Match.player1_id != current_user.id,
        ))
        .order_by(Match.created_at.desc())
        .limit(limit * 2)
    )
    games = []
    for match, creator in result.all():
        if await _blocked_pair(db, current_user.id, creator.id):
            continue
        games.append(OpenGameResponse(
            id=match.id,
            player1_id=creator.id,
            player1_username=creator.username,
            player1_stance=creator.stance.value,
            target_letters=match.target_letters,
            created_at=match.created_at,
        ))
        if len(games) >= limit:
            break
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
    if await _blocked_pair(db, current_user.id, match.player1_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Open game not found or already taken")

    now = utcnow()
    match.player2_id = current_user.id
    match.status = MatchStatusEnum.ACTIVE
    match.current_turn_user_id = GameService.coin_flip(match.player1_id, current_user.id)
    match.started_at = now
    match.last_activity = now
    await db.commit()
    await db.refresh(match)

    creator = await db.get(User, match.player1_id)
    if creator:
        await PushService.notify_match_found(creator.expo_push_token, current_user.username, match.id)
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
    matches = result.scalars().all()
    out = []
    for m in matches:
        if m.status == MatchStatusEnum.ACTIVE:
            await GameService.expire_if_timed_out(db, m)
        out.append(await match_out(db, m))
    return MatchListResponse(matches=out, total=len(out))


@router.get("/history", response_model=MatchListResponse)
async def get_match_history(
    limit: int = 20,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    base = select(Match).where(and_(
        or_(Match.player1_id == current_user.id, Match.player2_id == current_user.id),
        Match.status == MatchStatusEnum.COMPLETED,
    ))
    result = await db.execute(base.order_by(Match.completed_at.desc()).limit(limit).offset(offset))
    matches = result.scalars().all()
    out = [await match_out(db, m) for m in matches]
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
    winner = await db.get(User, match.winner_id)
    if winner:
        await PushService.notify_match_over(winner.expo_push_token, won=True, match_id=match.id)
    return await match_out(db, match)
