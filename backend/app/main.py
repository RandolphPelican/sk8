import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, delete, and_

from app.core.config import settings
from app.core.clock import utcnow
from app.api.v1 import auth, matches, clips, users, moderation, config, health
from app import pages
from app.core.logs import quiet_polling
from app.services import local_media

logger = logging.getLogger(__name__)
quiet_polling()


async def sweep_loop():
    """Every 60s: forfeit timed-out matches (and push-notify), purge stale queue entries."""
    from app.core.database import AsyncSessionLocal
    from app.models.match import Match, MatchStatusEnum
    from app.models.queue import QueueEntry
    from app.services.game_service import GameService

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
                        await GameService.expire_if_timed_out(db, match)
                    except Exception as e:
                        logger.warning(f"Sweep: match {match.id} expiry failed: {e}")

                # Purge stale queue entries that never got matched
                stale_before = utcnow() - timedelta(seconds=settings.QUEUE_STALE_SECONDS * 2)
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
    description="One take. No edits. No excuses.",
    docs_url="/api/docs" if settings.DEBUG else None,
    redoc_url=None,
    openapi_url="/api/openapi.json" if settings.DEBUG else None,
    lifespan=lifespan,
)

# Only a browser build of the app needs this; the phone app ignores CORS.
# Logins use a bearer token, never cookies, so no credentials are allowed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    return {"app": "SK8", "message": "One take. No edits. No excuses."}


app.include_router(auth.router, prefix="/api/v1/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/v1/users", tags=["users"])
app.include_router(matches.router, prefix="/api/v1/matches", tags=["matches"])
app.include_router(clips.router, prefix="/api/v1/clips", tags=["clips"])
app.include_router(moderation.router, prefix="/api/v1/moderation", tags=["moderation"])
app.include_router(config.router, prefix="/api/v1", tags=["config"])
app.include_router(health.router, prefix="/api/v1", tags=["health"])
app.include_router(pages.router, tags=["pages"])
app.include_router(local_media.router, include_in_schema=False)  # 404s unless testing without cloud storage
