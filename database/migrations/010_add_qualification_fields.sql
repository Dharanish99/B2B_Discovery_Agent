-- =============================================================================
-- Migration 010: Add qualification tracking fields (Phase 7)
-- =============================================================================
-- Adds qualification status lifecycle columns to raw_leads so Phase 7 can
-- track every record from 'pending' → 'filtered' | 'qualified' | 'duplicate'.
--
-- Also ensures all Phase 7/8 output columns exist on qualified_leads
-- (merged_sources, services_offered, social_links, website_quality_score,
--  fit_score, label, match_reason, suggested_action, rank).
--
-- qualification_status lifecycle on raw_leads:
--   pending   → default on insert (Phase 5)
--   filtered  → failed relevance filter (Phase 7 QUAL-001)
--   qualified → canonical lead selected (Phase 7 QUAL-003)
--   duplicate → non-canonical member of a duplicate group (Phase 7 QUAL-002)
-- =============================================================================

-- ── raw_leads: add qualification tracking columns ──────────────────────────────

ALTER TABLE raw_leads
  ADD COLUMN IF NOT EXISTS qualification_status  TEXT    NOT NULL DEFAULT 'pending',
  ADD COLUMN IF NOT EXISTS filter_reason         TEXT    DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS duplicate_group_id    UUID    DEFAULT NULL;

-- Constraint on qualification_status values (idempotent drop + add)
ALTER TABLE raw_leads
  DROP CONSTRAINT IF EXISTS chk_qualification_status;

ALTER TABLE raw_leads
  ADD CONSTRAINT chk_qualification_status
  CHECK (qualification_status IN ('pending', 'filtered', 'qualified', 'duplicate'));

-- Also add api_place_id column used by duplicate detector Signal 4
-- (may have been added in Phase 5 raw_lead_storage — add only if missing)
ALTER TABLE raw_leads
  ADD COLUMN IF NOT EXISTS api_place_id          TEXT    DEFAULT NULL;

-- Also expose resolved_location used by the filter location check
ALTER TABLE raw_leads
  ADD COLUMN IF NOT EXISTS resolved_location     TEXT    DEFAULT NULL;

-- Performance index for qualification pass query pattern:
--   SELECT ... WHERE search_id = $1 AND qualification_status = 'pending'
CREATE INDEX IF NOT EXISTS idx_raw_leads_qualification
  ON raw_leads(search_id, qualification_status, confidence_level);

-- ── qualified_leads: ensure all Phase 7/8 output columns exist ─────────────────

ALTER TABLE qualified_leads
  ADD COLUMN IF NOT EXISTS merged_sources         JSONB     DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS services_offered       TEXT[]    DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS social_links           JSONB     DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS website_quality_score  INTEGER   DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS email                  TEXT      DEFAULT NULL;

-- fit_score, label, match_reason, suggested_action, rank already defined in
-- Migration 004_create_qualified_leads.sql — only adding if missing
ALTER TABLE qualified_leads
  ADD COLUMN IF NOT EXISTS fit_score              INTEGER   DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS match_reason           TEXT      DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS suggested_action       TEXT      DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS rank                   INTEGER   DEFAULT NULL;

-- Performance index for Phase 8 scoring pass
CREATE INDEX IF NOT EXISTS idx_qualified_leads_search_score
  ON qualified_leads(search_id, fit_score DESC NULLS LAST);

-- ── Documentation ──────────────────────────────────────────────────────────────

COMMENT ON COLUMN raw_leads.qualification_status IS
  'Phase 7 lifecycle: pending | filtered | qualified | duplicate.';
COMMENT ON COLUMN raw_leads.filter_reason IS
  'Set when qualification_status=filtered. Values: job_posting, training_institute, franchise_listing, no_business_name, low_confidence, location_mismatch, excluded_keyword.';
COMMENT ON COLUMN raw_leads.duplicate_group_id IS
  'UUID shared by all raw leads representing the same business. Set by Phase 7 duplicate detector.';
COMMENT ON COLUMN qualified_leads.merged_sources IS
  'JSON array of source types that contributed to this merged record, e.g. ["google_places","tavily"].';
COMMENT ON COLUMN qualified_leads.website_quality_score IS
  'Carried from Phase 6 enrichment. Score 0-100. Used by Phase 8 FitScore calculator.';
