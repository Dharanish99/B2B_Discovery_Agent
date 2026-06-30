# Phase 19 UI Audit

## Files Found

- Results page: `frontend/app/searches/[search_id]/results/page.tsx`
- Lead table: `frontend/app/searches/[search_id]/results/components/LeadTable.tsx`
- Lead row: `frontend/app/searches/[search_id]/results/components/LeadTableRow.tsx`
- Lead detail sheet: `frontend/app/searches/[search_id]/results/components/LeadDetailSheet.tsx`
- Summary cards: `frontend/app/searches/[search_id]/results/components/SummaryCards.tsx`
- Ask AI: `frontend/app/searches/[search_id]/results/components/AskAIPanel.tsx`, `AskAIInput.tsx`, `AskAIResponse.tsx`
- Report summary: `frontend/app/searches/[search_id]/results/components/ReportSummaryCard.tsx`
- Export: `frontend/app/searches/[search_id]/results/components/ExportButton.tsx`
- Lead API client/types: `frontend/lib/api/leads.ts`, `frontend/types/lead.ts`
- Search API client: `frontend/lib/api/searches.ts`
- Backend lead schemas/routes: `backend/schemas/lead_schemas.py`, `backend/routes/leads.py`, `backend/routes/searches.py`
- Backend repositories/services: `backend/database/leads_repository.py`, `backend/services/lead_service.py`, `backend/services/search_service.py`
- Forum summary storage: `backend/services/forum/forum_signals_repository.py`, `database/migrations/018_forum_signals_schema.sql`

## Current Data Fields Available

- Existing list/detail fields: business name, category, location, address, phone, email, website, source URL/type, fit score, label, match reason, suggested action, confidence level, date found.
- Search status fields: raw leads found, qualified leads, duplicates removed, hot/warm counts, progress status, generated queries.
- Report summary and Ask AI are already exposed through `/api/v1/searches/{id}/summary` and `/api/v1/searches/{id}/ask`.
- Export remains handled through existing export components/routes.

## V2 Fields Already Present

- `qualified_leads`: `source_confidence`, `sources_found`, `merged_from_raw_lead_ids`, `data_conflicts`, `enrichment_summary`, startup columns from migration 017.
- `searches`: forum summary fields from migration 018: `forum_signals_count`, `forum_market_summary`, `forum_keywords`, `forum_pain_points`.
- `forum_signals`: safe display columns for high-intent examples and suggested queries.

## V2 Fields Missing Or Not Guaranteed

- `qualified_leads.source_platform` is not present in the migrations; UI supports it if returned later, but the list query does not select it.
- `qualified_leads.enrichment_status`, `enrichment_evidence`, and `enrichment_errors` are not guaranteed by the current migrations; UI treats them as optional. Raw lead enrichment evidence is not exposed through normal lead endpoints.
- Full raw payloads exist in source/forum tables but are intentionally not exposed in the normal UI.

## UI Components Modified Or Added

- Added `SourceBadges`, `SourceConfidenceBadge`, `DataConflictIndicator`.
- Added `AdvancedLeadFilters`.
- Added `EnrichmentSummaryPanel`, `StartupInfoPanel`, `ForumMarketInsightsCard`.
- Updated `LeadTable`, `LeadTableRow`, `LeadDetailSheet`, `SummaryCards`, and the results page.
- Updated frontend lead/search types and API normalization.
- Updated backend lead/search schemas and safe response mappings.
