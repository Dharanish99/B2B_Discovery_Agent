-- =============================================================================
-- Migration 005: Create export_records table
-- =============================================================================
-- Tracks every export request made by a user for a completed search.
-- The actual file is stored in Supabase Storage — this table holds the
-- metadata, status, and download link.
--
-- One search → many export_records (user may export the same search
-- multiple times, in different formats)
-- =============================================================================

-- Create export_status enum (idempotent)
DO $$ BEGIN
  CREATE TYPE export_status AS ENUM ('pending', 'generating', 'ready', 'failed');
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'export_status enum already exists, skipping.';
END $$;

-- Create export_file_type enum (idempotent)
DO $$ BEGIN
  CREATE TYPE export_file_type AS ENUM ('csv', 'xlsx');
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'export_file_type enum already exists, skipping.';
END $$;

CREATE TABLE IF NOT EXISTS export_records (
  id              UUID              DEFAULT gen_random_uuid() PRIMARY KEY,

  -- Parent search (cascade: search deletion removes all its exports)
  search_id       UUID              NOT NULL
    REFERENCES searches(id) ON DELETE CASCADE,

  -- Owner (denormalized from search for efficient RLS policy on this table)
  user_id         UUID              NOT NULL,

  -- Export configuration
  file_type       export_file_type  NOT NULL,

  -- Supabase Storage location
  storage_path    TEXT,             -- Object path in Supabase Storage bucket
  download_url    TEXT,             -- Signed or public download URL (set when status = ready)

  -- Lifecycle
  status          export_status     DEFAULT 'pending' NOT NULL,
  generated_at    TIMESTAMPTZ,      -- When the file was successfully generated

  -- Error handling
  failure_reason  TEXT,             -- Populated when status = failed

  -- Timestamps
  created_at      TIMESTAMPTZ       DEFAULT NOW() NOT NULL
);

-- Indexes for query patterns
CREATE INDEX IF NOT EXISTS idx_export_records_search_id
  ON export_records(search_id);

CREATE INDEX IF NOT EXISTS idx_export_records_user_id
  ON export_records(user_id);

CREATE INDEX IF NOT EXISTS idx_export_records_status
  ON export_records(status)
  WHERE status IN ('pending', 'generating');

-- Documentation
COMMENT ON TABLE export_records IS
  'Tracks file export requests for completed searches. Actual files stored in Supabase Storage.';
COMMENT ON COLUMN export_records.storage_path IS
  'Supabase Storage object path (e.g., exports/{user_id}/{search_id}/leads.csv).';
COMMENT ON COLUMN export_records.download_url IS
  'Signed download URL. Set when status transitions to ready. May expire — regenerate via storage API.';
COMMENT ON COLUMN export_records.user_id IS
  'Denormalized from parent search for efficient RLS enforcement on this table directly.';
