"""
Provider Capability Snapshot (Phase 23).

Returns capability status for every known discovery provider without
calling any external API. Used by:
  - Source Router (all_enabled mode)
  - Backend trace events
  - GET /api/v1/discovery/provider-capabilities endpoint

Each capability record describes:
  source        — source_type constant
  registered    — provider class is available (import succeeds)
  enabled       — feature flag is true
  configured    — required API key/config is present
  can_run       — enabled AND configured
  skip_reason   — human-readable explanation if can_run=false
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def get_provider_capability_snapshot() -> list[dict[str, Any]]:
    """
    Return capability status for every known discovery provider.

    Reads settings — never calls external APIs.
    Safe to call at any time, even in tests (no side effects).

    Returns:
        List of dicts with keys: source, registered, enabled, configured,
        can_run, skip_reason.
    """
    try:
        from config.settings import get_settings
        s = get_settings()
    except Exception as exc:
        logger.error("[provider_capability] Could not load settings: %s", exc)
        return []

    snapshot: list[dict[str, Any]] = []

    # ── Google Places ─────────────────────────────────────────────────────────
    gp_configured = bool(getattr(s, "GOOGLE_PLACES_API_KEY", ""))
    gp_enabled = True  # Always on (no separate flag; key drives it)
    snapshot.append(_record(
        source="google_places",
        registered=_is_registered("services.discovery.providers.google_places_provider_adapter", "GooglePlacesProviderAdapter"),
        enabled=gp_enabled,
        configured=gp_configured,
        skip_reason=None if gp_configured else "GOOGLE_PLACES_API_KEY is missing",
    ))

    # ── Tavily ────────────────────────────────────────────────────────────────
    tv_configured = bool(getattr(s, "TAVILY_API_KEY", ""))
    snapshot.append(_record(
        source="tavily",
        registered=_is_registered("services.discovery.providers.tavily_provider_adapter", "TavilyProviderAdapter"),
        enabled=True,
        configured=tv_configured,
        skip_reason=None if tv_configured else "TAVILY_API_KEY is missing",
    ))

    # ── JustDial via Apify ────────────────────────────────────────────────────
    apify_ok = getattr(s, "APIFY_ENABLED", False)
    apify_token = getattr(s, "APIFY_TOKEN", "")
    jd_flag = getattr(s, "APIFY_JUSTDIAL_ENABLED", False)
    jd_reasons = _apify_skip_reasons(apify_ok, bool(apify_token), jd_flag, "JustDial", "APIFY_JUSTDIAL_ENABLED")
    snapshot.append(_record(
        source="apify_justdial",
        registered=_is_registered("services.discovery.providers.justdial_provider", "JustDialProvider"),
        enabled=apify_ok and jd_flag,
        configured=apify_ok and bool(apify_token) and jd_flag,
        skip_reason=jd_reasons,
    ))

    # ── IndiaMART via Apify ───────────────────────────────────────────────────
    im_flag = getattr(s, "APIFY_INDIAMART_ENABLED", False)
    im_reasons = _apify_skip_reasons(apify_ok, bool(apify_token), im_flag, "IndiaMART", "APIFY_INDIAMART_ENABLED")
    snapshot.append(_record(
        source="apify_indiamart",
        registered=_is_registered("services.discovery.providers.indiamart_provider", "IndiaMARTProvider"),
        enabled=apify_ok and im_flag,
        configured=apify_ok and bool(apify_token) and im_flag,
        skip_reason=im_reasons,
    ))

    # ── Tracxn ────────────────────────────────────────────────────────────────
    startup_ok = getattr(s, "STARTUP_SOURCES_ENABLED", False)
    tracxn_flag = getattr(s, "TRACXN_ENABLED", False)
    tracxn_key = bool(getattr(s, "TRACXN_API_KEY", ""))
    tracxn_url = bool(getattr(s, "TRACXN_API_BASE_URL", ""))
    tracxn_cfg = startup_ok and tracxn_flag and tracxn_key and tracxn_url
    tracxn_reason = _startup_skip_reason(startup_ok, tracxn_flag, tracxn_key and tracxn_url, "Tracxn", "TRACXN_ENABLED", "TRACXN_API_KEY / TRACXN_API_BASE_URL")
    snapshot.append(_record(
        source="tracxn",
        registered=_is_registered("services.discovery.providers.tracxn_provider", "TracxnProvider"),
        enabled=startup_ok and tracxn_flag,
        configured=tracxn_cfg,
        skip_reason=tracxn_reason,
    ))

    # ── Startup India ─────────────────────────────────────────────────────────
    si_flag = getattr(s, "STARTUP_INDIA_ENABLED", False)
    si_reason = _startup_skip_reason(startup_ok, si_flag, True, "Startup India", "STARTUP_INDIA_ENABLED", None)
    snapshot.append(_record(
        source="startup_india",
        registered=_is_registered("services.discovery.providers.startup_india_provider", "StartupIndiaProvider"),
        enabled=startup_ok and si_flag,
        configured=startup_ok and si_flag,  # No additional key required in validation_only mode
        skip_reason=si_reason,
    ))

    # ── Apify Tracxn (Experimental) ───────────────────────────────────────────
    at_flag = getattr(s, "APIFY_TRACXN_ENABLED", False)
    at_reasons = _apify_skip_reasons(apify_ok, bool(apify_token), at_flag, "Apify Tracxn", "APIFY_TRACXN_ENABLED")
    if not startup_ok:
        at_reasons = "STARTUP_SOURCES_ENABLED=false"
    snapshot.append(_record(
        source="apify_tracxn",
        registered=_is_registered("services.discovery.providers.apify_tracxn_provider", "ApifyTracxnProvider"),
        enabled=startup_ok and apify_ok and at_flag,
        configured=startup_ok and apify_ok and bool(apify_token) and at_flag,
        skip_reason=at_reasons,
    ))

    # ── Forum Signal (Tavily fallback is the safe always-on variant) ──────────
    forum_ok = getattr(s, "FORUM_SIGNALS_ENABLED", False)
    forum_reason = None if forum_ok else "FORUM_SIGNALS_ENABLED=false"
    snapshot.append(_record(
        source="forum_signal",
        registered=True,  # Orchestrated separately, not a lead provider
        enabled=forum_ok,
        configured=forum_ok,  # Tavily fallback uses existing TAVILY_API_KEY
        skip_reason=forum_reason,
        notes="Forum signals are stored in forum_signals table, not qualified_leads.",
    ))

    return snapshot


# ── Helpers ───────────────────────────────────────────────────────────────────

def _record(
    source: str,
    registered: bool,
    enabled: bool,
    configured: bool,
    skip_reason: str | None,
    notes: str | None = None,
) -> dict[str, Any]:
    can_run = registered and enabled and configured
    if not can_run and skip_reason is None:
        if not registered:
            skip_reason = f"Provider class not registered (import error)"
        elif not enabled:
            skip_reason = f"Feature flag disabled"
        elif not configured:
            skip_reason = "Missing required API key or configuration"
    record: dict[str, Any] = {
        "source": source,
        "registered": registered,
        "enabled": enabled,
        "configured": configured,
        "can_run": can_run,
        "skip_reason": skip_reason,
    }
    if notes:
        record["notes"] = notes
    return record


def _is_registered(module_path: str, class_name: str) -> bool:
    """Try importing the provider class — returns True if successful."""
    try:
        import importlib
        mod = importlib.import_module(module_path)
        return hasattr(mod, class_name)
    except Exception:
        return False


def _apify_skip_reasons(
    apify_enabled: bool,
    token_ok: bool,
    provider_flag: bool,
    name: str,
    flag_name: str,
) -> str | None:
    if apify_enabled and token_ok and provider_flag:
        return None
    if not apify_enabled:
        return f"APIFY_ENABLED=false"
    if not token_ok:
        return f"APIFY_TOKEN is missing"
    return f"{flag_name}=false"


def _startup_skip_reason(
    startup_enabled: bool,
    flag: bool,
    configured: bool,
    name: str,
    flag_name: str,
    config_key: str | None,
) -> str | None:
    if startup_enabled and flag and configured:
        return None
    if not startup_enabled:
        return "STARTUP_SOURCES_ENABLED=false"
    if not flag:
        return f"{flag_name}=false"
    if config_key and not configured:
        return f"Missing required config: {config_key}"
    return None
