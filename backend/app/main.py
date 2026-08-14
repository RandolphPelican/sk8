import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, delete, and_

from app.core.config import settings
from app.api.v1 import auth, matches, clips, users, moderation, config, health

logger = logging.getLogger(__name__)


async def sweep_loop():
    """Every 60s: forfeit timed-out matches (and push-notify), purge stale queue entries."""
    from app.core.database import AsyncSessionLocal
    from app.models.match import Match, MatchStatusEnum
    from app.models.queue import QueueEntry
    from app.models.user import User
    from app.services.game_service import GameService
    from app.services.push_service import PushService

    while True:
        await asyncio.sleep(60)
        try:
            async with AsyncSessionLocal() as db:
                # Expire timed-out active matches
                result = await db.execute(
                    select(Match).where(Match.status == MatchStatusEnum.ACTIVE)
                )
                for match in result.scalars().all():
                    try:
                        expired = await GameService.expire_if_timed_out(db, match)
                        if expired and match.winner_id:
                            winner = await db.get(User, match.winner_id)
                            loser = await db.get(User, GameService.other_player(match, match.winner_id))
                            if winner:
                                await PushService.notify_match_over(winner.expo_push_token, True, match.id)
                            if loser:
                                await PushService.notify_match_over(loser.expo_push_token, False, match.id)
                    except Exception as e:
                        logger.warning(f"Sweep: match {match.id} expiry failed: {e}")

                # Purge stale queue entries that never got matched
                stale_before = datetime.utcnow() - timedelta(seconds=settings.QUEUE_STALE_SECONDS * 2)
                await db.execute(delete(QueueEntry).where(and_(
                    QueueEntry.heartbeat_at < stale_before,
                    QueueEntry.matched_match_id.is_(None),
                )))
                await db.commit()
        except Exception as e:
            logger.warning(f"Sweep loop error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(sweep_loop())
    yield
    task.cancel()


app = FastAPI(
    title="SK8 API",
    description="The realest SKATE game. One take. No edits. Pure skill.",
    version="2.0.0",
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url="/api/redoc" if settings.DEBUG else None,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {
        "app": "SK8",
        "version": "2.0.0",
        "status": "running",
        "message": "One take. No edits. No excuses.",
        "docs": "/api/docs" if settings.DEBUG else None,
    }


app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/v1/users", tags=["users"])
app.include_router(matches.router, prefix="/api/v1/matches", tags=["matches"])
app.include_router(clips.router, prefix="/api/v1/clips", tags=["clips"])
app.include_router(moderation.router, prefix="/api/v1/moderation", tags=["moderation"])
app.include_router(config.router, prefix="/api/v1", tags=["config"])
app.include_router(health.router, prefix="/api/v1", tags=["health"])
