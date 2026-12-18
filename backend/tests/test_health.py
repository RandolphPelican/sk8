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


def test_polling_is_not_logged_unless_it_fails():
    import logging
    from app.core.logs import QuietPolling

    def logged(method, path, status):
        record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                                   ("192.168.1.5:5000", method, path, "1.1", status), None)
        return QuietPolling().filter(record)

    assert not logged("GET", "/api/v1/matches/active", 200)
    assert not logged("GET", "/api/v1/matches/queue/status", 200)
    assert not logged("GET", "/api/v1/matches/0b6a1f9e-3c1d-4f7a-9a51-2f3c4d5e6f70", 200)
    assert not logged("GET", "/api/v1/health", 200)
    assert logged("GET", "/api/v1/matches/active", 500)       # trouble always shows
    assert logged("POST", "/api/v1/matches/queue/join", 200)  # moves always show
    assert logged("GET", "/api/v1/matches/history", 200)
    assert logged("GET", "/api/v1/clips/match/0b6a1f9e-3c1d-4f7a-9a51-2f3c4d5e6f70", 200)
