"""
Supabase client singleton.

Provides a server-side Supabase client initialized with the service role key.
Use this client for backend operations that require elevated database privileges.

Never expose the service role key to the frontend — that is what the anon key
and Row Level Security (RLS) policies are for.

Usage:
    from services.supabase_client import get_supabase
    client = get_supabase()
    result = await client.table("some_table").select("*").execute()
"""

from functools import lru_cache

from supabase import create_client, Client
from config.settings import get_settings


@lru_cache
def get_supabase() -> Client:
    """
    Return a cached Supabase client singleton.

    The client is created once using the service role key from settings.
    Subsequent calls return the same instance.

    Returns:
        Client: Initialized Supabase Python client.

    Raises:
        Exception: If SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY are invalid.
    """
    settings = get_settings()
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
