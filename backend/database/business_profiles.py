"""
Database access layer for business_profiles table.

All DB operations for business profiles go through this module.
The backend uses the service role client (bypasses RLS) — this is intentional.
RLS is enforced on the frontend via the anon key.

Functions follow a consistent pattern:
  - Accept typed Python arguments
  - Return plain dicts (the raw Supabase row)
  - Raise on DB errors (callers handle gracefully)
"""

import logging
from uuid import UUID

from database.connection import get_supabase_client

logger = logging.getLogger(__name__)


def create_business_profile(user_id: UUID, data: dict) -> dict:
    """
    Insert a new business_profiles row.

    Args:
        user_id: Authenticated user's UUID (from JWT — never from request body).
        data: Column values from BusinessProfileCreate (minus desired_lead_count).

    Returns:
        The newly created row as a dict.
    """
    client = get_supabase_client()
    payload = {"user_id": str(user_id), **data}

    logger.debug("Inserting business_profile for user_id=%s", user_id)
    result = client.table("business_profiles").insert(payload).execute()
    row: dict = result.data[0]
    logger.info("Created business_profile id=%s", row["id"])
    return row


def get_business_profile_by_id(profile_id: UUID, user_id: UUID) -> dict | None:
    """
    Fetch a single business profile, enforcing user ownership.

    The user_id check is a defence-in-depth measure on top of RLS.
    Returns None if not found or if it belongs to a different user.
    """
    client = get_supabase_client()
    result = (
        client.table("business_profiles")
        .select("*")
        .eq("id", str(profile_id))
        .eq("user_id", str(user_id))
        .maybe_single()
        .execute()
    )
    return result.data  # None if not found


def update_ai_profile(
    profile_id: UUID,
    ai_profile_json: dict,
    ideal_client_summary: str,
    suggested_keywords: list[str],
    market_insight: str,
) -> dict:
    """
    Write AI-generated fields back to an existing business_profiles row.

    Args:
        profile_id: UUID of the profile to update.
        ai_profile_json: Validated AIProfileOutput dict.
        ideal_client_summary: Extracted from ai_profile_json.
        suggested_keywords: Extracted from ai_profile_json.
        market_insight: Short market insight string from AI-006.

    Returns:
        The updated row as a dict.
    """
    client = get_supabase_client()
    payload = {
        "ai_profile_json": ai_profile_json,
        "ideal_client_summary": ideal_client_summary,
        "suggested_keywords": suggested_keywords,
        "market_insight": market_insight,
    }

    logger.debug("Updating AI fields for business_profile id=%s", profile_id)
    result = (
        client.table("business_profiles")
        .update(payload)
        .eq("id", str(profile_id))
        .execute()
    )
    row: dict = result.data[0]
    logger.info("Updated AI profile for id=%s", profile_id)
    return row


def list_business_profiles_for_user(user_id: UUID) -> list[dict]:
    """
    Return all business profiles owned by the given user.
    Ordered by created_at descending (newest first).
    """
    client = get_supabase_client()
    result = (
        client.table("business_profiles")
        .select("*")
        .eq("user_id", str(user_id))
        .order("created_at", desc=True)
        .execute()
    )
    return result.data or []


# Permitted keys for the PATCH endpoint — nothing outside these may be patched
_PATCH_ALLOWED_KEYS = frozenset({"target_industries", "suggested_keywords", "excluded_keywords"})


def patch_profile_arrays(
    profile_id: UUID,
    user_id: UUID,
    updates: dict,
) -> dict:
    """
    Partial UPDATE of array fields on an existing business_profiles row.

    Also syncs the same fields inside ai_profile_json JSONB so that all
    downstream pipeline stages (scoring, query generator, etc.) read the
    user-adjusted arrays, not the original AI output.

    Args:
        profile_id: UUID of the profile to patch.
        user_id:    Authenticated user UUID — ownership enforced.
        updates:    Dict containing only keys from _PATCH_ALLOWED_KEYS.
                    Keys with None values are ignored (no update for that field).

    Returns:
        The updated row as a dict.

    Raises:
        ValueError: If updates contains keys outside the permitted set.
        LookupError: If profile not found or does not belong to user.
    """
    # Guard: reject any unexpected keys
    disallowed = set(updates.keys()) - _PATCH_ALLOWED_KEYS
    if disallowed:
        raise ValueError(f"patch_profile_arrays: disallowed keys: {disallowed}")

    # Only include keys that are non-None
    payload: dict = {k: v for k, v in updates.items() if v is not None}
    if not payload:
        # Nothing to patch — fetch and return current row
        row = get_business_profile_by_id(profile_id, user_id)
        if not row:
            raise LookupError(f"Business profile {profile_id} not found for user {user_id}")
        return row

    client = get_supabase_client()

    # Fetch current ai_profile_json to merge the patched arrays into it
    current = (
        client.table("business_profiles")
        .select("ai_profile_json")
        .eq("id", str(profile_id))
        .eq("user_id", str(user_id))
        .maybe_single()
        .execute()
    )
    if not current.data:
        raise LookupError(f"Business profile {profile_id} not found for user {user_id}")

    ai_json: dict = dict(current.data.get("ai_profile_json") or {})
    for key, value in payload.items():
        ai_json[key] = value

    db_payload = {**payload, "ai_profile_json": ai_json}

    logger.debug(
        "Patching business_profile id=%s keys=%s",
        profile_id, list(payload.keys()),
    )
    result = (
        client.table("business_profiles")
        .update(db_payload)
        .eq("id", str(profile_id))
        .eq("user_id", str(user_id))
        .execute()
    )
    if not result.data:
        raise LookupError(f"Business profile {profile_id} not found for user {user_id}")

    row: dict = result.data[0]
    logger.info("Patched business_profile id=%s", profile_id)
    return row
