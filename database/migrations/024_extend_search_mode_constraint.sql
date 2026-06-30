-- Phase 23 fix: Extend chk_search_mode to allow full_pipeline_test.
--
-- Migration 019 added chk_search_mode CHECK (search_mode IN ('normal', 'deep')).
-- Phase 23 added full_pipeline_test as a valid developer-only search mode,
-- but did not update the DB constraint — causing a 23514 violation on insert.
--
-- Safe to run multiple times: drops the old constraint first (if exists),
-- then recreates with the full set of valid values.

ALTER TABLE searches
  DROP CONSTRAINT IF EXISTS chk_search_mode;

ALTER TABLE searches
  ADD CONSTRAINT chk_search_mode
    CHECK (search_mode IN ('normal', 'deep', 'full_pipeline_test'));

COMMENT ON COLUMN searches.search_mode IS
  'Discovery mode. normal = default dynamic routing. deep = deeper validation. '
  'full_pipeline_test = developer-only; forces all enabled providers (Phase 23).';
