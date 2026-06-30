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
    # Phase 25: per-mode enrichment caps (0 = use ENRICHMENT_MAX_LEADS)
    ENRICHMENT_MAX_LEADS_NORMAL: int = 30          # Normal search mode cap
    ENRICHMENT_MAX_LEADS_DEEP: int = 75            # Deep search mode cap
    ENRICHMENT_MAX_LEADS_FULL_TEST: int = 100      # Full Pipeline Test Mode cap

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

    # Phase 26: IndiaMART backup actor fallback support.
    # If the primary actor returns zero results and USE_BACKUP=true, the provider
    # will try this backup actor ID before giving up.
    # Leave empty to disable backup. User must choose a working actor from Apify store.
    # Known community actors: codingfrontend/indiamart-search-scraper
    #                         natanielsantos/indiamart-scraper
    APIFY_INDIAMART_BACKUP_ACTOR_ID: str = ""
    APIFY_INDIAMART_USE_BACKUP_ON_ZERO_RESULTS: bool = False

    # Future source flags
    DEEP_SEARCH_ENABLED: bool = False
    DEEP_SEARCH_TOP_N: int = 20

    # ── Phase 18: Forum Intelligence V1 ──────────────────────────────────────
    # Master switch — false by default. Forum data is market-signal data,
    # NOT direct lead data. Forum signals are stored in forum_signals table only.
    FORUM_SIGNALS_ENABLED: bool = False

    # Per-platform switches (all disabled by default)
    FORUM_REDDIT_ENABLED: bool = False
    FORUM_DISCOURSE_ENABLED: bool = False
    FORUM_QUORA_ENABLED: bool = False           # Experimental — disabled by default
    FORUM_TAVILY_FALLBACK_ENABLED: bool = True  # Safe web-search fallback

    # Apify actor IDs for forum sources
    APIFY_REDDIT_ACTOR_ID: str = "automation-lab/reddit-scraper"
    APIFY_REDDIT_BACKUP_ACTOR_ID: str = "trudax/reddit-scraper"
    APIFY_DISCOURSE_ACTOR_ID: str = "automation-lab/discourse-scraper"
    APIFY_QUORA_ACTOR_ID: str = "automation-lab/quora-scraper"

    # Forum runtime tuning
    FORUM_MAX_SIGNALS_PER_SEARCH: int = 50
    FORUM_MAX_ITEMS_PER_SOURCE: int = 25
    FORUM_MIN_BUYING_INTENT_SCORE: int = 40   # Signals below this are dropped
    FORUM_QUERY_LIMIT: int = 5
    FORUM_LOOKBACK_DAYS: int = 365

    # Forum data storage options
    FORUM_STORE_RAW_TEXT: bool = False          # If true, stores full raw text
    FORUM_STORE_RAW_PAYLOAD: bool = True        # If true, stores raw actor payload
    FORUM_ALLOW_COOKIE_BASED_SCRAPING: bool = False  # Must stay false unless explicitly enabled

    # Discourse — list of public Discourse forum start URLs (JSON array string)
    # e.g. '["https://discuss.python.org", "https://community.openai.com"]'
    FORUM_DISCOURSE_START_URLS: str = "[]"

    # Reddit input mode: search_queries | start_urls | subreddit_search
    FORUM_REDDIT_INPUT_MODE: str = "search_queries"

    STARTUP_SOURCES_ENABLED: bool = False

    # ── Phase 16: Browser Fetcher V2 — Playwright ────────────────────────────
    # Master switch — false by default. Enable only after installing browser
    # binaries: `python -m playwright install chromium`
    PLAYWRIGHT_FETCHER_ENABLED: bool = False

    # Browser type: chromium | firefox | webkit (chromium recommended)
    PLAYWRIGHT_BROWSER: str = "chromium"
    PLAYWRIGHT_HEADLESS: bool = True

    # Timeouts (seconds)
    PLAYWRIGHT_TIMEOUT_SECONDS: int = 20
    PLAYWRIGHT_NAVIGATION_TIMEOUT_SECONDS: int = 20

    # Load state to wait for before extracting content
    # Options: load | domcontentloaded | networkidle
    PLAYWRIGHT_WAIT_UNTIL: str = "networkidle"

    # Resource usage limits
    PLAYWRIGHT_MAX_PAGES_PER_LEAD: int = 2
    PLAYWRIGHT_MAX_CONCURRENT_CONTEXTS: int = 2

    # Resource blocking (saves bandwidth and speeds up page load)
    PLAYWRIGHT_BLOCK_IMAGES: bool = True
    PLAYWRIGHT_BLOCK_FONTS: bool = True
    PLAYWRIGHT_BLOCK_MEDIA: bool = True
    PLAYWRIGHT_BLOCK_ANALYTICS: bool = True

    # Storage — both disabled by default for privacy/resource reasons
    PLAYWRIGHT_SCREENSHOTS_ENABLED: bool = False
    PLAYWRIGHT_HTML_SNAPSHOT_ENABLED: bool = False

    # Quality threshold: if static fetch text length < this, try Playwright
    PLAYWRIGHT_MIN_TEXT_LENGTH: int = 300

    # If true, only use Playwright for leads with fit_score > 60 or missing contacts
    PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS: bool = True

    # Selenium deprecation — disabled in the default runtime path
    # Keep selenium in requirements.txt for now but do not call it
    SELENIUM_FETCHER_ENABLED: bool = False
    DYNAMIC_FETCHER_PROVIDER: str = "playwright"  # playwright | selenium | none

    # Website fetch tuning (shared by static fetcher)
    WEBSITE_FETCH_TIMEOUT_SECONDS: int = 6
    WEBSITE_MAX_HTML_CHARS: int = 200000

    # ── Phase 17: Startup Discovery V1 ───────────────────────────────────────
    # Master switch — false by default. All startup sources are disabled until
    # this flag is enabled along with the individual source flags below.
    STARTUP_SOURCES_ENABLED: bool = False

    # Tracxn Official Source
    # Requires official Tracxn API contract before live enablement.
    # Do NOT enable until API base URL and auth scheme are confirmed.
    TRACXN_ENABLED: bool = False
    TRACXN_SOURCE_MODE: str = "official_api"       # official_api (only supported mode)
    TRACXN_API_BASE_URL: str = ""                  # e.g. https://tracxn.com/api/v2
    TRACXN_API_KEY: str = ""                       # Never log this value
    TRACXN_API_TIMEOUT_SECONDS: int = 30
    TRACXN_MAX_RESULTS: int = 50

    # Startup India
    # Default mode is validation_only — no leads are created.
    # Set to dataset_file and provide STARTUP_INDIA_DATASET_PATH to create leads.
    STARTUP_INDIA_ENABLED: bool = False
    STARTUP_INDIA_SOURCE_MODE: str = "validation_only"  # validation_only | dataset_file | api
    STARTUP_INDIA_DATASET_PATH: str = ""               # Absolute path to CSV/JSON file
    STARTUP_INDIA_API_BASE_URL: str = ""               # Only if official endpoint is known
    STARTUP_INDIA_MAX_RESULTS: int = 50

    # Apify Tracxn (Experimental) — disabled by default
    # Do not use as primary startup source. Use only if official Tracxn access unavailable.
    APIFY_TRACXN_ENABLED: bool = False
    APIFY_TRACXN_ACTOR_ID: str = "fresh_cliff/tracxn-scraper-api"
    APIFY_TRACXN_MAX_ITEMS: int = 25
    APIFY_TRACXN_TIMEOUT_SECONDS: int = 180

    # Startup discovery tuning
    STARTUP_DISCOVERY_MAX_RESULTS: int = 100
    STARTUP_DISCOVERY_FALLBACK_TO_TAVILY: bool = True

    # ── Phase 22: Backend search trace observability ────────────────────────
    SEARCH_TRACE_ENABLED: bool = True
    SEARCH_TRACE_STORE_DB: bool = True
    SEARCH_TRACE_LOG_CONSOLE: bool = True
    SEARCH_TRACE_VERBOSE: bool = False
    SEARCH_TRACE_INCLUDE_DEBUG: bool = False
    SEARCH_TRACE_MAX_EVENTS_PER_SEARCH: int = 500
    SEARCH_TRACE_REDACT_SENSITIVE: bool = True
    SEARCH_TRACE_UI_ENABLED: bool = False
    TRACE_REDACT_KEYS: str = "api_key,token,password,authorization,cookie,secret,APIFY_TOKEN,TRACXN_API_KEY"

    # ── Phase 23: Full Pipeline Test Mode ────────────────────────────────────
    # Master gate — false by default. Enable ONLY for local developer testing.
    # NEVER enable in production. Full Pipeline Test Mode runs every enabled
    # provider and consumes API/Apify credits.
    ALLOW_FULL_PIPELINE_TEST_MODE: bool = False

    # Secondary gate — enables provider_mode=all_enabled override via API.
    # Separate flag so provider override can be allowed without full test mode.
    ALLOW_PROVIDER_OVERRIDE: bool = False

    # Per-provider lead cap in full pipeline test mode (prevents runaway costs)
    FULL_PIPELINE_TEST_MAX_LEADS_PER_PROVIDER: int = 25

    # Whether forum intelligence runs in full pipeline test mode
    FULL_PIPELINE_TEST_ALLOW_FORUM_SIGNALS: bool = True

    # Whether startup sources run in full pipeline test mode
    FULL_PIPELINE_TEST_ALLOW_STARTUP_SOURCES: bool = True

    # If true, reject full_pipeline_test requests when DEBUG=false (production guard)
    FULL_PIPELINE_TEST_REQUIRE_DEBUG: bool = True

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
