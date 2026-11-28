"""S3-compatible object storage with separate internal and browser endpoints."""

import mimetypes
from functools import lru_cache
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import settings


@lru_cache(maxsize=4)
def _client(endpoint: str, region: str, access_key: str, secret_key: str):
    # Explicit credentials keep self-hosted workers independent of cloud metadata services.
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=region,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


class S3Store:
    def __init__(self, bucket, client, signer):
        self.bucket = bucket
        self.client = client
        self.signer = signer

    @classmethod
    def from_settings(cls):
        endpoint = settings.s3_endpoint_url
        access, secret = settings.s3_access_key, settings.s3_secret_key
        if not (endpoint and access and secret and settings.s3_bucket):
            raise ValueError("S3 storage requires a bucket, endpoint, access key and secret key")
        credentials = (settings.s3_region, access, secret)
        return cls(
            settings.s3_bucket,
            _client(endpoint, *credentials),
            _client(settings.s3_public_endpoint_url or endpoint, *credentials),
        )

    def upload_bytes(self, object_name, data, content_type=None):
        self.client.put_object(
            Bucket=self.bucket, Key=object_name, Body=data,
            ContentType=content_type or "application/octet-stream",
        )
        return object_name

    def upload_file(self, local_path, object_name):
        content_type = mimetypes.guess_type(object_name)[0] or "application/octet-stream"
        self.client.upload_file(local_path, self.bucket, object_name, ExtraArgs={"ContentType": content_type})
        return object_name

    def download_file(self, object_name, destination_path):
        Path(destination_path).parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket, object_name, destination_path)
        return destination_path

    def delete_object(self, object_name):
        self.client.delete_object(Bucket=self.bucket, Key=object_name)

    def get_object_metadata(self, object_name):
        try:
            meta = self.client.head_object(Bucket=self.bucket, Key=object_name)
        except ClientError as error:
            if error.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
                return {}
            raise
        return {
            "size": meta["ContentLength"],
            "content_type": meta.get("ContentType"),
            "updated": meta["LastModified"].isoformat(),
        }

    def object_exists(self, object_name):
        return bool(self.get_object_metadata(object_name))

    def generate_signed_url(self, object_name, expiration_seconds=3600, method="GET"):
        if method != "GET":
            raise ValueError("Playback requires GET")
        return self.signer.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": object_name},
            ExpiresIn=expiration_seconds,
        )

    def generate_signed_upload_url(self, storage_key, content_type, size_bytes, expires_minutes=15):
        return self.signer.generate_presigned_url(
            "put_object",
            Params={
                "Bucket": self.bucket, "Key": storage_key,
                "ContentType": content_type, "ContentLength": size_bytes,
            },
            ExpiresIn=expires_minutes * 60,
        )
