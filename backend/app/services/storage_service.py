import asyncio
import logging

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from app.core.config import settings


logger = logging.getLogger(__name__)


class StorageUnavailable(Exception):
    pass


class StorageService:
    """S3-compatible video storage (Cloudflare R2 in prod).
    Backend never touches video bytes — presigned URLs only."""

    @staticmethod
    def get_s3_client():
        config = Config(
            signature_version='s3v4',
            s3={'addressing_style': 'path'}
        )
        return boto3.client(
            's3',
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.S3_REGION,
            endpoint_url=settings.S3_ENDPOINT_URL,
            config=config
        )

    # The client's upload link only ever writes to uploads/. On submit the server
    # copies the video to clips/, which nobody outside can write to, so a
    # submitted take can't be swapped afterwards.

    @staticmethod
    def upload_key(clip_id: str) -> str:
        return f"uploads/{clip_id}.mp4"

    @staticmethod
    def clip_key(clip_id: str) -> str:
        return f"clips/{clip_id}.mp4"

    @staticmethod
    async def generate_upload_url(clip_id: str, file_size: int, expires_in: int = 300) -> str:
        """Presigned PUT URL: the phone uploads the one-take directly to storage."""
        return StorageService.get_s3_client().generate_presigned_url(
            'put_object',
            Params={
                'Bucket': settings.S3_BUCKET_NAME,
                'Key': StorageService.upload_key(clip_id),
                'ContentType': 'video/mp4',
            },
            ExpiresIn=expires_in,
        )

    @staticmethod
    def playback_url(clip_id: str) -> str:
        """Public URL if a public bucket/domain is configured, otherwise a
        signed link to the private bucket that lasts 6 hours."""
        key = StorageService.clip_key(clip_id)
        if settings.PUBLIC_MEDIA_BASE_URL:
            return f"{settings.PUBLIC_MEDIA_BASE_URL}/{key}"
        return StorageService.get_s3_client().generate_presigned_url(
            'get_object',
            Params={'Bucket': settings.S3_BUCKET_NAME, 'Key': key},
            ExpiresIn=6 * 3600,
        )

    @staticmethod
    async def _size(key: str) -> int | None:
        def head():
            return StorageService.get_s3_client().head_object(Bucket=settings.S3_BUCKET_NAME, Key=key)
        try:
            response = await asyncio.to_thread(head)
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
        def copy():
            client = StorageService.get_s3_client()
            client.copy_object(
                Bucket=settings.S3_BUCKET_NAME,
                Key=StorageService.clip_key(clip_id),
                CopySource={'Bucket': settings.S3_BUCKET_NAME, 'Key': StorageService.upload_key(clip_id)},
            )
        try:
            await asyncio.to_thread(copy)
        except (ClientError, BotoCoreError) as e:
            raise StorageUnavailable(str(e)) from e
        size = await StorageService._size(StorageService.clip_key(clip_id))
        if size is None:
            raise StorageUnavailable("copied video is missing")
        return size

    @staticmethod
    async def delete_clip(clip_id: str) -> bool:
        def delete():
            client = StorageService.get_s3_client()
            for key in (StorageService.upload_key(clip_id), StorageService.clip_key(clip_id)):
                client.delete_object(Bucket=settings.S3_BUCKET_NAME, Key=key)
        try:
            await asyncio.to_thread(delete)
            return True
        except (ClientError, BotoCoreError) as e:
            logger.error(f"Could not delete video for clip {clip_id}: {e}")
            return False
