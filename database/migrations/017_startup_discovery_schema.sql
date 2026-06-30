-- Migration 017: Startup Discovery V1 Schema
-- Phase 17 — Add startup-specific columns to raw_leads and qualified_leads.
--
-- All columns are nullable with safe defaults.
-- Existing rows are unaffected (all new columns default to null/empty).
-- Apply this migration in Supabase SQL Editor.
--
-- WARNING: Run this BEFORE enabling STARTUP_SOURCES_ENABLED=true.

-- ── raw_leads table ──────────────────────────────────────────────────────────

ALTER TABLE raw_leads
  ADD COLUMN IF NOT EXISTS startup_enrichment    JSONB    DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS startup_stage         TEXT,
  ADD COLUMN IF NOT EXISTS startup_sector        TEXT,
  ADD COLUMN IF NOT EXISTS startup_funding_status TEXT,
  ADD COLUMN IF NOT EXISTS startup_founders      JSONB    DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS startup_investors     JSONB    DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS startup_founded_year  INTEGER,
  ADD COLUMN IF NOT EXISTS startup_city          TEXT,
  ADD COLUMN IF NOT EXISTS startup_country       TEXT,
  ADD COLUMN IF NOT EXISTS startup_website       TEXT,
  ADD COLUMN IF NOT EXISTS dpiit_recognized      BOOLEAN,
  ADD COLUMN IF NOT EXISTS startup_source_confidence INTEGER DEFAULT 0;

-- ── qualified_leads table ────────────────────────────────────────────────────

ALTER TABLE qualified_leads
  ADD COLUMN IF NOT EXISTS startup_enrichment    JSONB    DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS startup_stage         TEXT,
  ADD COLUMN IF NOT EXISTS startup_sector        TEXT,
  ADD COLUMN IF NOT EXISTS startup_funding_status TEXT,
  ADD COLUMN IF NOT EXISTS startup_founders      JSONB    DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS startup_investors     JSONB    DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS startup_founded_year  INTEGER,
  ADD COLUMN IF NOT EXISTS startup_city          TEXT,
  ADD COLUMN IF NOT EXISTS startup_country       TEXT,
  ADD COLUMN IF NOT EXISTS startup_website       TEXT,
  ADD COLUMN IF NOT EXISTS dpiit_recognized      BOOLEAN,
  ADD COLUMN IF NOT EXISTS startup_source_confidence INTEGER DEFAULT 0;

-- ── Indexes ──────────────────────────────────────────────────────────────────

-- Index on startup_sector for filtered dashboard queries
CREATE INDEX IF NOT EXISTS idx_raw_leads_startup_sector
  ON raw_leads (startup_sector)
  WHERE startup_sector IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_qualified_leads_startup_sector
  ON qualified_leads (startup_sector)
  WHERE startup_sector IS NOT NULL;

-- Index on dpiit_recognized for DPIIT-filtered queries
CREATE INDEX IF NOT EXISTS idx_raw_leads_dpiit_recognized
  ON raw_leads (dpiit_recognized)
  WHERE dpiit_recognized = TRUE;

CREATE INDEX IF NOT EXISTS idx_qualified_leads_dpiit_recognized
  ON qualified_leads (dpiit_recognized)
  WHERE dpiit_recognized = TRUE;

-- ── Comments ─────────────────────────────────────────────────────────────────

COMMENT ON COLUMN raw_leads.startup_enrichment IS
  'Phase 17: Full startup enrichment JSON (sector, funding, founders, investors, etc.)';
COMMENT ON COLUMN raw_leads.startup_source_confidence IS
  'Phase 17: Data quality score for startup lead (0-100). Separate from fit_score.';
COMMENT ON COLUMN raw_leads.dpiit_recognized IS
  'Phase 17: True if startup has DPIIT recognition number confirmed via reliable source.';

COMMENT ON COLUMN qualified_leads.startup_enrichment IS
  'Phase 17: Full startup enrichment JSON (sector, funding, founders, investors, etc.)';
COMMENT ON COLUMN qualified_leads.startup_source_confidence IS
  'Phase 17: Data quality score for startup lead (0-100). Separate from fit_score.';
COMMENT ON COLUMN qualified_leads.dpiit_recognized IS
  'Phase 17: True if startup has DPIIT recognition number confirmed via reliable source.';
