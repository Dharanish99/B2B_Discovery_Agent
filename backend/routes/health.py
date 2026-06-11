"""
Health check router.

Provides:
  GET  /api/v1/health              — Service liveness + dependency status
  GET  /api/v1/health/enqueue-test — DEBUG-only: enqueue a test RQ job
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from redis import Redis, ConnectionError as RedisConnectionError

from config.settings import get_settings
from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("")
async def health_check() -> dict:
    """
    Return the liveness and dependency status of the service.

    Response codes:
      200 — Service is running (may be degraded if dependencies are unreachable)

    Response body:
      status       : "ok" | "degraded"
      timestamp    : ISO 8601 UTC timestamp
      supabase     : "connected" | "unreachable"
      redis        : "connected" | "unreachable"
      environment  : current ENVIRONMENT setting
    """
    settings = get_settings()
    result: dict = {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "environment": settings.ENVIRONMENT,
        "supabase": "unknown",
        "redis": "unknown",
    }

    # ── Supabase connectivity check ──────────────────────────────────────────
    try:
        client = get_supabase()
        # Lightweight ping: count rows in business_profiles (always returns fast,
        # even when empty). Uses service role so RLS is bypassed.
        client.table("business_profiles").select("id", count="exact").limit(0).execute()
        result["supabase"] = "connected"
    except Exception as exc:
        logger.warning("Supabase unreachable: %s", exc)
        result["supabase"] = "unreachable"
        result["status"] = "degraded"

    # ── Redis connectivity check ─────────────────────────────────────────────
    try:
        redis_conn = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=2)
        redis_conn.ping()
        result["redis"] = "connected"
    except (RedisConnectionError, Exception) as exc:
        logger.warning("Redis unreachable: %s", exc)
        result["redis"] = "unreachable"
        result["status"] = "degraded"

    return result


@router.get("/enqueue-test")
async def enqueue_test_job() -> dict:
    """
    DEBUG-ONLY: Enqueue a test job on the default RQ queue.

    This endpoint is only available when DEBUG=true in the environment config.
    It exists to verify that Redis is reachable and the RQ worker is processing
    jobs correctly.

    Returns:
        dict: {"job_id": str} — the RQ job ID for the enqueued job.

    Raises:
        403: If DEBUG mode is not enabled.
        503: If Redis is unreachable.
    """
    settings = get_settings()

    if not settings.DEBUG:
        raise HTTPException(
            status_code=403,
            detail="This endpoint is only available in DEBUG mode.",
        )

    try:
        from rq import Queue
        from workers.test_job import run_test_job

        redis_conn = Redis.from_url(settings.REDIS_URL)
        queue = Queue("searches", connection=redis_conn)
        job = queue.enqueue(run_test_job)

        return {"job_id": job.id, "queue": "searches", "status": "enqueued"}


    except (RedisConnectionError, Exception) as exc:
        logger.error("Failed to enqueue test job: %s", exc)
        raise HTTPException(
            status_code=503,
            detail=f"Redis unavailable: {exc}",
        )
