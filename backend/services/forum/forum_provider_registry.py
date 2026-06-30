"""
Forum Provider Registry (Phase 18).

Loads and returns all enabled ForumProvider instances.
Defensive — import errors in individual providers are caught and logged.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from services.forum.providers.base_forum_provider import ForumProvider

logger = logging.getLogger(__name__)

# ── Provider registration order ───────────────────────────────────────────────
# Tavily is always attempted last as a fallback.
_PROVIDER_SPECS = [
    ("services.forum.providers.reddit_forum_provider",    "RedditForumProvider"),
    ("services.forum.providers.discourse_forum_provider", "DiscourseForumProvider"),
    ("services.forum.providers.quora_forum_provider",     "QuoraForumProvider"),
    ("services.forum.providers.tavily_forum_provider",    "TavilyForumProvider"),
]


def get_forum_providers() -> "list[ForumProvider]":
    """
    Return all instantiated ForumProvider subclasses.

    Each provider is imported defensively — if a provider fails to
    import or instantiate, it is skipped with a warning. The rest
    of the registry continues to load.

    Returns:
        list of ForumProvider instances (may be empty if all fail).
    """
    providers: list = []
    for module_path, class_name in _PROVIDER_SPECS:
        try:
            import importlib
            module = importlib.import_module(module_path)
            cls    = getattr(module, class_name)
            providers.append(cls())
            logger.debug("[forum_registry] Loaded provider: %s", class_name)
        except Exception as exc:
            logger.warning(
                "[forum_registry] Could not load %s.%s: %s",
                module_path, class_name, exc,
            )
    return providers


def get_enabled_forum_providers(business_profile: dict) -> "list[ForumProvider]":
    """
    Return only providers that are enabled AND support the given profile.

    Args:
        business_profile: Profile dict for supports() check.

    Returns:
        list of enabled ForumProvider instances.
    """
    enabled = []
    for provider in get_forum_providers():
        try:
            if provider.is_enabled() and provider.supports(business_profile):
                enabled.append(provider)
                logger.debug(
                    "[forum_registry] Provider enabled: %s",
                    provider.provider_name,
                )
            else:
                logger.debug(
                    "[forum_registry] Provider disabled: %s",
                    provider.provider_name,
                )
        except Exception as exc:
            logger.warning(
                "[forum_registry] Error checking provider %s: %s",
                getattr(provider, "provider_name", "unknown"), exc,
            )
    return enabled
