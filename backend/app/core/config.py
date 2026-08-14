from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./sk8.db"

    # Security
    SECRET_KEY: str = "change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080

    # Storage (S3-compatible — Cloudflare R2 in prod)
    S3_BUCKET_NAME: str = "sk8-clips"
    S3_REGION: str = "auto"
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    S3_ENDPOINT_URL: str | None = None
    PUBLIC_MEDIA_BASE_URL: str | None = None  # e.g. R2 public bucket / custom domain

    # App
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    ALLOWED_ORIGINS: List[str] = ["*"]

    # Game timing (server-tunable, no app update needed)
    NORMAL_MODE_TIMEOUT_MINUTES: int = 3      # live match turn window -> forfeit
    LONG_MODE_TIMEOUT_HOURS: int = 24         # open/async match turn window -> forfeit
    CAMERA_SETUP_SECONDS: int = 10            # walk-to-your-mark time
    CAMERA_RECORD_SECONDS: int = 15           # one-take length
    QUEUE_STALE_SECONDS: int = 30             # heartbeat older than this = out of queue

    # Video
    MAX_CLIP_DURATION_SECONDS: int = 30
    MAX_CLIP_SIZE_MB: int = 60

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
