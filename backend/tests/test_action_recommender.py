"""
Tests for Action Recommender (SCORE-003).

Validates:
  - Each label returns a non-empty string
  - Action strings differ per label tier
  - Actions are appropriate for their tier
  - Unknown label returns a safe default (not crash)
"""

import pytest
from services.scoring.action_recommender import recommend_action
from services.scoring.label_assigner import (
    HOT_LEAD,
    WARM_LEAD,
    LOW_PRIORITY,
    NOT_RELEVANT,
)


class TestActionRecommender:
    """Each label tier must return a meaningful, distinct action string."""

    def test_hot_lead_action_is_non_empty(self):
        action = recommend_action(HOT_LEAD)
        assert isinstance(action, str) and len(action) > 0

    def test_warm_lead_action_is_non_empty(self):
        action = recommend_action(WARM_LEAD)
        assert isinstance(action, str) and len(action) > 0

    def test_low_priority_action_is_non_empty(self):
        action = recommend_action(LOW_PRIORITY)
        assert isinstance(action, str) and len(action) > 0

    def test_not_relevant_action_is_non_empty(self):
        action = recommend_action(NOT_RELEVANT)
        assert isinstance(action, str) and len(action) > 0

    def test_all_actions_are_distinct(self):
        """Each tier must produce a unique action string."""
        actions = [
            recommend_action(HOT_LEAD),
            recommend_action(WARM_LEAD),
            recommend_action(LOW_PRIORITY),
            recommend_action(NOT_RELEVANT),
        ]
        assert len(set(actions)) == 4, "All four action strings must be distinct"

    def test_hot_action_implies_urgency(self):
        """Hot Lead action should mention immediate contact."""
        action = recommend_action(HOT_LEAD).lower()
        assert "contact" in action or "immediate" in action

    def test_not_relevant_action_implies_deprioritise(self):
        """Not Relevant action should suggest deprioritising."""
        action = recommend_action(NOT_RELEVANT).lower()
        assert "deprioritise" in action or "not" in action or "exclude" in action

    def test_unknown_label_returns_safe_default(self):
        """Unknown labels must not raise — return a fallback string."""
        action = recommend_action("UNKNOWN_LABEL")
        assert isinstance(action, str) and len(action) > 0
