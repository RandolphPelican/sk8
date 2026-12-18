"""Video storage on this computer, for testing without a cloud account.

Used when no storage keys are set; config refuses it in production. It behaves
like the cloud bucket: the phone gets short-lived signed links, can only write
to uploads/, and a submitted take is copied to clips/, where no link can write.
Links are paths on this server; the app puts the server's address in front."""
import hashlib
import hmac
import os
import re
import shutil
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse

from app.core.config import settings

router = APIRouter()

CLIP_FILE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.mp4")
BYTE_RANGE = re.compile(r"bytes=(\d*)-(\d*)")


def path(key: str) -> Path:
    return Path(settings.LOCAL_MEDIA_DIR) / key


def size_of(key: str) -> int | None:
    file = path(key)
    return file.stat().st_size if file.is_file() else None


def copy(source_key: str, target_key: str) -> int:
    target = path(target_key)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path(source_key), target)
    return target.stat().st_size


def delete(key: str) -> None:
    path(key).unlink(missing_ok=True)


def _signature(method: str, key: str, expires: int) -> str:
    message = f"{method} {key} {expires}".encode()
    return hmac.new(settings.SECRET_KEY.encode(), message, hashlib.sha256).hexdigest()


def link(method: str, key: str, seconds: int) -> str:
    expires = int(time.time()) + seconds
    return f"/media/{key}?expires={expires}&sig={_signature(method, key, expires)}"


def _checked(method: str, folder: str, name: str, request: Request) -> Path:
    if not settings.uses_local_storage or not CLIP_FILE.fullmatch(name):
        raise HTTPException(status_code=404, detail="Not found")
    key = f"{folder}/{name}"
    expires = request.query_params.get("expires", "")
    signature = request.query_params.get("sig", "")
    if (not expires.isdigit() or int(expires) < time.time()
            or not hmac.compare_digest(signature, _signature(method, key, int(expires)))):
        raise HTTPException(status_code=403, detail="Link expired or invalid")
    return path(key)


@router.put("/media/uploads/{name}")
async def receive_upload(name: str, request: Request):
    target = _checked("PUT", "uploads", name, request)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(f"{name}.{uuid.uuid4().hex}.part")
    limit = settings.MAX_CLIP_SIZE_MB * 1024 * 1024
    received = 0
    try:
        with partial.open("wb") as out:
            async for chunk in request.stream():
                received += len(chunk)
                if received > limit:
                    raise HTTPException(status_code=413,
                                        detail=f"File too large: max {settings.MAX_CLIP_SIZE_MB}MB")
                out.write(chunk)
        os.replace(partial, target)  # a take appears whole or not at all
    finally:
        partial.unlink(missing_ok=True)
    return Response(status_code=200)


@router.get("/media/clips/{name}")
async def send_clip(name: str, request: Request):
    file = _checked("GET", "clips", name, request)
    if not file.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    return _byte_range(file, request.headers.get("range"))


def _byte_range(file: Path, header: str | None) -> Response:
    """Players fetch a video in pieces: to seek, and to read the index a phone
    writes at the end of a recording before playing the start."""
    size = file.stat().st_size
    wanted = BYTE_RANGE.fullmatch(header or "")
    if not wanted or wanted.groups() == ("", ""):
        return FileResponse(file, media_type="video/mp4", headers={"Accept-Ranges": "bytes"})
    first, last = wanted.groups()
    if first:
        start, end = int(first), min(int(last), size - 1) if last else size - 1
    else:  # bytes=-N: the last N bytes
        start, end = max(0, size - int(last)), size - 1
    if start > end:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})

    def piece():
        with file.open("rb") as video:
            video.seek(start)
            left = end - start + 1
            while left > 0:
                data = video.read(min(256 * 1024, left))
                if not data:
                    return
                left -= len(data)
                yield data

    return StreamingResponse(piece(), status_code=206, media_type="video/mp4", headers={
        "Accept-Ranges": "bytes",
        "Content-Range": f"bytes {start}-{end}/{size}",
        "Content-Length": str(end - start + 1),
    })
