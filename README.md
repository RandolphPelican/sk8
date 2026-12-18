# SK8

> One take. No edits. No excuses.

A mobile game of SKATE: live matches, one-take video, honor system.
The v1 spec is [DESIGN_V1.md](DESIGN_V1.md).

## Where it stands

| Piece | State |
|---|---|
| Backend (FastAPI), `backend/` | Built and tested, not deployed |
| Mobile app (Expo, Android first), `app/` | Built; **not yet run on a real phone** |
| Deployment (Fly.io Tokyo + Cloudflare R2) | Configured, not done: [docs/DEPLOY.md](docs/DEPLOY.md) |
| Google Play | Not registered: [docs/DEPLOY.md](docs/DEPLOY.md) |

### Known gaps

- Camera, sound, upload, autoplay and push are untested on a device.
- No password reset and no email verification. A player who forgot their password
  emails you; `python -m app.admin delete-account` handles deletion requests.
- Nothing screens a video before the opponent sees it; moderation is report and block.
- The login rate limit is counted per server process.
- Terms, privacy text and the Japanese strings are drafts that need review.

## Test on your phone (Windows)

Needs [uv](https://docs.astral.sh/uv/), Node 22.13 or newer, and Expo Go on an
Android phone on the same Wi-Fi as the PC. From the repo folder:

```powershell
.\dev.cmd
```

It installs anything new since your last `git pull`, updates the local database,
points the app at this PC's Wi-Fi address, checks Windows Firewall will let the
phone in (and offers to fix it), opens the server and sk8bot in their own
windows, and shows a QR code to scan with Expo Go. Ctrl+C stops everything.
`.\dev.cmd nobot` skips the practice bot.

No cloud account needed: videos are kept in `backend/local_media/`.

## Run it by hand

Needs [uv](https://docs.astral.sh/uv/) and Python 3.11 (the pinned packages do
not install on 3.13).

Windows (PowerShell):

```powershell
cd backend
uv venv --python 3.11
uv pip install -r requirements.txt
.venv\Scripts\python -m pytest -q
copy .env.example .env
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

macOS / Linux: the same, with `.venv/bin/python` and `cp`.

With the storage keys in `.env` left empty, videos are kept in
`backend/local_media/` on your computer, so you can play whole games on a phone
with no cloud account. `--host 0.0.0.0` lets the phone reach the server.

No second phone? In another window, from `backend/`:

```powershell
.venv\Scripts\python -m app.bot
```

That starts **sk8bot**, a practice opponent: it waits in the SK8 queue (`app.bot
skate` for SKATE), takes any open game you leave, and plays every turn with a
short practice clip. Test servers only.

API docs: http://localhost:8000/api/docs (only when `DEBUG=True`).
Endpoint list: [docs/API_ENDPOINTS.md](docs/API_ENDPOINTS.md).

## The app

Needs Node 22.13 or newer.

```powershell
cd app
npm.cmd ci
$ip = (Get-NetIPConfiguration | Where-Object IPv4DefaultGateway).IPv4Address.IPAddress | Select-Object -First 1
"EXPO_PUBLIC_API_URL=http://${ip}:8000" | Set-Content .env
$env:REACT_NATIVE_PACKAGER_HOSTNAME = $ip
npm.cmd start
```

That points the app at the server on your PC, then shows a QR code: scan it
with Expo Go on a phone on the same Wi-Fi. `npm.cmd run typecheck` and
`npm.cmd test` check the code.

## Tests

By default the tests use in-memory SQLite. GitHub Actions runs them against
Postgres with the real migration on every push, which is what counts: SQLite
hides Postgres problems.

## License

Not chosen yet; `LICENSE` is empty.
