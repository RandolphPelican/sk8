from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./sk8.db"

    # Security
    SECRET_KEY: str = "change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080

    # Storage (S3-compatible — Cloudflare R2 in prod). With no keys, videos are
    # kept in LOCAL_MEDIA_DIR on this computer instead: for testing only.
    S3_BUCKET_NAME: str = "sk8-clips"
    S3_REGION: str = "auto"
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    S3_ENDPOINT_URL: str | None = None
    PUBLIC_MEDIA_BASE_URL: str | None = None  # e.g. R2 public bucket / custom domain
    LOCAL_MEDIA_DIR: str = "local_media"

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

    # Accounts and policy pages
    MIN_AGE: int = 18
    TERMS_VERSION: str = "2026-12"
    OPERATOR_NAME: str = "SK8"
    CONTACT_EMAIL: str = ""                   # shown on the terms / privacy pages

    @field_validator("DATABASE_URL")
    @classmethod
    def async_driver(cls, url: str) -> str:
        """Hosts hand out postgres:// URLs; SQLAlchemy needs the asyncpg form."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+asyncpg://" + url[len(prefix):]
        return url.replace("sslmode=", "ssl=")

    @property
    def uses_local_storage(self) -> bool:
        return not self.AWS_ACCESS_KEY_ID

    @model_validator(mode="after")
    def safe_in_production(self):
        if self.ENVIRONMENT == "production":
            if len(self.SECRET_KEY) < 32 or self.SECRET_KEY.startswith("change"):
                raise ValueError("Set SECRET_KEY to a long random string in production")
            if self.DEBUG:
                raise ValueError("Set DEBUG=False in production")
            if not self.CONTACT_EMAIL:
                raise ValueError("Set CONTACT_EMAIL in production (the policy pages show it)")
            if self.uses_local_storage:
                # the server's disk is wiped on every deploy
                raise ValueError("Set the storage keys (AWS_ACCESS_KEY_ID, ...) in production")
        return self


settings = Settings()
