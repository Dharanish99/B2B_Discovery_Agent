"""
Action Recommender (SCORE-003).

Maps a lead label to a static, human-readable recommended action string.
No AI involved — static strings per label tier.

These strings are shown to the sales team in the results dashboard (Phase 9).
"""

from services.scoring.label_assigner import (
    HOT_LEAD,
    WARM_LEAD,
    LOW_PRIORITY,
    NOT_RELEVANT,
)

# ── Static action strings ──────────────────────────────────────────────────────

_ACTION_MAP: dict[str, str] = {
    HOT_LEAD:     "Contact immediately. This lead is a strong fit for your services.",
    WARM_LEAD:    "Review this lead and research before outreach. Likely a good opportunity.",
    LOW_PRIORITY: "Optional follow-up. May convert with the right timing or offer.",
    NOT_RELEVANT: "Deprioritise. This lead does not closely match your target profile.",
}

_DEFAULT_ACTION = "Review this lead before taking action."


def recommend_action(label: str) -> str:
    """
    Return a static suggested action string for the given label.

    Args:
        label: One of the four label tier strings. Unknown labels get
               a generic default action rather than raising an error.

    Returns:
        A non-empty action string appropriate for the label tier.
    """
    return _ACTION_MAP.get(label, _DEFAULT_ACTION)
