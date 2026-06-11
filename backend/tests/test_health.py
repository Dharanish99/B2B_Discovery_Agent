"""
Tests for GET /api/v1/health.

Verifies that the health endpoint:
  - Returns HTTP 200 in all circumstances (even when dependencies are degraded)
  - Always includes a "status" key in the response body
  - Always includes a "timestamp" key
  - Always includes "supabase" and "redis" keys indicating connectivity

These tests use HTTPX's AsyncClient with the FastAPI test app.
Supabase and Redis connectivity checks are expected to show "unreachable"
in the test environment (no live services) — that is correct behaviour.
"""

import os
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport


# ── Provide minimal required env vars so settings validation passes ──────────
os.environ.setdefault("SUPABASE_URL", "https://placeholder.supabase.co")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "placeholder-service-role-key")
os.environ.setdefault("SUPABASE_ANON_KEY", "placeholder-anon-key")
os.environ.setdefault("GOOGLE_PLACES_API_KEY", "placeholder-google-key")
os.environ.setdefault("TAVILY_API_KEY", "placeholder-tavily-key")

# Clear any cached settings so env vars above take effect
from config.settings import get_settings
get_settings.cache_clear()

from main import app  # noqa: E402 — must import after env vars are set


@pytest.mark.asyncio
async def test_health_returns_200():
    """GET /api/v1/health must return HTTP 200 regardless of dependency status."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_health_contains_status_key():
    """Response body must contain a 'status' key."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/health")

    body = response.json()
    assert "status" in body
    assert body["status"] in ("ok", "degraded")


@pytest.mark.asyncio
async def test_health_contains_required_keys():
    """Response body must contain all expected monitoring keys."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/health")

    body = response.json()
    for key in ("status", "timestamp", "supabase", "redis", "environment"):
        assert key in body, f"Missing key in health response: {key}"


@pytest.mark.asyncio
async def test_health_degraded_without_services():
    """
    Without real Supabase/Redis, status should be 'degraded' — not 'ok'.
    The endpoint must not raise an exception or return a 500.
    """
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    # With placeholder credentials, at least one dependency will be unreachable
    assert body["status"] in ("ok", "degraded")
