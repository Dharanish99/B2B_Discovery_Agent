"""
Probe script: Discourse Actor (Phase 18).

Tests the discourse_forum_provider with a real Apify run.

Usage:
    cd backend
    .venv/Scripts/python.exe scripts/probe_discourse_actor.py

Set in .env:
    FORUM_SIGNALS_ENABLED=true
    FORUM_DISCOURSE_ENABLED=true
    APIFY_ENABLED=true
    APIFY_TOKEN=<your token>
    FORUM_DISCOURSE_START_URLS=["https://discuss.python.org"]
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

    print(f"FORUM_SIGNALS_ENABLED:        {s.FORUM_SIGNALS_ENABLED}")
    print(f"FORUM_DISCOURSE_ENABLED:      {s.FORUM_DISCOURSE_ENABLED}")
    print(f"FORUM_DISCOURSE_START_URLS:   {getattr(s, 'FORUM_DISCOURSE_START_URLS', '[]')}")
    print(f"APIFY_TOKEN set:              {'Yes' if s.APIFY_TOKEN else 'No'}")
    print()

    from services.forum.providers.discourse_forum_provider import DiscourseForumProvider
    provider = DiscourseForumProvider()
    print(f"Provider is_enabled(): {provider.is_enabled()}")

    if not provider.is_enabled():
        print("\nProvider disabled. Set FORUM_DISCOURSE_ENABLED=true and FORUM_DISCOURSE_START_URLS.")
        return

    profile = {
        "target_location": "India",
        "services_offered": ["SaaS platform", "developer tools"],
        "target_industries": ["software", "technology"],
    }

    from services.forum.forum_query_builder import build_forum_queries
    queries = build_forum_queries(profile)
    print(f"Generated queries: {queries}")

    search_id = "probe-discourse-001"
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
