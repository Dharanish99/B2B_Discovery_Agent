"""
Probe script: Reddit Actor (Phase 18).

Tests the reddit_forum_provider with a real Apify run.
Run from the backend directory with APIFY_TOKEN and FORUM_REDDIT_ENABLED=true.

Usage:
    cd backend
    .venv/Scripts/python.exe scripts/probe_reddit_actor.py
"""

import sys
import os

# Ensure backend is in path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")

from dotenv import load_dotenv
load_dotenv(".env")

def main():
    from config.settings import get_settings
    s = get_settings()

    print(f"FORUM_SIGNALS_ENABLED: {s.FORUM_SIGNALS_ENABLED}")
    print(f"FORUM_REDDIT_ENABLED:  {s.FORUM_REDDIT_ENABLED}")
    print(f"APIFY_ENABLED:         {getattr(s, 'APIFY_ENABLED', False)}")
    print(f"APIFY_TOKEN set:       {'Yes' if s.APIFY_TOKEN else 'No'}")
    print()

    from services.forum.providers.reddit_forum_provider import RedditForumProvider

    provider = RedditForumProvider()
    print(f"Provider is_enabled(): {provider.is_enabled()}")

    if not provider.is_enabled():
        print("\nProvider disabled. Set FORUM_SIGNALS_ENABLED=true, FORUM_REDDIT_ENABLED=true,")
        print("APIFY_ENABLED=true, and APIFY_TOKEN=<your token> in .env to test.")
        return

    profile = {
        "target_location": "Coimbatore",
        "services_offered": ["website development", "CRM software"],
        "target_industries": ["healthcare", "dental"],
        "suggested_keywords": ["dental CRM", "clinic website"],
    }

    from services.forum.forum_query_builder import build_forum_queries
    queries = build_forum_queries(profile)
    print(f"Generated queries: {queries}")
    print()

    search_id = "probe-reddit-001"
    signals = provider.search(search_id, profile, queries)

    print(f"\nProbe result: {len(signals)} signals returned")
    for i, sig in enumerate(signals[:5]):
        print(f"\n--- Signal {i+1} ---")
        print(f"  Platform:      {sig.platform}")
        print(f"  Title:         {sig.thread_title[:80] if sig.thread_title else None}")
        print(f"  URL:           {sig.thread_url}")
        print(f"  Intent Score:  {sig.buying_intent_score}")
        print(f"  Urgency:       {sig.urgency_label}")
        print(f"  Pain Point:    {sig.pain_point[:80] if sig.pain_point else None}")
        print(f"  Keywords:      {sig.extracted_keywords[:5]}")
        print(f"  Confidence:    {sig.confidence_level}")


if __name__ == "__main__":
    main()
