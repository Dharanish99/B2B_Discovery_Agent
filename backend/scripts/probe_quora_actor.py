"""
Probe script: Quora Actor (Phase 18, EXPERIMENTAL).

Tests the quora_forum_provider with a real Apify run.
WARNING: This is experimental. Quora actors may require session cookies.

Usage:
    cd backend
    .venv/Scripts/python.exe scripts/probe_quora_actor.py

Required .env settings:
    FORUM_SIGNALS_ENABLED=true
    FORUM_QUORA_ENABLED=true
    APIFY_ENABLED=true
    APIFY_TOKEN=<your token>
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
from dotenv import load_dotenv
load_dotenv(".env")


def main():
    from config.settings import get_settings
    s = get_settings()

    print("⚠️  EXPERIMENTAL: Quora actor probe")
    print(f"FORUM_QUORA_ENABLED:          {s.FORUM_QUORA_ENABLED}")
    print(f"FORUM_ALLOW_COOKIE_SCRAPING:  {getattr(s, 'FORUM_ALLOW_COOKIE_BASED_SCRAPING', False)}")
    print(f"APIFY_TOKEN set:              {'Yes' if s.APIFY_TOKEN else 'No'}")
    print()

    from services.forum.providers.quora_forum_provider import QuoraForumProvider
    provider = QuoraForumProvider()
    print(f"Provider is_enabled(): {provider.is_enabled()}")

    if not provider.is_enabled():
        print("\nProvider disabled. Set FORUM_QUORA_ENABLED=true to test.")
        return

    profile = {
        "target_location": "India",
        "services_offered": ["CRM software"],
        "target_industries": ["healthcare"],
    }

    from services.forum.forum_query_builder import build_forum_queries
    queries = build_forum_queries(profile)
    print(f"Generated queries: {queries}")

    search_id = "probe-quora-001"
    signals = provider.search(search_id, profile, queries)

    print(f"\nProbe result: {len(signals)} signals returned")
    for i, sig in enumerate(signals[:3]):
        print(f"\n--- Signal {i+1} ---")
        print(f"  Platform:     {sig.platform}")
        print(f"  Title:        {sig.thread_title}")
        print(f"  Intent Score: {sig.buying_intent_score}")
        print(f"  Pain Point:   {sig.pain_point}")


if __name__ == "__main__":
    main()
