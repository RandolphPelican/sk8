"""The ways to cheat or break a match, each one tried and refused."""
import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import select, func

from app.core.clock import utcnow
from app.models.clip import Clip
from app.models.match import Match
from app.services.game_service import GameService
from tests.conftest import TEST_DATABASE_URL, TestSessionLocal, register_user
from tests.test_game_flow import make_match

pytestmark = pytest.mark.asyncio
needs_postgres = pytest.mark.skipif(not TEST_DATABASE_URL, reason="needs real row locks")


async def init(client, match_id, headers):
    resp = await client.post("/api/v1/clips/upload/init", json={
        "match_id": match_id, "duration_seconds": 14, "file_size_bytes": 1000,
    }, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["clip_id"]


async def complete(client, clip_id, headers, landed=True):
    return await client.post(f"/api/v1/clips/upload/complete/{clip_id}",
                             json={"landed": landed}, headers=headers)


async def set_last_activity(match_id, when):
    async with TestSessionLocal() as db:
        match = await db.get(Match, match_id)
        match.last_activity = when
        await db.commit()


async def me(client, headers):
    return (await client.get("/api/v1/auth/me", headers=headers)).json()


async def test_no_video_no_turn(client, uploaded_video):
    match_id, setter, _, setter_id = await make_match(client, "nov1", "nov2")
    clip_id = await init(client, match_id, setter)

    uploaded_video.return_value = None
    assert (await complete(client, clip_id, setter)).status_code == 400
    match = (await client.get(f"/api/v1/matches/{match_id}", headers=setter)).json()
    assert match["current_turn_user_id"] == setter_id

    uploaded_video.return_value = 1234  # upload retried and arrived
    assert (await complete(client, clip_id, setter)).status_code == 200


async def test_oversized_upload_rejected(client, uploaded_video):
    match_id, setter, _, _ = await make_match(client, "big1", "big2")
    clip_id = await init(client, match_id, setter)
    uploaded_video.return_value = 500 * 1024 * 1024  # declared 1000 bytes, sent 500MB
    assert (await complete(client, clip_id, setter)).status_code == 400


async def test_one_clip_per_turn(client):
    match_id, setter, _, _ = await make_match(client, "one1", "one2")
    assert await init(client, match_id, setter) == await init(client, match_id, setter)
    async with TestSessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Clip)) == 1


async def test_clip_from_earlier_turn_rejected(client):
    match_id, setter, _, _ = await make_match(client, "old1", "old2")
    clip_id = await init(client, match_id, setter)
    await set_last_activity(match_id, utcnow() + timedelta(seconds=1))  # a newer turn began
    resp = await complete(client, clip_id, setter)
    assert resp.status_code == 400 and "earlier turn" in resp.json()["detail"]


async def test_hard_clock(client):
    match_id, setter, opponent, _ = await make_match(client, "late1", "late2")
    clip_id = await init(client, match_id, setter)
    await set_last_activity(match_id, utcnow() - timedelta(minutes=30))

    resp = await complete(client, clip_id, setter)
    assert resp.status_code == 400 and "Time's up" in resp.json()["detail"]
    match = (await client.get(f"/api/v1/matches/{match_id}", headers=opponent)).json()
    assert match["status"] == "completed"
    assert match["winner_id"] == (await me(client, opponent))["id"]
    assert (await me(client, opponent))["wins"] == 1
    assert (await me(client, setter))["losses"] == 1


async def test_timestamps_carry_a_timezone(client):
    """The app's countdown is wrong by hours if these arrive without one."""
    match_id, setter, _, _ = await make_match(client, "tz1", "tz2")
    match = (await client.get(f"/api/v1/matches/{match_id}", headers=setter)).json()
    for field in ("created_at", "started_at", "last_activity"):
        assert match[field].endswith(("Z", "+00:00")), (field, match[field])


@needs_postgres
async def test_simultaneous_joins_make_one_match(client):
    for i in range(15):
        a = await register_user(client, f"joina{i}")
        b = await register_user(client, f"joinb{i}")
        responses = await asyncio.gather(*[
            client.post("/api/v1/matches/queue/join", json={"target_letters": 3}, headers=h)
            for h in (a, b)
        ])
        assert [r.status_code for r in responses] == [200, 200]
        async with TestSessionLocal() as db:
            ids = [(await me(client, h))["id"] for h in (a, b)]
            count = await db.scalar(select(func.count()).select_from(Match).where(
                Match.player1_id.in_(ids)))
        assert count == 1


async def test_timeout_counted_once(client):
    """Two server workers each sweep: both load the match as active, then both
    try to forfeit it. Only one may record the result."""
    match_id, setter, opponent, _ = await make_match(client, "race1", "race2")
    await set_last_activity(match_id, utcnow() - timedelta(minutes=30))

    async with TestSessionLocal() as worker_a, TestSessionLocal() as worker_b:
        seen_by_a = await worker_a.get(Match, match_id)
        seen_by_b = await worker_b.get(Match, match_id)
        assert await GameService.expire_if_timed_out(worker_a, seen_by_a) is True
        assert await GameService.expire_if_timed_out(worker_b, seen_by_b) is False

    assert (await me(client, opponent))["wins"] == 1
    assert (await me(client, setter))["losses"] == 1


@needs_postgres
async def test_double_tap_submits_once(client):
    match_id, setter, _, _ = await make_match(client, "tap1", "tap2")
    clip_id = await init(client, match_id, setter)
    responses = await asyncio.gather(*[complete(client, clip_id, setter) for _ in range(4)])
    assert sorted(r.status_code for r in responses).count(200) == 1
    assert all(r.status_code < 500 for r in responses)
