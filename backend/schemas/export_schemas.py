"""
Pydantic schemas and constants for Phase 11 Export endpoints.

Provides:
  ExportLabelFilter — Enum of valid label query param values.
  LABEL_FILTER_MAP  — Maps param values to DB label strings.
  ExportQueryParams — Used for documenting the optional label query param.
"""

from enum import Enum
from typing import Optional
from pydantic import BaseModel


class ExportLabelFilter(str, Enum):
    hot          = "hot"
    warm         = "warm"
    low_priority = "low_priority"
    not_relevant = "not_relevant"


# Maps the URL query param value to the DB label string stored in qualified_leads.label
LABEL_FILTER_MAP: dict[ExportLabelFilter, str] = {
    ExportLabelFilter.hot:          "Hot Lead",
    ExportLabelFilter.warm:         "Warm Lead",
    ExportLabelFilter.low_priority: "Low Priority",
    ExportLabelFilter.not_relevant: "Not Relevant",
}


class ExportQueryParams(BaseModel):
    """Optional query params for both export endpoints."""
    label: Optional[ExportLabelFilter] = None
