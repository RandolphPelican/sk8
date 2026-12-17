"""Full honor-system game flow: sets, attempts, letters, winning."""
import pytest
from unittest.mock import patch, AsyncMock
from tests.conftest import register_user

pytestmark = pytest.mark.asyncio

FAKE_UPLOAD_URL = "https://fake-storage/upload"


async def make_match(client, name_a, name_b, target_letters=3):
    a = await register_user(client, name_a)
    b = await register_user(client, name_b)
    await client.post("/api/v1/matches/queue/join", json={"target_letters": target_letters}, headers=a)
    resp = await client.post("/api/v1/matches/queue/join", json={"target_letters": target_letters}, headers=b)
    match_id = resp.json()["match_id"]
    resp = await client.get(f"/api/v1/matches/{match_id}", headers=a)
    match = resp.json()

    # Figure out whose headers map to whose turn
    resp_a = await client.get("/api/v1/auth/me", headers=a)
    a_id = resp_a.json()["id"]
    if match["current_turn_user_id"] == a_id:
        return match_id, a, b, a_id
    return match_id, b, a, match["current_turn_user_id"]


async def send_clip(client, match_id, headers, landed: bool, trick="kickflip"):
    with patch("app.api.v1.clips.StorageService.generate_upload_url", new=AsyncMock(return_value=FAKE_UPLOAD_URL)), \
         patch("app.api.v1.clips.StorageService.get_clip_url", new=AsyncMock(return_value="https://fake-storage/clip.mp4")):
        resp = await client.post("/api/v1/clips/upload/init", json={
            "match_id": match_id,
            "duration_seconds": 14.5,
            "file_size_bytes": 5_000_000,
            "trick_name": trick,
        }, headers=headers)
        assert resp.status_code == 200, resp.text
        clip_id = resp.json()["clip_id"]
        resp = await client.post(f"/api/v1/clips/upload/complete/{clip_id}", json={"landed": landed}, headers=headers)
        assert resp.status_code == 200, resp.text
        return resp.json()


async def test_set_landed_passes_turn_to_attempter(client):
    match_id, setter, opponent, setter_id = await make_match(client, "set1", "opp1")
    match = await send_clip(client, match_id, setter, landed=True)
    assert match["current_set_clip_id"] is not None    # trick on the table
    assert match["current_turn_user_id"] != setter_id  # opponent must attempt


async def test_set_failed_passes_offense_no_letter(client):
    match_id, setter, opponent, setter_id = await make_match(client, "set2", "opp2")
    match = await send_clip(client, match_id, setter, landed=False)
    assert match["current_set_clip_id"] is None        # nothing on the table
    assert match["current_turn_user_id"] != setter_id  # opponent sets now
    assert match["player1_letters"] == 0 and match["player2_letters"] == 0


async def test_failed_attempt_gives_honor_letter(client):
    match_id, setter, attempter, setter_id = await make_match(client, "set3", "opp3")
    await send_clip(client, match_id, setter, landed=True)
    match = await send_clip(client, match_id, attempter, landed=False)
    assert match["player1_letters"] + match["player2_letters"] == 1
    assert match["current_turn_user_id"] == setter_id  # setter keeps offense
    assert match["current_set_clip_id"] is None


async def test_landed_attempt_takes_offense(client):
    match_id, setter, attempter, setter_id = await make_match(client, "set4", "opp4")
    await send_clip(client, match_id, setter, landed=True)
    match = await send_clip(client, match_id, attempter, landed=True)
    assert match["player1_letters"] + match["player2_letters"] == 0
    assert match["current_turn_user_id"] != setter_id  # attempter sets next
    assert match["current_set_clip_id"] is None


async def test_full_sk8_game_to_completion(client):
    """3-letter game: setter lands three sets, attempter fails all three -> S-K-8, game over."""
    match_id, setter, attempter, setter_id = await make_match(client, "set5", "opp5", target_letters=3)
    for i in range(3):
        await send_clip(client, match_id, setter, landed=True, trick=f"trick{i}")
        match = await send_clip(client, match_id, attempter, landed=False)
    assert match["status"] == "completed"
    assert match["winner_id"] == setter_id
    assert max(match["player1_letters"], match["player2_letters"]) == 3

    # Stats updated
    resp = await client.get("/api/v1/auth/me", headers=setter)
    assert resp.json()["wins"] == 1
    resp = await client.get("/api/v1/auth/me", headers=attempter)
    assert resp.json()["losses"] == 1

    # Can't submit to a completed match
    resp = await client.post("/api/v1/clips/upload/init", json={
        "match_id": match_id, "duration_seconds": 10, "file_size_bytes": 1000,
    }, headers=setter)
    assert resp.status_code == 400


async def test_cannot_submit_out_of_turn(client):
    match_id, setter, opponent, _ = await make_match(client, "set6", "opp6")
    resp = await client.post("/api/v1/clips/upload/init", json={
        "match_id": match_id, "duration_seconds": 10, "file_size_bytes": 1000,
    }, headers=opponent)
    assert resp.status_code == 403


async def test_clip_too_long_rejected(client):
    match_id, setter, _, _ = await make_match(client, "set7", "opp7")
    resp = await client.post("/api/v1/clips/upload/init", json={
        "match_id": match_id, "duration_seconds": 45, "file_size_bytes": 1000,
    }, headers=setter)
    assert resp.status_code == 400


async def test_forfeit(client):
    match_id, setter, opponent, setter_id = await make_match(client, "set8", "opp8")
    resp = await client.post(f"/api/v1/matches/{match_id}/forfeit", headers=setter)
    match = resp.json()
    assert match["status"] == "completed"
    assert match["winner_id"] != setter_id


async def test_highlights(client):
    match_id, setter, _, setter_id = await make_match(client, "set9", "opp9")
    await send_clip(client, match_id, setter, landed=True)

    resp = await client.get(f"/api/v1/clips/match/{match_id}", headers=setter)
    clip_id = resp.json()["clips"][0]["id"]

    resp = await client.post(f"/api/v1/clips/{clip_id}/highlight", headers=setter)
    assert resp.json()["is_highlight"] is True

    # the setter is picked by coin flip, so ask who it was
    username = (await client.get("/api/v1/auth/me", headers=setter)).json()["username"]
    resp = await client.get(f"/api/v1/users/{username}/highlights", headers=setter)
    assert resp.json()["total"] == 1


async def test_report_and_block(client):
    a = await register_user(client, "reporter1")
    b = await register_user(client, "sketchy1")
    resp = await client.get("/api/v1/auth/me", headers=b)
    b_id = resp.json()["id"]

    resp = await client.post("/api/v1/moderation/report", json={
        "reported_user_id": b_id, "reason": "inappropriate clip content"
    }, headers=a)
    assert resp.status_code == 201

    resp = await client.post(f"/api/v1/moderation/block/{b_id}", headers=a)
    assert resp.status_code == 201
    resp = await client.get("/api/v1/moderation/blocks", headers=a)
    assert resp.json()["total"] == 1

    # Blocked user's profile is invisible
    resp = await client.get("/api/v1/users/sketchy1", headers=a)
    assert resp.status_code == 404


async def test_config_endpoint(client):
    a = await register_user(client, "confuser")
    resp = await client.get("/api/v1/config")
    data = resp.json()
    assert data["camera_setup_seconds"] == 10
    assert data["camera_record_seconds"] == 15
    assert data["game_lengths"] == [3, 5]
