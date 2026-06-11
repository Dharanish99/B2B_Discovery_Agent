-- =============================================================================
-- Migration 011: AI Summary column + ai_interactions table (Phase 10)
-- =============================================================================
-- Adds:
--   1. searches.ai_summary TEXT  — cached AI report summary per search
--   2. ai_interactions table     — audit log for Ask AI + summary generation
--
-- Run this in the Supabase SQL Editor or via migration runner.
-- All statements are idempotent (IF NOT EXISTS / IF EXISTS guards).
-- =============================================================================

-- ── 1. Add ai_summary column to searches ──────────────────────────────────────

ALTER TABLE searches
  ADD COLUMN IF NOT EXISTS ai_summary TEXT DEFAULT NULL;

COMMENT ON COLUMN searches.ai_summary IS
  'AI-generated report summary (Phase 10 AI-007). Populated once per search after '
  'completion by the worker. Null = not yet generated or generation failed.';

-- ── 2. Create ai_interactions table ──────────────────────────────────────────

CREATE TABLE IF NOT EXISTS ai_interactions (
  id               UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  search_id        UUID         NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
  user_id          UUID         NOT NULL,
  interaction_type VARCHAR(50)  NOT NULL,
  prompt           TEXT         NOT NULL,
  response         TEXT,
  model_used       VARCHAR(100),
  created_at       TIMESTAMPTZ  NOT NULL DEFAULT now(),

  CONSTRAINT chk_interaction_type
    CHECK (interaction_type IN ('ask_ai', 'report_summary'))
);

-- Index for lookup by search / user
CREATE INDEX IF NOT EXISTS idx_ai_interactions_search_id
  ON ai_interactions(search_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_interactions_user_id
  ON ai_interactions(user_id, created_at DESC);

-- ── 3. Row Level Security ──────────────────────────────────────────────────────

ALTER TABLE ai_interactions ENABLE ROW LEVEL SECURITY;

-- Drop existing policies if present (idempotent re-run)
DROP POLICY IF EXISTS "Users can read own ai_interactions" ON ai_interactions;

-- Users may SELECT their own rows; service role handles INSERTs
CREATE POLICY "Users can read own ai_interactions"
  ON ai_interactions
  FOR SELECT
  USING (user_id = auth.uid());

-- ── 4. Column comments ────────────────────────────────────────────────────────

COMMENT ON TABLE ai_interactions IS
  'Audit log for AI interactions (Ask AI + report summary). '
  'Not shown to users in MVP — backend audit trail only.';

COMMENT ON COLUMN ai_interactions.interaction_type IS
  'Type of AI call: ask_ai | report_summary';

COMMENT ON COLUMN ai_interactions.prompt IS
  'For ask_ai: the raw user question. For report_summary: a descriptor tag.';

COMMENT ON COLUMN ai_interactions.response IS
  'The AI response text returned to the user or stored on the search record.';
