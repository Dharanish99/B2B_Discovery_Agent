-- =============================================================================
-- Migration 003: Create raw_leads table
-- =============================================================================
-- Stores every business found during a search, before any AI qualification
-- or scoring. Think of this as the "inbox" — all raw data from external
-- sources lands here first.
--
-- One search → many raw_leads
-- Raw leads are processed by the AI pipeline to produce qualified_leads.
--
-- CRITICAL: source_url is NOT NULL. Every lead MUST have a traceable source.
-- =============================================================================

CREATE TABLE IF NOT EXISTS raw_leads (
  id                  UUID        DEFAULT gen_random_uuid() PRIMARY KEY,

  -- Parent search (cascade: deleting a search removes all its raw leads)
  search_id           UUID        NOT NULL
    REFERENCES searches(id) ON DELETE CASCADE,

  -- Core business information (populated from external APIs/scraping)
  business_name       TEXT        NOT NULL,
  category            TEXT,           -- Business category/type from source
  location            TEXT,           -- City/area as returned by source
  address             TEXT,           -- Full street address if available
  website             TEXT,
  phone               TEXT,
  email               TEXT,

  -- Source traceability — REQUIRED fields
  source_url          TEXT        NOT NULL,  -- Original URL where this lead was found
  source_type         TEXT        NOT NULL,  -- 'google_places' | 'tavily' | 'directory' | 'website'
  search_query_used   TEXT,           -- The exact query that surfaced this lead

  -- Content
  description         TEXT,           -- Business description from source

  -- Initial quality signal (before AI scoring)
  confidence_level    TEXT        DEFAULT 'low'
    CHECK (confidence_level IN ('high', 'medium', 'low')),

  -- Full original API/scrape response (for auditing and reprocessing)
  raw_data_json       JSONB,

  -- When the lead was discovered
  date_found          TIMESTAMPTZ DEFAULT NOW() NOT NULL,
  created_at          TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- Indexes for worker query patterns
CREATE INDEX IF NOT EXISTS idx_raw_leads_search_id
  ON raw_leads(search_id);

CREATE INDEX IF NOT EXISTS idx_raw_leads_source_type
  ON raw_leads(source_type);

CREATE INDEX IF NOT EXISTS idx_raw_leads_date_found
  ON raw_leads(date_found DESC);

-- Documentation
COMMENT ON TABLE raw_leads IS
  'All businesses discovered during a search before AI qualification. Source of truth for traceability.';
COMMENT ON COLUMN raw_leads.source_url IS
  'REQUIRED: The URL where this lead was originally found. Cannot be null — all leads must be traceable.';
COMMENT ON COLUMN raw_leads.source_type IS
  'Which data source produced this lead: google_places | tavily | directory | website.';
COMMENT ON COLUMN raw_leads.raw_data_json IS
  'Original unmodified API or scrape response. Used for debugging and reprocessing without re-fetching.';
COMMENT ON COLUMN raw_leads.confidence_level IS
  'Initial quality signal before AI analysis: high | medium | low.';
