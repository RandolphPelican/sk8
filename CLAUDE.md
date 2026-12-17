# SK8

`DESIGN_V1.md` is the spec. Anything in its "Later pile" does not get built.

## Commands (run from `backend/`)

- Setup: `uv venv --python 3.11 && uv pip install -r requirements.txt`
- Tests: `.venv/bin/python -m pytest -q` (Windows: `.venv\Scripts\python`)
- New migration: `python -m alembic revision --autogenerate -m "..."`, then read it before committing

## Rules

- Python 3.11. Production database is Postgres; CI is the check that matters.
- Schema changes need an Alembic migration. Never edit `001` once deployed.
- Times are timezone-aware: `utcnow()` and `UTCDateTime` from `app/core/clock.py`.
- Lock a match (`GameService.lock_match`) before changing it.
- Enum columns use `native_enum=False` (the migrations create VARCHAR).
- Work on a branch, small commits. Don't push to `main`.
- Never commit secrets or `.env`.
