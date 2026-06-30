"""
Result Context Builder (Phase 10 — AI-008 core).

Shared utility used by both report_summary_service and ask_ai_service to
build a compact, token-efficient context payload from the database.

Context structure:
  - business_profile: type, services, target customers/location/industries, summary
  - search_summary:   raw/qualified/duplicates/hot/warm counts + location
  - top_leads:        top 20 by fit_score with boolean contact flags

All string fields are truncated to their documented limits.
Context size is estimated and logged as a warning if it exceeds 3000 tokens.

Provides:
  build_context(search_id)    → dict
  context_to_prompt_string(ctx) → str   (labelled plain-text, not raw JSON)
"""

import logging
from typing import Optional

from services.supabase_client import get_supabase

logger = logging.getLogger(__name__)

# ── Truncation limits ─────────────────────────────────────────────────────────
_MAX_FIELD_CHARS   = 500    # Per text field in business profile
_MAX_REASON_CHARS  = 200    # Per match_reason in lead list
_MAX_LEADS         = 20     # Maximum leads included in context
_TOKEN_WARNING     = 3000   # Warn if estimated token count exceeds this


# ── Helpers ───────────────────────────────────────────────────────────────────

def _trunc(value: Optional[str], limit: int = _MAX_FIELD_CHARS) -> Optional[str]:
    """Truncate a string to limit chars. Returns None unchanged."""
    if value and len(value) > limit:
        return value[:limit] + "…"
    return value


def _estimate_tokens(text: str) -> int:
    """Very rough token estimate: ~4 chars per token."""
    return len(text) // 4


# ── Main builder ──────────────────────────────────────────────────────────────

def build_context(search_id: str) -> dict:
    """
    Fetch and assemble the structured context payload for AI features.

    Args:
        search_id: UUID string of the completed search.

    Returns:
        dict with keys: business_profile, search_summary, top_leads.
        Returns an empty-leads context dict rather than raising on DB errors.

    Raises:
        Exception: On unrecoverable DB errors (caller wraps in try/except).
    """
    client = get_supabase()

    # ── 1. Fetch search + joined business profile ─────────────────────────────
    search_result = (
        client.table("searches")
        .select(
            "id, location, raw_leads_found, qualified_leads, duplicates_removed, "
            "hot_leads_count, warm_leads_count, business_profile_id, "
            "forum_signals_count, forum_market_summary, forum_keywords, forum_pain_points, "
            "business_profiles(business_description, services, target_client_types, "
            "target_industries, target_location, ideal_client_summary, business_name)"
        )
        .eq("id", search_id)
        .maybe_single()
        .execute()
    )

    if not search_result.data:
        logger.warning("[context_builder] No search found for search_id=%s", search_id)
        return _empty_context(search_id)

    search = search_result.data
    profile: dict = search.get("business_profiles") or {}

    # ── 2. Build business_profile section ─────────────────────────────────────
    services = profile.get("services")
    if isinstance(services, list):
        services = ", ".join(services)
    industries = profile.get("target_industries")
    if isinstance(industries, list):
        industries = ", ".join(industries)
    customers = profile.get("target_client_types")
    if isinstance(customers, list):
        customers = ", ".join(customers)

    business_profile = {
        "business_name":    profile.get("business_name"),
        "business_type":    profile.get("business_description"),
        "services_offered": _trunc(services),
        "target_customers": _trunc(customers),
        "target_location":  profile.get("target_location"),
        "target_industries": industries,
        "ideal_client_summary": _trunc(profile.get("ideal_client_summary")),
    }

    # ── 3. Build search_summary section ───────────────────────────────────────
    search_summary = {
        "location":          search.get("location"),
        "raw_leads_found":   search.get("raw_leads_found", 0),
        "qualified_leads":   search.get("qualified_leads", 0),
        "duplicates_removed":search.get("duplicates_removed", 0),
        "hot_leads_count":   search.get("hot_leads_count", 0),
        "warm_leads_count":  search.get("warm_leads_count", 0),
    }

    # ── 4. Fetch top 20 leads by fit_score ────────────────────────────────────
    leads_result = (
        client.table("qualified_leads")
        .select(
            "business_name, category, location, fit_score, label, match_reason, "
            "phone, email, website"
        )
        .eq("search_id", search_id)
        .order("fit_score", desc=True)
        .limit(_MAX_LEADS)
        .execute()
    )

    raw_leads = leads_result.data or []
    top_leads = []
    for idx, lead in enumerate(raw_leads):
        top_leads.append({
            "rank":          idx + 1,
            "business_name": lead.get("business_name"),
            "category":      lead.get("category"),
            "location":      lead.get("location"),
            "fit_score":     lead.get("fit_score"),
            "label":         lead.get("label"),
            "match_reason":  _trunc(lead.get("match_reason"), _MAX_REASON_CHARS),
            "has_phone":     lead.get("phone") is not None,
            "has_email":     lead.get("email") is not None,
            "has_website":   lead.get("website") is not None,
        })

    # ── 5. Build compact forum context (if available) ────────────────────────
    forum_context = None
    forum_signals_count = search.get("forum_signals_count") or 0
    if forum_signals_count > 0:
        raw_keywords   = search.get("forum_keywords") or []
        raw_pain_points = search.get("forum_pain_points") or []
        # Fetch up to 3 high-intent excerpts
        try:
            from services.forum.forum_signals_repository import get_forum_signals_for_search
            high_intent = get_forum_signals_for_search(
                search_id, min_score=70, limit=3
            )
        except Exception:
            high_intent = []

        forum_context = {
            "forum_signals_count":     forum_signals_count,
            "top_pain_points":         raw_pain_points[:5],
            "top_keywords":            raw_keywords[:10],
            "high_intent_examples":    [
                {
                    "platform": r.get("platform", ""),
                    "score":    r.get("buying_intent_score", 0),
                    "excerpt":  _trunc(r.get("text_excerpt"), 300),
                }
                for r in high_intent[:3]
            ],
            "forum_market_summary": _trunc(
                search.get("forum_market_summary"), _MAX_FIELD_CHARS
            ),
        }

    context = {
        "business_profile": business_profile,
        "search_summary":   search_summary,
        "top_leads":        top_leads,
    }
    if forum_context:
        context["forum_context"] = forum_context

    # ── 5. Token size warning ─────────────────────────────────────────────────
    ctx_str = context_to_prompt_string(context)
    estimated_tokens = _estimate_tokens(ctx_str)
    if estimated_tokens > _TOKEN_WARNING:
        logger.warning(
            "[context_builder] Context may be large: ~%d estimated tokens for search_id=%s",
            estimated_tokens, search_id,
        )

    logger.debug(
        "[context_builder] Built context: search_id=%s leads=%d ~%d tokens",
        search_id, len(top_leads), estimated_tokens,
    )
    return context


def _empty_context(search_id: str) -> dict:
    """Return a minimal context when no data is available."""
    return {
        "business_profile": {},
        "search_summary":   {"location": None, "raw_leads_found": 0, "qualified_leads": 0,
                              "duplicates_removed": 0, "hot_leads_count": 0, "warm_leads_count": 0},
        "top_leads":        [],
    }


# ── Context serialiser ────────────────────────────────────────────────────────

def context_to_prompt_string(context: dict) -> str:
    """
    Serialise the context dict into a clean, labelled plain-text string.

    Produces a format that models can parse easily — NOT raw JSON.
    Used as the USER CONTEXT block in both Ask AI and report summary prompts.
    """
    lines: list[str] = []

    # Business profile
    bp = context.get("business_profile", {})
    lines.append("=== BUSINESS PROFILE ===")
    if bp.get("business_name"):
        lines.append(f"Business Name: {bp['business_name']}")
    if bp.get("business_type"):
        lines.append(f"Business Type: {bp['business_type']}")
    if bp.get("services_offered"):
        lines.append(f"Services Offered: {bp['services_offered']}")
    if bp.get("target_customers"):
        lines.append(f"Target Customers: {bp['target_customers']}")
    if bp.get("target_location"):
        lines.append(f"Target Location: {bp['target_location']}")
    if bp.get("target_industries"):
        lines.append(f"Target Industries: {bp['target_industries']}")
    if bp.get("ideal_client_summary"):
        lines.append(f"Ideal Client: {bp['ideal_client_summary']}")

    # Search summary
    ss = context.get("search_summary", {})
    lines.append("\n=== SEARCH STATISTICS ===")
    if ss.get("location"):
        lines.append(f"Search Location: {ss['location']}")
    lines.append(f"Raw Leads Found: {ss.get('raw_leads_found', 0)}")
    lines.append(f"Qualified Leads: {ss.get('qualified_leads', 0)}")
    lines.append(f"Duplicates Removed: {ss.get('duplicates_removed', 0)}")
    lines.append(f"Hot Leads: {ss.get('hot_leads_count', 0)}")
    lines.append(f"Warm Leads: {ss.get('warm_leads_count', 0)}")

    # Top leads
    top_leads = context.get("top_leads", [])
    lines.append(f"\n=== TOP {len(top_leads)} LEADS (by Fit Score) ===")
    if not top_leads:
        lines.append("No qualified leads found for this search.")
    else:
        for lead in top_leads:
            contact_flags = []
            if lead.get("has_phone"):  contact_flags.append("phone")
            if lead.get("has_email"):  contact_flags.append("email")
            if lead.get("has_website"): contact_flags.append("website")
            contact_str = ", ".join(contact_flags) if contact_flags else "none"
            reason = lead.get("match_reason") or "—"
            lines.append(
                f"#{lead['rank']} {lead.get('business_name', 'Unknown')} "
                f"| {lead.get('category', '—')} | {lead.get('location', '—')} "
                f"| Score: {lead.get('fit_score', 0)} | {lead.get('label', '—')} "
                f"| Contact: {contact_str} | Reason: {reason}"
            )

    # Forum context (compact — no usernames, no raw payloads)
    fc = context.get("forum_context")
    if fc and fc.get("forum_signals_count", 0) > 0:
        lines.append("\n=== FORUM MARKET SIGNALS ===")
        lines.append(f"Forum Signals Collected: {fc['forum_signals_count']}")
        if fc.get("forum_market_summary"):
            lines.append(f"Market Summary: {fc['forum_market_summary']}")
        if fc.get("top_pain_points"):
            lines.append("Top Pain Points: " + "; ".join(str(p)[:80] for p in fc["top_pain_points"][:5]))
        if fc.get("top_keywords"):
            lines.append("Top Keywords: " + ", ".join(str(k) for k in fc["top_keywords"][:10]))
        if fc.get("high_intent_examples"):
            lines.append("High-Intent Examples:")
            for ex in fc["high_intent_examples"][:3]:
                lines.append(
                    f"  [{ex.get('platform','?')} score={ex.get('score',0)}] "
                    f"{ex.get('excerpt','')[:200]}"
                )
    elif fc is not None:
        lines.append("\n=== FORUM MARKET SIGNALS ===")
        lines.append("The current search does not include forum market signals.")

    return "\n".join(lines)
