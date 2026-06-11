-- =============================================================================
-- Migration 007: Add market_insight column to business_profiles
-- =============================================================================
-- Stores the AI-generated market insight text produced by AI-006.
-- Separate column from ai_profile_json for easy querying and display.
-- =============================================================================

ALTER TABLE business_profiles
  ADD COLUMN IF NOT EXISTS market_insight TEXT;

COMMENT ON COLUMN business_profiles.market_insight IS
  'AI-generated market insight (AI-006): 2-3 sentences about the opportunity '
  'in the target segment and location. Populated after AI profiling.';
