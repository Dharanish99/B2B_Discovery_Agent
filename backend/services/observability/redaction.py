"""Redaction and metadata sanitization for search trace events."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from config.settings import get_settings

REDACTED = "[REDACTED]"
DEFAULT_MAX_STRING = 500

_BEARER_RE = re.compile(r"bearer\s+[a-z0-9._~+/=-]+", re.IGNORECASE)
_HTML_RE = re.compile(r"<(?:!doctype|html|head|body|script|div|span|p|a)\b", re.IGNORECASE)

_RAW_CONTENT_KEYS = {
    "html",
    "raw_html",
    "page_html",
    "prompt",
    "full_prompt",
    "raw_prompt",
    "page_content",
    "raw_content",
    "raw_payload",
    "payload",
    "dataset_items",
    "items",
}


def _redact_keys() -> set[str]:
    try:
        settings = get_settings()
        configured = getattr(settings, "TRACE_REDACT_KEYS", "")
    except Exception:
        configured = ""
    keys = {
        "api_key",
        "apikey",
        "token",
        "password",
        "authorization",
        "cookie",
        "secret",
        "apify_token",
        "tracxn_api_key",
    }
    for item in str(configured).split(","):
        item = item.strip().lower()
        if item:
            keys.add(item)
    return keys


def sanitize_url(url: str | None) -> str | None:
    """Return URL without query string, fragment, credentials, or long tail."""
    if not url:
        return url
    try:
        parsed = urlsplit(str(url))
        netloc = parsed.hostname or ""
        if parsed.port:
            netloc = f"{netloc}:{parsed.port}"
        clean = urlunsplit((parsed.scheme, netloc, parsed.path[:180], "", ""))
        return _trim(clean)
    except Exception:
        return _trim(str(url))


def sanitize_error_message(error: Any) -> str:
    """Stringify an error safely for DB trace storage."""
    text = str(error or "")
    text = _BEARER_RE.sub(f"Bearer {REDACTED}", text)
    return _trim(text, DEFAULT_MAX_STRING)


def safe_metadata(metadata: dict | None) -> dict:
    """Return sanitized trace metadata. Missing/invalid metadata becomes {}."""
    if not isinstance(metadata, dict):
        return {}
    sanitized = redact_sensitive_data(metadata)
    return sanitized if isinstance(sanitized, dict) else {}


def redact_sensitive_data(obj: Any) -> Any:
    """Recursively redact secrets and oversized/raw content from trace data."""
    return _redact(obj, parent_key="")


def _redact(obj: Any, parent_key: str) -> Any:
    key = (parent_key or "").lower()
    redact_keys = _redact_keys()

    if key in redact_keys or any(sensitive in key for sensitive in redact_keys):
        return REDACTED

    if key in _RAW_CONTENT_KEYS:
        return REDACTED

    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            safe_key = str(k)
            out[safe_key] = _redact(v, safe_key)
        return out

    if isinstance(obj, (list, tuple, set)):
        values = list(obj)
        if len(values) > 50:
            values = values[:50] + [f"... {len(obj) - 50} more items omitted"]
        return [_redact(v, parent_key) for v in values]

    if isinstance(obj, str):
        text = _BEARER_RE.sub(f"Bearer {REDACTED}", obj)
        if _HTML_RE.search(text):
            return _trim("[HTML_REDACTED] " + re.sub(r"\s+", " ", text), DEFAULT_MAX_STRING)
        if key.endswith("url") or key in {"url", "source_url", "website"}:
            return sanitize_url(text)
        return _trim(text, DEFAULT_MAX_STRING)

    if isinstance(obj, (int, float, bool)) or obj is None:
        return obj

    return _trim(str(obj), DEFAULT_MAX_STRING)


def _trim(text: str, max_len: int = DEFAULT_MAX_STRING) -> str:
    if len(text) <= max_len:
        return text
    return text[:max_len] + "...[truncated]"
