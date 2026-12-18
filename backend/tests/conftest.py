"""Tests run on in-memory SQLite by default.

Set TEST_DATABASE_URL to run them against a real database that has already had
`alembic upgrade head` applied (CI does this with Postgres). The tables are
emptied after every test, so never point it at data you care about.
"""
import os
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from app.main import app
from app.core.config import settings
from app.services.storage_service import StorageService
from app.core.database import Base
from app.api.deps import get_db
from app.models import user, match, clip, queue, moderation  # noqa: F401 — register tables

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")

if TEST_DATABASE_URL:
    # each test has its own event loop, so connections can't be pooled
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
else:
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

TestSessionLocal = async_sessionmaker(
    engine,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def override_get_db():
    async with TestSessionLocal() as session:
        yield session


app.dependency_overrides[get_db] = override_get_db


@pytest.fixture(autouse=True)
def uploaded_video(request, monkeypatch, tmp_path):
    """Videos go to a temporary folder (the server's no-cloud-keys mode).
    Tests about game rules don't upload anything: for them every upload has
    arrived. Change `.return_value` to fake a missing or oversized file.
    Mark a test `real_storage` to upload and play back for real instead."""
    monkeypatch.setattr(settings, "AWS_ACCESS_KEY_ID", "")
    monkeypatch.setattr(settings, "LOCAL_MEDIA_DIR", str(tmp_path / "media"))
    if request.node.get_closest_marker("real_storage"):
        return None
    fake = AsyncMock(return_value=5_000_000)
    monkeypatch.setattr(StorageService, "get_uploaded_size", fake)
    monkeypatch.setattr(StorageService, "publish_clip", AsyncMock(side_effect=lambda clip_id: fake.return_value))
    monkeypatch.setattr(StorageService, "upload_url", lambda clip_id: f"https://fake-storage/uploads/{clip_id}.mp4")
    monkeypatch.setattr(StorageService, "delete_clip", AsyncMock(return_value=True))
    monkeypatch.setattr(StorageService, "playback_url", lambda clip_id: f"https://fake-storage/clips/{clip_id}.mp4")
    return fake


@pytest_asyncio.fixture
async def client():
    if not TEST_DATABASE_URL:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test"
    ) as ac:
        yield ac
    async with engine.begin() as conn:
        if TEST_DATABASE_URL:
            # keep the migrated schema, just empty it (children before parents)
            for table in reversed(Base.metadata.sorted_tables):
                await conn.execute(table.delete())
        else:
            await conn.run_sync(Base.metadata.drop_all)


async def register_user(client, username: str, stance: str = "regular") -> dict:
    """Helper: register and return auth headers."""
    resp = await client.post("/api/v1/auth/register", json={
        "username": username,
        "email": f"{username}@test.com",
        "password": "password123",
        "stance": stance,
        "accept_terms": True,
    })
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
