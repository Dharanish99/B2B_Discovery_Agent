# Frontend V2 Alignment Audit

## Files Found

- Landing page: `frontend/app/page.tsx`
- Business profile form: `frontend/app/(protected)/profile/new/page.tsx`
- Discovery profile preview / search start: `frontend/app/(protected)/profile/[id]/preview/page.tsx`
- Progress page: `frontend/app/searches/[search_id]/progress/page.tsx`
- Results page: `frontend/app/searches/[search_id]/results/page.tsx`
- Result intelligence components: `frontend/app/searches/[search_id]/results/components/*`
- Profile API hook/types: `frontend/hooks/useBusinessProfile.ts`
- Search API client/types: `frontend/lib/api/searches.ts`
- Shared visual primitives/styles: `frontend/app/globals.css`, `frontend/components/ui/*`

## Current Support

- `search_mode` support exists in the search API client and backend search creation payload.
- Profile preview sends `search_mode` to `createSearch`.
- Progress and results pages already show selected pipeline metadata when backend returns it: mode, detected type, selected sources, skipped sources.
- Results page includes Phase 19 intelligence: source badges, source trust, conflicts, enrichment panel, startup panel, and forum market insights.

## Gaps Found

- Landing page still used fake dashboard-style lead metrics before any search existed.
- Landing page copy described a simpler local lead finder instead of source-aware B2B intelligence.
- Header labels used internal/demo wording: `Design`, `Flow`.
- Profile form said `Step 1 of 2` while showing three sections.
- Long tags/chips could become oversized and visually noisy.
- Profile setup did not show Search Mode or likely pipeline preview.
- Profile preview had Search Mode but did not explain likely sources before starting discovery.

## Updates Made

- Replaced landing fake metrics with a Discovery Pipeline preview.
- Updated landing hero, nav labels, bottom cards, and source section copy for V2.
- Fixed profile setup wording and section labels.
- Added compact chip truncation with full text in `title`.
- Added Normal Search / Deep Search selector on profile setup.
- Stored preferred search mode in `sessionStorage` and carried it into profile preview.
- Added frontend-only Likely Pipeline preview on profile setup and preview pages.
- Kept backend Source Router as final authority; frontend preview is explicitly advisory.

## Risky Areas

- Profile setup still stores services/products as arrays because backend schema expects arrays.
- Likely Pipeline preview is intentionally heuristic and may differ from backend router decisions.
- Existing dirty worktree contains prior Phase 17-20 changes; this phase avoids reverting them.
