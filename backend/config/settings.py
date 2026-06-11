"""
Pydantic Settings configuration loader.

All application configuration is read from environment variables.
Missing required variables cause a clear ValidationError at startup — the
application will NOT start with an incomplete configuration.

Usage:
    from config.settings import get_settings
    settings = get_settings()
"""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    Required fields have no default and will raise a ValidationError at startup
    if not supplied. Optional fields have safe defaults.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # ── Supabase ─────────────────────────────────────────────────────────────
    SUPABASE_URL: str
    SUPABASE_SERVICE_ROLE_KEY: str
    SUPABASE_ANON_KEY: str
    SUPABASE_JWT_SECRET: str  # Dashboard → Settings → API → JWT Secret

    # ── Redis ─────────────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379"

    # ── AI Provider (provider-agnostic placeholder — Phase 3+) ─────────────────
    AI_PROVIDER: str = "ollama"
    AI_BASE_URL: str = ""
    AI_API_KEY: str = ""  # Bearer token for cloud AI providers (leave empty for local Ollama)
    # Per-task model names — never hardcoded in business logic
    AI_MODEL_PROFILE_GENERATION: str = ""
    AI_MODEL_QUERY_GENERATION: str = ""
    AI_MODEL_LEAD_EXTRACTION: str = ""
    AI_MODEL_REASONING: str = ""
    # Phase 10: Ask AI + Report Summary — if empty, falls back to AI_MODEL_REASONING
    AI_MODEL_ASK_AI: str = ""
    AI_MODEL_SUMMARY: str = ""
    # ── External APIs (required for Phase 4+ search features) ──────────────────
    GOOGLE_PLACES_API_KEY: str = ""
    TAVILY_API_KEY: str = ""

    # ── Discovery Engine tuning (Phase 5) ─────────────────────────────────────
    DISCOVERY_REQUEST_DELAY_SECONDS: float = 1.0   # Pause between API calls
    GOOGLE_PLACES_MAX_RESULTS_PER_QUERY: int = 10
    TAVILY_MAX_RESULTS_PER_QUERY: int = 5
    SELENIUM_PAGE_LOAD_TIMEOUT: int = 15           # Hard limit — do not increase
    SELENIUM_SCRIPT_TIMEOUT: int = 10              # Hard limit — do not increase
    EXTRACTION_MODEL: str = ""                     # Override for AI-004 lead extractor

    # ── Enrichment Engine tuning (Phase 6) ──────────────────────────────────
    ENRICHMENT_REQUEST_DELAY_SECONDS: float = 0.5  # Delay between per-lead AI calls
    ENRICHMENT_MAX_LEADS: int = 100                # Hard cap: enrich top N by confidence

    # ── Qualification Engine tuning (Phase 7) ───────────────────────────────
    # Minimum confidence threshold for qualification. Leads below this threshold
    # are filtered with reason 'low_confidence'. Options: low | medium | high.
    # Default 'low' disables the confidence filter for MVP (all levels pass).
    QUALIFICATION_MIN_CONFIDENCE: str = "low"      # low | medium | high

    # ── Phase 12: Discovery & Enrichment V2 feature flags ────────────────────
    # All flags default to False — existing pipeline runs unchanged until enabled.
    DISCOVERY_V2_ENABLED: bool = False             # Master switch for V2 orchestrator

    # Apify integration (requires APIFY_TOKEN)
    APIFY_ENABLED: bool = False                    # Master Apify switch
    APIFY_TOKEN: str = ""                          # Never log this value
    APIFY_JUSTDIAL_ENABLED: bool = False           # JustDial actor
    APIFY_INDIAMART_ENABLED: bool = False          # IndiaMART actor

    # Apify actor IDs (configurable without code changes)
    APIFY_JUSTDIAL_ACTOR_ID: str = "tugelbay/justdial-leads-extractor"
    APIFY_INDIAMART_ACTOR_ID: str = "thirdwatch/indiamart-supplier-scraper"

    # Apify runtime tuning
    APIFY_DEFAULT_TIMEOUT_SECONDS: int = 180
    APIFY_MAX_ITEMS_PER_SOURCE: int = 50
    APIFY_MAX_ACTOR_RETRIES: int = 2

    # ── Phase 13: JustDial-specific tuning ───────────────────────────────────
    # Read by JustDialActorAdapter and JustDialProvider.
    # These override the generic APIFY_* defaults for JustDial only.
    APIFY_JUSTDIAL_MAX_ITEMS: int = 50              # Max listings to fetch per run
    APIFY_JUSTDIAL_DETAIL_MODE: bool = False        # True = fetch detail pages (slow/costly)
    APIFY_JUSTDIAL_TIMEOUT_SECONDS: int = 180       # Per-run timeout
    # Input mode for JustDial actor — must be one of:
    #   category_city   → {"category": "...", "city": "...", "maxItems": N}
    #   search_queries  → {"searchQueries": [...], "maxItems": N}
    #   start_urls      → {"startUrls": [{"url": "..."}], "maxItems": N}
    APIFY_JUSTDIAL_INPUT_MODE: str = "category_city"

    # ── Phase 14: IndiaMART-specific tuning ────────────────────────────────
    # Read by IndiaMARTActorAdapter and IndiaMARTProvider.
    # These override the generic APIFY_* defaults for IndiaMART only.
    APIFY_INDIAMART_MAX_ITEMS: int = 50             # Max listings to fetch per run
    APIFY_INDIAMART_DETAIL_MODE: bool = False       # True = fetch detail pages (slow/costly)
    APIFY_INDIAMART_TIMEOUT_SECONDS: int = 180      # Per-run timeout
    # Input mode for IndiaMART actor — must be one of:
    #   query_city      → {"query": "...", "city": "...", "maxItems": N}
    #   search_queries  → {"searchQueries": [...], "location": "...", "maxResultsPerQuery": N}
    #   search_url      → {"url": "https://dir.indiamart.com/search.mp?ss=..."}
    APIFY_INDIAMART_INPUT_MODE: str = "query_city"

    # Future source flags
    DEEP_SEARCH_ENABLED: bool = False
    DEEP_SEARCH_TOP_N: int = 20
    FORUM_SIGNALS_ENABLED: bool = False
    STARTUP_SOURCES_ENABLED: bool = False

    # ── App ───────────────────────────────────────────────────────────────────
    ENVIRONMENT: Literal["development", "staging", "production"] = "development"
    DEBUG: bool = True

    @field_validator("SUPABASE_URL")
    @classmethod
    def supabase_url_must_be_https(cls, v: str) -> str:
        if v and not v.startswith(("https://", "http://")):
            raise ValueError("SUPABASE_URL must start with https://")
        return v


@lru_cache
def get_settings() -> Settings:
    """
    Return a cached Settings instance.

    The cache ensures we only parse environment variables once per process.
    In tests, call get_settings.cache_clear() to reset between test cases.
    """
    return Settings()
