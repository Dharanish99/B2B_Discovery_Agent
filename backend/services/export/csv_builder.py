"""
CSV Builder for Phase 11 export (EXPORT-001).

Provides:
  build_csv_bytes(leads: list[dict]) -> io.BytesIO

Produces a UTF-8 BOM encoded CSV (utf-8-sig) so that Microsoft Excel on
Windows renders non-ASCII characters (Tamil, etc.) without garbling.

Column order is defined once in EXPORT_COLUMNS and used by both the builder
and the test suite — do not change order without updating tests and the spec.

Null values are normalised to empty string "" before writing so that
the CSV never contains the literal strings "None", "null", or "NaN".
"""

import csv
import io
from typing import Any

# ── Column specification ──────────────────────────────────────────────────────
# (Header, source_field) pairs in the exact export order (Technical Req 3).

EXPORT_COLUMNS: list[tuple[str, str]] = [
    ("Rank",             "rank"),
    ("Business Name",    "business_name"),
    ("Category",         "category"),
    ("Location",         "location"),
    ("Address",          "address"),
    ("Phone",            "phone"),
    ("Email",            "email"),
    ("Website",          "website"),
    ("Source URL",       "source_url"),
    ("Source Type",      "source_type"),
    ("Fit Score",        "fit_score"),
    ("Label",            "label"),
    ("Match Reason",     "match_reason"),
    ("Suggested Action", "suggested_action"),
    ("Confidence Level", "confidence_level"),
    ("Date Found",       "date_found"),
]


def _normalise(value: Any) -> str:
    """Convert None / NaN / 'None' to empty string. Leave others as-is."""
    if value is None:
        return ""
    s = str(value)
    if s.lower() in ("none", "nan", "null"):
        return ""
    return s


def build_csv_bytes(leads: list[dict]) -> io.BytesIO:
    """
    Build a UTF-8 BOM CSV file in memory from a list of transformed lead dicts.

    Args:
        leads: List of lead dicts prepared by export_service.prepare_export_data().
               Fields have already been transformed (confidence %, date strings, etc.).

    Returns:
        io.BytesIO positioned at offset 0, ready for streaming.
    """
    output = io.StringIO()
    headers = [col[0] for col in EXPORT_COLUMNS]

    writer = csv.DictWriter(
        output,
        fieldnames=headers,
        extrasaction="ignore",
        lineterminator="\r\n",  # RFC 4180 compliant
    )
    writer.writeheader()

    for lead in leads:
        row = {
            header: _normalise(lead.get(field))
            for header, field in EXPORT_COLUMNS
        }
        writer.writerow(row)

    # utf-8-sig adds the BOM (U+FEFF) at the start so Excel on Windows
    # correctly detects the UTF-8 encoding when opening via file association.
    encoded = output.getvalue().encode("utf-8-sig")
    output.close()

    result = io.BytesIO(encoded)
    result.seek(0)
    return result
