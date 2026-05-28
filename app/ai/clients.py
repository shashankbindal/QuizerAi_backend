"""
AI Client Factory — Shared AWS Bedrock client initialisation.

All AI inference goes through AWS Bedrock:
  - Claude Sonnet / Haiku  →  AnthropicBedrock  (anthropic SDK)
  - Titan Text Embeddings  →  boto3 bedrock-runtime

Both clients are lazy-initialised module-level singletons.
Creating them once and reusing is much cheaper than creating a new client
per request (avoids repeated TLS handshakes and credential chain lookups).

Usage:
    from app.ai.clients import get_anthropic_client, get_bedrock_runtime

    # Claude chat completion / streaming
    claude = get_anthropic_client()
    msg = claude.messages.create(model=settings.AI_QUIZ_MODEL, ...)

    # Titan embeddings
    bedrock = get_bedrock_runtime()
    response = bedrock.invoke_model(
        modelId=settings.AI_EMBEDDING_MODEL,
        body=json.dumps({"inputText": "hello world"}),
    )

Credentials:
    Picked up from settings.AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY
    (same IAM credentials used for S3 and SES elsewhere in the app).
    The Bedrock region is settings.AWS_BEDROCK_REGION (defaults to us-east-1
    — can differ from your S3 region since Bedrock model availability varies).

IAM permissions required for the executing role / access key:
    bedrock:InvokeModel
    bedrock:InvokeModelWithResponseStream   (for tutor streaming)
"""

import logging
from typing import Optional

import anthropic
import boto3

from app.core.config import settings

logger = logging.getLogger(__name__)

# ── Module-level singletons ──────────────────────────────────────────────────

_anthropic_client: Optional[anthropic.AnthropicBedrock] = None
_bedrock_runtime_client = None


def get_anthropic_client() -> anthropic.AnthropicBedrock:
    """
    Return (or create) the shared AnthropicBedrock client.

    Thread-safe for read-only singleton access; the worst case is two threads
    each creating a client simultaneously on first call — both are valid and
    one will be overwritten.  This is fine for lazy initialisation.
    """
    global _anthropic_client

    if _anthropic_client is None:
        _anthropic_client = anthropic.AnthropicBedrock(
            aws_access_key=settings.AWS_ACCESS_KEY_ID or None,
            aws_secret_key=settings.AWS_SECRET_ACCESS_KEY or None,
            aws_region=settings.AWS_BEDROCK_REGION,
        )
        logger.info(
            "AnthropicBedrock client initialised (region=%s)",
            settings.AWS_BEDROCK_REGION,
        )

    return _anthropic_client


def get_bedrock_runtime():
    """
    Return (or create) the shared boto3 bedrock-runtime client.

    Used for Amazon Titan Text Embeddings V1 (1536-dim vectors).
    """
    global _bedrock_runtime_client

    if _bedrock_runtime_client is None:
        kwargs: dict = {"region_name": settings.AWS_BEDROCK_REGION}

        # Only pass explicit credentials if set — falls back to the standard
        # boto3 credential chain (env vars, ~/.aws/credentials, EC2 instance role)
        if settings.AWS_ACCESS_KEY_ID:
            kwargs["aws_access_key_id"] = settings.AWS_ACCESS_KEY_ID
        if settings.AWS_SECRET_ACCESS_KEY:
            kwargs["aws_secret_access_key"] = settings.AWS_SECRET_ACCESS_KEY

        _bedrock_runtime_client = boto3.client("bedrock-runtime", **kwargs)
        logger.info(
            "boto3 bedrock-runtime client initialised (region=%s)",
            settings.AWS_BEDROCK_REGION,
        )

    return _bedrock_runtime_client
