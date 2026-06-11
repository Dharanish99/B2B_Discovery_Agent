-- =============================================================================
-- Migration 009: Add enrichment fields to raw_leads table (Phase 6)
-- =============================================================================
-- These columns store the results of the deep website analysis and AI
-- enrichment pass that runs after Phase 5 raw lead collection.
--
-- enrichment_status lifecycle:
--   pending  → default on insert (Phase 5)
--   enriched → enrichment pass completed successfully
--   skipped  → lead has no URL to enrich from
--   failed   → enrichment attempted but threw an exception
-- =============================================================================

ALTER TABLE raw_leads
  ADD COLUMN IF NOT EXISTS services_offered        TEXT[]        DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS social_links            JSONB         DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS website_quality_score   INTEGER       DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS website_quality_signals JSONB         DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS enriched_description    TEXT          DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS enriched_category       TEXT          DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS enrichment_status       TEXT          NOT NULL DEFAULT 'pending',
  ADD COLUMN IF NOT EXISTS enriched_at             TIMESTAMPTZ   DEFAULT NULL;

-- Index for enrichment pass query pattern:
--   SELECT ... WHERE search_id = $1 AND enrichment_status = 'pending'
--   ORDER BY confidence_level DESC LIMIT 100
CREATE INDEX IF NOT EXISTS idx_raw_leads_enrichment
  ON raw_leads(search_id, enrichment_status, confidence_level);

-- Constraint on enrichment_status values
ALTER TABLE raw_leads
  DROP CONSTRAINT IF EXISTS chk_enrichment_status;

ALTER TABLE raw_leads
  ADD CONSTRAINT chk_enrichment_status
  CHECK (enrichment_status IN ('pending', 'enriched', 'skipped', 'failed'));

-- Documentation
COMMENT ON COLUMN raw_leads.services_offered IS
  'List of service strings extracted by Phase 6 AI enrichment pass.';
COMMENT ON COLUMN raw_leads.social_links IS
  'JSONB map of platform→URL discovered from business website HTML.';
COMMENT ON COLUMN raw_leads.website_quality_score IS
  'Rule-based score 0–100. Maps to Phase 8 FitScore: 70-100=5pts, 40-69=3pts, 1-39=1pt, 0=0pts.';
COMMENT ON COLUMN raw_leads.website_quality_signals IS
  'JSONB of individual quality signals (has_phone_visible, has_ssl, etc.)';
COMMENT ON COLUMN raw_leads.enrichment_status IS
  'pending | enriched | skipped | failed. Set by Phase 6 enrichment engine.';
COMMENT ON COLUMN raw_leads.enriched_at IS
  'Timestamp when enrichment completed for this lead.';
