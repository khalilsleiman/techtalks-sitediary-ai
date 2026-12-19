import logging
from functools import lru_cache
from typing import BinaryIO

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from botocore.response import StreamingBody
from fastapi import HTTPException

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class PhotoStorage:
    def __init__(self):
        settings = get_settings()
        if not all(
            (
                settings.r2_account_id,
                settings.r2_access_key_id,
                settings.r2_secret_access_key,
                settings.r2_bucket_name,
            )
        ):
            raise HTTPException(
                503, "Photo storage is unavailable. Please try again later."
            )
        self.bucket = settings.r2_bucket_name
        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name="auto",
            config=Config(
                signature_version="s3v4",
                connect_timeout=5,
                read_timeout=30,
                retries={"mode": "standard", "total_max_attempts": 2},
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
            ),
        )

    def put(self, key: str, media_type: str, body: BinaryIO) -> None:
        try:
            self.client.put_object(
                Bucket=self.bucket, Key=key, ContentType=media_type, Body=body
            )
        except (ClientError, BotoCoreError):
            raise HTTPException(
                503, "Photo upload failed. Please retry saving the draft."
            ) from None

    def open(self, key: str) -> StreamingBody:
        try:
            return self.client.get_object(Bucket=self.bucket, Key=key)["Body"]
        except (ClientError, BotoCoreError):
            raise HTTPException(
                503, "This photograph is temporarily unavailable. Please retry."
            ) from None

    def discard_uncommitted(self, key: str) -> None:
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except (ClientError, BotoCoreError):
            # An unavailable bucket must not mask the original error or expose a key.
            logger.warning("Could not clean up an uncommitted inspection upload")


@lru_cache
def get_photo_storage() -> PhotoStorage:
    return PhotoStorage()
