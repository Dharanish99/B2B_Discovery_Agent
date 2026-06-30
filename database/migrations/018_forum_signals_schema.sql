-- ─── Phase 18: Forum Intelligence V1 Schema ──────────────────────────────────
-- Run this in Supabase SQL Editor BEFORE enabling FORUM_SIGNALS_ENABLED=true.
-- All columns on existing tables are nullable — safe to run on live data.
-- ─────────────────────────────────────────────────────────────────────────────

-- ── 1. forum_signals table ────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS forum_signals (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    search_id               UUID NOT NULL,
    platform                TEXT NOT NULL,                  -- reddit | discourse | quora | tavily_forum | unknown
    source_type             TEXT NOT NULL DEFAULT 'forum_signal',
    thread_title            TEXT,
    thread_url              TEXT,
    post_url                TEXT,
    posted_at               TIMESTAMPTZ,
    -- Privacy: author_label is generic/optional. Never a lead identifier.
    author_label            TEXT,
    location_mentioned      TEXT,
    industry_mentioned      TEXT,
    pain_point              TEXT,
    buying_intent_score     INTEGER NOT NULL DEFAULT 0,
    sentiment_label         TEXT,                           -- positive | neutral | negative | mixed
    urgency_label           TEXT,                           -- low | medium | high
    extracted_keywords      JSONB DEFAULT '[]'::JSONB,
    mentioned_companies     JSONB DEFAULT '[]'::JSONB,
    suggested_search_queries JSONB DEFAULT '[]'::JSONB,
    raw_payload             JSONB,
    text_excerpt            TEXT,                           -- max 500 chars
    confidence_level        INTEGER NOT NULL DEFAULT 0,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- If Phase 12 already created the earlier forum_signals stub, CREATE TABLE
-- IF NOT EXISTS above will not add the Phase 18 columns. Keep this migration
-- safe for both fresh and already-migrated databases.
ALTER TABLE forum_signals
    ADD COLUMN IF NOT EXISTS source_type TEXT NOT NULL DEFAULT 'forum_signal',
    ADD COLUMN IF NOT EXISTS post_url TEXT,
    ADD COLUMN IF NOT EXISTS author_label TEXT,
    ADD COLUMN IF NOT EXISTS sentiment_label TEXT,
    ADD COLUMN IF NOT EXISTS urgency_label TEXT,
    ADD COLUMN IF NOT EXISTS suggested_search_queries JSONB DEFAULT '[]'::JSONB,
    ADD COLUMN IF NOT EXISTS text_excerpt TEXT;

-- ── 2. Indexes ────────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_forum_signals_search_id
    ON forum_signals (search_id);

CREATE INDEX IF NOT EXISTS idx_forum_signals_platform
    ON forum_signals (platform);

CREATE INDEX IF NOT EXISTS idx_forum_signals_buying_intent
    ON forum_signals (buying_intent_score DESC);

CREATE INDEX IF NOT EXISTS idx_forum_signals_created_at
    ON forum_signals (created_at DESC);

-- ── 3. Add forum summary columns to searches ──────────────────────────────────
ALTER TABLE searches
    ADD COLUMN IF NOT EXISTS forum_signals_count INTEGER DEFAULT 0,
    ADD COLUMN IF NOT EXISTS forum_market_summary TEXT,
    ADD COLUMN IF NOT EXISTS forum_keywords       JSONB DEFAULT '[]'::JSONB,
    ADD COLUMN IF NOT EXISTS forum_pain_points    JSONB DEFAULT '[]'::JSONB;

ALTER TABLE forum_signals ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "Service role full access on forum_signals" ON forum_signals;
CREATE POLICY "Service role full access on forum_signals"
    ON forum_signals FOR ALL
    USING (auth.role() = 'service_role');

-- ── 4. Verification query ─────────────────────────────────────────────────────
-- Run this to verify:
-- SELECT column_name FROM information_schema.columns
--   WHERE table_name = 'forum_signals' ORDER BY ordinal_position;
-- SELECT column_name FROM information_schema.columns
--   WHERE table_name = 'searches' AND column_name LIKE 'forum_%';
