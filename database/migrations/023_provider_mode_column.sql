-- Phase 23: Full Pipeline Test Mode — Add provider_mode column to searches table.
--
-- Run this in your Supabase SQL Editor before enabling
-- ALLOW_FULL_PIPELINE_TEST_MODE=true.
--
-- This migration is safe to run multiple times (IF NOT EXISTS).
-- Existing rows default to 'auto' (normal dynamic routing — no behavior change).

ALTER TABLE searches
  ADD COLUMN IF NOT EXISTS provider_mode text DEFAULT 'auto';

COMMENT ON COLUMN searches.provider_mode IS
  'Phase 23: Provider selection mode. auto = dynamic Source Router. all_enabled = Full Pipeline Test Mode (forces all enabled providers).';
