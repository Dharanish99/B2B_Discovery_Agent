-- =============================================================================
-- Migration 002: Create searches table
-- =============================================================================
-- Represents a single lead discovery run triggered by a user.
-- Links a business profile to a target location and tracks the full
-- lifecycle of the search from queued → running → completed/failed.
--
-- One business profile → many searches
-- One search → many raw_leads, qualified_leads, export_records
-- =============================================================================

-- Create the search_status enum (idempotent via exception handler)
DO $$ BEGIN
  CREATE TYPE search_status AS ENUM ('queued', 'running', 'completed', 'failed');
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'search_status enum already exists, skipping.';
END $$;

CREATE TABLE IF NOT EXISTS searches (
  id                    UUID          DEFAULT gen_random_uuid() PRIMARY KEY,

  -- Ownership — matched by RLS
  user_id               UUID          NOT NULL,

  -- Parent business profile (cascade delete: removing a profile removes its searches)
  business_profile_id   UUID          NOT NULL
    REFERENCES business_profiles(id) ON DELETE CASCADE,

  -- Search parameters
  location              TEXT          NOT NULL,
  target_industries     TEXT[],

  -- Lifecycle state
  status                search_status DEFAULT 'queued' NOT NULL,
  progress_stage        TEXT,         -- Human-readable current stage (e.g., "Scraping Google Maps")

  -- Result counters (updated by worker as search progresses)
  raw_leads_found       INTEGER       DEFAULT 0 NOT NULL,
  qualified_leads       INTEGER       DEFAULT 0 NOT NULL,
  duplicates_removed    INTEGER       DEFAULT 0 NOT NULL,

  -- Output artifacts
  export_file_link      TEXT,         -- Link to generated export file (populated by export phase)
  ai_report_summary     TEXT,         -- AI-generated human-readable summary of the search results

  -- Error tracking
  failure_reason        TEXT,         -- Populated only when status = 'failed'

  -- Timestamps
  created_at            TIMESTAMPTZ   DEFAULT NOW() NOT NULL,
  updated_at            TIMESTAMPTZ   DEFAULT NOW() NOT NULL
);

-- Indexes for frequent query patterns
CREATE INDEX IF NOT EXISTS idx_searches_user_id
  ON searches(user_id);

CREATE INDEX IF NOT EXISTS idx_searches_business_profile_id
  ON searches(business_profile_id);

CREATE INDEX IF NOT EXISTS idx_searches_status
  ON searches(status);

CREATE INDEX IF NOT EXISTS idx_searches_created_at
  ON searches(created_at DESC);

-- Documentation
COMMENT ON TABLE searches IS
  'A single lead discovery run. Tracks status, progress, and output of the AI search pipeline.';
COMMENT ON COLUMN searches.status IS
  'Enum: queued | running | completed | failed. Managed by the RQ worker.';
COMMENT ON COLUMN searches.progress_stage IS
  'Human-readable current stage shown in the frontend progress UI.';
COMMENT ON COLUMN searches.failure_reason IS
  'Error message populated when status = failed. Used for UI error display and debugging.';
