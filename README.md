# SK8

> One take. No edits. No excuses.

A mobile game of SKATE: live matches, one-take video, honor system.
The v1 spec is [DESIGN_V1.md](DESIGN_V1.md).

## Where it stands

| Piece | State |
|---|---|
| Backend (FastAPI) | Built, not deployed |
| Mobile app (Expo) | Not started |
| Deployment (Fly.io Tokyo + Cloudflare R2) | Not started |
| Google Play | Not started |

### Known gaps in the backend

- A clip can be marked complete without any video being uploaded.
- A clip started on one turn can be submitted on a later turn.
- A clip can be submitted after the turn clock has run out.
- Two players joining the queue at the same instant can deadlock.
- Each server worker runs its own timeout sweep, so stats could be counted twice.
- Models declare timezone-aware timestamps; migration `001` creates naive ones.
  Settle this before the first deploy.
- No account deletion or terms acceptance yet (Google Play needs both).
- `SECRET_KEY` and `DEBUG` have unsafe defaults. Set both in production.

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

## Tests

By default the tests use in-memory SQLite. GitHub Actions runs them against
Postgres with the real migration on every push, which is what counts: SQLite
hides Postgres problems.

## License

Not chosen yet; `LICENSE` is empty.
