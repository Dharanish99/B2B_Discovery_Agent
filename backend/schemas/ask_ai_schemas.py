"""
Pydantic schemas for Phase 10 Ask AI and Report Summary endpoints.

Defines:
  - AskAIRequest   — validated POST body for /searches/{id}/ask
  - AskAIResponse  — response envelope from the Ask AI endpoint
  - ReportSummaryResponse — response for GET /searches/{id}/summary
"""

from pydantic import BaseModel, Field


class AskAIRequest(BaseModel):
    """Validated request body for POST /searches/{id}/ask."""

    question: str = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Natural-language question about the current search results (max 500 chars).",
    )


class AskAIResponse(BaseModel):
    """Response from the Ask AI endpoint."""

    answer: str
    search_id: str
    interaction_id: str          # UUID of the logged ai_interactions row


class ReportSummaryResponse(BaseModel):
    """Response for GET /searches/{id}/summary."""

    search_id: str
    summary: str
    generated: bool              # True = freshly generated; False = returned from cache
