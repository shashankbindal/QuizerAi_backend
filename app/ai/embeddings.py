"""
Embedding Service — Amazon Titan Text Embeddings V1 via AWS Bedrock.

Provides two functions:
  - ``embed_text(text)``   — embed a single string → list[float] (1536 dims)
  - ``embed_batch(texts)`` — embed multiple strings, one Bedrock call per text

Why Titan Text Embeddings V1:
  - Produces 1536-dimensional vectors — identical to our pgvector schema
    (Vector(1536)).  No schema migration needed.
  - Available in the same Bedrock account as our Claude models.
  - No separate API key required — uses the same IAM credentials as S3/SES.

Why not Titan V2:
  Titan Embed Text V2 produces 256/512/1024 dims (not 1536), which would
  require a schema migration of ai_questions and ai_tutor_interactions.

Bedrock does NOT support native batch embedding (unlike OpenAI).  Each text
needs a separate invoke_model call.  This is acceptable because:
  1. The data pipeline (load_vectors.py) is an infrequent admin operation.
  2. Redis caching eliminates repeat calls for the same text.
  3. Student-facing paths embed one message at a time anyway.

Cache key format: ``emb:{model}:{sha256_hex}``
"""

import hashlib
import json
import logging
from typing import Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

# ── Redis cache client (lazy) ─────────────────────────────────────────────────

_redis_client = None


def _get_redis():
    """Lazy-init the Redis client for embedding cache."""
    global _redis_client
    if _redis_client is None:
        try:
            import redis
            _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)
            _redis_client.ping()
            logger.info("Embedding cache connected to Redis")
        except Exception as exc:
            logger.warning("Redis unavailable for embedding cache: %s", exc)
            _redis_client = False  # sentinel: tried and failed
    return _redis_client if _redis_client is not False else None


# ── Cache helpers ─────────────────────────────────────────────────────────────

def _cache_key(text: str) -> str:
    """Deterministic cache key from text content + model name."""
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return f"emb:{settings.AI_EMBEDDING_MODEL}:{text_hash}"


def _cache_get(text: str) -> Optional[list[float]]:
    """Read an embedding from Redis.  Returns None on miss or disabled."""
    if settings.AI_EMBEDDING_CACHE_TTL <= 0:
        return None
    r = _get_redis()
    if r is None:
        return None
    try:
        raw = r.get(_cache_key(text))
        return json.loads(raw) if raw else None
    except Exception as exc:
        logger.debug("Cache read failed: %s", exc)
        return None


def _cache_set(text: str, vector: list[float]) -> None:
    """Store an embedding in Redis with TTL."""
    if settings.AI_EMBEDDING_CACHE_TTL <= 0:
        return
    r = _get_redis()
    if r is None:
        return
    try:
        r.setex(_cache_key(text), settings.AI_EMBEDDING_CACHE_TTL, json.dumps(vector))
    except Exception as exc:
        logger.debug("Cache write failed: %s", exc)


# ── Bedrock Titan embedding call ──────────────────────────────────────────────

def _call_titan(text: str) -> list[float]:
    """
    Call Amazon Titan Text Embeddings V1 via Bedrock.

    Request body:  {"inputText": "..."}
    Response body: {"embedding": [...1536 floats...], "inputTextTokenCount": N}
    """
    from app.ai.clients import get_bedrock_runtime

    bedrock = get_bedrock_runtime()

    response = bedrock.invoke_model(
        modelId=settings.AI_EMBEDDING_MODEL,
        contentType="application/json",
        accept="application/json",
        body=json.dumps({"inputText": text}),
    )

    result = json.loads(response["body"].read())
    return result["embedding"]


# ── Public API ────────────────────────────────────────────────────────────────

def embed_text(text: str) -> list[float]:
    """
    Embed a single text string → 1536-dimensional float vector.

    Checks Redis cache first.  On cache miss, calls Amazon Titan via Bedrock
    and caches the result for future calls.

    Args:
        text: The text to embed (question text, query, student message, etc.)

    Returns:
        A list of 1536 floats representing the embedding vector.
    """
    # Try cache first
    cached = _cache_get(text)
    if cached is not None:
        return cached

    # Call Titan on Bedrock
    vector = _call_titan(text)

    # Store in cache for next time
    _cache_set(text, vector)

    logger.debug(
        "Embedded text via Bedrock Titan (len=%d chars, model=%s)",
        len(text), settings.AI_EMBEDDING_MODEL,
    )
    return vector


def embed_batch(texts: list[str]) -> list[list[float]]:
    """
    Embed multiple texts, one Bedrock call per uncached text.

    Checks Redis cache for each text first.  Only calls Bedrock for those
    that aren't cached, then stores the new results.

    Note: Bedrock Titan does not support native batch embedding — each text
    requires a separate invoke_model call.  This is acceptable because the
    data pipeline is an infrequent admin operation and most texts will be
    cached on re-runs.

    Args:
        texts: List of strings to embed.

    Returns:
        List of 1536-dimensional vectors, one per input text, in the same order.
    """
    results: list[Optional[list[float]]] = [None] * len(texts)
    uncached_count = 0

    for i, text in enumerate(texts):
        cached = _cache_get(text)
        if cached is not None:
            results[i] = cached
        else:
            vector = _call_titan(text)
            results[i] = vector
            _cache_set(text, vector)
            uncached_count += 1

    cached_count = len(texts) - uncached_count
    logger.info(
        "Batch embedded %d texts (%d cached, %d Bedrock calls, model=%s)",
        len(texts), cached_count, uncached_count, settings.AI_EMBEDDING_MODEL,
    )

    return results  # type: ignore[return-value]
