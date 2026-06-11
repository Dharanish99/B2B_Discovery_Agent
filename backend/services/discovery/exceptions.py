"""
Custom exceptions for the Discovery Engine (Phase 5).

Raised by individual source clients (Google Places, Tavily) and caught
by the discovery engine facade to allow partial-failure handling:
  - Auth failures → skip that source, log error
  - Rate limit → stop that source early, continue with others
  - General errors → skip, continue

DiscoveryError is the terminal error: raised when ALL sources fail.
"""


class DiscoveryError(Exception):
    """All configured discovery sources failed — cannot produce any leads."""


class DiscoveryAuthError(Exception):
    """API key is invalid or rejected. Source must be skipped."""


class DiscoveryRateLimitError(Exception):
    """Rate limit hit for a source. Stop that source early."""
