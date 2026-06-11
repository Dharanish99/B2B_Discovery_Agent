"""
Source type constants for Discovery V2 (Phase 12).

These string constants identify which discovery source produced a raw lead.
Used across RawLeadNormalized, lead_source_records, source_confidence_calculator,
and the source router.

Do not change existing values — they are stored in the database.
"""

GOOGLE_PLACES  = "google_places"
TAVILY         = "tavily"
APIFY_JUSTDIAL = "apify_justdial"
APIFY_INDIAMART = "apify_indiamart"
TRACXN         = "tracxn"
STARTUP_INDIA  = "startup_india"
FORUM_SIGNAL   = "forum_signal"
WEBSITE_SCRAPE = "website_scrape"
UNKNOWN        = "unknown"

# All valid source types — used for validation
ALL_SOURCE_TYPES: frozenset[str] = frozenset({
    GOOGLE_PLACES,
    TAVILY,
    APIFY_JUSTDIAL,
    APIFY_INDIAMART,
    TRACXN,
    STARTUP_INDIA,
    FORUM_SIGNAL,
    WEBSITE_SCRAPE,
    UNKNOWN,
})

# Sources that produce qualified business leads (not forum signals or startup data)
LEAD_SOURCES: frozenset[str] = frozenset({
    GOOGLE_PLACES,
    TAVILY,
    APIFY_JUSTDIAL,
    APIFY_INDIAMART,
    WEBSITE_SCRAPE,
    UNKNOWN,
})

# Sources that should NOT directly become qualified leads
NON_LEAD_SOURCES: frozenset[str] = frozenset({
    FORUM_SIGNAL,
    TRACXN,
    STARTUP_INDIA,
})
