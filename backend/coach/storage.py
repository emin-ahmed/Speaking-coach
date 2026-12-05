from typing import Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from coach.config import Settings


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...
    def url(self, key: str, expires_s: int = 3600) -> str: ...
    def delete(self, keys: list[str]) -> None: ...
    def delete_prefix(self, prefix: str) -> int: ...


class S3Storage:
    def __init__(self, settings: Settings):
        self.bucket = settings.s3_bucket

        def client(endpoint: str):
            return boto3.client(
                "s3",
                endpoint_url=endpoint,
                aws_access_key_id=settings.s3_key,
                aws_secret_access_key=settings.s3_secret,
                region_name="us-east-1",
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            )

        self._client = client(settings.s3_endpoint)
        # Presigned URLs embed the host, so sign against the endpoint clients can reach.
        self._public = client(settings.s3_public_endpoint)

    def ensure_bucket(self) -> None:
        try:
            self._client.head_bucket(Bucket=self.bucket)
        except ClientError as e:
            code = str(e.response.get("Error", {}).get("Code", ""))
            if code not in ("404", "NoSuchBucket", "NotFound"):
                raise
            self._client.create_bucket(Bucket=self.bucket)

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type)

    def url(self, key: str, expires_s: int = 3600) -> str:
        return self._public.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=expires_s
        )

    def delete(self, keys: list[str]) -> None:
        # Per-key delete: batch DeleteObjects requires Content-MD5, which MinIO enforces.
        for key in keys:
            self._client.delete_object(Bucket=self.bucket, Key=key)

    def delete_prefix(self, prefix: str) -> int:
        """Delete every object under `prefix`; returns how many were removed."""
        count = 0
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            keys = [o["Key"] for o in page.get("Contents", [])]
            self.delete(keys)
            count += len(keys)
        return count
