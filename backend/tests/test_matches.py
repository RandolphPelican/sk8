"""Live queue matchmaking + open games."""
import pytest
from tests.conftest import register_user

pytestmark = pytest.mark.asyncio


async def test_queue_pairs_two_players(client):
    tony = await register_user(client, "tony")
    rodney = await register_user(client, "rodney", stance="goofy")

    # Tony joins — empty queue, he waits
    resp = await client.post("/api/v1/matches/queue/join", json={"target_letters": 5}, headers=tony)
    assert resp.status_code == 200
    assert resp.json()["in_queue"] is True

    # Rodney joins — instant match
    resp = await client.post("/api/v1/matches/queue/join", json={"target_letters": 5}, headers=rodney)
    assert resp.status_code == 200
    data = resp.json()
    assert data["in_queue"] is False
    assert data["match_id"]

    # Tony's next poll picks up the match
    resp = await client.get("/api/v1/matches/queue/status", headers=tony)
    assert resp.json()["match_id"] == data["match_id"]

    # Match is active, someone won the coin flip
    resp = await client.get(f"/api/v1/matches/{data['match_id']}", headers=tony)
    match = resp.json()
    assert match["status"] == "active"
    assert match["target_letters"] == 5
    assert match["current_turn_user_id"] in [match["player1_id"], match["player2_id"]]


async def test_queue_respects_game_length_preference(client):
    a = await register_user(client, "shortgame")
    b = await register_user(client, "longgame")
    await client.post("/api/v1/matches/queue/join", json={"target_letters": 3}, headers=a)
    resp = await client.post("/api/v1/matches/queue/join", json={"target_letters": 5}, headers=b)
    # Different game lengths don't pair
    assert resp.json()["in_queue"] is True


async def test_queue_leave(client):
    a = await register_user(client, "quitter")
    await client.post("/api/v1/matches/queue/join", json={"target_letters": 5}, headers=a)
    resp = await client.post("/api/v1/matches/queue/leave", headers=a)
    assert resp.json()["in_queue"] is False
    resp = await client.get("/api/v1/matches/queue/status", headers=a)
    assert resp.json()["in_queue"] is False


async def test_blocked_players_never_match(client):
    a = await register_user(client, "blocker")
    b = await register_user(client, "blocked")

    # a blocks b
    resp = await client.get("/api/v1/auth/me", headers=b)
    b_id = resp.json()["id"]
    await client.post(f"/api/v1/moderation/block/{b_id}", headers=a)

    await client.post("/api/v1/matches/queue/join", json={"target_letters": 5}, headers=a)
    resp = await client.post("/api/v1/matches/queue/join", json={"target_letters": 5}, headers=b)
    assert resp.json()["in_queue"] is True  # no match despite both queued


async def test_open_game_create_and_join(client):
    a = await register_user(client, "opener")
    b = await register_user(client, "joiner")

    resp = await client.post("/api/v1/matches/open/create", json={"target_letters": 3}, headers=a)
    assert resp.status_code == 200
    game_id = resp.json()["id"]

    resp = await client.get("/api/v1/matches/open/list", headers=b)
    assert any(g["id"] == game_id for g in resp.json()["games"])

    resp = await client.post(f"/api/v1/matches/open/{game_id}/join", headers=b)
    assert resp.status_code == 200
    assert resp.json()["status"] == "active"
    assert resp.json()["mode"] == "long"

    # Can't join a taken game
    c = await register_user(client, "toolate")
    resp = await client.post(f"/api/v1/matches/open/{game_id}/join", headers=c)
    assert resp.status_code == 404
