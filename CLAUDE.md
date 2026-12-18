# SK8

`DESIGN_V1.md` is the spec. Anything in its "Later pile" does not get built.

Layout: `backend/` (FastAPI), `app/` (Expo SDK 58, TypeScript), `docs/DEPLOY.md`.
`dev.cmd` (runs `scripts/dev.py`) starts server, sk8bot and Metro for phone testing on Windows.

## App commands (run from `app/`)

- `npm ci`, `npm run typecheck`, `npm test`
- Add packages with `npx expo install <name>` so versions match the SDK.
- Every user-facing string goes in `src/lib/strings.ts`, in both English and Japanese
  (push notification text: `backend/app/services/push_service.py`, same rule).
- `npm start` opens the app in Expo Go. Don't add `expo-dev-client` unless you switch to development builds.

## Backend commands (run from `backend/`)

- Setup: `uv venv --python 3.11 && uv pip install -r requirements.txt`
- Tests: `.venv/bin/python -m pytest -q` (Windows: `.venv\Scripts\python`)
- New migration: `python -m alembic revision --autogenerate -m "..."`, then read it before committing
- Practice opponent for one-phone testing: `python -m app.bot` (local test server only)

## Rules

- Python 3.11. Production database is Postgres; CI is the check that matters.
- Schema changes need an Alembic migration. Never edit `001` once deployed.
- Times are timezone-aware: `utcnow()` and `UTCDateTime` from `app/core/clock.py`.
- Lock a match (`GameService.lock_match`) before changing it.
- Enum columns use `native_enum=False` (the migrations create VARCHAR).
- Work on a branch, small commits. Don't push to `main`.
- Never commit secrets or `.env`.
- No storage keys in `backend/.env` = videos kept in `backend/local_media/` (testing only; production refuses to start that way).
