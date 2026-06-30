-- Phase 22: Backend Observability, Search Trace Logs, and Transparent Pipeline Debugging
-- Safe to run on existing databases. Adds per-search trace event storage.

CREATE TABLE IF NOT EXISTS search_trace_events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  search_id UUID NOT NULL REFERENCES searches(id) ON DELETE CASCADE,
  event_index INTEGER NOT NULL,
  stage TEXT NOT NULL,
  event_type TEXT NOT NULL,
  status TEXT NOT NULL,
  severity TEXT NOT NULL,
  message TEXT NOT NULL,
  provider TEXT,
  source_type TEXT,
  duration_ms INTEGER,
  counts JSONB NOT NULL DEFAULT '{}'::jsonb,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  error_code TEXT,
  error_message TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT uq_search_trace_event_index UNIQUE (search_id, event_index)
);

CREATE INDEX IF NOT EXISTS idx_search_trace_events_search_id
  ON search_trace_events(search_id);

CREATE INDEX IF NOT EXISTS idx_search_trace_events_search_event_index
  ON search_trace_events(search_id, event_index);

CREATE INDEX IF NOT EXISTS idx_search_trace_events_search_stage
  ON search_trace_events(search_id, stage);

CREATE INDEX IF NOT EXISTS idx_search_trace_events_search_severity
  ON search_trace_events(search_id, severity);

ALTER TABLE searches
  ADD COLUMN IF NOT EXISTS trace_summary JSONB DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS last_trace_event TEXT,
  ADD COLUMN IF NOT EXISTS trace_event_count INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS pipeline_debug_enabled BOOLEAN NOT NULL DEFAULT false;

COMMENT ON TABLE search_trace_events IS
  'Structured per-search pipeline trace events for debugging source routing, providers, enrichment, scoring, and exports.';
COMMENT ON COLUMN search_trace_events.metadata IS
  'Sanitized JSON metadata only. Do not store raw payloads, full HTML, full prompts, tokens, or secrets.';
COMMENT ON COLUMN searches.trace_summary IS
  'Compact human-readable summary built from search_trace_events.';
