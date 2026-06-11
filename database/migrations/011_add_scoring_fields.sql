-- =============================================================================
-- Migration 011: Add Phase 8 scoring fields
-- =============================================================================
-- Adds:
--   qualified_leads.factor_breakdown  JSONB  — per-factor score breakdown
--   searches.hot_leads_count          INTEGER — count of Hot leads after scoring
--   searches.warm_leads_count         INTEGER — count of Warm leads after scoring
--
-- fit_score, label, match_reason, suggested_action, rank were added in
-- Migration 010 (or earlier in 004). This migration only adds what is missing.
-- =============================================================================

-- ── qualified_leads: add factor_breakdown ─────────────────────────────────────

ALTER TABLE qualified_leads
  ADD COLUMN IF NOT EXISTS factor_breakdown JSONB DEFAULT NULL;

COMMENT ON COLUMN qualified_leads.factor_breakdown IS
  'Phase 8 scoring: JSON object mapping each of the 8 factor names to their '
  'weighted sub-score contribution. Sum equals fit_score (±1 rounding). '
  'Keys: location_match, industry_match, service_need_match, contact_availability, '
  'source_confidence, website_presence, business_size_fit, keyword_relevance.';

-- ── searches: add hot/warm lead counts ───────────────────────────────────────

ALTER TABLE searches
  ADD COLUMN IF NOT EXISTS hot_leads_count  INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS warm_leads_count INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN searches.hot_leads_count IS
  'Count of qualified leads labelled "Hot Lead" (fit_score >= 85) after Phase 8 scoring.';
COMMENT ON COLUMN searches.warm_leads_count IS
  'Count of qualified leads labelled "Warm Lead" (fit_score 70–84) after Phase 8 scoring.';

-- ── Performance index for scoring dashboard queries ───────────────────────────

-- Efficient retrieval of leads by label within a search (for Phase 9 dashboard)
CREATE INDEX IF NOT EXISTS idx_qualified_leads_label
  ON qualified_leads(search_id, label);
