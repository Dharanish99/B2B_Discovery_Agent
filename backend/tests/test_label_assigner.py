"""
Tests for Label Assigner (SCORE-002).

Validates all boundary values for the four label tiers:
  85–100 → "Hot Lead"
  70–84  → "Warm Lead"
  50–69  → "Low Priority"
   0–49  → "Not Relevant"
"""

import pytest
from services.scoring.label_assigner import (
    assign_label,
    HOT_LEAD,
    WARM_LEAD,
    LOW_PRIORITY,
    NOT_RELEVANT,
)


class TestLabelAssignerBoundaries:
    """All boundary values must map to the correct tier."""

    # ── Hot Lead boundaries ───────────────────────────────────────────────────

    def test_100_is_hot(self):
        assert assign_label(100) == HOT_LEAD

    def test_85_is_hot(self):
        assert assign_label(85) == HOT_LEAD

    def test_86_is_hot(self):
        assert assign_label(86) == HOT_LEAD

    # ── Warm Lead boundaries ──────────────────────────────────────────────────

    def test_84_is_warm(self):
        assert assign_label(84) == WARM_LEAD

    def test_70_is_warm(self):
        assert assign_label(70) == WARM_LEAD

    def test_75_is_warm(self):
        assert assign_label(75) == WARM_LEAD

    # ── Low Priority boundaries ───────────────────────────────────────────────

    def test_69_is_low_priority(self):
        assert assign_label(69) == LOW_PRIORITY

    def test_50_is_low_priority(self):
        assert assign_label(50) == LOW_PRIORITY

    def test_60_is_low_priority(self):
        assert assign_label(60) == LOW_PRIORITY

    # ── Not Relevant boundaries ───────────────────────────────────────────────

    def test_49_is_not_relevant(self):
        assert assign_label(49) == NOT_RELEVANT

    def test_0_is_not_relevant(self):
        assert assign_label(0) == NOT_RELEVANT

    def test_25_is_not_relevant(self):
        assert assign_label(25) == NOT_RELEVANT

    # ── Edge: values above/below normal range ─────────────────────────────────

    def test_score_above_100_is_hot(self):
        """Graceful handling of clamping overshoots."""
        assert assign_label(101) == HOT_LEAD

    def test_negative_score_is_not_relevant(self):
        """Graceful handling of negative values (should not occur but must not crash)."""
        assert assign_label(-1) == NOT_RELEVANT

    # ── Label strings are correct ─────────────────────────────────────────────

    def test_hot_label_string(self):
        assert assign_label(90) == "Hot Lead"

    def test_warm_label_string(self):
        assert assign_label(77) == "Warm Lead"

    def test_low_priority_label_string(self):
        assert assign_label(55) == "Low Priority"

    def test_not_relevant_label_string(self):
        assert assign_label(10) == "Not Relevant"
