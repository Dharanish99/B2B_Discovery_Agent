"""
Browser Fetcher V2 — Phase 16.

Architecture:
    FetchStrategyRouter
    ├── StaticFetcher   (primary: fast, low-cost, requests-based)
    └── PlaywrightFetcher (fallback: JS-rendered content, feature-flagged)

Usage:
    from services.enrichment.fetchers.fetch_strategy_router import FetchStrategyRouter
    router = FetchStrategyRouter(settings)
    result = router.fetch(url, purpose="contact")
    if result.success:
        print(result.text[:500])
"""
