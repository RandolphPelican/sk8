"""Slow down password guessing. Per server process, in memory: enough to stop a
script hammering one account, not a substitute for a real rate limiter."""
import time

from fastapi import HTTPException, Request

WINDOW_SECONDS = 15 * 60
MAX_FAILURES = 10
_failures: dict[tuple[str, str], list[float]] = {}


def _key(request: Request, username: str) -> tuple[str, str]:
    ip = request.headers.get("fly-client-ip") or (request.client.host if request.client else "")
    return ip, username.lower()


def check(request: Request, username: str) -> None:
    key = _key(request, username)
    recent = [t for t in _failures.get(key, []) if t > time.monotonic() - WINDOW_SECONDS]
    if recent:
        _failures[key] = recent
    else:
        _failures.pop(key, None)
    if len(recent) >= MAX_FAILURES:
        raise HTTPException(status_code=429, detail="Too many attempts. Wait 15 minutes.")


def failed(request: Request, username: str) -> None:
    if len(_failures) > 10_000:
        _failures.clear()
    _failures.setdefault(_key(request, username), []).append(time.monotonic())
