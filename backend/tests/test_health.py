from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.main import app


async def test_root(client):
    resp = await client.get("/")
    assert resp.status_code == 200
    assert resp.json()["app"] == "SK8"


async def test_health(client):
    resp = await client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "healthy", "database": "ok"}


async def test_health_fails_loudly_without_a_database(client):
    """Fly only stops routing to a machine if the check returns an error code."""
    class Broken(AsyncSession):
        async def execute(self, *args, **kwargs):
            raise ConnectionError("database is down")

    async def broken_db():
        yield Broken()

    previous = app.dependency_overrides[get_db]
    app.dependency_overrides[get_db] = broken_db
    try:
        resp = await client.get("/api/v1/health")
    finally:
        app.dependency_overrides[get_db] = previous
    assert resp.status_code == 503
    assert "down" not in resp.text  # no internals on a public page
