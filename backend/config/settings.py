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
