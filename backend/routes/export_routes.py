"""
Export routes — Phase 11 (EXPORT-001, EXPORT-002).

Endpoints:
  GET /api/v1/searches/{search_id}/export/csv
  GET /api/v1/searches/{search_id}/export/excel

Both endpoints:
  - Require JWT auth (401 on missing/invalid token).
  - Enforce search ownership (403 if owned by another user).
  - Enforce search completion (409 if not completed).
  - Enforce 500-lead size limit (400 with advisory message).
  - Support optional ?label={hot|warm|low_priority|not_relevant} filter (422 on invalid).
  - Return file downloads via StreamingResponse with correct Content-Disposition.
  - Do NOT write files to disk.
  - Do NOT put auth tokens in the URL.

Auth token is provided via the standard Authorization: Bearer header by the
frontend's fetch()-based download utility (lib/utils/downloadFile.ts).
"""

import logging
from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse

from middleware.auth import get_current_user
from schemas.export_schemas import LABEL_FILTER_MAP, ExportLabelFilter
from services.export import csv_builder, excel_builder
from services.export.export_service import prepare_export_data

logger = logging.getLogger(__name__)
router = APIRouter()

# ── CSV Media type ─────────────────────────────────────────────────────────────
CSV_MEDIA_TYPE   = "text/csv; charset=utf-8"
EXCEL_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# ── Helpers ───────────────────────────────────────────────────────────────────

def _csv_filename(search_id: str) -> str:
    return f"leads_{search_id[:8]}_{date.today().isoformat()}.csv"

def _excel_filename(search_id: str) -> str:
    return f"leads_{search_id[:8]}_{date.today().isoformat()}.xlsx"


# ── GET /searches/{search_id}/export/csv ──────────────────────────────────────

@router.get(
    "/{search_id}/export/csv",
    summary="Download search results as CSV (EXPORT-001)",
    response_class=StreamingResponse,
)
async def export_csv(
    search_id: UUID,
    label: Optional[ExportLabelFilter] = Query(default=None),
    user_id: UUID = Depends(get_current_user),
) -> StreamingResponse:
    """
    Generate and stream a CSV file of all qualified leads for the search.

    Sorted by fit_score DESC. UTF-8 BOM encoded for Excel Windows compatibility.
    Null fields rendered as empty string.

    Query params:
      label: optional (hot | warm | low_priority | not_relevant) — filter by tier.

    Returns:
      200 — file download with Content-Type text/csv.
      400 — more than 500 leads (filter by label and retry).
      401 — missing/invalid auth token.
      403 — search not found or owned by another user.
      409 — search not yet completed.
      422 — invalid label value.
    """
    label_str = LABEL_FILTER_MAP[label] if label else None
    trace = None
    try:
        from services.observability.search_trace_service import get_search_trace_service
        trace = get_search_trace_service()
        trace.record_event(
            search_id=str(search_id),
            stage="export",
            event_type="started",
            status="started",
            severity="info",
            message="CSV export requested.",
            metadata={"format": "csv", "label_filter": label_str},
        )
    except Exception:
        trace = None

    try:
        leads, _meta = prepare_export_data(
            search_id=str(search_id),
            user_id=user_id,
            label_filter=label_str,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("[export_routes] CSV export unexpected error: search_id=%s %s", search_id, exc)
        if trace:
            trace.record_error(str(search_id), "export", "CSV export preparation failed.", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Export generation failed. Please try again.",
        )

    try:
        csv_bytes = csv_builder.build_csv_bytes(leads)
    except Exception as exc:
        logger.error("[export_routes] CSV build failed: search_id=%s %s", search_id, exc)
        if trace:
            trace.record_error(str(search_id), "export", "CSV export build failed.", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Export generation failed. Please try again.",
        )

    filename = _csv_filename(str(search_id))
    logger.info("[export_routes] CSV export: search_id=%s rows=%d filename=%s", search_id, len(leads), filename)
    if trace:
        columns = list(leads[0].keys()) if leads else []
        trace.record_event(
            search_id=str(search_id),
            stage="export",
            event_type="completed",
            status="success",
            severity="info",
            message="CSV export generated.",
            counts={"lead_count": len(leads), "column_count": len(columns)},
            metadata={
                "format": "csv",
                "label_filter": label_str,
                "columns": columns,
                "v2_fields_included": any(c in columns for c in ("source_confidence", "enrichment_summary", "startup_enrichment")),
            },
        )

    return StreamingResponse(
        csv_bytes,
        media_type=CSV_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control":        "no-store",
        },
    )


# ── GET /searches/{search_id}/export/excel ────────────────────────────────────

@router.get(
    "/{search_id}/export/excel",
    summary="Download search results as formatted Excel workbook (EXPORT-002)",
    response_class=StreamingResponse,
)
async def export_excel(
    search_id: UUID,
    label: Optional[ExportLabelFilter] = Query(default=None),
    user_id: UUID = Depends(get_current_user),
) -> StreamingResponse:
    """
    Generate and stream a formatted .xlsx workbook of qualified leads.

    Sheet 1 "Leads": bold dark header, frozen panes, label-tier row colours,
    auto-sized columns, text wrap on Match Reason and Suggested Action.
    Sheet 2 "Search Info": 11 metadata rows.

    Query params:
      label: optional (hot | warm | low_priority | not_relevant) — filter by tier.

    Returns:
      200 — file download with Content-Type application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.
      400 — more than 500 leads.
      401 — missing/invalid auth token.
      403 — search not found or owned by another user.
      409 — search not yet completed.
      422 — invalid label value.
    """
    label_str = LABEL_FILTER_MAP[label] if label else None
    trace = None
    try:
        from services.observability.search_trace_service import get_search_trace_service
        trace = get_search_trace_service()
        trace.record_event(
            search_id=str(search_id),
            stage="export",
            event_type="started",
            status="started",
            severity="info",
            message="Excel export requested.",
            metadata={"format": "excel", "label_filter": label_str},
        )
    except Exception:
        trace = None

    try:
        leads, search_meta = prepare_export_data(
            search_id=str(search_id),
            user_id=user_id,
            label_filter=label_str,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("[export_routes] Excel export unexpected error: search_id=%s %s", search_id, exc)
        if trace:
            trace.record_error(str(search_id), "export", "Excel export preparation failed.", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Export generation failed. Please try again.",
        )

    # exported_by: use search_id as fallback (no user email from JWT in this project)
    exported_by = str(user_id)

    try:
        excel_bytes = excel_builder.build_excel_bytes(
            leads=leads,
            search_meta=search_meta,
            exported_by=exported_by,
        )
    except Exception as exc:
        logger.error("[export_routes] Excel build failed: search_id=%s %s", search_id, exc)
        if trace:
            trace.record_error(str(search_id), "export", "Excel export build failed.", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Export generation failed. Please try again.",
        )

    filename = _excel_filename(str(search_id))
    logger.info("[export_routes] Excel export: search_id=%s rows=%d filename=%s", search_id, len(leads), filename)
    if trace:
        columns = list(leads[0].keys()) if leads else []
        trace.record_event(
            search_id=str(search_id),
            stage="export",
            event_type="completed",
            status="success",
            severity="info",
            message="Excel export generated.",
            counts={"lead_count": len(leads), "column_count": len(columns)},
            metadata={
                "format": "excel",
                "label_filter": label_str,
                "columns": columns,
                "v2_fields_included": any(c in columns for c in ("source_confidence", "enrichment_summary", "startup_enrichment")),
            },
        )

    return StreamingResponse(
        excel_bytes,
        media_type=EXCEL_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control":        "no-store",
        },
    )
