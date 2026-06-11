-- =============================================================================
-- Migration 006: Enable Row Level Security and create access policies
-- =============================================================================
-- RLS ensures users can only access their own data via the anon/authenticated
-- key. The backend service role key bypasses all RLS policies — this is
-- intentional for background worker operations.
--
-- IMPORTANT: Run this AFTER tables 001-005 have been created.
--
-- Pattern for idempotent policy creation:
--   DO $$ BEGIN CREATE POLICY ...; EXCEPTION WHEN duplicate_object THEN NULL; END $$;
--   (PostgreSQL does not support CREATE POLICY IF NOT EXISTS)
-- =============================================================================

-- =============================================================================
-- Enable RLS on all user-owned tables
-- =============================================================================

ALTER TABLE business_profiles  ENABLE ROW LEVEL SECURITY;
ALTER TABLE searches           ENABLE ROW LEVEL SECURITY;
ALTER TABLE raw_leads          ENABLE ROW LEVEL SECURITY;
ALTER TABLE qualified_leads    ENABLE ROW LEVEL SECURITY;
ALTER TABLE export_records     ENABLE ROW LEVEL SECURITY;

-- =============================================================================
-- business_profiles policies
-- =============================================================================
-- Users can only SELECT, INSERT, UPDATE, DELETE their own profiles.
-- auth.uid() returns the currently authenticated user's UUID.

DO $$ BEGIN
  CREATE POLICY "Users can manage own business profiles"
  ON business_profiles
  FOR ALL
  TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'Policy "Users can manage own business profiles" already exists, skipping.';
END $$;

-- =============================================================================
-- searches policies
-- =============================================================================

DO $$ BEGIN
  CREATE POLICY "Users can manage own searches"
  ON searches
  FOR ALL
  TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'Policy "Users can manage own searches" already exists, skipping.';
END $$;

-- =============================================================================
-- raw_leads policies
-- =============================================================================
-- raw_leads has no direct user_id — access is granted by checking if the
-- parent search belongs to the authenticated user. This join-based policy
-- is efficient due to the idx_searches_user_id index.

DO $$ BEGIN
  CREATE POLICY "Users can access raw leads from own searches"
  ON raw_leads
  FOR ALL
  TO authenticated
  USING (
    search_id IN (
      SELECT id FROM searches WHERE user_id = auth.uid()
    )
  );
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'Policy "Users can access raw leads from own searches" already exists, skipping.';
END $$;

-- =============================================================================
-- qualified_leads policies
-- =============================================================================

DO $$ BEGIN
  CREATE POLICY "Users can access qualified leads from own searches"
  ON qualified_leads
  FOR ALL
  TO authenticated
  USING (
    search_id IN (
      SELECT id FROM searches WHERE user_id = auth.uid()
    )
  );
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'Policy "Users can access qualified leads from own searches" already exists, skipping.';
END $$;

-- =============================================================================
-- export_records policies
-- =============================================================================

DO $$ BEGIN
  CREATE POLICY "Users can manage own export records"
  ON export_records
  FOR ALL
  TO authenticated
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);
EXCEPTION
  WHEN duplicate_object THEN
    RAISE NOTICE 'Policy "Users can manage own export records" already exists, skipping.';
END $$;

-- =============================================================================
-- Service Role Note (for documentation — no SQL action needed)
-- =============================================================================
-- The Supabase service role key bypasses ALL RLS policies automatically.
-- The backend Python client uses SUPABASE_SERVICE_ROLE_KEY and therefore
-- can read/write any row across all tables. This is required for:
--   - Worker inserting raw_leads discovered during a search
--   - Worker inserting qualified_leads after AI processing
--   - Worker updating search status (running → completed/failed)
--   - Worker populating progress_stage and result counters
--
-- The frontend uses SUPABASE_ANON_KEY — subject to all RLS policies above.
-- Users will always see only their own data through the frontend.
--
-- To verify service role bypass, connect via psql with service role and run:
--   SELECT COUNT(*) FROM business_profiles; -- should return all rows
-- =============================================================================
