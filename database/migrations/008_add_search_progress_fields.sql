-- =============================================================================
-- Migration 008: Add search progress tracking fields to searches table
-- =============================================================================
-- Adds columns needed for Phase 4 job pipeline:
--   generated_queries  — AI-generated query strings stored for attribution
--   queried_at         — timestamp when query generation completed
--   completed_at       — timestamp when job reached completed/failed
-- =============================================================================

ALTER TABLE searches
  ADD COLUMN IF NOT EXISTS generated_queries  JSONB         DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS queried_at         TIMESTAMPTZ   DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS completed_at       TIMESTAMPTZ   DEFAULT NULL;

COMMENT ON COLUMN searches.generated_queries IS
  'JSON array of AI-generated search query strings (AI-003). Stored for debugging and audit.';
COMMENT ON COLUMN searches.queried_at IS
  'Timestamp when AI query generation completed (Stage 1 of pipeline).';
COMMENT ON COLUMN searches.completed_at IS
  'Timestamp when search reached completed or failed terminal state.';
