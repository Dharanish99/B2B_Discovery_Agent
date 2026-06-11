"""
Business Profiles API routes (BE-003, BE-004).

Endpoints:
  POST  /api/v1/business-profiles/         — Create profile + run AI profiling + enrichment
  GET   /api/v1/business-profiles/{id}     — Fetch profile by ID (owner only)
  GET   /api/v1/business-profiles/         — List all profiles for current user
  PATCH /api/v1/business-profiles/{id}     — Patch target_industries, suggested_keywords,
                                             excluded_keywords (owner only)

Authentication:
  All endpoints require a valid Supabase JWT in the Authorization header.
  The user_id is always extracted from the verified JWT — never from the
  request body or query parameters.

AI Failure Handling:
  If the AI profiler or market insight generator fails (e.g. provider
  unreachable), the profile is still saved and HTTP 201 is returned.
  ai_profile_json will be null. The frontend handles this case gracefully.

  If enrichment fails, the original ai_profile is used unchanged (WARNING logged).
  Profile creation never fails because of enrichment.
"""

import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from database.business_profiles import (
    create_business_profile,
    get_business_profile_by_id,
    list_business_profiles_for_user,
    patch_profile_arrays,
    update_ai_profile,
)
from middleware.auth import get_current_user
from schemas.business_profile import (
    BusinessProfileCreate,
    BusinessProfilePatch,
    BusinessProfileResponse,
    EnrichmentSuggestions,
)
from services.business_profiler import enrich_business_profile, generate_business_profile
from services.market_insight import generate_market_insight

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/business-profiles", tags=["Business Profiles"])


@router.post(
    "/",
    response_model=BusinessProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new business profile and generate AI discovery profile",
)
async def create_profile(
    body: BusinessProfileCreate,
    user_id: UUID = Depends(get_current_user),
) -> BusinessProfileResponse:
    """
    Create a business profile, trigger AI profiling + enrichment + market insight,
    save AI output to the database, and return the complete profile.

    Flow:
      1. INSERT raw profile
      2. generate_business_profile() → structured ai_profile
      3. enrich_business_profile()   → expanded ai_profile (never raises)
      4. generate_market_insight()   → market paragraph
      5. update_ai_profile()         → DB UPDATE
      6. Calculate enrichment_suggestions diff
      7. Return response with enrichment_suggestions

    The `user_id` is sourced exclusively from the verified JWT — never from
    the request body. The `desired_lead_count` field is not stored in the DB.

    On AI failure, the profile is still returned with ai_profile_json=null
    and market_insight=null. The frontend must handle this gracefully.
    """
    # ── 1. Persist the base profile ──────────────────────────────────────────
    profile_data = body.model_dump(exclude={"desired_lead_count"})
    try:
        saved = create_business_profile(user_id, profile_data)
    except Exception as exc:
        logger.error("Failed to create business_profile in DB: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save business profile. Please try again.",
        )

    profile_id = UUID(saved["id"])

    # ── 2. AI profiling + enrichment (graceful degradation on failure) ────────
    try:
        # Step 2a: Structure the raw input into ai_profile_json
        ai_profile_model = await generate_business_profile(body)
        original_profile  = ai_profile_model.model_dump()

        # Step 2b: Enrich — expands industries, keywords, exclusions
        #          Never raises; returns original profile on any failure.
        enriched_profile = await enrich_business_profile(original_profile)

        # Step 2c: Reconstruct AIProfileOutput from enriched dict for market_insight
        #          AIProfileOutput has extra='ignore' so enrichment_applied key is dropped safely.
        from schemas.business_profile import AIProfileOutput as _AIProfileOutput
        enriched_model = _AIProfileOutput(**enriched_profile)

        # Step 2d: Market insight uses the enriched profile for richer context
        market_insight = await generate_market_insight(enriched_model)

        # Step 2e: Persist enriched profile + market insight
        updated = update_ai_profile(
            profile_id=profile_id,
            ai_profile_json=enriched_profile,
            ideal_client_summary=enriched_model.ideal_client_summary,
            suggested_keywords=enriched_model.suggested_keywords,
            market_insight=market_insight,
        )

        # Step 2f: Calculate what the enrichment pass actually added
        orig_industries  = set(original_profile.get("target_industries") or [])
        orig_keywords    = set(kw.lower() for kw in (original_profile.get("suggested_keywords") or []))
        orig_exclusions  = set(ex.lower() for ex in (original_profile.get("excluded_keywords") or []))

        enr_industries   = enriched_profile.get("target_industries") or []
        enr_keywords     = enriched_profile.get("suggested_keywords") or []
        enr_exclusions   = enriched_profile.get("excluded_keywords") or []

        added_industries = [x for x in enr_industries  if x not in orig_industries]
        added_keywords   = [x for x in enr_keywords    if x not in orig_keywords]
        added_exclusions = [x for x in enr_exclusions  if x not in orig_exclusions]

        enrichment_suggestions: EnrichmentSuggestions | None = None
        if enriched_profile.get("enrichment_applied"):
            enrichment_suggestions = EnrichmentSuggestions(
                added_industries=added_industries,
                added_keywords=added_keywords,
                added_exclusions=added_exclusions,
            )

        response_data = BusinessProfileResponse(**updated)
        response_data.enrichment_suggestions = enrichment_suggestions
        return response_data

    except Exception as exc:
        logger.error(
            "AI profiling failed for profile_id=%s (non-fatal): %s",
            profile_id,
            exc,
        )
        # Return the saved profile without AI data — no 500
        return BusinessProfileResponse(**saved)


@router.get(
    "/",
    response_model=list[BusinessProfileResponse],
    summary="List all business profiles for the authenticated user",
)
async def list_profiles(
    user_id: UUID = Depends(get_current_user),
) -> list[BusinessProfileResponse]:
    """Return all profiles owned by the authenticated user, newest first."""
    profiles = list_business_profiles_for_user(user_id)
    return [BusinessProfileResponse(**p) for p in profiles]


@router.get(
    "/{profile_id}",
    response_model=BusinessProfileResponse,
    summary="Fetch a business profile by ID (owner only)",
)
async def get_profile(
    profile_id: UUID,
    user_id: UUID = Depends(get_current_user),
) -> BusinessProfileResponse:
    """
    Fetch a single business profile.

    Returns 404 if the profile does not exist OR belongs to a different user.
    This intentionally hides the existence of other users' profiles.
    """
    profile = get_business_profile_by_id(profile_id, user_id)
    if not profile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business profile not found.",
        )
    return BusinessProfileResponse(**profile)


@router.patch(
    "/{profile_id}",
    response_model=BusinessProfileResponse,
    summary="Patch target_industries, suggested_keywords, or excluded_keywords (owner only)",
)
async def patch_profile(
    profile_id: UUID,
    body: BusinessProfilePatch,
    user_id: UUID = Depends(get_current_user),
) -> BusinessProfileResponse:
    """
    Partially update the three enrichment array fields on a business profile.

    Permitted fields: target_industries, suggested_keywords, excluded_keywords.
    Any other field in the request body causes a 422 Unprocessable Entity
    (enforced by BusinessProfilePatch schema with extra='forbid').

    Both the top-level DB columns AND the ai_profile_json JSONB are updated
    to keep downstream pipeline stages in sync.

    Returns 404 if not found or owned by a different user.
    """
    updates = body.model_dump(exclude_none=True)

    try:
        updated = patch_profile_arrays(
            profile_id=profile_id,
            user_id=user_id,
            updates=updates,
        )
    except LookupError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business profile not found.",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except Exception as exc:
        logger.error("patch_profile failed for profile_id=%s: %s", profile_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update business profile. Please try again.",
        )

    return BusinessProfileResponse(**updated)
