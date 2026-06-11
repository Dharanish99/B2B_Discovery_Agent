-- =============================================================================
-- Migration 001: Create business_profiles table
-- =============================================================================
-- Stores AI-generated business profiles that define who the user is looking
-- for. Each user can have multiple profiles (e.g., different business types).
--
-- One user → many business profiles
-- One business profile → many searches
-- =============================================================================

-- Ensure pgcrypto is available for gen_random_uuid() on older Supabase instances.
-- On Supabase (PostgreSQL 14+), gen_random_uuid() is built-in; this is a safety net.
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS business_profiles (
  id                    UUID        DEFAULT gen_random_uuid() PRIMARY KEY,

  -- Owner reference — links to Supabase Auth user table.
  -- Not a hard FK to auth.users because Supabase manages that table internally;
  -- RLS policy enforces ownership by matching auth.uid().
  user_id               UUID        NOT NULL,

  -- Core business identity
  business_name         TEXT        NOT NULL,
  business_description  TEXT,

  -- What this business does / offers (array of strings)
  services              TEXT[],

  -- Who they are trying to sell to
  target_client_types   TEXT[],
  target_industries     TEXT[],
  target_location       TEXT        NOT NULL,

  -- AI-generated search strategy
  suggested_keywords    TEXT[],
  excluded_keywords     TEXT[],

  -- Full structured AI profile output (JSON for flexibility)
  ai_profile_json       JSONB,

  -- Human-readable summary of the ideal client
  ideal_client_summary  TEXT,

  -- Timestamps
  created_at            TIMESTAMPTZ DEFAULT NOW() NOT NULL,
  updated_at            TIMESTAMPTZ DEFAULT NOW() NOT NULL
);

-- Index for efficient lookup of all profiles belonging to a user
CREATE INDEX IF NOT EXISTS idx_business_profiles_user_id
  ON business_profiles(user_id);

-- Comment for documentation
COMMENT ON TABLE business_profiles IS
  'AI-generated business profiles defining who the user wants to find as leads.';
COMMENT ON COLUMN business_profiles.user_id IS
  'References auth.users(id). RLS enforces user can only access their own rows.';
COMMENT ON COLUMN business_profiles.ai_profile_json IS
  'Full structured AI-generated profile stored as JSONB for schema flexibility.';
COMMENT ON COLUMN business_profiles.services IS
  'Array of services the user''s business provides. Used to match against potential clients.';
