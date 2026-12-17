from fastapi import APIRouter
from app.core.config import settings

router = APIRouter()


@router.get("/config")
async def get_client_config():
    """Server-tunable game timing — the app reads this, no update needed to change it."""
    return {
        "camera_setup_seconds": settings.CAMERA_SETUP_SECONDS,
        "camera_record_seconds": settings.CAMERA_RECORD_SECONDS,
        "normal_mode_timeout_minutes": settings.NORMAL_MODE_TIMEOUT_MINUTES,
        "long_mode_timeout_hours": settings.LONG_MODE_TIMEOUT_HOURS,
        "game_lengths": [3, 5],
        "max_clip_size_mb": settings.MAX_CLIP_SIZE_MB,
        "min_age": settings.MIN_AGE,
        "terms_version": settings.TERMS_VERSION,
    }
