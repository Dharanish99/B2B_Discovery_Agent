"""
Unit tests for services/export/csv_builder.py (Phase 11).
No external dependencies — pure in-memory logic.
"""

import csv
import io
import pytest

from services.export.csv_builder import build_csv_bytes, EXPORT_COLUMNS

EXPECTED_HEADERS = [col[0] for col in EXPORT_COLUMNS]


def _make_lead(
    rank=1,
    business_name="Clinic ABC",
    phone="9876543210",
    email=None,
    confidence_level="85%",
    date_found="2026-06-05",
    label="Hot Lead",
    fit_score=90,
):
    return {
        "rank": rank,
        "business_name": business_name,
        "category": "Healthcare",
        "location": "Coimbatore",
        "address": "123 Main St",
        "phone": phone,
        "email": email,
        "website": "https://clinic.com",
        "source_url": "https://source.com",
        "source_type": "google_places",
        "fit_score": fit_score,
        "label": label,
        "match_reason": "Strong match.",
        "suggested_action": "Call now.",
        "confidence_level": confidence_level,
        "date_found": date_found,
    }


def _parse_csv(csv_bytes: io.BytesIO) -> list[dict]:
    """Decode utf-8-sig bytes and parse as CSV."""
    text = csv_bytes.read().decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    return list(reader)


class TestBuildCSVBytes:

    def test_returns_bytesio(self):
        result = build_csv_bytes([_make_lead()])
        assert isinstance(result, io.BytesIO)

    def test_output_readable_at_offset_zero(self):
        result = build_csv_bytes([_make_lead()])
        assert result.tell() == 0

    def test_first_row_headers_in_correct_order(self):
        result = build_csv_bytes([_make_lead()])
        text = result.read().decode("utf-8-sig")
        reader = csv.reader(io.StringIO(text))
        first_row = next(reader)
        assert first_row == EXPECTED_HEADERS

    def test_exactly_16_columns(self):
        assert len(EXPECTED_HEADERS) == 16

    def test_row_count_equals_leads_plus_header(self):
        leads = [_make_lead(rank=i) for i in range(1, 4)]
        result = build_csv_bytes(leads)
        rows = _parse_csv(result)
        assert len(rows) == 3  # 3 data rows (not counting header)

    def test_none_phone_renders_as_empty_string(self):
        result = build_csv_bytes([_make_lead(phone=None)])
        rows = _parse_csv(result)
        assert rows[0]["Phone"] == ""

    def test_none_email_renders_as_empty_string(self):
        result = build_csv_bytes([_make_lead(email=None)])
        rows = _parse_csv(result)
        assert rows[0]["Email"] == ""

    def test_string_none_renders_as_empty_string(self):
        """No 'None' string should appear in any cell."""
        lead = _make_lead()
        lead["phone"] = None
        lead["email"] = None
        result = build_csv_bytes([lead])
        rows = _parse_csv(result)
        for key, val in rows[0].items():
            assert val != "None", f"Column {key!r} contains the string 'None'"
            assert val != "null", f"Column {key!r} contains the string 'null'"
            assert val != "NaN",  f"Column {key!r} contains the string 'NaN'"

    def test_tamil_business_name_encodes_correctly(self):
        """Non-ASCII characters must survive a UTF-8 BOM round-trip."""
        tamil_name = "டாக்டர் கிளினிக்"
        lead = _make_lead(business_name=tamil_name)
        result = build_csv_bytes([lead])
        rows = _parse_csv(result)
        assert rows[0]["Business Name"] == tamil_name

    def test_zero_leads_returns_header_only(self):
        result = build_csv_bytes([])
        rows = _parse_csv(result)
        assert len(rows) == 0

    def test_special_characters_in_business_name(self):
        """Commas, quotes, and newlines in fields must be properly CSV-quoted."""
        special_name = 'Clinic & Co, "Premium" Care\nLine2'
        lead = _make_lead(business_name=special_name)
        result = build_csv_bytes([lead])
        rows = _parse_csv(result)
        assert rows[0]["Business Name"] == special_name

    def test_column_order_matches_spec(self):
        """Column order must match EXPORT_COLUMNS exactly."""
        result = build_csv_bytes([_make_lead()])
        text = result.read().decode("utf-8-sig")
        reader = csv.reader(io.StringIO(text))
        actual_headers = next(reader)
        for i, (expected, actual) in enumerate(zip(EXPECTED_HEADERS, actual_headers)):
            assert expected == actual, f"Column {i}: expected '{expected}', got '{actual}'"

    def test_data_values_correct_in_first_row(self):
        lead = _make_lead(rank=1, business_name="Test Clinic", fit_score=88, label="Hot Lead")
        result = build_csv_bytes([lead])
        rows = _parse_csv(result)
        assert rows[0]["Rank"] == "1"
        assert rows[0]["Business Name"] == "Test Clinic"
        assert rows[0]["Fit Score"] == "88"
        assert rows[0]["Label"] == "Hot Lead"
