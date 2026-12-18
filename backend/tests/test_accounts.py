"""Account rules Google Play asks for, plus moderation and the swap-proof upload."""
import pytest
from sqlalchemy import select

from app import admin
from app.core import throttle
from app.core.config import Settings
from app.models.clip import Clip
from app.models.user import User
from app.services import push_service
from app.services.storage_service import StorageService
from tests.conftest import TestSessionLocal, register_user
from tests.test_game_flow import make_match
from tests.test_integrity import complete, init


async def new_match(client):
    mid, setter, other, _ = await make_match(client, "alice", "bobby")
    return mid, setter, other


async def match_of(client, headers, mid):
    return (await client.get(f"/api/v1/matches/{mid}", headers=headers)).json()


async def upload(client, headers, mid):
    return await init(client, mid, headers)


@pytest.fixture(autouse=True)
def clear_throttle():
    throttle._failures.clear()


async def test_register_requires_terms(client):
    resp = await client.post("/api/v1/auth/register", json={
        "username": "noterms", "email": "n@test.com", "password": "password123", "stance": "goofy"})
    assert resp.status_code == 400


@pytest.mark.parametrize("name", ["a b", "a/b", "deleted_abc", "x" * 21])
async def test_bad_usernames(client, name):
    resp = await client.post("/api/v1/auth/register", json={
        "username": name, "email": "n@test.com", "password": "password123",
        "stance": "goofy", "accept_terms": True})
    assert resp.status_code == 422


async def test_japanese_username_ok(client):
    await register_user(client, "すけーたー")


async def test_delete_account(client):
    mid, setter, other = await new_match(client)
    clip = await upload(client, setter, mid)
    assert (await complete(client, clip, setter)).status_code == 200

    wrong = await client.post("/api/v1/auth/delete-account", json={"password": "nope"}, headers=setter)
    assert wrong.status_code == 400
    me = (await client.get("/api/v1/auth/me", headers=setter)).json()
    resp = await client.post("/api/v1/auth/delete-account", json={"password": "password123"}, headers=setter)
    assert resp.status_code == 200, resp.text

    StorageService.delete_clip.assert_awaited_with(clip)
    assert (await client.get("/api/v1/auth/me", headers=setter)).status_code == 403
    login = await client.post("/api/v1/auth/login", json={"username": me["username"], "password": "password123"})
    assert login.status_code == 401
    match = await match_of(client, other, mid)
    assert match["status"] == "completed"
    assert match["current_set_clip_id"] is None
    assert me["username"] not in (match["player1_username"], match["player2_username"])
    async with TestSessionLocal() as db:
        assert (await db.execute(select(Clip))).scalars().all() == []
        gone = await db.get(User, me["id"])
        assert gone.email.endswith("@deleted.invalid") and gone.hashed_password == ""
    # the name and email are free again
    await register_user(client, me["username"])


async def test_delete_account_web_page(client):
    await register_user(client, "webuser")
    assert "cannot be undone" in (await client.get("/delete-account")).text
    bad = await client.post("/delete-account", data={"username": "webuser", "password": "wrong"})
    assert "Wrong username" in bad.text
    good = await client.post("/delete-account", data={"username": "webuser", "password": "password123"})
    assert "have been deleted" in good.text
    assert (await client.get("/terms")).status_code == 200
    assert (await client.get("/privacy")).status_code == 200


async def test_login_throttle(client):
    await register_user(client, "target")
    for _ in range(throttle.MAX_FAILURES):
        r = await client.post("/api/v1/auth/login", json={"username": "target", "password": "guess"})
        assert r.status_code == 401
    r = await client.post("/api/v1/auth/login", json={"username": "target", "password": "password123"})
    assert r.status_code == 429


async def test_block_ends_match_without_a_result(client):
    mid, setter, other = await new_match(client)
    other_id = (await client.get("/api/v1/auth/me", headers=other)).json()["id"]
    assert (await client.post(f"/api/v1/moderation/block/{other_id}", headers=setter)).status_code == 201
    match = await match_of(client, setter, mid)
    assert match["status"] == "abandoned" and match["winner_id"] is None


async def test_takedown_and_ban(client):
    mid, setter, other = await new_match(client)
    clip = await upload(client, setter, mid)
    await complete(client, clip, setter)
    setter_me = (await client.get("/api/v1/auth/me", headers=setter)).json()
    report = await client.post("/api/v1/moderation/report", headers=other, json={
        "reported_user_id": setter_me["id"], "clip_id": clip, "reason": "not ok"})
    assert report.status_code == 201

    async with TestSessionLocal() as db:
        assert "not ok" in await admin.reports(db)
        assert await admin.remove_clip(db, clip) == "Clip removed."
    listed = (await client.get(f"/api/v1/clips/match/{mid}", headers=other)).json()
    assert listed["total"] == 0
    assert (await match_of(client, other, mid))["current_set_clip_id"] is None

    async with TestSessionLocal() as db:
        await admin.set_banned(db, setter_me["username"], True)
    assert (await client.get("/api/v1/auth/me", headers=setter)).status_code == 403
    assert (await match_of(client, other, mid))["status"] == "completed"


async def test_turn_countdown_comes_from_the_server(client):
    mid, setter, _ = await new_match(client)
    left = (await match_of(client, setter, mid))["turn_seconds_left"]
    assert 170 <= left <= 180


async def test_trick_name_can_arrive_with_the_declaration(client):
    mid, setter, other = await new_match(client)
    clip = await upload(client, setter, mid)
    resp = await client.post(f"/api/v1/clips/upload/complete/{clip}",
                             json={"landed": True, "trick_name": "nollie heel"}, headers=setter)
    assert resp.status_code == 200
    listed = (await client.get(f"/api/v1/clips/match/{mid}", headers=other)).json()
    assert listed["clips"][0]["trick_name"] == "nollie heel"


def test_production_refuses_unsafe_settings():
    good = dict(ENVIRONMENT="production", DEBUG=False, SECRET_KEY="k" * 48, CONTACT_EMAIL="a@b.co",
                AWS_ACCESS_KEY_ID="key")
    Settings(**good)
    # no storage keys = videos on the server's own disk, which every deploy wipes
    for bad in ({"SECRET_KEY": "change-me"}, {"DEBUG": True}, {"CONTACT_EMAIL": ""}, {"AWS_ACCESS_KEY_ID": ""}):
        with pytest.raises(ValueError):
            Settings(**{**good, **bad})


def test_host_database_urls_are_converted():
    url = Settings(DATABASE_URL="postgres://u:p@host:5432/db?sslmode=disable").DATABASE_URL
    assert url == "postgresql+asyncpg://u:p@host:5432/db?ssl=disable"


async def test_push_token_follows_the_phone(client):
    """Two accounts on one phone: notifications go to whoever signed in last,
    and stop when they log out."""
    a = await register_user(client, "phoneowner")
    b = await register_user(client, "borrower")
    token = "ExponentPushToken[same-phone]"
    assert (await client.post("/api/v1/users/push-token", headers=a,
                              json={"expo_push_token": token, "language": "ja"})).status_code == 204
    await client.post("/api/v1/users/push-token", headers=b, json={"expo_push_token": token})
    async with TestSessionLocal() as db:
        users = {u.username: u for u in (await db.execute(select(User))).scalars()}
    assert users["phoneowner"].expo_push_token is None
    assert users["phoneowner"].language == "ja"
    assert users["borrower"].expo_push_token == token

    assert (await client.delete("/api/v1/users/push-token", headers=b)).status_code == 204
    async with TestSessionLocal() as db:
        assert (await db.scalar(select(User).where(User.username == "borrower"))).expo_push_token is None


async def test_push_speaks_the_players_language(monkeypatch):
    sent = []

    async def capture(message):
        sent.append(message)
    monkeypatch.setattr(push_service, "_post", capture)
    player = User(expo_push_token="ExponentPushToken[x]", language="ja")
    push_service.PushService.your_turn(player, "tony", "match-1")
    push_service.PushService.your_turn(User(expo_push_token=None), "tony", "match-1")  # no phone: nothing
    await push_service.PushService.finish()
    assert len(sent) == 1
    assert sent[0]["body"] == "tonyがクリップを送りました。滑ろう。"
    assert sent[0]["data"] == {"match_id": "match-1"}


async def test_operator_can_delete_an_account_on_request(client):
    await register_user(client, "forgetful")
    async with TestSessionLocal() as db:
        assert await admin.delete_account(db, "FORGETFUL") == "FORGETFUL deleted."
        assert await admin.delete_account(db, "forgetful") == "No such user."
    login = await client.post("/api/v1/auth/login", json={"username": "forgetful", "password": "password123"})
    assert login.status_code == 401


async def test_delete_page_shrugs_off_junk(client):
    await register_user(client, "webuser2")
    huge = await client.post("/delete-account", content=b"username=" + b"x" * 100_000,
                             headers={"content-type": "application/x-www-form-urlencoded"})
    assert huge.status_code == 200 and "Enter your username" in huge.text
    wrong_type = await client.post("/delete-account", json={"username": "webuser2", "password": "password123"})
    assert "Enter your username" in wrong_type.text
    gone = await client.post("/delete-account", data={"username": "WebUser2", "password": "password123"})
    assert "have been deleted" in gone.text
