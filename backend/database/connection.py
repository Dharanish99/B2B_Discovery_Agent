"""
Database connection module.

Provides the Supabase client for database operations.

This is an alias to services/supabase_client.py — the canonical singleton
is defined there. Import from either location:
    from database.connection import get_supabase_client
    from services.supabase_client import get_supabase

IMPORTANT — Service Role Key:
    The backend uses the SUPABASE_SERVICE_ROLE_KEY which bypasses Row Level
    Security (RLS) entirely. This is intentional for:
      - Background worker operations (inserting raw_leads, qualified_leads)
      - Updating search status on behalf of users
      - Reading data across user boundaries for deduplication

    The frontend uses the ANON KEY — RLS enforces data isolation there.
    NEVER expose the service role key to the frontend or browser.
"""

from services.supabase_client import get_supabase as get_supabase_client

__all__ = ["get_supabase_client"]
