import asyncio

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from app.core.config import settings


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

    @staticmethod
    async def generate_upload_url(clip_id: str, file_size: int, expires_in: int = 300) -> str:
        """Presigned PUT URL — client uploads the one-take directly to storage."""
        s3_client = StorageService.get_s3_client()
        key = f"clips/{clip_id}.mp4"
        try:
            return s3_client.generate_presigned_url(
                'put_object',
                Params={
                    'Bucket': settings.S3_BUCKET_NAME,
                    'Key': key,
                    'ContentType': 'video/mp4'
                },
                ExpiresIn=expires_in
            )
        except ClientError as e:
            raise Exception(f"Failed to generate upload URL: {str(e)}")

    @staticmethod
    async def get_clip_url(clip_id: str) -> str:
        """Playback URL. Prefer the public R2 bucket / custom domain."""
        key = f"clips/{clip_id}.mp4"
        if settings.PUBLIC_MEDIA_BASE_URL:
            return f"{settings.PUBLIC_MEDIA_BASE_URL}/{key}"
        if settings.S3_ENDPOINT_URL:
            return f"{settings.S3_ENDPOINT_URL}/{settings.S3_BUCKET_NAME}/{key}"
        return f"https://{settings.S3_BUCKET_NAME}.s3.{settings.S3_REGION}.amazonaws.com/{key}"

    @staticmethod
    async def get_uploaded_size(clip_id: str) -> int | None:
        """Size of the uploaded video in bytes, or None if nothing is there.
        Raises StorageUnavailable if storage can't be asked."""
        def head():
            return StorageService.get_s3_client().head_object(
                Bucket=settings.S3_BUCKET_NAME, Key=f"clips/{clip_id}.mp4"
            )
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
    async def delete_clip(clip_id: str) -> bool:
        s3_client = StorageService.get_s3_client()
        try:
            s3_client.delete_object(Bucket=settings.S3_BUCKET_NAME, Key=f"clips/{clip_id}.mp4")
            return True
        except ClientError:
            return False
