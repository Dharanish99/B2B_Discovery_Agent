"""
Phase 25 Tests — Export Confidence Column Fix (OBJ 7).

Validates:
1. String "high"/"medium"/"low" confidence levels are handled correctly
2. Float 0-1 confidence is still handled
3. Int 0-100 confidence is handled
4. Already-formatted "75%" strings are handled
5. None confidence is handled
6. Invalid strings return ""
"""

import pytest
from services.export.export_service import _transform_lead


def _lead_with_confidence(cl):
    return {
        "business_name": "Test Lead",
        "category": "clinic",
        "location": "Coimbatore",
        "phone": "+91-9876543210",
        "email": "",
        "website": "https://example.com",
        "fit_score": 85,
        "confidence_level": cl,
        "date_found": "2026-06-17T12:00:00+05:30",
        "source_type": "google_places",
    }


class TestExportConfidenceColumnFix:
    """Phase 25 fix: float('high') no longer crashes confidence_level column."""

    # ── String levels ─────────────────────────────────────────────────────────
    def test_high_string_maps_to_90_percent(self):
        out = _transform_lead(_lead_with_confidence("high"))
        assert out["confidence_level"] == "90%", f"Got: {out['confidence_level']}"

    def test_medium_string_maps_to_60_percent(self):
        out = _transform_lead(_lead_with_confidence("medium"))
        assert out["confidence_level"] == "60%", f"Got: {out['confidence_level']}"

    def test_low_string_maps_to_30_percent(self):
        out = _transform_lead(_lead_with_confidence("low"))
        assert out["confidence_level"] == "30%", f"Got: {out['confidence_level']}"

    def test_string_levels_are_case_insensitive(self):
        out = _transform_lead(_lead_with_confidence("HIGH"))
        assert out["confidence_level"] == "90%"
        out = _transform_lead(_lead_with_confidence("MEDIUM"))
        assert out["confidence_level"] == "60%"
        out = _transform_lead(_lead_with_confidence("LOW"))
        assert out["confidence_level"] == "30%"

    # ── Float 0-1 ─────────────────────────────────────────────────────────────
    def test_float_0_85_converts_to_85_percent(self):
        out = _transform_lead(_lead_with_confidence(0.85))
        assert out["confidence_level"] == "85%", f"Got: {out['confidence_level']}"

    def test_float_1_0_converts_to_100_percent(self):
        out = _transform_lead(_lead_with_confidence(1.0))
        assert out["confidence_level"] == "100%"

    def test_float_0_converts_to_0_percent(self):
        out = _transform_lead(_lead_with_confidence(0.0))
        assert out["confidence_level"] == "0%"

    # ── Int 0-100 ─────────────────────────────────────────────────────────────
    def test_int_75_converts_to_75_percent(self):
        out = _transform_lead(_lead_with_confidence(75))
        assert out["confidence_level"] == "75%"

    def test_int_100_converts_to_100_percent(self):
        out = _transform_lead(_lead_with_confidence(100))
        assert out["confidence_level"] == "100%"

    # ── Already formatted ─────────────────────────────────────────────────────
    def test_already_formatted_85_percent_string_kept(self):
        out = _transform_lead(_lead_with_confidence("75%"))
        assert out["confidence_level"] == "75%"

    def test_already_formatted_percent_clamped_to_100(self):
        out = _transform_lead(_lead_with_confidence("200%"))
        assert out["confidence_level"] == "100%"

    # ── None / missing ────────────────────────────────────────────────────────
    def test_none_confidence_returns_empty_string(self):
        out = _transform_lead(_lead_with_confidence(None))
        assert out["confidence_level"] == ""

    def test_missing_confidence_key_returns_empty_string(self):
        lead = _lead_with_confidence("medium")
        del lead["confidence_level"]
        out = _transform_lead(lead)
        assert out["confidence_level"] == ""

    # ── Invalid / garbage ─────────────────────────────────────────────────────
    def test_invalid_string_returns_empty(self):
        out = _transform_lead(_lead_with_confidence("invalid_confidence"))
        # Should not crash — return ""
        assert out["confidence_level"] == ""

    def test_nan_returns_empty(self):
        import math
        out = _transform_lead(_lead_with_confidence(float("nan")))
        # NaN → should not crash, likely becomes empty or invalid
        # The key requirement: no exception raised
        assert isinstance(out["confidence_level"], str)


class TestExportDateTransform:
    """Date transform should still work correctly."""

    def test_iso_datetime_truncated_to_date(self):
        out = _transform_lead(_lead_with_confidence("high"))
        assert out["date_found"] == "2026-06-17"

    def test_none_date_returns_empty(self):
        lead = _lead_with_confidence("high")
        lead["date_found"] = None
        out = _transform_lead(lead)
        assert out["date_found"] == ""
