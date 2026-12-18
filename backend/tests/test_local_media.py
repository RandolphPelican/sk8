"""Testing without a cloud account: videos are kept on this computer and the
phone uploads and plays them through signed links on this server."""
import time

import pytest

from app.core.config import Settings
from app.services import local_media
from tests.test_game_flow import make_match

pytestmark = pytest.mark.real_storage

VIDEO = bytes(range(256)) * 400  # 100 KB of not-really-mp4


async def film(client, match_id, headers, video=VIDEO):
    init = await client.post("/api/v1/clips/upload/init", json={
        "match_id": match_id, "duration_seconds": 3, "file_size_bytes": len(video),
    }, headers=headers)
    assert init.status_code == 200, init.text
    upload_url = init.json()["upload_url"]
    assert upload_url.startswith("/media/uploads/")  # the app adds the server address
    put = await client.put(upload_url, content=video, headers={"Content-Type": "video/mp4"})
    assert put.status_code == 200, put.text
    return init.json()["clip_id"], upload_url


async def test_take_goes_up_and_comes_back(client):
    match_id, setter, other, _ = await make_match(client, "local1", "local2")
    clip_id, _ = await film(client, match_id, setter)
    done = await client.post(f"/api/v1/clips/upload/complete/{clip_id}", json={"landed": True}, headers=setter)
    assert done.status_code == 200, done.text

    clips = (await client.get(f"/api/v1/clips/match/{match_id}", headers=other)).json()["clips"]
    video_url = clips[0]["video_url"]
    assert video_url.startswith(f"/media/clips/{clip_id}.mp4?")
    whole = await client.get(video_url)
    assert whole.status_code == 200 and whole.content == VIDEO
    assert whole.headers["accept-ranges"] == "bytes"

    # players read the end of a recording first, then seek
    tail = await client.get(video_url, headers={"Range": "bytes=-100"})
    assert tail.status_code == 206 and tail.content == VIDEO[-100:]
    assert tail.headers["content-range"] == f"bytes {len(VIDEO) - 100}-{len(VIDEO) - 1}/{len(VIDEO)}"
    middle = await client.get(video_url, headers={"Range": "bytes=1000-1999"})
    assert middle.status_code == 206 and middle.content == VIDEO[1000:2000]
    rest = await client.get(video_url, headers={"Range": "bytes=99000-"})
    assert rest.content == VIDEO[99000:]
    past_the_end = await client.get(video_url, headers={"Range": "bytes=999999-"})
    assert past_the_end.status_code == 416


async def test_no_upload_no_turn(client):
    match_id, setter, _, _ = await make_match(client, "lazy1", "lazy2")
    init = await client.post("/api/v1/clips/upload/init", json={
        "match_id": match_id, "duration_seconds": 3, "file_size_bytes": 10}, headers=setter)
    done = await client.post(f"/api/v1/clips/upload/complete/{init.json()['clip_id']}",
                             json={"landed": True}, headers=setter)
    assert done.status_code == 400 and "No video uploaded" in done.text


async def test_submitted_take_cannot_be_swapped(client):
    match_id, setter, other, _ = await make_match(client, "swap1", "swap2")
    clip_id, upload_url = await film(client, match_id, setter, video=b"BAIL" * 100)
    await client.post(f"/api/v1/clips/upload/complete/{clip_id}", json={"landed": True}, headers=setter)
    # the upload link still works for a few minutes, but only writes to uploads/
    await client.put(upload_url, content=b"MAKE" * 100)
    clips = (await client.get(f"/api/v1/clips/match/{match_id}", headers=other)).json()["clips"]
    assert (await client.get(clips[0]["video_url"])).content == b"BAIL" * 100


async def test_links_cannot_be_forged_or_reused_late(client, monkeypatch):
    match_id, setter, _, _ = await make_match(client, "forge1", "forge2")
    _, upload_url = await film(client, match_id, setter)
    path, query = upload_url.split("?")
    other_clip = "/media/uploads/00000000-0000-0000-0000-000000000000.mp4"
    assert (await client.put(f"{other_clip}?{query}", content=b"x")).status_code == 403
    assert (await client.put(path, content=b"x")).status_code == 403
    assert (await client.put(f"{path}?{query}x", content=b"x")).status_code == 403
    assert (await client.get(upload_url)).status_code in (403, 404, 405)  # uploads are never served
    assert (await client.put("/media/uploads/..%2F..%2Fsk8.db?" + query, content=b"x")).status_code == 404

    later = time.time() + 10 * 60
    monkeypatch.setattr(local_media.time, "time", lambda: later)
    assert (await client.put(upload_url, content=b"x")).status_code == 403


async def test_upload_size_is_capped(client, monkeypatch):
    match_id, setter, _, _ = await make_match(client, "big1", "big2")
    init = await client.post("/api/v1/clips/upload/init", json={
        "match_id": match_id, "duration_seconds": 3, "file_size_bytes": 10}, headers=setter)
    monkeypatch.setattr(local_media.settings, "MAX_CLIP_SIZE_MB", 0)  # the phone sends more than it said
    put = await client.put(init.json()["upload_url"], content=b"too big")
    assert put.status_code == 413
    assert not any(local_media.path("uploads").iterdir())  # nothing half-written left behind


async def test_deleting_an_account_deletes_its_videos(client):
    match_id, setter, _, _ = await make_match(client, "gone1", "gone2")
    clip_id, _ = await film(client, match_id, setter)
    await client.post(f"/api/v1/clips/upload/complete/{clip_id}", json={"landed": True}, headers=setter)
    assert local_media.size_of(f"clips/{clip_id}.mp4") == len(VIDEO)
    resp = await client.post("/api/v1/auth/delete-account", json={"password": "password123"}, headers=setter)
    assert resp.status_code == 200
    assert local_media.size_of(f"clips/{clip_id}.mp4") is None
    assert local_media.size_of(f"uploads/{clip_id}.mp4") is None


async def test_media_routes_are_off_with_cloud_storage(client, monkeypatch):
    match_id, setter, _, _ = await make_match(client, "cloud1", "cloud2")
    _, upload_url = await film(client, match_id, setter)
    monkeypatch.setattr(local_media.settings, "AWS_ACCESS_KEY_ID", "AKIA-something")
    assert (await client.put(upload_url, content=b"x")).status_code == 404


def test_production_refuses_local_storage():
    with pytest.raises(ValueError, match="storage keys"):
        Settings(ENVIRONMENT="production", DEBUG=False, SECRET_KEY="x" * 40,
                 CONTACT_EMAIL="ops@example.com", AWS_ACCESS_KEY_ID="")
    Settings(ENVIRONMENT="production", DEBUG=False, SECRET_KEY="x" * 40,
             CONTACT_EMAIL="ops@example.com", AWS_ACCESS_KEY_ID="key")
