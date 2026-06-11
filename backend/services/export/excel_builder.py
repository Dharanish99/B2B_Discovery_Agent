"""
Excel Builder — ClientRadar Lead Export (EXPORT-002).

3-sheet workbook produced exactly to spec:
  Sheet 1 "Lead Results"  — 16 columns, subtitle row, per-row label colouring,
                            per-cell score colouring, phone-as-text, URL hyperlinks,
                            alternating rows, freeze at A3, outer border.
  Sheet 2 "Search Summary" — merged header + 20 structured info rows.
  Sheet 3 "How to Use"    — static guide, no live data.

All null/None values render as NULL_DISPLAY (em dash U+2014) — never "None",
never blank for intentional null fields.

Phone cells use number_format "@" so Excel treats them as text, preserving
leading zeros in Indian mobile numbers.

No temporary files. Returns io.BytesIO positioned at 0, ready for streaming.
"""

import io
import logging
from datetime import date, datetime
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────────────

NULL_DISPLAY = "\u2014"   # em dash — rendered for every null/empty field

# ── Colour palette ────────────────────────────────────────────────────────────

SUBTITLE_BG   = "1E3A5F"   # deep navy — sheet 1 row 1 subtitle
HEADER_BG     = "0F172A"   # slate-950 — column header row
HEADER_FG     = "FFFFFF"
HEADER_BORDER = "334155"   # thin bottom border on header row

ROW_ODD       = "FFFFFF"
ROW_EVEN      = "F8FAFC"   # slate-50

# Label tier colours — applied to ENTIRE row background
LABEL_ROW_COLOURS: dict[str, str] = {
    "Hot Lead":     "FFF1F2",   # rose-50
    "Warm Lead":    "FFFBEB",   # amber-50
    "Low Priority": "F8FAFC",   # slate-50  (same as even row — no override needed)
    "Not Relevant": "FFFFFF",
}

# Label cell font colours — applied to Col L (label cell) only
LABEL_CELL_FG: dict[str, str] = {
    "Hot Lead":     "9F1239",   # rose-800
    "Warm Lead":    "92400E",   # amber-800
    "Low Priority": "475569",   # slate-600
    "Not Relevant": "94A3B8",   # slate-400
}

# Score colours — applied to Col K (fit_score cell) only
def _score_colour(score: Any) -> Optional[str]:
    try:
        s = int(score)
    except (TypeError, ValueError):
        return None
    if s >= 85:
        return "BE123C"   # rose-700
    if s >= 70:
        return "B45309"   # amber-700
    if s >= 50:
        return "475569"   # slate-600
    return "94A3B8"       # slate-400

# Search summary sheet
SUMMARY_HEADER_BG = "0F172A"

# How to Use sheet
HOWTO_HEADER_BG = "0F172A"

# ── Column specification for Sheet 1 ─────────────────────────────────────────
# (header, source_field, width, h_align, bold, wrap_text)
# Note: EXPORT_COLUMNS from csv_builder is NOT used here — Excel has different headers/widths.

EXCEL_COLUMNS: list[tuple[str, str, int, str, bool, bool]] = [
    # header               field               width  align     bold   wrap
    ("Rank",               "rank",             8,     "center", False, False),
    ("Business Name",      "business_name",    35,    "left",   True,  False),
    ("Category / Type",    "category",         22,    "left",   False, False),
    ("Location",           "location",         20,    "left",   False, False),
    ("Address",            "address",          40,    "left",   False, True),
    ("Phone",              "phone",            18,    "left",   False, False),
    ("Email",              "email",            30,    "left",   False, False),
    ("Website",            "website",          35,    "left",   False, False),
    ("Source Link",        "source_url",       35,    "left",   False, False),
    ("Source",             "source_type",      16,    "center", False, False),
    ("Fit Score /100",     "fit_score",        12,    "center", True,  False),
    ("Lead Quality",       "label",            16,    "center", True,  False),
    ("Why This Lead",      "match_reason",     55,    "left",   False, True),
    ("Recommended Action", "suggested_action", 40,    "left",   False, True),
    ("Confidence",         "confidence_level", 14,    "center", False, False),
    ("Date Found",         "date_found",       14,    "center", False, False),
]

# 1-based column indices for URL cells (Website=8, Source Link=9)
_URL_COLS  = {8, 9}
# 1-based column index for Phone (6) — text format
_PHONE_COL = 6
# 1-based column index for Fit Score (11) and Label (12)
_SCORE_COL = 11
_LABEL_COL = 12

# ── Helpers ───────────────────────────────────────────────────────────────────

def _v(value: Any) -> Any:
    """Normalise null-ish values to NULL_DISPLAY for data cells."""
    if value is None:
        return NULL_DISPLAY
    s = str(value)
    if s.strip().lower() in ("none", "null", "nan", ""):
        return NULL_DISPLAY
    return value


def _make_fill(hex_colour: str) -> PatternFill:
    return PatternFill("solid", fgColor=hex_colour)


def _make_font(
    bold: bool = False,
    colour: str = "000000",
    size: int = 10,
    italic: bool = False,
    underline: Optional[str] = None,
) -> Font:
    return Font(bold=bold, color=colour, size=size, italic=italic, underline=underline)


def _thin_border_bottom(colour: str = "334155") -> Border:
    side = Side(style="thin", color=colour)
    return Border(bottom=side)


def _outer_border(colour: str = "CBD5E1") -> Border:
    side = Side(style="thin", color=colour)
    return Border(left=side, right=side, top=side, bottom=side)


# ── Sheet 1 builder ───────────────────────────────────────────────────────────

def _build_lead_results_sheet(ws, leads: list[dict], search_meta: dict) -> None:
    num_cols = len(EXCEL_COLUMNS)

    # ── Row 1: subtitle banner ────────────────────────────────────────────────
    location   = search_meta.get("location", "")
    export_date = str(date.today())
    lead_count  = len(leads)
    subtitle_text = (
        f"ClientRadar Lead Export  —  {location}  —  {export_date}  —  {lead_count} leads"
    )

    ws.row_dimensions[1].height = 20
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=num_cols)
    title_cell = ws.cell(row=1, column=1, value=subtitle_text)
    title_cell.fill      = _make_fill(SUBTITLE_BG)
    title_cell.font      = _make_font(bold=False, colour="FFFFFF", size=10, italic=True)
    title_cell.alignment = Alignment(horizontal="left", vertical="center")

    # ── Row 2: column headers ─────────────────────────────────────────────────
    ws.row_dimensions[2].height = 32
    header_fill = _make_fill(HEADER_BG)
    header_border = _thin_border_bottom(HEADER_BORDER)

    for col_idx, (header, _field, width, h_align, bold, _wrap) in enumerate(EXCEL_COLUMNS, start=1):
        cell = ws.cell(row=2, column=col_idx, value=header)
        cell.fill      = header_fill
        cell.font      = _make_font(bold=True, colour=HEADER_FG, size=11)
        cell.alignment = Alignment(horizontal=h_align, vertical="center")
        cell.border    = header_border
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    # ── Freeze panes at A3 ────────────────────────────────────────────────────
    ws.freeze_panes = "A3"

    # ── Data rows from row 3 ──────────────────────────────────────────────────
    for row_num, lead in enumerate(leads, start=3):
        data_row_idx = row_num - 3   # 0-based for alternating logic

        raw_label  = str(lead.get("label") or "")
        row_bg     = LABEL_ROW_COLOURS.get(raw_label, ROW_ODD if data_row_idx % 2 == 0 else ROW_EVEN)
        row_fill   = _make_fill(row_bg)
        row_height = 20
        ws.row_dimensions[row_num].height = row_height

        for col_idx, (header, field, _width, h_align, bold, wrap) in enumerate(EXCEL_COLUMNS, start=1):
            raw_value = lead.get(field)
            cell = ws.cell(row=row_num, column=col_idx)
            cell.fill = row_fill

            # ── URL cells (Website, Source Link) ──────────────────────────────
            if col_idx in _URL_COLS:
                url = str(raw_value).strip() if raw_value else ""
                if url and url.lower().startswith("http") and url != NULL_DISPLAY:
                    cell.value     = url
                    cell.hyperlink = url
                    cell.font      = _make_font(colour="1D4ED8", underline="single", size=10)
                else:
                    cell.value = NULL_DISPLAY
                    cell.font  = _make_font(colour="94A3B8", size=10)
                cell.alignment = Alignment(horizontal="left", vertical="center")
                continue

            # ── Phone cell — text format ──────────────────────────────────────
            if col_idx == _PHONE_COL:
                phone_val = str(raw_value).strip() if raw_value else ""
                cell.value         = phone_val if phone_val else NULL_DISPLAY
                cell.number_format = "@"
                cell.font          = _make_font(size=10)
                cell.alignment     = Alignment(horizontal="left", vertical="center")
                continue

            # ── Fit Score cell — colour by score ─────────────────────────────
            if col_idx == _SCORE_COL:
                cell.value     = _v(raw_value)
                score_col      = _score_colour(raw_value)
                score_bold     = raw_value is not None and int(raw_value if raw_value else 0) >= 70
                cell.font      = _make_font(bold=score_bold, colour=score_col or "475569", size=10)
                cell.alignment = Alignment(horizontal="center", vertical="center")
                continue

            # ── Label cell — coloured font ────────────────────────────────────
            if col_idx == _LABEL_COL:
                display_label = _display_label(raw_label)
                cell.value     = display_label or NULL_DISPLAY
                fg             = LABEL_CELL_FG.get(display_label, "475569")
                cell.font      = _make_font(bold=True, colour=fg, size=10)
                cell.alignment = Alignment(horizontal="center", vertical="center")
                continue

            # ── Standard cell ─────────────────────────────────────────────────
            cell.value     = _v(raw_value)
            cell.font      = _make_font(bold=bold, size=10)
            cell.alignment = Alignment(
                horizontal=h_align,
                vertical="top" if wrap else "center",
                wrap_text=wrap,
            )

    # ── Outer border around entire data range ─────────────────────────────────
    if leads:
        last_row = 2 + len(leads)
        thin = Side(style="thin", color="CBD5E1")
        for row in ws.iter_rows(min_row=2, max_row=last_row, min_col=1, max_col=num_cols):
            for cell in row:
                existing = cell.border
                left   = thin if cell.column == 1       else existing.left
                right  = thin if cell.column == num_cols else existing.right
                top    = thin if cell.row == 2          else existing.top
                bottom = thin if cell.row == last_row   else existing.bottom
                cell.border = Border(left=left, right=right, top=top, bottom=bottom)


def _display_label(db_label: str) -> str:
    """Convert DB label snake_case to display label."""
    _MAP = {
        "hot":          "Hot Lead",
        "warm":         "Warm Lead",
        "low_priority": "Low Priority",
        "not_relevant": "Not Relevant",
    }
    return _MAP.get(db_label.lower().strip(), db_label)


# ── Sheet 2 builder ───────────────────────────────────────────────────────────

def _build_search_summary_sheet(ws, leads: list[dict], search_meta: dict, exported_by: str) -> None:
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 45

    # Derived counts
    hot_count   = int(search_meta.get("hot_leads_count", 0)  or 0)
    warm_count  = int(search_meta.get("warm_leads_count", 0) or 0)
    qual_count  = int(search_meta.get("qualified_leads", 0)  or 0)

    label_counts: dict[str, int] = {}
    for lead in leads:
        lbl = str(lead.get("label") or "")
        label_counts[lbl] = label_counts.get(lbl, 0) + 1
    not_relevant_count = label_counts.get("not_relevant", 0)
    low_priority_count = max(0, qual_count - hot_count - warm_count - not_relevant_count)

    industries = search_meta.get("target_industries") or []
    if isinstance(industries, list):
        industries_str = ", ".join(str(i) for i in industries)
    else:
        industries_str = str(industries)

    created_at_raw = search_meta.get("created_at", "")
    date_of_search = str(created_at_raw)[:10] if created_at_raw else NULL_DISPLAY
    export_date    = str(date.today())

    # ── Merged header row ─────────────────────────────────────────────────────
    ws.row_dimensions[1].height = 28
    ws.merge_cells("A1:B1")
    hdr = ws.cell(row=1, column=1, value="Search Overview")
    hdr.fill      = _make_fill(SUMMARY_HEADER_BG)
    hdr.font      = _make_font(bold=True, colour="FFFFFF", size=12)
    hdr.alignment = Alignment(horizontal="left", vertical="center")

    # ── Data rows ─────────────────────────────────────────────────────────────
    rows: list[tuple[str, Any]] = [
        ("Search ID",                search_meta.get("search_id", NULL_DISPLAY)),
        ("Export Date",              export_date),
        ("Exported By",              exported_by or NULL_DISPLAY),
        ("",                         ""),
        ("Target Location",          search_meta.get("location", NULL_DISPLAY) or NULL_DISPLAY),
        ("Target Industries",        industries_str or NULL_DISPLAY),
        ("Date of Search",           date_of_search),
        ("",                         ""),
        ("Total Raw Leads Found",    search_meta.get("raw_leads_found",    0)),
        ("Qualified After Filter",   qual_count),
        ("Duplicates Removed",       search_meta.get("duplicates_removed", 0)),
        ("",                         ""),
        ("Hot Leads (Score 85-100)", hot_count),
        ("Warm Leads (Score 70-84)", warm_count),
        ("Low Priority (Score 50-69)", low_priority_count),
        ("Not Relevant (Score 0-49)",  not_relevant_count),
        ("",                         ""),
        ("Leads in This Export",     len(leads)),
        ("Filter Applied",           "All Leads"),   # caller can override if label filter used
    ]

    for i, (label_text, value) in enumerate(rows, start=2):
        row_num = i
        ws.row_dimensions[row_num].height = 20
        a_cell = ws.cell(row=row_num, column=1, value=label_text)
        b_cell = ws.cell(row=row_num, column=2, value=value if value != "" else None)

        # Alternating fill (skip blank separator rows)
        if label_text:
            fill_colour = ROW_ODD if (i % 2 == 0) else ROW_EVEN
            a_cell.fill = _make_fill(fill_colour)
            b_cell.fill = _make_fill(fill_colour)

        a_cell.font      = _make_font(bold=bool(label_text), size=10)
        a_cell.alignment = Alignment(horizontal="left", vertical="center")

        # Number cells: bold + right-aligned in column B
        is_number = isinstance(value, int)
        b_cell.font      = _make_font(bold=is_number, size=10)
        b_cell.alignment = Alignment(horizontal="right" if is_number else "left", vertical="center")


# ── Sheet 3 builder ───────────────────────────────────────────────────────────

def _build_howto_sheet(ws) -> None:
    ws.column_dimensions["A"].width = 25
    ws.column_dimensions["B"].width = 30
    ws.column_dimensions["C"].width = 15
    ws.column_dimensions["D"].width = 20

    # Merged header
    ws.row_dimensions[1].height = 30
    ws.merge_cells("A1:D1")
    hdr = ws.cell(row=1, column=1, value="How to Use This Export")
    hdr.fill      = _make_fill(HOWTO_HEADER_BG)
    hdr.font      = _make_font(bold=True, colour="FFFFFF", size=12)
    hdr.alignment = Alignment(horizontal="left", vertical="center")

    # Guide rows: (section_label, key, explanation)
    # key goes in col A (bold), explanation merged into cols B-D
    guide_rows: list[tuple[str, str, str]] = [
        ("Lead Quality Labels", "",                      ""),
        ("",                    "Hot Lead (85-100)",     "This business is a strong fit. Contact immediately."),
        ("",                    "Warm Lead (70-84)",     "Good potential. Research before outreach."),
        ("",                    "Low Priority (50-69)",  "Possible fit. Follow up when time allows."),
        ("",                    "Not Relevant (0-49)",   "Does not closely match your profile. Deprioritise."),
        ("",                    "",                      ""),
        ("Fit Score",           "",                      ""),
        ("",                    "How it works",          "Score out of 100 based on location match, industry fit, service need, contact availability, and 4 other signals. Higher is better."),
        ("",                    "",                      ""),
        ("Columns to act on first", "",                  ""),
        ("",                    "Phone & Email",         "Use these for direct outreach."),
        ("",                    "Website",               "Visit to understand the business before calling."),
        ("",                    "Why This Lead",         "Read before reaching out — personalise your pitch with this."),
        ("",                    "Recommended Action",    "Follow the suggested action for each lead tier."),
        ("",                    "",                      ""),
        ("Tips",                "",                      ""),
        ("",                    "Sort by Fit Score",     "Column K — highest score = best leads."),
        ("",                    "Filter by Label",       "Column L — filter to \"Hot Lead\" to see only top leads."),
        ("",                    "Colours",               "Row colours match lead quality: rose=hot, amber=warm."),
    ]

    for i, (section, key, explanation) in enumerate(guide_rows, start=2):
        ws.row_dimensions[i].height = 20

        a_cell = ws.cell(row=i, column=1, value=section or key or None)
        ws.merge_cells(start_row=i, start_column=2, end_row=i, end_column=4)
        b_cell = ws.cell(row=i, column=2, value=explanation or None)

        is_section = bool(section)
        a_cell.font      = _make_font(bold=True, size=10, colour="1E293B" if is_section else "334155")
        a_cell.alignment = Alignment(horizontal="left", vertical="center")

        b_cell.font      = _make_font(size=10, colour="475569")
        b_cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)


# ── Public API ────────────────────────────────────────────────────────────────

def build_excel_bytes(
    leads: list[dict],
    search_meta: dict,
    exported_by: str,
) -> io.BytesIO:
    """
    Build a formatted 3-sheet .xlsx workbook from prepared lead data.

    Args:
        leads:       Lead dicts prepared by export_service.prepare_export_data().
        search_meta: Search metadata dict (search_id, location, counts, etc.).
        exported_by: User email or UUID string (shown in Search Summary sheet).

    Returns:
        io.BytesIO positioned at offset 0, ready for streaming.
    """
    wb = Workbook()

    # Sheet 1: Lead Results
    ws1 = wb.active
    ws1.title = "Lead Results"
    _build_lead_results_sheet(ws1, leads, search_meta)

    # Sheet 2: Search Summary
    ws2 = wb.create_sheet(title="Search Summary")
    _build_search_summary_sheet(ws2, leads, search_meta, exported_by)

    # Sheet 3: How to Use
    ws3 = wb.create_sheet(title="How to Use")
    _build_howto_sheet(ws3)

    try:
        output = io.BytesIO()
        wb.save(output)
        output.seek(0)
        logger.info(
            "[excel_builder] Workbook built: leads=%d sheets=%s",
            len(leads), wb.sheetnames,
        )
        return output
    except Exception as exc:
        logger.error("[excel_builder] Workbook serialisation failed: %s", exc)
        raise
