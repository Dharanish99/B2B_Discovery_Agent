"""
Unit tests for services/export/excel_builder.py (Phase 11).
No external network calls — pure openpyxl in-memory logic.
"""

import io
import pytest
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill

from services.export.csv_builder import EXPORT_COLUMNS
from services.export.excel_builder import (
    HEADER_BG,
    LABEL_ROW_COLOURS,
    WRAP_TEXT_COLUMNS,
    build_excel_bytes,
)


def _make_lead(
    rank=1,
    label="Hot Lead",
    phone="9876543210",
    email=None,
    match_reason="Strong match for the target industry.",
    fit_score=90,
):
    return {
        "rank": rank,
        "business_name": "Clinic ABC",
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
        "match_reason": match_reason,
        "suggested_action": "Call now.",
        "confidence_level": "85%",
        "date_found": "2026-06-05",
    }


SAMPLE_META = {
    "search_id":          "11111111-1111-1111-1111-111111111111",
    "location":           "Coimbatore",
    "target_industries":  ["healthcare", "retail"],
    "created_at":         "2026-06-04T08:00:00",
    "raw_leads_found":    50,
    "qualified_leads":    10,
    "duplicates_removed": 5,
    "hot_leads_count":    3,
    "warm_leads_count":   4,
}

EXPORTED_BY = "user@example.com"


def _load_wb(data: io.BytesIO):
    data.seek(0)
    return load_workbook(data)


class TestBuildExcelBytes:

    def test_returns_bytesio(self):
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        assert isinstance(result, io.BytesIO)

    def test_output_is_valid_workbook(self):
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        assert wb is not None

    def test_workbook_has_exactly_2_sheets(self):
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        assert len(wb.sheetnames) == 2
        assert "Leads" in wb.sheetnames
        assert "Search Info" in wb.sheetnames

    def test_header_row_is_bold(self):
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        for col_idx in range(1, len(EXPORT_COLUMNS) + 1):
            cell = ws.cell(row=1, column=col_idx)
            assert cell.font.bold, f"Header column {col_idx} is not bold"

    def test_header_row_has_dark_fill(self):
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        for col_idx in range(1, len(EXPORT_COLUMNS) + 1):
            cell = ws.cell(row=1, column=col_idx)
            assert cell.fill.fgColor.rgb.endswith(HEADER_BG), (
                f"Header col {col_idx} fill is {cell.fill.fgColor.rgb}, expected to end with {HEADER_BG}"
            )

    def test_freeze_panes_at_a2(self):
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        assert str(ws.freeze_panes) == "A2"

    def test_hot_lead_row_colour(self):
        result = build_excel_bytes([_make_lead(label="Hot Lead")], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        cell = ws.cell(row=2, column=1)
        expected = LABEL_ROW_COLOURS["Hot Lead"]
        assert cell.fill.fgColor.rgb.endswith(expected), (
            f"Hot Lead row colour: {cell.fill.fgColor.rgb}, expected ends with {expected}"
        )

    def test_warm_lead_row_colour(self):
        result = build_excel_bytes([_make_lead(label="Warm Lead")], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        cell = ws.cell(row=2, column=1)
        expected = LABEL_ROW_COLOURS["Warm Lead"]
        assert cell.fill.fgColor.rgb.endswith(expected)

    def test_not_relevant_row_colour(self):
        result = build_excel_bytes([_make_lead(label="Not Relevant")], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        cell = ws.cell(row=2, column=1)
        expected = LABEL_ROW_COLOURS["Not Relevant"]
        assert cell.fill.fgColor.rgb.endswith(expected)

    def test_match_reason_column_has_wrap_text(self):
        """Column 13 (Match Reason) must have wrap_text=True on data rows."""
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        cell = ws.cell(row=2, column=13)  # Match Reason
        assert cell.alignment.wrap_text is True, "Match Reason cell does not have wrap_text=True"

    def test_suggested_action_column_has_wrap_text(self):
        """Column 14 (Suggested Action) must have wrap_text=True on data rows."""
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        cell = ws.cell(row=2, column=14)  # Suggested Action
        assert cell.alignment.wrap_text is True, "Suggested Action cell does not have wrap_text=True"

    def test_email_none_produces_empty_cell(self):
        """email=None must produce an empty cell, not the string 'None'."""
        lead = _make_lead(email=None)
        result = build_excel_bytes([lead], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        # Email is column 7 in EXPORT_COLUMNS
        email_col = [col[0] for col in EXPORT_COLUMNS].index("Email") + 1
        cell = ws.cell(row=2, column=email_col)
        assert cell.value != "None", "Email cell contains string 'None' — should be empty"
        assert cell.value in (None, ""), f"Email cell has unexpected value: {cell.value!r}"

    def test_search_info_sheet_has_11_rows(self):
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws2 = wb["Search Info"]
        data_rows = sum(1 for row in ws2.iter_rows(min_row=1) if any(c.value for c in row))
        assert data_rows == 11, f"Search Info has {data_rows} rows, expected 11"

    def test_search_info_labels_are_bold(self):
        result = build_excel_bytes([_make_lead()], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws2 = wb["Search Info"]
        for row_idx in range(1, 12):
            cell = ws2.cell(row=row_idx, column=1)
            assert cell.font.bold, f"Search Info row {row_idx} label is not bold"

    def test_zero_leads_produces_headers_only_sheet(self):
        """Empty lead list → headers in row 1, no data rows. No crash."""
        result = build_excel_bytes([], SAMPLE_META, EXPORTED_BY)
        wb = _load_wb(result)
        ws = wb["Leads"]
        # Row 1 = header, row 2 should be empty
        row2_values = [ws.cell(row=2, column=c).value for c in range(1, len(EXPORT_COLUMNS) + 1)]
        assert all(v is None for v in row2_values)

    def test_wrap_text_columns_constant_covers_both_required_columns(self):
        """WRAP_TEXT_COLUMNS must include both 13 and 14."""
        assert 13 in WRAP_TEXT_COLUMNS
        assert 14 in WRAP_TEXT_COLUMNS
