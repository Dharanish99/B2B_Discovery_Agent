-- =============================================================================
-- Migration 004: Create qualified_leads table
-- =============================================================================
-- Stores AI-scored and filtered leads after the qualification pipeline runs.
-- Each qualified lead traces back to a raw lead and includes fit scores,
-- labels, deduplication metadata, and suggested actions.
--
-- One search → many qualified_leads
-- Each qualified_lead optionally references one raw_lead (ON DELETE SET NULL
-- preserves qualified leads even if raw data is cleaned up)
-- =============================================================================

CREATE TABLE IF NOT EXISTS qualified_leads (
  id                  UUID        DEFAULT gen_random_uuid() PRIMARY KEY,

  -- Parent search
  search_id           UUID        NOT NULL
    REFERENCES searches(id) ON DELETE CASCADE,

  -- Source raw lead (SET NULL rather than CASCADE — qualified leads are
  -- valuable output and should survive raw data cleanup)
  raw_lead_id         UUID
    REFERENCES raw_leads(id) ON DELETE SET NULL,

  -- Core business information (carried through from raw lead, may be enriched)
  business_name       TEXT        NOT NULL,
  category            TEXT,
  description         TEXT,
  location            TEXT,
  address             TEXT,
  website             TEXT,
  phone               TEXT,
  email               TEXT,

  -- Source traceability — always carry through from raw lead
  source_url          TEXT        NOT NULL,
  source_type         TEXT,

  -- AI Scoring
  fit_score           INTEGER
    CHECK (fit_score >= 0 AND fit_score <= 100), -- 0-100 scale

  -- Qualification label
  label               TEXT
    CHECK (label IN ('hot', 'warm', 'low_priority', 'not_relevant')),

  -- AI reasoning
  match_reason        TEXT,        -- Why this lead scored the way it did
  suggested_action    TEXT,        -- What the user should do next (e.g., "Call and pitch X")

  -- Quality signal
  confidence_level    TEXT        DEFAULT 'medium'
    CHECK (confidence_level IN ('high', 'medium', 'low')),

  -- Deduplication metadata
  -- Leads representing the same physical business share a duplicate_group_id.
  -- Only the is_canonical=TRUE record is shown by default in the UI.
  duplicate_group_id  UUID,        -- Groups duplicate leads together
  is_canonical        BOOLEAN     DEFAULT TRUE NOT NULL, -- TRUE = preferred record in group

  -- Final display ordering
  rank                INTEGER,     -- Lower number = higher priority in export

  -- When the original lead was found (carried from raw_lead)
  date_found          TIMESTAMPTZ,
  created_at          TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- Indexes for UI query patterns
CREATE INDEX IF NOT EXISTS idx_qualified_leads_search_id
  ON qualified_leads(search_id);

CREATE INDEX IF NOT EXISTS idx_qualified_leads_fit_score
  ON qualified_leads(fit_score DESC NULLS LAST);

CREATE INDEX IF NOT EXISTS idx_qualified_leads_label
  ON qualified_leads(label);

CREATE INDEX IF NOT EXISTS idx_qualified_leads_duplicate_group
  ON qualified_leads(duplicate_group_id)
  WHERE duplicate_group_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_qualified_leads_canonical
  ON qualified_leads(search_id, is_canonical)
  WHERE is_canonical = TRUE;

-- Documentation
COMMENT ON TABLE qualified_leads IS
  'AI-scored leads after the qualification pipeline. These are the actionable output shown to users.';
COMMENT ON COLUMN qualified_leads.fit_score IS
  'Rule-based + AI fit score 0-100. Higher = better match for the user''s business profile.';
COMMENT ON COLUMN qualified_leads.label IS
  'Qualification label: hot | warm | low_priority | not_relevant.';
COMMENT ON COLUMN qualified_leads.duplicate_group_id IS
  'UUID shared by leads that represent the same physical business. NULL = unique lead.';
COMMENT ON COLUMN qualified_leads.is_canonical IS
  'TRUE = this is the best record in its duplicate group. Only canonical records are shown by default.';
COMMENT ON COLUMN qualified_leads.raw_lead_id IS
  'References raw_leads(id) with ON DELETE SET NULL — qualified leads survive raw data cleanup.';
