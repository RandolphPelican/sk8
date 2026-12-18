"""S3-compatible video storage (Cloudflare R2 in prod), or a folder on this
computer when no storage keys are set (testing only: see local_media.py).

Phones upload and play through signed links. The client's upload link only ever
writes to uploads/. On submit the server copies the video to clips/, which nobody
outside can write to, so a submitted take can't be swapped afterwards."""
import asyncio
import logging
from functools import cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings
from app.services import local_media

logger = logging.getLogger(__name__)

UPLOAD_LINK_SECONDS = 5 * 60
PLAYBACK_LINK_SECONDS = 6 * 3600


class StorageUnavailable(Exception):
    pass


@cache
def _client():
    """One client per process: building one is slow, and they are thread-safe."""
    return boto3.client(
        "s3",
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        region_name=settings.S3_REGION,
        endpoint_url=settings.S3_ENDPOINT_URL or None,  # blank = Amazon S3 itself
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


class StorageService:

    @staticmethod
    def upload_key(clip_id: str) -> str:
        return f"uploads/{clip_id}.mp4"

    @staticmethod
    def clip_key(clip_id: str) -> str:
        return f"clips/{clip_id}.mp4"

    @staticmethod
    def upload_url(clip_id: str) -> str:
        """Signed PUT link: the phone uploads the one-take straight to storage."""
        if settings.uses_local_storage:
            return local_media.link("PUT", StorageService.upload_key(clip_id), UPLOAD_LINK_SECONDS)
        return _client().generate_presigned_url(
            "put_object",
            Params={
                "Bucket": settings.S3_BUCKET_NAME,
                "Key": StorageService.upload_key(clip_id),
                "ContentType": "video/mp4",
            },
            ExpiresIn=UPLOAD_LINK_SECONDS,
        )

    @staticmethod
    def playback_url(clip_id: str) -> str:
        """Public URL if a public bucket/domain is configured, otherwise a
        signed link to the private bucket."""
        key = StorageService.clip_key(clip_id)
        if settings.uses_local_storage:
            return local_media.link("GET", key, PLAYBACK_LINK_SECONDS)
        if settings.PUBLIC_MEDIA_BASE_URL:
            return f"{settings.PUBLIC_MEDIA_BASE_URL.rstrip('/')}/{key}"
        return _client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.S3_BUCKET_NAME, "Key": key},
            ExpiresIn=PLAYBACK_LINK_SECONDS,
        )

    @staticmethod
    async def _size(key: str) -> int | None:
        if settings.uses_local_storage:
            return local_media.size_of(key)
        try:
            response = await asyncio.to_thread(
                _client().head_object, Bucket=settings.S3_BUCKET_NAME, Key=key)
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return None
            raise StorageUnavailable(str(e)) from e
        except BotoCoreError as e:
            raise StorageUnavailable(str(e)) from e
        return response["ContentLength"]

    @staticmethod
    async def get_uploaded_size(clip_id: str) -> int | None:
        """Size of the uploaded video in bytes, or None if nothing is there.
        Raises StorageUnavailable if storage can't be asked."""
        return await StorageService._size(StorageService.upload_key(clip_id))

    @staticmethod
    async def publish_clip(clip_id: str) -> int:
        """Copy the upload to its final home and return the size of what landed there."""
        if settings.uses_local_storage:
            try:
                return await asyncio.to_thread(
                    local_media.copy, StorageService.upload_key(clip_id), StorageService.clip_key(clip_id))
            except OSError as e:
                raise StorageUnavailable(str(e)) from e
        try:
            await asyncio.to_thread(
                _client().copy_object,
                Bucket=settings.S3_BUCKET_NAME,
                Key=StorageService.clip_key(clip_id),
                CopySource={"Bucket": settings.S3_BUCKET_NAME, "Key": StorageService.upload_key(clip_id)},
            )
        except (ClientError, BotoCoreError) as e:
            raise StorageUnavailable(str(e)) from e
        size = await StorageService._size(StorageService.clip_key(clip_id))
        if size is None:
            raise StorageUnavailable("copied video is missing")
        return size

    @staticmethod
    async def delete_clip(clip_id: str) -> bool:
        def delete():
            for key in (StorageService.upload_key(clip_id), StorageService.clip_key(clip_id)):
                if settings.uses_local_storage:
                    local_media.delete(key)
                else:
                    _client().delete_object(Bucket=settings.S3_BUCKET_NAME, Key=key)
        try:
            await asyncio.to_thread(delete)
            return True
        except (ClientError, BotoCoreError, OSError) as e:
            logger.error("Could not delete video for clip %s: %s", clip_id, e)
            return False
