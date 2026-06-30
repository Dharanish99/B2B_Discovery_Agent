"""
Source type constants for Discovery V2 (Phase 12).

These string constants identify which discovery source produced a raw lead.
Used across RawLeadNormalized, lead_source_records, source_confidence_calculator,
and the source router.

Do not change existing values — they are stored in the database.
"""

GOOGLE_PLACES   = "google_places"
TAVILY          = "tavily"
APIFY_JUSTDIAL  = "apify_justdial"
APIFY_INDIAMART = "apify_indiamart"
TRACXN          = "tracxn"
STARTUP_INDIA   = "startup_india"
APIFY_TRACXN    = "apify_tracxn"       # Phase 17 — Experimental Apify Tracxn actor
STARTUP_WEBSITE = "startup_website"    # Phase 17 — Website enrichment for startup leads
FORUM_SIGNAL    = "forum_signal"
WEBSITE_SCRAPE  = "website_scrape"
UNKNOWN         = "unknown"

# All valid source types — used for validation
ALL_SOURCE_TYPES: frozenset[str] = frozenset({
    GOOGLE_PLACES,
    TAVILY,
    APIFY_JUSTDIAL,
    APIFY_INDIAMART,
    TRACXN,
    STARTUP_INDIA,
    APIFY_TRACXN,
    STARTUP_WEBSITE,
    FORUM_SIGNAL,
    WEBSITE_SCRAPE,
    UNKNOWN,
})

# Sources that produce qualified business leads (startup sources included — Phase 17)
LEAD_SOURCES: frozenset[str] = frozenset({
    GOOGLE_PLACES,
    TAVILY,
    APIFY_JUSTDIAL,
    APIFY_INDIAMART,
    TRACXN,
    STARTUP_INDIA,
    APIFY_TRACXN,
    STARTUP_WEBSITE,
    WEBSITE_SCRAPE,
    UNKNOWN,
})

# Sources that should NOT directly become qualified leads
NON_LEAD_SOURCES: frozenset[str] = frozenset({
    FORUM_SIGNAL,
})
