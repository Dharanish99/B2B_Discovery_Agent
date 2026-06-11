"""
Lead Label Assigner (SCORE-002).

Maps a FitScore integer to one of four label tiers using fixed thresholds.
No external dependencies — purely deterministic.

Label tiers:
  85–100 → "Hot Lead"
  70–84  → "Warm Lead"
  50–69  → "Low Priority"
   0–49  → "Not Relevant"
"""

# ── Label constants ────────────────────────────────────────────────────────────

HOT_LEAD       = "hot"
WARM_LEAD      = "warm"
LOW_PRIORITY   = "low_priority"
NOT_RELEVANT   = "not_relevant"

LABEL_HOT_MIN  = 85
LABEL_WARM_MIN = 70
LABEL_LOW_MIN  = 50


def assign_label(score: int) -> str:
    """
    Map a FitScore to a label tier.

    Args:
        score: Integer in [0, 100]. Values outside this range are handled
               gracefully (clamped semantically: anything ≥ 85 → Hot, < 0 → Not Relevant).

    Returns:
        One of: "Hot Lead", "Warm Lead", "Low Priority", "Not Relevant".
    """
    if score >= LABEL_HOT_MIN:
        return HOT_LEAD
    if score >= LABEL_WARM_MIN:
        return WARM_LEAD
    if score >= LABEL_LOW_MIN:
        return LOW_PRIORITY
    return NOT_RELEVANT
