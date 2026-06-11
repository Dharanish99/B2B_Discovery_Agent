-- Phase 12: Discovery & Enrichment V2 Schema Migration
-- Run this once in Supabase SQL editor (or via run_migrations.py)
-- All statements use IF NOT EXISTS / ADD COLUMN IF NOT EXISTS to be safe

-- ─── 1. Add V2 columns to raw_leads ──────────────────────────────────────────
ALTER TABLE raw_leads
  ADD COLUMN IF NOT EXISTS source_platform     TEXT,
  ADD COLUMN IF NOT EXISTS external_source_id  TEXT,
  ADD COLUMN IF NOT EXISTS source_confidence   INTEGER DEFAULT 0,
  ADD COLUMN IF NOT EXISTS raw_payload         JSONB,
  ADD COLUMN IF NOT EXISTS normalized_payload  JSONB,
  ADD COLUMN IF NOT EXISTS sources_found       JSONB DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS data_conflicts      JSONB DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS enrichment_summary  TEXT;

-- ─── 2. Add V2 columns to qualified_leads ────────────────────────────────────
ALTER TABLE qualified_leads
  ADD COLUMN IF NOT EXISTS source_confidence        INTEGER DEFAULT 0,
  ADD COLUMN IF NOT EXISTS sources_found            JSONB DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS merged_from_raw_lead_ids JSONB DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS data_conflicts           JSONB DEFAULT '[]'::jsonb,
  ADD COLUMN IF NOT EXISTS enrichment_summary       TEXT;

-- ─── 3. Create lead_source_records table ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS lead_source_records (
  id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  search_id               UUID NOT NULL,
  raw_lead_id             UUID,
  qualified_lead_id       UUID,
  source_type             TEXT NOT NULL,
  source_platform         TEXT,
  source_url              TEXT,
  external_id             TEXT,
  raw_payload             JSONB,
  normalized_payload      JSONB,
  confidence_contribution INTEGER DEFAULT 0,
  created_at              TIMESTAMPTZ DEFAULT NOW()
);

-- Index for efficient lookups by search and lead
CREATE INDEX IF NOT EXISTS idx_lead_source_records_search_id
  ON lead_source_records(search_id);
CREATE INDEX IF NOT EXISTS idx_lead_source_records_raw_lead_id
  ON lead_source_records(raw_lead_id);

-- ─── 4. Create forum_signals table (stub — not fully integrated yet) ─────────
CREATE TABLE IF NOT EXISTS forum_signals (
  id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  search_id            UUID NOT NULL,
  platform             TEXT NOT NULL,
  thread_title         TEXT,
  thread_url           TEXT,
  posted_at            TIMESTAMPTZ,
  location_mentioned   TEXT,
  industry_mentioned   TEXT,
  pain_point           TEXT,
  buying_intent_score  INTEGER DEFAULT 0,
  extracted_keywords   JSONB DEFAULT '[]'::jsonb,
  mentioned_companies  JSONB DEFAULT '[]'::jsonb,
  confidence_level     INTEGER DEFAULT 0,
  raw_payload          JSONB,
  created_at           TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_forum_signals_search_id
  ON forum_signals(search_id);

-- ─── 5. RLS policies for new tables ──────────────────────────────────────────
-- lead_source_records: service role only (no user-facing RLS needed yet)
ALTER TABLE lead_source_records ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "Service role full access on lead_source_records" ON lead_source_records;
CREATE POLICY "Service role full access on lead_source_records"
  ON lead_source_records FOR ALL
  USING (auth.role() = 'service_role');

-- forum_signals: service role only
ALTER TABLE forum_signals ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "Service role full access on forum_signals" ON forum_signals;
CREATE POLICY "Service role full access on forum_signals"
  ON forum_signals FOR ALL
  USING (auth.role() = 'service_role');
