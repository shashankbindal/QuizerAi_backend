import logging
import uuid
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


def upload_file_to_s3(file_bytes: bytes, filename: str, content_type: str = "application/octet-stream") -> str:
    """Upload bytes to S3 and return the S3 object key."""
    import boto3
    from botocore.exceptions import ClientError

    ext = filename.rsplit(".", 1)[-1] if "." in filename else "bin"
    key = f"uploads/{uuid.uuid4().hex}.{ext}"

    client = boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )
    try:
        client.put_object(
            Bucket=settings.AWS_S3_BUCKET,
            Key=key,
            Body=file_bytes,
            ContentType=content_type,
        )
    except ClientError as exc:
        logger.error("S3 upload failed: %s", exc)
        raise

    return key


def generate_presigned_url(key: str, expires_in: int = 3600) -> Optional[str]:
    """Return a presigned GET URL for an S3 object key."""
    import boto3
    from botocore.exceptions import ClientError

    client = boto3.client(
        "s3",
        region_name=settings.AWS_REGION,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
    )
    try:
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.AWS_S3_BUCKET, "Key": key},
            ExpiresIn=expires_in,
        )
    except ClientError as exc:
        logger.error("Presigned URL generation failed: %s", exc)
        return None
