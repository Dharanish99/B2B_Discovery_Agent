-- Phase 20: Dynamic Pipeline Controls and Search Mode Routing
-- Safe to run on existing databases. Existing searches default to normal mode.

ALTER TABLE searches
  ADD COLUMN IF NOT EXISTS search_mode TEXT NOT NULL DEFAULT 'normal',
  ADD COLUMN IF NOT EXISTS detected_search_type TEXT,
  ADD COLUMN IF NOT EXISTS selected_sources JSONB NOT NULL DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS skipped_sources JSONB NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS source_router_decision JSONB;

DO $$ BEGIN
  ALTER TABLE searches
    ADD CONSTRAINT chk_search_mode
    CHECK (search_mode IN ('normal', 'deep'));
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'chk_search_mode already exists, skipping.';
END $$;

CREATE INDEX IF NOT EXISTS idx_searches_search_mode
  ON searches(search_mode);

CREATE INDEX IF NOT EXISTS idx_searches_detected_search_type
  ON searches(detected_search_type)
  WHERE detected_search_type IS NOT NULL;

COMMENT ON COLUMN searches.search_mode IS
  'User-selected search mode: normal or deep. Env flags still control global capability availability.';
COMMENT ON COLUMN searches.detected_search_type IS
  'Source Router classification for this search, e.g. local_service_business or startup_discovery.';
COMMENT ON COLUMN searches.selected_sources IS
  'Source types selected by the Source Router for this search.';
COMMENT ON COLUMN searches.skipped_sources IS
  'Source types skipped by router/registry with user-safe reasons.';
COMMENT ON COLUMN searches.source_router_decision IS
  'Full Source Router decision JSON for pipeline transparency and debugging.';
