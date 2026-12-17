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

## Run it locally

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
.venv\Scripts\python -m uvicorn app.main:app --reload
```

macOS / Linux: the same, with `.venv/bin/python` and `cp`.

Before starting the server, edit `.env`: set `SECRET_KEY`. Video upload needs
the R2 values.

API docs: http://localhost:8000/api/docs (only when `DEBUG=True`).
Endpoint list: [docs/API_ENDPOINTS.md](docs/API_ENDPOINTS.md).

## The app

Needs Node 22.13 or newer.

```powershell
cd app
npm.cmd ci
copy .env.example .env
npm.cmd start
```

Set `EXPO_PUBLIC_API_URL` in `.env` to your PC's Wi-Fi address, and start the
server with `--host 0.0.0.0`. `npm.cmd run typecheck` and `npm.cmd test` check it.

## Tests

By default the tests use in-memory SQLite. GitHub Actions runs them against
Postgres with the real migration on every push, which is what counts: SQLite
hides Postgres problems.

## License

Not chosen yet; `LICENSE` is empty.
