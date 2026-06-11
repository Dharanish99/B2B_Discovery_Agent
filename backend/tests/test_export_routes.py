"""
API-level tests for Phase 11 export routes.

  GET /api/v1/searches/{id}/export/csv
  GET /api/v1/searches/{id}/export/excel

All DB + service calls are mocked — no Supabase or file I/O required.
Auth is bypassed via FastAPI dependency override.
"""

import csv
import io
import pytest
from datetime import date
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from uuid import UUID

from main import app
from middleware.auth import get_current_user

# ── Auth overrides ─────────────────────────────────────────────────────────────

TEST_USER_ID  = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
OTHER_USER_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")

def _override_auth():
    return TEST_USER_ID


# ── Fixtures ───────────────────────────────────────────────────────────────────

SEARCH_UUID = "11111111-1111-1111-1111-111111111111"

def _make_lead(rank=1, label="Hot Lead"):
    return {
        "rank": rank,
        "business_name": "Clinic ABC",
        "category": "Healthcare",
        "location": "Coimbatore",
        "address": "123 Main St",
        "phone": "9876543210",
        "email": None,
        "website": "https://clinic.com",
        "source_url": "https://source.com",
        "source_type": "google_places",
        "fit_score": 90,
        "label": label,
        "match_reason": "Strong match.",
        "suggested_action": "Call now.",
        "confidence_level": "85%",
        "date_found": "2026-06-05",
    }

SAMPLE_META = {
    "search_id": SEARCH_UUID,
    "location": "Coimbatore",
    "target_industries": ["healthcare"],
    "created_at": "2026-06-04",
    "raw_leads_found": 50,
    "qualified_leads": 10,
    "duplicates_removed": 5,
    "hot_leads_count": 3,
    "warm_leads_count": 4,
}

_TODAY = date.today().isoformat()
_CSV_FILENAME  = f"leads_{SEARCH_UUID[:8]}_{_TODAY}.csv"
_XLSX_FILENAME = f"leads_{SEARCH_UUID[:8]}_{_TODAY}.xlsx"


# ── Helper ─────────────────────────────────────────────────────────────────────

def _client_with_auth() -> TestClient:
    app.dependency_overrides[get_current_user] = _override_auth
    return TestClient(app)


def _client_no_auth() -> TestClient:
    app.dependency_overrides.clear()
    return TestClient(app)


# ═══════════════════════════════════════════════════════════════════
# CSV endpoint tests
# ═══════════════════════════════════════════════════════════════════

class TestExportCSV:

    def setup_method(self):
        app.dependency_overrides[get_current_user] = _override_auth

    def teardown_method(self):
        app.dependency_overrides.clear()

    @patch("routes.export_routes.prepare_export_data")
    def test_valid_returns_200_with_csv_content_type(self, mock_prep):
        mock_prep.return_value = ([_make_lead()], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv")
        assert resp.status_code == 200
        assert "text/csv" in resp.headers["content-type"]

    @patch("routes.export_routes.prepare_export_data")
    def test_content_disposition_contains_csv_filename(self, mock_prep):
        mock_prep.return_value = ([_make_lead()], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv")
        disposition = resp.headers.get("content-disposition", "")
        assert ".csv" in disposition
        assert _CSV_FILENAME in disposition

    @patch("routes.export_routes.prepare_export_data")
    def test_csv_has_correct_16_headers(self, mock_prep):
        mock_prep.return_value = ([_make_lead()], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv")
        text = resp.content.decode("utf-8-sig")
        reader = csv.reader(io.StringIO(text))
        headers = next(reader)
        assert len(headers) == 16
        assert headers[0] == "Rank"
        assert headers[-1] == "Date Found"

    def test_no_auth_returns_401(self):
        app.dependency_overrides.clear()
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv")
        assert resp.status_code == 401

    @patch("routes.export_routes.prepare_export_data")
    def test_different_user_returns_403(self, mock_prep):
        from fastapi import HTTPException, status
        mock_prep.side_effect = HTTPException(status_code=403, detail="Access denied.")
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv")
        assert resp.status_code == 403

    @patch("routes.export_routes.prepare_export_data")
    def test_running_search_returns_409(self, mock_prep):
        from fastapi import HTTPException, status
        mock_prep.side_effect = HTTPException(status_code=409, detail="Not completed.")
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv")
        assert resp.status_code == 409

    @patch("routes.export_routes.prepare_export_data")
    def test_over_500_leads_returns_400(self, mock_prep):
        from fastapi import HTTPException, status
        mock_prep.side_effect = HTTPException(
            status_code=400,
            detail="This search has too many leads for direct export."
        )
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv")
        assert resp.status_code == 400

    def test_invalid_label_returns_422(self):
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv?label=invalid_value")
        assert resp.status_code == 422

    @patch("routes.export_routes.prepare_export_data")
    def test_label_hot_filter_param_accepted(self, mock_prep):
        mock_prep.return_value = ([_make_lead(label="Hot Lead")], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv?label=hot")
        assert resp.status_code == 200

    @patch("routes.export_routes.prepare_export_data")
    def test_zero_leads_returns_headers_only(self, mock_prep):
        mock_prep.return_value = ([], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/csv")
        assert resp.status_code == 200
        text = resp.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        assert len(rows) == 1  # headers only


# ═══════════════════════════════════════════════════════════════════
# Excel endpoint tests
# ═══════════════════════════════════════════════════════════════════

class TestExportExcel:

    def setup_method(self):
        app.dependency_overrides[get_current_user] = _override_auth

    def teardown_method(self):
        app.dependency_overrides.clear()

    @patch("routes.export_routes.prepare_export_data")
    def test_valid_returns_200_with_xlsx_content_type(self, mock_prep):
        mock_prep.return_value = ([_make_lead()], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        assert resp.status_code == 200
        assert "openxmlformats" in resp.headers["content-type"]

    @patch("routes.export_routes.prepare_export_data")
    def test_content_disposition_contains_xlsx_filename(self, mock_prep):
        mock_prep.return_value = ([_make_lead()], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        disposition = resp.headers.get("content-disposition", "")
        assert ".xlsx" in disposition
        assert _XLSX_FILENAME in disposition

    @patch("routes.export_routes.prepare_export_data")
    def test_excel_response_is_valid_workbook(self, mock_prep):
        from openpyxl import load_workbook
        mock_prep.return_value = ([_make_lead()], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        assert resp.status_code == 200
        wb = load_workbook(io.BytesIO(resp.content))
        assert "Leads" in wb.sheetnames
        assert "Search Info" in wb.sheetnames

    def test_no_auth_returns_401(self):
        app.dependency_overrides.clear()
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        assert resp.status_code == 401

    @patch("routes.export_routes.prepare_export_data")
    def test_different_user_returns_403(self, mock_prep):
        from fastapi import HTTPException
        mock_prep.side_effect = HTTPException(status_code=403, detail="Access denied.")
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        assert resp.status_code == 403

    @patch("routes.export_routes.prepare_export_data")
    def test_running_search_returns_409(self, mock_prep):
        from fastapi import HTTPException
        mock_prep.side_effect = HTTPException(status_code=409, detail="Not completed.")
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        assert resp.status_code == 409

    @patch("routes.export_routes.prepare_export_data")
    def test_over_500_leads_returns_400(self, mock_prep):
        from fastapi import HTTPException
        mock_prep.side_effect = HTTPException(status_code=400, detail="Too many leads.")
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        assert resp.status_code == 400

    def test_invalid_label_returns_422(self):
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel?label=bad_value")
        assert resp.status_code == 422

    @patch("routes.export_routes.prepare_export_data")
    def test_label_warm_filter_param_accepted(self, mock_prep):
        mock_prep.return_value = ([_make_lead(label="Warm Lead")], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel?label=warm")
        assert resp.status_code == 200

    @patch("routes.export_routes.prepare_export_data")
    def test_filename_follows_naming_convention(self, mock_prep):
        mock_prep.return_value = ([_make_lead()], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        disposition = resp.headers.get("content-disposition", "")
        short_id = SEARCH_UUID[:8]
        assert short_id in disposition

    @patch("routes.export_routes.prepare_export_data")
    def test_cache_control_is_no_store(self, mock_prep):
        mock_prep.return_value = ([_make_lead()], SAMPLE_META)
        resp = TestClient(app).get(f"/api/v1/searches/{SEARCH_UUID}/export/excel")
        assert resp.headers.get("cache-control") == "no-store"
