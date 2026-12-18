"""A practice opponent, so one phone can play a whole game. Test server only.

    python -m app.bot          waits in the SK8 queue
    python -m app.bot skate    waits in the SKATE queue

Run it next to the server (from backend/, in its own window; dev.cmd does
this for you). It plays as "sk8bot": sits in the live queue, takes any open
game you leave, and answers every turn within seconds with a short practice
clip. It lands most of its tricks and is honest about the rest. If the server
isn't up yet, it waits for it. Ctrl+C stops it.
"""
import hashlib
import hmac
import random
import sys
import time
from pathlib import Path

import httpx

from app.core.config import settings

SERVER = "http://127.0.0.1:8000"
NAME = "sk8bot"
CLIP_FILE = Path(__file__).resolve().parent.parent / "dev" / "bot_clip.mp4"
TRICKS = ["kickflip", "heelflip", "tre flip", "hardflip", "varial kickflip",
          "backside 180", "pop shove-it", "nollie flip", "fakie bigspin"]
LANDS_SET, LANDS_ATTEMPT = 0.65, 0.55


def log(message: str) -> None:
    print(f"{time.strftime('%H:%M:%S')}  {message}", flush=True)


def bot_password() -> str:
    """The same on every run, and only someone with the server's SECRET_KEY can work it out."""
    return hmac.new(settings.SECRET_KEY.encode(), b"sk8bot", hashlib.sha256).hexdigest()[:24]


def sign_in(api: httpx.Client) -> str:
    login = {"username": NAME, "password": bot_password()}
    response = api.post("/api/v1/auth/login", json=login)
    if response.status_code == 401:
        response = api.post("/api/v1/auth/register", json={
            **login, "email": "sk8bot@example.com", "stance": "goofy", "accept_terms": True})
        if response.status_code == 400:
            sys.exit(f"{NAME} exists with another password (did SECRET_KEY change?). Free the name with\n"
                     f"    python -m app.admin delete-account {NAME}")
    response.raise_for_status()
    api.headers["Authorization"] = f"Bearer {response.json()['access_token']}"
    return api.get("/api/v1/auth/me").json()["id"]


def take_turn(api: httpx.Client, match: dict, me: str, clip: bytes) -> None:
    setting = match["current_set_clip_id"] is None
    rival = match["player2_username"] if match["player1_id"] == me else match["player1_username"]
    trick = random.choice(TRICKS) if setting else None
    landed = random.random() < (LANDS_SET if setting else LANDS_ATTEMPT)

    started = api.post("/api/v1/clips/upload/init", json={
        "match_id": match["id"], "duration_seconds": 3, "file_size_bytes": len(clip), "trick_name": trick})
    started.raise_for_status()
    url = started.json()["upload_url"]
    httpx.put(url if url.startswith("http") else SERVER + url, content=clip,
              headers={"Content-Type": "video/mp4"}, timeout=30, trust_env=False).raise_for_status()
    done = api.post(f"/api/v1/clips/upload/complete/{started.json()['clip_id']}",
                    json={"landed": landed, "trick_name": trick})
    done.raise_for_status()

    if setting:
        log(f"vs {rival}: set a {trick}, {'landed it. Your turn.' if landed else 'bailed. You set.'}")
    else:
        log(f"vs {rival}: tried your trick, {'landed it.' if landed else 'bailed and took a letter.'}")
    after = done.json()
    if after["status"] == "completed":
        log(f"vs {rival}: game over, {'sk8bot wins' if after['winner_id'] == me else f'{rival} wins'}.")


def step(api: httpx.Client, me: str, letters: int, clip: bytes) -> None:
    queue = api.get("/api/v1/matches/queue/status").json()  # also keeps the bot's place in line
    if not queue["in_queue"] and not queue["match_id"]:
        queue = api.post("/api/v1/matches/queue/join", json={"target_letters": letters}).json()
    if queue["match_id"]:
        log("matched from the queue")

    for game in api.get("/api/v1/matches/open/list").json()["games"]:
        if api.post(f"/api/v1/matches/open/{game['id']}/join").status_code == 200:
            log(f"took {game['player1_username']}'s open game")

    for match in api.get("/api/v1/matches/active").json()["matches"]:
        if match["status"] == "active" and match["current_turn_user_id"] == me:
            try:
                take_turn(api, match, me, clip)
            except httpx.HTTPStatusError as e:
                log(f"turn refused: {e.response.status_code} {e.response.text[:120]}")


def wait_for_server(api: httpx.Client) -> str:
    waiting = False
    while True:
        try:
            return sign_in(api)
        except httpx.TransportError:
            if not waiting:
                log(f"waiting for the server at {SERVER} (start it in another window)")
                waiting = True
            time.sleep(2)


def main(args: list[str]) -> None:
    if settings.ENVIRONMENT == "production":
        sys.exit("The practice bot is for a test server.")
    letters = 5 if args[:1] == ["skate"] else 3
    clip = CLIP_FILE.read_bytes()
    # trust_env=False: talk to this computer directly, never through a proxy
    with httpx.Client(base_url=SERVER, timeout=15, trust_env=False) as api:
        try:
            me = wait_for_server(api)
            log(f"{NAME} is waiting in the {'SKATE' if letters == 5 else 'SK8'} queue. Ctrl+C stops it.")
            while True:
                try:
                    step(api, me, letters, clip)
                except httpx.HTTPError as e:
                    log(f"server trouble ({e.__class__.__name__}), retrying")
                time.sleep(2)
        except KeyboardInterrupt:
            try:
                api.post("/api/v1/matches/queue/leave")
            except httpx.HTTPError:
                pass  # the server is gone too
            log("stopped")


if __name__ == "__main__":
    main(sys.argv[1:])
