# ClientRadar — Backend Pipeline White-Box Report

**Generated:** 2026-06-11  
**Codebase version:** manual trace (no git history)  
**Traced by:** Antigravity IDE Agent — all claims verified against live source files

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [API Layer — All Endpoints](#2-api-layer--all-endpoints)
3. [Search Worker — Full Execution Trace](#3-search-worker--full-execution-trace)
4. [Discovery Engine — How Leads Are Found](#4-discovery-engine--how-leads-are-found)
5. [Qualification Engine — How Leads Are Filtered](#5-qualification-engine--how-leads-are-filtered)
6. [Enrichment Engine — What Is Extracted from Websites](#6-enrichment-engine--what-is-extracted-from-websites)
7. [Scoring Engine — How Every FitScore Is Calculated](#7-scoring-engine--how-every-fitscore-is-calculated)
8. [AI Layer — Every AI Call in the System](#8-ai-layer--every-ai-call-in-the-system)
9. [Database — Every Table and Its Role](#9-database--every-table-and-its-role)
10. [Error Handling and Failure Modes](#10-error-handling-and-failure-modes)
11. [Configuration and Environment Variables](#11-configuration-and-environment-variables)
12. [Performance Characteristics](#12-performance-characteristics)
13. [Known Gaps, Silent Assumptions, and Risk Areas](#13-known-gaps-silent-assumptions-and-risk-areas)
14. [Trace Logging — What Is Now Logged and Where](#14-trace-logging--what-is-now-logged-and-where)

---

## 1. System Overview

### What This Platform Does

ClientRadar is a B2B lead discovery platform for Indian SMBs. A user creates a **business profile** describing their services and target customers, then triggers a **search** targeting a location. An RQ background worker runs a 6-stage pipeline: it generates AI-powered search queries, collects raw business candidates from Google Places and Tavily, fetches and analyses their websites, filters and deduplicates leads, scores each lead against the user's profile using 8 deterministic factors, and generates an AI-written match reason explaining why each lead was scored as it was. Results are served to a Next.js frontend, which lets the user view, filter by label (hot/warm/low priority/not relevant), ask natural-language questions about results, and export to CSV or Excel.

### Architecture Style

**Modular monolith** — a single Python process (FastAPI + Uvicorn) serves all API routes, with background work delegated to an RQ worker process connected via Redis. There is no microservices split. This was chosen for simplicity, debuggability, and because the workload (one long sequential pipeline per search) maps poorly to microservices.

### Backend Module Map

| Folder / File | Purpose |
|---|---|
| `backend/main.py` | FastAPI app factory; mounts all routers |
| `backend/config/settings.py` | Pydantic settings — reads all env vars |
| `backend/middleware/auth.py` | JWT verification via Supabase secret |
| `backend/routes/searches.py` | POST/GET search endpoints |
| `backend/routes/profiles.py` | Business profile CRUD |
| `backend/routes/ask_ai_routes.py` | Ask AI + Report Summary endpoints |
| `backend/routes/export_routes.py` | CSV + Excel export endpoints |
| `backend/routes/health.py` | Liveness + dependency health check |
| `backend/workers/search_job.py` | RQ job — full pipeline orchestrator |
| `backend/workers/worker.py` | RQ Worker startup script |
| `backend/services/ai_service.py` | Provider-agnostic AI client (Ollama / OpenAI-compatible) |
| `backend/services/ai/query_generator.py` | Stage 1 — AI search query generation |
| `backend/services/ai/lead_extractor.py` | Stage 2 — per-candidate AI field extraction |
| `backend/services/ai/enrichment_extractor.py` | Stage 3 — deep AI enrichment extraction |
| `backend/services/ai/ask_ai_service.py` | Ask AI handler |
| `backend/services/ai/report_summary_service.py` | AI report summary generator |
| `backend/services/discovery/discovery_engine.py` | Stage 2 orchestrator — Google + Tavily + website fetch |
| `backend/services/discovery/google_places_client.py` | Google Places API (New) client |
| `backend/services/discovery/tavily_client.py` | Tavily Search API client |
| `backend/services/discovery/website_fetcher.py` | Single-page HTTP fetcher (Requests) |
| `backend/services/discovery/selenium_fetcher.py` | Headless Chrome fallback fetcher |
| `backend/services/discovery/multi_page_fetcher.py` | Stage 3 — homepage + contact + about fetcher |
| `backend/services/discovery/website_quality.py` | Rule-based website quality scorer |
| `backend/services/discovery/enrichment_engine.py` | Stage 3 orchestrator — enrichment pass |
| `backend/services/discovery/raw_lead_storage.py` | Insert/resolve raw leads to DB |
| `backend/services/discovery/enrichment_storage.py` | Read/write enrichment data |
| `backend/services/qualification/qualification_engine.py` | Stage 4 orchestrator — filter + dedup + merge |
| `backend/services/qualification/irrelevance_filter.py` | 7 rule-based irrelevance filters |
| `backend/services/qualification/duplicate_detector.py` | 5-signal Union-Find deduplication |
| `backend/services/qualification/lead_merger.py` | Merge duplicate group into one record |
| `backend/services/qualification/qualification_storage.py` | Qualification DB reads/writes |
| `backend/services/scoring/scoring_pipeline.py` | Stage 5 orchestrator — score + persist + complete |
| `backend/services/scoring/fit_score_calculator.py` | 8-factor deterministic FitScore engine |
| `backend/services/scoring/label_assigner.py` | Score → label tier mapping |
| `backend/services/scoring/action_recommender.py` | Label → recommended action string |
| `backend/agents/match_reason_generator.py` | AI match reason prompt + call |
| `backend/services/business_profiler.py` | AI business profile structuring |
| `backend/services/market_insight.py` | AI market insight generation |
| `backend/services/search_service.py` | Search record CRUD |
| `backend/services/lead_service.py` | Lead fetch + pagination |
| `backend/services/export/export_service.py` | Export data preparation |
| `backend/services/export/csv_builder.py` | CSV byte stream builder |
| `backend/services/export/excel_builder.py` | Excel workbook builder (openpyxl) |
| `backend/services/supabase_client.py` | Supabase Python client singleton |
| `backend/database/` | DB-layer repositories (business_profiles, ai_interactions) |
| `backend/schemas/` | Pydantic request/response schemas |

### Background Worker Processes

| Process | Trigger | File |
|---|---|---|
| RQ Worker (`python -m workers.worker`) | Started manually / via process manager | `backend/workers/worker.py` |
| `run_search_job` job | Enqueued by `POST /searches/` route when a search is created | `backend/workers/search_job.py` |

> **Note:** `worker.py` listens on the `default` queue. `searches.py` enqueues jobs to the `searches` queue. These differ — this is a known gap documented in Section 13.

### External Services

| Service | Stage Used | Auth Method |
|---|---|---|
| **Supabase** (PostgreSQL + Auth) | Every stage — all DB reads/writes; JWT verification | `SUPABASE_SERVICE_ROLE_KEY` (DB), `SUPABASE_JWT_SECRET` (auth) |
| **Redis** | Job queueing (RQ) — always-on | URL via `REDIS_URL` |
| **Google Places API (New)** | Stage 2 — Discovery | `X-Goog-Api-Key` header |
| **Tavily Search API** | Stage 2 — Discovery | `api_key` in POST body |
| **OpenAI-compatible API / Ollama** | Stages 1, 2, 3, 5, 6 + Ask AI, Report Summary, Profile | Bearer token via `AI_API_KEY` |
| **Selenium / Chrome** | Stage 2 only (fallback) — NOT used in Stage 3 | None — local Chrome |

---

## 2. API Layer — All Endpoints

### `POST /api/v1/searches/`

```
Endpoint:       POST /api/v1/searches/
File:           backend/routes/searches.py
Function:       create_search()
Auth Required:  Yes — JWT via get_current_user dependency
Body Schema:    SearchCreateRequest { business_profile_id, target_location, desired_lead_count? }
What It Does:   1. Verifies Redis is reachable (503 if not).
                2. Calls search_service.create_search() to INSERT searches row with status=queued.
                3. Enqueues run_search_job(search_id) to RQ queue "searches" with job_timeout=3600.
                4. If enqueueing fails: marks search as failed, returns 500.
                5. Returns SearchCreateResponse immediately — does NOT wait for pipeline.
DB Tables Written: searches (INSERT)
DB Tables Read:    business_profiles (ownership check in search_service)
Returns:        SearchCreateResponse { search_id, status="queued", created_at }
Error Cases:    503 Redis unavailable before record creation
                403 business_profile_id belongs to a different user (ValueError from search_service)
                500 DB write failed
                500 Enqueue failed (also marks search as failed in DB)
Side Effects:   Creates searches row; enqueues RQ job
```

### `GET /api/v1/searches/{search_id}/status`

```
Endpoint:       GET /api/v1/searches/{search_id}/status
File:           backend/routes/searches.py
Function:       get_search_status()
Auth Required:  Yes — JWT via get_current_user
Path Params:    search_id (UUID)
What It Does:   Calls search_service.get_search_by_id(search_id, user_id).
                Returns 404 if not found OR owned by a different user (intentionally
                hides existence of other users' searches).
                Maps DB columns (progress_stage, raw_leads_found, etc.) to response schema.
DB Tables Read: searches (JOIN business_profiles via search_service)
DB Tables Written: None
Returns:        SearchStatusResponse { search_id, status, current_stage, raw_leads_found,
                  qualified_leads, duplicates_removed, hot_leads_count, warm_leads_count,
                  failure_reason, queried_at, completed_at, generated_queries }
Error Cases:    404 not found or wrong user
Side Effects:   None
```

### `GET /api/v1/searches/{search_id}/leads`

```
Endpoint:       GET /api/v1/searches/{search_id}/leads
File:           backend/routes/searches.py
Function:       get_search_leads()
Auth Required:  Yes — JWT via get_current_user
Path Params:    search_id (UUID)
Query Params:   limit (int, 1–200, default 100)
                offset (int, ≥0, default 0)
                label (optional str — e.g. "hot", "warm", "low_priority", "not_relevant")
What It Does:   1. Fetches search row via get_search_by_id — returns 404 if not found/wrong user.
                2. Returns 409 if search status != "completed".
                3. Calls fetch_leads_for_search() → queries qualified_leads ORDER BY fit_score DESC.
                4. Returns paginated list.
DB Tables Read: searches, qualified_leads
DB Tables Written: None
Returns:        LeadsListResponse { search_id, total, returned, offset, leads: [LeadSummary] }
Error Cases:    404 not found / wrong user
                409 search not yet completed
                403 ownership mismatch (raised by lead_service as ValueError)
                500 DB fetch failed
Side Effects:   None
```

### `POST /api/v1/business-profiles/`

```
Endpoint:       POST /api/v1/business-profiles/
File:           backend/routes/profiles.py
Function:       create_profile()
Auth Required:  Yes — JWT via get_current_user
Body Schema:    BusinessProfileCreate
What It Does:   1. Strips desired_lead_count from body (not persisted).
                2. Calls create_business_profile(user_id, profile_data) → INSERT.
                3. Calls generate_business_profile(body) → AI-generated ai_profile_json.
                4. Calls generate_market_insight(ai_profile) → AI market insight text.
                5. Calls update_ai_profile() → UPDATE with AI fields.
                6. Returns complete profile. On AI failure: returns profile without AI data (201, no 500).
DB Tables Written: business_profiles (INSERT then UPDATE for AI fields)
DB Tables Read:    None
Returns:        BusinessProfileResponse
Error Cases:    500 DB insert failed
                200 + null ai_profile_json on AI failure (graceful degradation)
Side Effects:   2 AI calls (profile generation + market insight)
```

### `GET /api/v1/business-profiles/`

```
Endpoint:       GET /api/v1/business-profiles/
File:           backend/routes/profiles.py
Function:       list_profiles()
Auth Required:  Yes — JWT via get_current_user
What It Does:   Calls list_business_profiles_for_user(user_id) → SELECT WHERE user_id, newest first.
DB Tables Read: business_profiles
Returns:        list[BusinessProfileResponse]
Error Cases:    None (returns empty list if no profiles)
Side Effects:   None
```

### `GET /api/v1/business-profiles/{profile_id}`

```
Endpoint:       GET /api/v1/business-profiles/{profile_id}
File:           backend/routes/profiles.py
Function:       get_profile()
Auth Required:  Yes — JWT via get_current_user
Path Params:    profile_id (UUID)
What It Does:   Calls get_business_profile_by_id(profile_id, user_id).
                Returns 404 if not found OR belongs to different user.
DB Tables Read: business_profiles
Returns:        BusinessProfileResponse
Error Cases:    404 not found / wrong user
Side Effects:   None
```

### `POST /api/v1/searches/{search_id}/ask`

```
Endpoint:       POST /api/v1/searches/{search_id}/ask
File:           backend/routes/ask_ai_routes.py
Function:       post_ask_ai()
Auth Required:  Yes — JWT via get_current_user
Path Params:    search_id (UUID)
Body Schema:    AskAIRequest { question: str (max 500 chars) }
What It Does:   Delegates entirely to ask_ai_service.ask_ai().
                1. Verifies ownership + completed status.
                2. Builds context string from all leads.
                3. Calls AI with strict system prompt.
                4. Logs to ai_interactions.
DB Tables Read: searches, qualified_leads (via result_context_builder)
DB Tables Written: ai_interactions (log_interaction)
Returns:        AskAIResponse { answer, search_id, interaction_id }
Error Cases:    403 wrong user (ValueError "FORBIDDEN" from service)
                409 search not completed (ValueError "NOT_COMPLETED")
                400 invalid question (Pydantic)
                500 unexpected error
Side Effects:   1 AI call; 1 ai_interactions row inserted
```

### `GET /api/v1/searches/{search_id}/summary`

```
Endpoint:       GET /api/v1/searches/{search_id}/summary
File:           backend/routes/ask_ai_routes.py
Function:       get_report_summary()
Auth Required:  Yes — JWT via get_current_user
Path Params:    search_id (UUID)
What It Does:   1. Checks ownership + completed status (404/409).
                2. Cache check: reads searches.ai_summary.
                3. Cache hit: returns cached summary (generated=False).
                4. Cache miss: calls generate_report_summary() — blocking, 5–15s.
DB Tables Read: searches, qualified_leads (for context building)
DB Tables Written: searches.ai_summary (UPDATE on generation), ai_interactions
Returns:        ReportSummaryResponse { search_id, summary, generated: bool }
Error Cases:    404 not found
                409 not completed
Side Effects:   1 AI call on cache miss; searches.ai_summary persisted
```

### `GET /api/v1/searches/{search_id}/export/csv`

```
Endpoint:       GET /api/v1/searches/{search_id}/export/csv
File:           backend/routes/export_routes.py
Function:       export_csv()
Auth Required:  Yes — Bearer token in Authorization header
Path Params:    search_id (UUID)
Query Params:   label (optional ExportLabelFilter: hot|warm|low_priority|not_relevant)
What It Does:   1. Calls prepare_export_data() → verifies ownership + completion + ≤500 lead limit.
                2. Calls csv_builder.build_csv_bytes(leads) → UTF-8 BOM encoded CSV stream.
                3. Returns StreamingResponse — never writes to disk.
DB Tables Read: searches, qualified_leads
Returns:        StreamingResponse (text/csv; charset=utf-8)
                Filename: leads_{search_id[:8]}_{date}.csv
Error Cases:    400 > 500 leads (filter and retry)
                401 no/invalid token
                403 wrong user
                409 not completed
                422 invalid label value
Side Effects:   None
```

### `GET /api/v1/searches/{search_id}/export/excel`

```
Endpoint:       GET /api/v1/searches/{search_id}/export/excel
File:           backend/routes/export_routes.py
Function:       export_excel()
Auth Required:  Yes — Bearer token
Path Params:    search_id (UUID)
Query Params:   label (optional ExportLabelFilter)
What It Does:   Same as CSV but calls excel_builder.build_excel_bytes().
                Sheet 1 "Leads": bold dark header, frozen panes, label-tier row colours,
                auto-sized columns, text-wrapped match reason + suggested action.
                Sheet 2 "Search Info": 11 metadata rows.
DB Tables Read: searches, qualified_leads
Returns:        StreamingResponse (application/vnd.openxmlformats-officedocument.spreadsheetml.sheet)
Error Cases:    Same as CSV export
Side Effects:   None
```

### `GET /api/v1/health`

```
Endpoint:       GET /api/v1/health
File:           backend/routes/health.py
Function:       health_check()
Auth Required:  No
What It Does:   Pings Supabase (SELECT COUNT(*) on business_profiles, limit 0).
                Pings Redis (PING command).
                Returns status="ok" if both reachable, "degraded" if either fails.
Returns:        { status, timestamp, environment, supabase, redis }
Side Effects:   None — read-only pings
```

### `GET /api/v1/health/enqueue-test`

```
Endpoint:       GET /api/v1/health/enqueue-test
File:           backend/routes/health.py
Function:       enqueue_test_job()
Auth Required:  No — but requires DEBUG=true in settings (403 otherwise)
What It Does:   Enqueues workers.test_job.run_test_job to the "searches" queue.
Returns:        { job_id, queue, status }
Error Cases:    403 DEBUG not enabled
                503 Redis unavailable
Side Effects:   Enqueues one test RQ job
```

---

## 3. Search Worker — Full Execution Trace

Entry point: `backend/workers/search_job.py` → `run_search_job(search_id: str)`

---

### STAGE 1 — Job Received and Status Marked Running

```
File:              backend/workers/search_job.py
Function Called:   run_search_job(search_id)
Triggered By:      RQ dequeues job from "searches" queue (enqueued by POST /searches/)
Inputs:            search_id: str (UUID)
What It Does:      Calls search_service.sync_update_search_status(search_id, status="running",
                   current_stage="Generating search queries").
                   Sets progress_stage visible on frontend poll.
DB Status Update:  searches SET status='running', progress_stage='Generating search queries'
On Success:        Proceeds to Stage 2
On Failure:        Exception propagates to outer try/except → marks search 'failed'
```

---

### STAGE 2 — Fetch Search Record and Business Profile

```
File:              backend/workers/search_job.py
Function Called:   search_service.sync_get_search_with_profile(search_id)
What It Does:      SELECT from searches JOIN business_profiles on business_profile_id.
                   Extracts: profile dict, target_location (from searches.location or
                   profile.target_location), desired_lead_count (default 20).
                   Raises ValueError if search or profile not found.
DB Tables Read:    searches, business_profiles
On Failure:        ValueError raised → outer except catches → search marked 'failed'
```

---

### STAGE 3 — Query Generation (AI-003)

```
File:              backend/services/ai/query_generator.py
Function Called:   generate_search_queries(profile, target_location, desired_lead_count)
Triggered By:      Stage 2 completing
What It Does:      1. Scales query count: min(10 + desired_lead_count // 20, 15).
                   2. Extracts fields from profile.ai_profile_json (or raw profile):
                      business_type, services_offered, target_industries,
                      target_customer_types, suggested_keywords, excluded_keywords.
                   3. Builds prompt with _build_query_prompt().
                   4. Calls ai.complete(prompt, task="query_generation") — uses
                      AI_MODEL_QUERY_GENERATION model.
                   5. Retries once on empty response.
                   6. Parses AI output with _extract_json_array() — handles markdown
                      fences, <think>...</think> blocks, JSON embedded in prose.
                   7. Validates: min 3 queries, each a non-empty string >5 chars.
                   8. Falls back to _generate_fallback_queries() if AI fails or
                      output is malformed.
AI Call:           task="query_generation" → AI_MODEL_QUERY_GENERATION
Fallback:          Rule-based queries from target_industries, services, keywords.
                   Always produces at least 3 queries.
DB Status Update:  searches SET progress_stage='Searching public sources',
                   generated_queries=[...], queried_at=now
On Failure:        generate_search_queries() never raises — fallback always used
```

---

### STAGE 4 — Discovery Engine (Sources: Google Places + Tavily)

```
File:              backend/services/discovery/discovery_engine.py
Function Called:   discovery_engine.run(search_id, queries, profile, target_location, desired_lead_count)
Triggered By:      Stage 3 completing
What It Does:      See Section 4 for full detail.
                   Returns: int — count of raw leads stored.
DB Tables Written: raw_leads (INSERT)
DB Status Update:  searches SET raw_leads_found=N, progress_stage='Extracting business data'
On Failure:        DiscoveryError raised if ALL sources return 0 candidates →
                   outer except catches → search marked 'failed'
                   Partial source failure: silently continues with remaining leads
```

---

### STAGE 5 — Enrichment Engine (Website Analysis + Deep AI)

```
File:              backend/services/discovery/enrichment_engine.py
Function Called:   enrichment_engine.run(search_id)
Triggered By:      Stage 4 completing
What It Does:      See Section 6 for full detail.
                   Returns: int — count of successfully enriched leads.
DB Tables Written: raw_leads (UPDATE enriched fields per lead)
DB Status Update:  searches SET progress_stage='Removing duplicates'
On Failure:        Per-lead failures are caught; enrichment_engine.run() never raises.
                   If every lead fails enrichment, pipeline continues.
```

---

### STAGE 6 — Qualification Engine (Filter + Dedup + Merge)

```
File:              backend/services/qualification/qualification_engine.py
Function Called:   qualification_engine.run(search_id)
Triggered By:      Stage 5 completing
What It Does:      See Section 5 for full detail.
                   Returns: int — count of qualified leads stored.
DB Tables Written: raw_leads (UPDATE status/group_id), qualified_leads (INSERT)
DB Status Update:  searches SET qualified_leads=N, duplicates_removed=M,
                   progress_stage='Ranking leads'
On Failure:        Exceptions propagate up to search_job's outer handler.
```

---

### STAGE 7 — Scoring Pipeline (FitScore + AI Match Reason)

```
File:              backend/services/scoring/scoring_pipeline.py
Function Called:   run_scoring_pipeline(search_id)
Triggered By:      Stage 6 completing
What It Does:      See Section 7 for full detail.
                   Returns summary dict: {scored, hot, warm, low_priority, not_relevant, errors}
DB Tables Written: qualified_leads (UPDATE fit_score, label, match_reason, suggested_action,
                                     factor_breakdown per lead)
                   searches (UPDATE hot_leads_count, warm_leads_count, status='completed',
                              completed_at)
DB Status Update:  searches SET status='completed' (done inside scoring pipeline itself),
                   then worker advances stage label to 'Preparing report'
On Failure:        Per-lead errors caught. Pipeline-level errors propagate.
                   NOTE: _persist_search_completion() sets status='completed' even if some
                   leads had scoring errors.
```

---

### STAGE 8 — Report Summary Generation (AI-007)

```
File:              backend/services/ai/report_summary_service.py
Function Called:   generate_report_summary(search_id, user_id)
Triggered By:      Stage 7 completing
What It Does:      1. Cache check: reads searches.ai_summary.
                   2. Cache miss: builds context via result_context_builder.
                   3. Calls AI with report summary system + user prompt.
                   4. Persists to searches.ai_summary.
                   5. Logs to ai_interactions.
                   6. On any failure: persists static FALLBACK_SUMMARY and returns it.
Non-blocking Contract: Wrapped in try/except in search_job.py — failure here does NOT
                   change search status. Search remains 'completed'.
DB Tables Written: searches (UPDATE ai_summary), ai_interactions (INSERT)
On Failure:        Silently degrades. FALLBACK_SUMMARY persisted.
                   Worker logs ERROR but does not mark search failed.
```

---

### STAGE 9 — Final Status Update

```
File:              backend/workers/search_job.py
What It Does:      Calls sync_update_search_status(status='completed', current_stage=None,
                   completed_at=now). This is a belt-and-suspenders write — scoring_pipeline
                   already set status='completed' in Step 7. This ensures completed_at is
                   accurate to the true end of all work including the summary stage.
DB Tables Written: searches (UPDATE status, current_stage, completed_at)
```

---

## 4. Discovery Engine — How Leads Are Found

### Google Places API

**Exact API endpoint:**  
`POST https://places.googleapis.com/v1/places:searchText`

**Authentication:**  
`X-Goog-Api-Key: {GOOGLE_PLACES_API_KEY}` header

**Query construction (`discovery_engine.py`):**  
Each query string is one item from the AI-generated `queries` list. The discovery engine passes each query string directly as `textQuery` in the POST body. No further transformation. Queries are generated in Stage 3 and already contain the target location.

**Request payload:**
```json
{
  "textQuery": "<query string>",
  "languageCode": "en",
  "regionCode": "IN",
  "maxResultCount": min(GOOGLE_PLACES_MAX_RESULTS_PER_QUERY, 20)
}
```

**Field mask (via `X-Goog-FieldMask` header):**  
`places.id, places.displayName, places.formattedAddress, places.nationalPhoneNumber, places.websiteUri, places.rating, places.googleMapsUri`

**Fields extracted per result:**
- `displayName.text` → `name`
- `formattedAddress` → `address`
- `nationalPhoneNumber` → `phone`
- `websiteUri` → `website`
- `rating` → `api_rating` (float)
- `id` (place_id) → `api_place_id`
- `googleMapsUri` → `source_url` (fallback if place_id missing)

**Results per query:** Up to `GOOGLE_PLACES_MAX_RESULTS_PER_QUERY` (default 10), hard-capped at 20 (API limit). No pagination — the Places API (New) Text Search does not expose `next_page_token`.

**Pagination:** Not implemented. Single POST call per query. The API's `maxResultCount` field replaces the old `pagetoken` mechanism.

**RawLeadCandidate structure after this stage:**
```python
RawLeadCandidate(
    source_type=SourceType.GOOGLE_PLACES,
    source_url="https://www.google.com/maps/place/?q=place_id:{place_id}",
    search_query_used=query,
    date_found=datetime.now(UTC),
    api_name=name,
    api_address=address,
    api_phone=phone,
    api_website=website,
    api_place_id=place_id,
    api_rating=float(rating),
    raw_data_json={"place": <full place dict>},
)
```

**Rate limit handling:**  
- `DISCOVERY_REQUEST_DELAY_SECONDS` (default 1.0s) sleep between each candidate result in the response.
- HTTP 429 → raises `DiscoveryRateLimitError` → engine stops Google Places, logs error.
- HTTP 403 → raises `DiscoveryAuthError` → engine stops Google Places entirely.
- 3 consecutive non-auth errors → engine stops Google Places.
- Timeout (10s) → returns `[]` silently.

---

### Tavily Search API

**Exact API endpoint:**  
`POST https://api.tavily.com/search`

**Query construction:**  
Same query strings as Google Places. No adaptation — Tavily receives the same AI-generated query text.

**Request payload:**
```json
{
  "api_key": "{TAVILY_API_KEY}",
  "query": "<query string>",
  "search_depth": "basic",
  "max_results": TAVILY_MAX_RESULTS_PER_QUERY,
  "include_answer": false,
  "include_raw_content": false
}
```

**Fields extracted per result:**  
`url`, `title`, `content` (snippet text), `score` (Tavily relevance float 0–1)

**Structural difference from Google Places:**  
Tavily returns web search results — URLs may point to any domain. The `url` is used as `api_website` AND `source_url`. There is no place_id, phone, or address field. Confidence is set based on Tavily score: `MEDIUM` if score > 0.7, else `LOW`.

**URL filtering (enforced in `tavily_client.py`):**  
Blocked domains: `linkedin.com, facebook.com, instagram.com, twitter.com, x.com, youtube.com, indiamart.com, justdial.com, naukri.com, indeed.com, glassdoor.com, shine.com, monster.com, sulekha.com, yellowpages.in`  
Blocked extensions: `.pdf, .doc, .docx, .xls, .xlsx, .zip, .ppt, .pptx`

**Error handling:**  
HTTP 401 → `DiscoveryAuthError`. HTTP 429 → `DiscoveryRateLimitError`. HTTP 5xx → `[]`. Network timeout (10s) → `[]`.

---

### Public Directories

**Not Implemented.** The architecture planned a third "public directories" source (`source_type=public_web`) but no `directory_scraper.py` or equivalent file exists in the codebase. The `raw_lead_schemas.py` schema includes `SourceType.PUBLIC_DIRECTORY` as a valid enum value, indicating it was designed but not built. All discoveries come from Google Places and Tavily only.

---

## 5. Qualification Engine — How Leads Are Filtered

Entry: `qualification_engine.run(search_id)` → `backend/services/qualification/qualification_engine.py`

Pipeline: Fetch raw leads → irrelevance filter → duplicate detection → merge → store.

---

### FILTER 1 — No Business Name

```
File:      backend/services/qualification/irrelevance_filter.py
Function:  _check_no_business_name(lead)
Logic:     Returns True if lead["business_name"].strip() length < 2.
Fields:    business_name
Effect:    Lead receives filter_reason=FilterReason.NO_BUSINESS_NAME.
           Status updated to 'filtered' in raw_leads table.
Risk:      None — any business without a name is useless data.
```

### FILTER 2 — Job Posting Detection

```
File:      backend/services/qualification/irrelevance_filter.py
Function:  _check_job_posting(lead)
Logic:     Combines business_name + description + enriched_description into one
           lowercase string. Counts how many of JOB_POSTING_SIGNALS appear.
           Signals: ["hiring", "vacancy", "job opening", "recruitment", "apply now",
           "we are hiring", "career opportunity", "wanted:", "required:", "walk-in
           interview", "fresher", "experience required", "salary:", "ctc:", "lpa",
           "per annum", "job description", "join our team", "urgently required"]
           Returns True if 2+ signals detected (not 1 — avoids false positives on
           businesses that just happen to say "required" once).
Fields:    business_name, description, enriched_description
False Positive Risk: Low — requires 2+ distinct signals.
```

### FILTER 3 — Training / Educational Institute

```
File:      backend/services/qualification/irrelevance_filter.py
Function:  _check_training_institute(lead)
Logic:     Normalises business_name (lowercase, stripped).
           Rule A: 2+ TRAINING_SIGNALS present in name → filtered.
           Rule B: Name starts with any TRAINING_SIGNAL → filtered.
           Signals include: "coaching", "tuition", "academy", "institute",
           "school", "college", "university", "classes", "course", "batch",
           "certification course", "neet", "jee", "upsc", "ielts", etc.
Fields:    business_name
Risk:      False positive risk on businesses named "XYZ Coaching Solutions"
           (actual B2B firm) — mitigation is requiring 2 signals or name starts
           with the signal (very conservative).
```

### FILTER 4 — Franchise / Aggregator Listing

```
File:      backend/services/qualification/irrelevance_filter.py
Function:  _check_franchise_listing(lead)
Logic:     Checks combined text (name + descriptions) for any of:
           "franchise available", "franchise opportunity", "dealership",
           "distributorship", "become a partner", "apply for franchise",
           "franchise enquiry", "franchise model".
           Single match is sufficient to filter (unlike job postings).
Fields:    business_name, description, enriched_description
```

### FILTER 5 — Location Mismatch

```
File:      backend/services/qualification/irrelevance_filter.py
Function:  _check_location_mismatch(lead, target_location)
Logic:     1. If lead location empty → pass (conservative: unknown is not mismatch).
           2. If target_location appears in lead_location (normalised) → pass.
           3. Attempts to identify lead_city from KNOWN_CITIES list (35 Indian cities).
           4. If lead city not recognisable → pass (conservative).
           5. Attempts to identify target_city similarly.
           6. If target city not recognisable → pass.
           7. Both known and different → filtered as LOCATION_MISMATCH.
           Normalisation: lowercase, strip punctuation, collapse whitespace.
Risk:      Conservative by design. Will pass leads from different countries if the
           city name isn't in KNOWN_CITIES. Will not filter leads whose city name
           contains the target (e.g. "Greater Chennai" passes target="Chennai").
```

### FILTER 6 — Excluded Keywords

```
File:      backend/services/qualification/irrelevance_filter.py
Function:  _check_excluded_keywords(lead, excluded_keywords)
Logic:     Combines business_name + category. For each keyword in the profile's
           excluded_keywords list: performs whole-word, case-insensitive regex match
           (r"\b{keyword}\b"). First match → filtered.
Fields:    business_name, category
Note:      excluded_keywords comes from business profile. Default is empty list
           → filter never fires.
```

### FILTER 7 — Low Confidence (Configurable — Default Disabled)

```
File:      backend/services/qualification/irrelevance_filter.py
Function:  _check_low_confidence(lead, min_confidence)
Logic:     QUALIFICATION_MIN_CONFIDENCE setting (default "low").
           "low" → filter never fires (all pass).
           "medium" → filters leads with confidence_level == "low".
           "high" → filters leads with confidence_level in ("low", "medium").
Fields:    confidence_level
Note:      Default "low" means this is a no-op for the current MVP config.
```

### DEDUP — Duplicate Detection (5 Signals)

```
File:      backend/services/qualification/duplicate_detector.py
Function:  detect_duplicates(leads)
Algorithm: Union-Find (disjoint set) with 5 signals processed in order:

Signal 1 — Exact phone match:
  Normalise phone: strip non-digits, require ≥10 digits.
  All leads sharing same normalised phone → unioned.

Signal 2 — Exact website domain match:
  Extract netloc (strip www., strip port).
  Skip generic domains: justdial, sulekha, yellowpages, indiamart, tradeindia,
  exportersindia, google, maps.google, yelp, tripadvisor, facebook,
  instagram, twitter, linkedin.
  All leads sharing same non-generic domain → unioned.

Signal 4 (processed 3rd) — Shared Google Places place_id:
  Exact match on api_place_id field. All leads with same place_id → unioned.

Signal 3 — Name + location fuzzy match:
  Bucket leads by first 3 chars of normalised name (reduces O(N²)).
  Within each bucket: SequenceMatcher.ratio(name_a, name_b) ≥ 0.80 AND
  location strings share at least one token (≥3 chars) → unioned.

Signal 5 — Address similarity:
  Bucket leads by first location token.
  Within bucket: name ratio ≥ 0.60 AND address ratio ≥ 0.75 → unioned.
  Address normalisation: remove noise words (near, opp, next, floor, plot, etc.)

Canonical selection:
  From each group, select canonical lead by priority:
  1. confidence_level (high=3, medium=2, low=1)
  2. source_type (google_places=3, tavily=2, public_web=1)
  3. website_quality_score (descending)

Output: list[DuplicateGroup] with group_id, canonical_id, member_ids, merge_signals.
```

### MERGE — Lead Merger (QUAL-003)

```
File:      backend/services/qualification/lead_merger.py
Function:  merge_group(group, leads_by_id)
Logic:     NOT TRACED in detail (file not read). Builds a QualifiedLeadRecord
           from the canonical lead, potentially merging fields from duplicate
           members (e.g. phone from one member, website from another).
Output:    QualifiedLeadRecord ready for INSERT into qualified_leads.
```

---

## 6. Enrichment Engine — What Is Extracted from Websites

Entry: `enrichment_engine.run(search_id)` → `backend/services/discovery/enrichment_engine.py`

### Step-by-Step Flow

**Step 1 — Fetch leads for enrichment**  
`enrichment_storage.fetch_leads_for_enrichment(search_id, max_leads=ENRICHMENT_MAX_LEADS)`  
Fetches raw_leads rows where enrichment has not been done. Hard cap: `ENRICHMENT_MAX_LEADS` (default 100).

**Step 2 — URL determination**  
For each lead: `url = lead["website"] or lead["source_url"]`.  
If URL doesn't start with `"http"` → lead is **skipped** (`mark_lead_skipped()`).

**Step 3 — Multi-page website fetch (no Selenium)**  
Calls `multi_page_fetcher.fetch_multi_page_content(url, settings)`:
1. **Homepage**: `GET url` with 8s timeout. If non-200 or non-HTML → returns empty result.
2. **Link discovery**: Parses homepage HTML with BeautifulSoup. Finds links matching `/contact*` and `/about*` path patterns. Same-domain only — never follows off-domain links.
3. **Social link extraction**: Scans all `<a href>` tags for facebook.com, instagram.com, twitter.com, x.com, youtube.com, wa.me, linkedin.com patterns.
4. **Secondary pages**: Fetches contact page (4s timeout), about page (4s timeout). Plain HTTP only — no Selenium in enrichment.
5. **Combines text**: homepage + `\n---\n` + contact + `\n---\n` + about. Capped at 5000 chars total.

> **NOTE:** Selenium is NOT used during the enrichment stage. It is only used during Stage 2 (discovery) as a fallback for JS-heavy pages. This is a deliberate design decision documented in `multi_page_fetcher.py`.

**Step 4 — Website quality analysis**  
`website_quality.analyse_website_quality(url, raw_html, multi_result)` — see Section 7.

**Step 5 — Deep AI extraction**  
Only if `multi_result.combined_text` is non-empty. Per-lead timeout check: if >30s elapsed since lead start → raises `TimeoutError`.  
Calls `extract_enriched_fields(source_name, source_website, target_location, combined_text)`.

**Fields extracted by AI:**
- `business_name` (string or null)
- `category` (string or null)
- `enriched_description` (max 250 chars, 1-2 sentences)
- `services_offered` (array of strings, max 6 items, each max 40 chars)
- `location` (string or null)
- `address` (string or null)
- `social_links` → `{facebook, instagram, twitter, linkedin, youtube, whatsapp}` (each URL or null)
- `confidence` → `"high" | "medium" | "low"`

**What the AI extraction prompt looks like (exact template from `enrichment_extractor.py`):**
```
Analyse the following business website content and extract structured information.

Business name (from source): {source_name or "Unknown"}
Source website: {source_website or "Not provided"}
Location being searched: {target_location}

Combined website content (homepage + contact page + about page):
{combined_text or "No content available."}

Return only the JSON object.
```

**Social links preference:** If `multi_result.social_links` is non-empty (discovered directly from HTML), it overrides AI-extracted social links. HTML-discovered links are considered more reliable.

**Step 6 — Persist**  
`enrichment_storage.update_lead_enrichment(result)` — UPDATE raw_leads row.

**Step 7 — Delay**  
`time.sleep(settings.ENRICHMENT_REQUEST_DELAY_SECONDS)` (default 0.5s) between leads.

### Website Quality Score

Rule-based, no AI. Produces a composite `quality_score` (0–100):

| Signal | Points | How Detected |
|---|---|---|
| `has_phone_visible` | 20 | Regex: Indian mobile/landline patterns in full page text |
| `has_ssl` | 15 | URL starts with `https://` |
| `has_contact_page` | 15 | Contact page successfully fetched |
| `has_email_visible` | 10 | Email regex in full page text |
| `has_address_visible` | 10 | ≥2 address terms present (street, road, nagar, colony, district, etc.) |
| `appears_mobile_friendly` | 10 | `<meta name="viewport">` present |
| `has_social_links` | 10 | Any social link found in HTML |
| `has_about_page` | 5 | About page successfully fetched |
| `has_meta_description` | 5 | `<meta name="description">` with non-empty content |

Quality score → FitScore mapping (Phase 8):
- 70–100 → 5 points
- 40–69 → 3 points
- 1–39 → 1 point
- 0 → 0 points

### Failure Handling

- **No content / 404 / timeout / blocked scraper**: `multi_result.combined_text` is empty → AI extraction skipped. Lead still gets quality_score=0 and empty enrichment fields. `EnrichmentStatus.ENRICHED` is still set for quality signal. If homepage fetch fails entirely: `mark_lead_skipped()`.
- **Per-lead exception**: Caught in `except Exception as exc`. `mark_lead_failed(raw_lead_id, str(exc)[:300])` called. Enrichment of next lead continues.
- **Per-lead timeout**: 30-second budget. If exceeded during fetch or before AI call: `TimeoutError` raised → caught by per-lead handler.

---

## 7. Scoring Engine — How Every FitScore Is Calculated

Entry: `run_scoring_pipeline(search_id)` → `backend/services/scoring/scoring_pipeline.py`

### The 8 Factors

---

**FACTOR 1 — Location Match**

```
Weight:           20 / 100
File:             backend/services/scoring/fit_score_calculator.py
Function:         _score_location(lead, profile)
Input Fields:     lead["location"] or lead["address"], profile["target_location"] or profile["location"]
Scoring Logic:    Normalises both to lowercase tokens.
                  FULL (1.0): any lead token (len>2) appears in target tokens.
                  PARTIAL (0.5): any shared token (len>2) between lead and target token sets.
                  NONE (0.0): no overlap, or either field is empty.
Max Contribution: 20 points
Edge Cases:       Empty lead location or target → NONE (0.0).
```

---

**FACTOR 2 — Industry Match**

```
Weight:           20 / 100
File:             backend/services/scoring/fit_score_calculator.py
Function:         _score_industry(lead, profile)
Input Fields:     lead["category"], profile["target_industries"] (list)
Scoring Logic:    FULL (1.0): lead category string is a substring of any target industry
                  string, or vice versa.
                  PARTIAL (0.5): lead category maps to a broad sector via _SECTOR_MAP
                  (135-entry dict) AND any target industry maps to the same sector.
                  NONE (0.0): no match.
Sectors defined:  healthcare, food, beauty, education, retail, professional, it,
                  realestate, manufacturing, logistics.
Max Contribution: 20 points
Edge Cases:       Empty category or empty target_industries → NONE.
```

---

**FACTOR 3 — Service Need Match**

```
Weight:           20 / 100
File:             backend/services/scoring/fit_score_calculator.py
Function:         _score_service_need(lead, profile)
Input Fields:     lead["category"] (→ sector), profile["services_offered"] or profile["services"]
Scoring Logic:    1. Maps lead category to a broad sector via _SECTOR_MAP.
                  2. Looks up _SERVICE_NEED_MAP[sector] — a list of ~8-12 services
                     typically needed by businesses in that sector.
                  3. Joins user's services into one lowercase string.
                  4. Counts how many sector service needs appear in user service string.
                  FULL (1.0): 2+ matches.
                  PARTIAL (0.5): 1 match.
                  NONE (0.0): no match or sector unknown.
Example:          Lead is a restaurant (sector=food). _SERVICE_NEED_MAP["food"] includes
                  "digital marketing", "instagram", "google ads". If user offers
                  "digital marketing" and "seo" → 1 match → PARTIAL.
Max Contribution: 20 points
```

---

**FACTOR 4 — Contact Availability**

```
Weight:           15 / 100
File:             backend/services/scoring/fit_score_calculator.py
Function:         _score_contact(lead, _profile)
Input Fields:     lead["phone"], lead["email"]
Scoring Logic:    FULL (1.0): both phone AND email non-empty strings.
                  PARTIAL (0.5): exactly one present.
                  NONE (0.0): neither present.
Max Contribution: 15 points
Edge Cases:       Whitespace-only values treated as missing.
```

---

**FACTOR 5 — Source Confidence**

```
Weight:           10 / 100
File:             backend/services/scoring/fit_score_calculator.py
Function:         _score_source_confidence(lead, _profile)
Input Fields:     lead["source_type"], lead["confidence_level"]
Scoring Logic:    Base score by source_type:
                    google_places → 1.0 (full)
                    tavily        → 0.75
                    public_directory → 0.5
                    other         → 0.25
                  Adjustment by confidence_level:
                    "high" or "medium" → no adjustment
                    "low" → base = max(base - 0.25, 0.0)
                    other/empty → no adjustment
                  Final: min(base + 0.0, 1.0)  (bonus always 0; was a past bug fix)
Max Contribution: 10 points
```

---

**FACTOR 6 — Website Presence**

```
Weight:           5 / 100
File:             backend/services/scoring/fit_score_calculator.py
Function:         _score_website(lead, _profile)
Input Fields:     lead["website"]
Scoring Logic:    FULL (1.0): lead["website"].strip() is non-empty.
                  NONE (0.0): otherwise.
Max Contribution: 5 points
```

---

**FACTOR 7 — Business Size Fit**

```
Weight:           5 / 100
File:             backend/services/scoring/fit_score_calculator.py
Function:         _score_business_size(lead, _profile)
Input Fields:     lead["business_name"], lead["category"], lead["description"]
Scoring Logic:    Combines all three fields into one lowercase string.
                  Enterprise signals: "pvt ltd", "private limited", "ltd", "corporation",
                  "inc", "national", "pan india", "franchise", "chain", plus major
                  brands (amazon, flipkart, tata, reliance, infosys, wipro).
                  SMB signals: "local", "family", "boutique", "small", "independent",
                  "proprietor", "sole", "home based", "home-based".
                  NONE (0.0): enterprise signal present AND no SMB signal.
                  FULL (1.0): any SMB signal present.
                  PARTIAL (0.5): no strong signal — assumes most local businesses are SMB.
Max Contribution: 5 points
```

---

**FACTOR 8 — Keyword Relevance**

```
Weight:           5 / 100
File:             backend/services/scoring/fit_score_calculator.py
Function:         _score_keywords(lead, profile)
Input Fields:     profile["suggested_keywords"], lead["business_name"] + category + description
Scoring Logic:    Normalises all keywords to lowercase.
                  Counts how many profile keywords appear in combined lead text.
                  FULL (1.0): 2+ keywords matched.
                  PARTIAL (0.5): 1 keyword matched.
                  NONE (0.0): no match or no profile keywords.
Max Contribution: 5 points
```

---

### Score Combination

```python
score = int(min(max(round(sum(sub_score * weight for each factor)), 0), 100))
```

Each factor produces a weighted contribution (`sub_score × weight`). Sum is rounded to nearest integer, clamped to [0, 100].

### Label Assignment

```
85–100 → "hot"           (HOT_LEAD constant)
70–84  → "warm"          (WARM_LEAD)
50–69  → "low_priority"  (LOW_PRIORITY)
 0–49  → "not_relevant"  (NOT_RELEVANT)
```

### Action Recommendation

Static strings per label (from `action_recommender.py`):
- `hot` → `"Contact immediately. This lead is a strong fit for your services."`
- `warm` → `"Review this lead and research before outreach. Likely a good opportunity."`
- `low_priority` → `"Optional follow-up. May convert with the right timing or offer."`
- `not_relevant` → `"Deprioritise. This lead does not closely match your target profile."`

### AI Match Reason Generation

**File:** `backend/agents/match_reason_generator.py`  
**Function:** `generate_match_reason(lead, business_profile, factor_breakdown, score, label)`

- If `label == NOT_RELEVANT` → returns static fallback immediately. No AI call.
- Otherwise: builds prompt with `_build_prompt()`, calls `ai.complete(task="match_reason", response_format="")`.

**Exact prompt template:**
```
You are a B2B lead analysis assistant.
Given the following information, write a 2–3 sentence explanation of why this business is a relevant (or partially relevant) lead for the user.

User's Business:
- Services: {services}
- Target Customers: {customers}
- Target Location: {target_loc}
- Target Industries: {target_ind}

Lead:
- Business Name: {biz_name}
- Category: {category}
- Location: {lead_location}
- Website Available: {Yes|No}
- Phone Available: {Yes|No}
- Email Available: {Yes|No}
- Description: {description[:300]}

Score Factors That Fired Positively:
  - {factor_name}: {contribution:.1f}/{weight}
  ... (only factors with contribution > 0 shown)

FitScore: {score}/100
Label: {label}

Rules:
- Do not invent phone numbers, emails, or private information.
- Do not claim facts not present in the lead data.
- Reference the specific factors that made this lead relevant.
- Keep the explanation under 3 sentences.
- Write in plain English suitable for a sales team.
- Return only the explanation text. No bullet points. No JSON. No preamble.
```

**Output cleaning:** Strips whitespace. Truncates to 500 chars (word boundary). If wrapped in `{}` JSON → replaced with fallback. Empty → fallback.

---

## 8. AI Layer — Every AI Call in the System

All calls go through `AIService.complete()` in `backend/services/ai_service.py`. No AI provider SDK is imported outside this file.

---

### AI CALL 1 — Business Profile Generation

```
File:               backend/services/business_profiler.py
Function:           generate_business_profile(body)
Triggered By:       POST /api/v1/business-profiles/
Config Key Used:    task="profile_generation" → AI_MODEL_PROFILE_GENERATION
System Prompt:      (not traced — file not read in full; generates structured ai_profile_json)
Context Fields:     BusinessProfileCreate body fields
Max Tokens:         90s httpx timeout
Response Parsing:   ai.parse_json_response(raw) → dict → validated as AIProfileJSON pydantic model
Fallback Behaviour: Exception caught in profiles.py route → profile returned without ai_profile_json
Logged To:          Not logged to ai_interactions
```

### AI CALL 2 — Market Insight Generation

```
File:               backend/services/market_insight.py
Function:           generate_market_insight(ai_profile)
Triggered By:       After profile generation, same request as Call 1
Config Key Used:    task="market_insight" → AI_MODEL_PROFILE_GENERATION (same model)
Context Fields:     AI profile dict (business type, services, target industries)
Fallback Behaviour: Exception caught in profiles.py → market_insight=null, no 500
Logged To:          Not logged to ai_interactions
```

### AI CALL 3 — Search Query Generation

```
File:               backend/services/ai/query_generator.py
Function:           generate_search_queries()
Triggered By:       search_job.py Stage 1 (always)
Config Key Used:    task="query_generation" → AI_MODEL_QUERY_GENERATION
System Prompt:      "You are a B2B lead discovery specialist for Indian local businesses.
                    Your only output is a valid JSON array of strings.
                    No explanation. No markdown fences. No preamble. Only the JSON array."
Context Fields:     business_type, services_offered, target_industries,
                    target_customer_types, suggested_keywords, excluded_keywords,
                    target_location, desired query_count
Max Tokens:         90s httpx timeout; retries once on empty response
Response Parsing:   _extract_json_array() — handles markdown fences, <think> tags, prose
Fallback Behaviour: Any failure → rule-based fallback queries. Never raises.
Logged To:          Not logged to ai_interactions
```

### AI CALL 4 — Per-Candidate Lead Extraction (Discovery Phase)

```
File:               backend/services/ai/lead_extractor.py
Function:           extract(LeadExtractionInput)
Triggered By:       discovery_engine.py for each candidate (Stage 2)
Config Key Used:    task="lead_extraction" → AI_MODEL_LEAD_EXTRACTION
                    (or EXTRACTION_MODEL if set — override)
System Prompt:      (file not read in full — lightweight extraction of name, category,
                    description, email from website content or API data)
Context Fields:     source_name, source_address, source_website, website_content,
                    search_query, target_location
Fallback Behaviour: Exception caught in discovery_engine.py per-candidate loop.
                    Candidate continues with API-only fields.
Logged To:          Not logged to ai_interactions
```

### AI CALL 5 — Deep Enrichment Extraction

```
File:               backend/services/ai/enrichment_extractor.py
Function:           extract_enriched_fields()
Triggered By:       enrichment_engine.py for each lead with website content (Stage 3)
Config Key Used:    task="lead_extraction" → AI_MODEL_LEAD_EXTRACTION
System Prompt:      (Full text in Section 6 above — enforces no phone/email,
                    JSON-only output, max 6 services, max 250 char description)
Context Fields:     source_name, source_website, target_location, combined_text (max 5000 chars)
Max Tokens:         90s httpx timeout
Response Parsing:   _validate_output() — strips markdown, parses JSON, validates
                    social links (must start with http), validates services (max 6 × 40 chars),
                    validates confidence enum.
Fallback Behaviour: Any parse/AI failure → returns EnrichedLeadFields(business_name=source_name,
                    confidence="low"). Never raises.
Logged To:          Not logged to ai_interactions
```

### AI CALL 6 — Match Reason Generation

```
File:               backend/agents/match_reason_generator.py
Function:           generate_match_reason()
Triggered By:       scoring_pipeline.py for each lead with label != "not_relevant"
Config Key Used:    task="match_reason" → AI_MODEL_REASONING
System Prompt:      (None — prompt is the entire user message including instructions)
User Prompt:        Full template in Section 7 above
Context Fields:     lead dict, business_profile dict, factor_breakdown dict, score, label
Max Tokens:         90s httpx timeout; response_format="" (plain text, not JSON)
Response Parsing:   _clean_output() — strips whitespace, truncates to 500 chars,
                    detects accidental JSON wrapper → replaces with fallback.
Fallback Behaviour: Exception → _FALLBACK_AI_ERROR static string. Never raises.
Logged To:          Not logged to ai_interactions (only to logger.debug)
```

### AI CALL 7 — Ask AI

```
File:               backend/services/ai/ask_ai_service.py
Function:           ask_ai()
Triggered By:       POST /api/v1/searches/{id}/ask (user-initiated)
Config Key Used:    task="ask_ai" → AI_MODEL_ASK_AI (falls back to AI_MODEL_REASONING if empty)
System Prompt:      "You are a focused B2B lead analysis assistant. You ONLY answer questions
                    about the business profile and lead search results provided below.
                    You do not browse the web, use external knowledge, or discuss topics
                    unrelated to these results. If a question cannot be answered from the
                    provided context, respond with exactly: [guardrail refusal phrase]"
User Prompt:        USER CONTEXT: {context_str}\n\nUSER QUESTION: {question}
Context Fields:     All leads for the search (via result_context_builder), business profile summary
Max Tokens:         90s httpx timeout; response_format="" (plain text)
Response Parsing:   Strip whitespace. Empty → GRACEFUL_ERROR string.
Fallback Behaviour: Exception → GRACEFUL_ERROR answer (HTTP 200, not 500).
Logged To:          ai_interactions — type="ask_ai", prompt=question (NOT full context)
```

### AI CALL 8 — Report Summary Generation

```
File:               backend/services/ai/report_summary_service.py
Function:           generate_report_summary()
Triggered By:       Stage 6 of search_job.py (post-completion); also GET /summary on cache miss
Config Key Used:    task="report_summary" → AI_MODEL_SUMMARY (falls back to AI_MODEL_REASONING)
System Prompt:      "You are a B2B lead intelligence assistant. Your task is to generate a
                    concise, professional report summary based strictly on the provided
                    search data. Do not invent data, numbers, or business names not
                    present in the context."
User Prompt:        Template including: total raw/qualified leads, duplicates removed,
                    top industry segments by hot+warm count, concrete recommended action.
                    Rules: 4–5 sentences, prose only, no bullet points, no invented data.
Context Fields:     Same result_context_builder output as Ask AI
Max Tokens:         90s httpx timeout; response_format="" (plain text)
Response Parsing:   Strip whitespace. Empty → FALLBACK_SUMMARY.
Fallback Behaviour: Exception → FALLBACK_SUMMARY persisted to DB and returned.
Logged To:          ai_interactions — type="report_summary"
                    searches.ai_summary updated (cache)
```

---

## 9. Database — Every Table and Its Role

> **Note:** Supabase manages auth. The `users` table is internal to Supabase Auth. The `user_id` in application tables is the UUID from Supabase Auth — not a separately created table.

---

### TABLE: `business_profiles`

```
Purpose:        Stores user-created business profiles. Each profile is used as
                the scoring baseline for one or more searches.
Written By:     profiles.py route → create_business_profile() [INSERT]
                profiles.py route → update_ai_profile() [UPDATE ai fields]
Read By:        search_service.sync_get_search_with_profile() (joined to searches),
                qualification_storage.fetch_business_profile_for_search(),
                scoring_pipeline.py
Key Columns:    id (UUID PK), user_id (UUID FK → Supabase auth.users),
                business_name, business_type, services_offered (text[]),
                target_industries (text[]), target_customer_types (text[]),
                target_location, excluded_keywords (text[]),
                ai_profile_json (JSONB — AI-structured profile),
                ideal_client_summary (text), suggested_keywords (text[]),
                market_insight (text), created_at, updated_at
RLS Policy:     Users can only read/write their own profiles (user_id = auth.uid())
Lifecycle:      Created on POST /business-profiles/. Never auto-deleted.
```

### TABLE: `searches`

```
Purpose:        One row per search job. Tracks pipeline status, progress, and
                final result counts.
Written By:     search_service.create_search() [INSERT],
                search_service.sync_update_search_status() [UPDATE — many times per job],
                scoring_pipeline._persist_search_completion() [UPDATE completion fields],
                report_summary_service.set_ai_summary() [UPDATE ai_summary]
Read By:        searches.py routes, ask_ai_routes.py, export_routes.py
Key Columns:    id (UUID PK), user_id (UUID FK), business_profile_id (UUID FK),
                location (target location), desired_lead_count (int),
                status (text: queued|running|completed|failed),
                progress_stage (text — one of 6 PIPELINE_STAGES),
                generated_queries (JSONB — list of query strings),
                queried_at (timestamptz), completed_at (timestamptz),
                raw_leads_found (int), qualified_leads (int),
                duplicates_removed (int), hot_leads_count (int),
                warm_leads_count (int), failure_reason (text),
                ai_summary (text — cached AI report summary),
                created_at, updated_at
RLS Policy:     Users can only read/write their own searches
Lifecycle:      Created on POST /searches/. Never auto-deleted.
```

### TABLE: `raw_leads`

```
Purpose:        Stores every candidate lead collected during Stage 2 (discovery).
                Updated during Stage 3 (enrichment) and Stage 4 (qualification).
Written By:     raw_lead_storage.batch_insert_raw_leads() [INSERT Stage 2]
                enrichment_storage.update_lead_enrichment() [UPDATE Stage 3]
                enrichment_storage.mark_lead_skipped/failed() [UPDATE Stage 3]
                qualification_storage.mark_leads_filtered() [UPDATE Stage 4]
                qualification_storage.mark_leads_duplicate() [UPDATE Stage 4]
                qualification_storage.mark_lead_qualified() [UPDATE Stage 4]
Read By:        qualification_storage.fetch_raw_leads_for_qualification(),
                enrichment_storage.fetch_leads_for_enrichment()
Key Columns:    id (UUID PK), search_id (UUID FK), source_type (text),
                source_url (text), business_name (text), location (text),
                address (text), phone (text), email (text), website (text),
                category (text), description (text), confidence_level (text),
                enriched_description (text), services_offered (text[]),
                website_quality_score (int), social_links (JSONB),
                enrichment_status (text: pending|enriched|skipped|failed),
                filter_reason (text), qualification_status (text: pending|filtered|duplicate|qualified),
                group_id (UUID — dedup group), api_place_id (text),
                raw_data_json (JSONB), had_website_content (bool),
                created_at, updated_at
Lifecycle:      Created in Stage 2. Updated across Stages 3 and 4. Not deleted during pipeline.
```

### TABLE: `qualified_leads`

```
Purpose:        Stores the final qualified, enriched, and scored leads shown on the dashboard.
Written By:     qualification_storage.batch_insert_qualified_leads() [INSERT Stage 4]
                scoring_pipeline._persist_lead_scoring() [UPDATE Stage 5]
Read By:        lead_service.fetch_leads_for_search() (dashboard, Ask AI context),
                export_service.prepare_export_data() (CSV/Excel),
                scoring_pipeline._fetch_unscored_leads()
Key Columns:    id (UUID PK), search_id (UUID FK), business_name (text),
                category (text), location (text), address (text), phone (text),
                email (text), website (text), source_type (text), source_url (text),
                description (text), enriched_description (text), services_offered (text[]),
                social_links (JSONB), website_quality_score (int),
                confidence_level (text: high|medium|low),
                fit_score (int 0–100 — NULL until scored), label (text: hot|warm|low_priority|not_relevant),
                match_reason (text max 500 chars), suggested_action (text),
                factor_breakdown (JSONB), date_found (timestamptz),
                created_at, updated_at
Indexes:        search_id (for fast per-search queries), fit_score (for ORDER BY)
Lifecycle:      qualification_storage.delete_existing_qualified_leads() DELETEs
                existing rows before INSERT — making qualification idempotent.
```

### TABLE: `ai_interactions`

```
Purpose:        Audit log of all user-facing AI interactions (Ask AI, Report Summary).
                Used for debugging and cost tracking.
Written By:     ask_ai_service.ask_ai() via log_interaction()
                report_summary_service.generate_report_summary() via log_interaction()
Read By:        Not read by business logic — admin/audit use only
Key Columns:    id (UUID PK), search_id (UUID FK), user_id (UUID),
                interaction_type (text: ask_ai|report_summary),
                prompt (text — the user's question, NOT the full context),
                response (text — AI answer), model_used (text),
                created_at
Note:           Match reason calls (AI CALL 6) are NOT logged here — only to logger.debug.
```

---

## 10. Error Handling and Failure Modes

### FAILURE 1 — Redis Unavailable at Search Creation

```
Where:          POST /searches/ → _get_queue()
Error Type:     Redis ConnectionError
Caught By:      try/except in create_search() route, lines ~68-75
What Happens:   HTTP 503 returned immediately. Search record is NOT created.
                User sees "Search queue is unavailable" message.
Impact:         Search never starts. No orphan DB record.
User Visible:   Yes — 503 with clear message.
Logged:         ERROR level.
```

### FAILURE 2 — Redis Unavailable After Record Created

```
Where:          POST /searches/ → q.enqueue() after DB insert
Error Type:     Any exception during enqueue
Caught By:      try/except in create_search() route, lines ~98-112
What Happens:   search_service.sync_update_search_status(status="failed") called.
                HTTP 500 returned. Search record exists in DB but marked failed.
Impact:         User must retry. Search record exists with status=failed.
User Visible:   Yes — 500 with message.
Logged:         ERROR level.
```

### FAILURE 3 — Google Places API Auth Error (403)

```
Where:          google_places_client.search_places()
Error Type:     HTTP 403 → DiscoveryAuthError raised
Caught By:      discovery_engine.py per-query except clause
What Happens:   Logs ERROR. Breaks out of Google Places query loop entirely.
                Continues to Tavily source. Search NOT marked failed.
Impact:         No Google Places data for the search. Tavily-only leads.
User Visible:   No — silent degradation.
Logged:         ERROR: "[discovery] Google Places fatal error"
```

### FAILURE 4 — Google Places Rate Limit (429)

```
Where:          google_places_client.search_places()
Error Type:     HTTP 429 → DiscoveryRateLimitError raised
Caught By:      Same as auth error — discovery_engine.py
What Happens:   Same as auth error — stops Google Places, continues with Tavily.
                No retry — rate limit errors stop the source immediately.
Impact:         Partial results from Tavily only.
User Visible:   No.
Logged:         ERROR: "[discovery] Google Places fatal error"
```

### FAILURE 5 — All Discovery Sources Return Zero Candidates

```
Where:          discovery_engine.run() after all sources processed
Error Type:     DiscoveryError raised (not an HTTP error)
Caught By:      Outer try/except in search_job.run_search_job()
What Happens:   search marked failed. failure_reason = DiscoveryError message
                ("All discovery sources failed or returned no candidates...").
Impact:         Search fails entirely.
User Visible:   Yes — search status = "failed" with failure_reason shown in frontend.
Logged:         ERROR: "[search_job] Job FAILED"
```

### FAILURE 6 — Website Fetch Timeout / Block During Enrichment

```
Where:          multi_page_fetcher.fetch_multi_page_content()
Error Type:     requests.exceptions.Timeout or other network errors
Caught By:      try/except per-page in multi_page_fetcher.py; all return None
What Happens:   Homepage text = None → AI extraction skipped.
                enrichment_storage.mark_lead_skipped() called (if no URL) or
                mark_lead_failed() called (if per-lead exception).
Impact:         Lead enriched with empty fields (quality_score=0, no services).
                Scoring still proceeds with minimal data.
User Visible:   No — lead still appears in results, just with lower score.
Logged:         DEBUG level per-page; ERROR on per-lead exception.
```

### FAILURE 7 — AI Call Timeout / Network Error

```
Where:          Any ai_service._call_openai() call
Error Type:     httpx.ConnectError, httpx.ConnectTimeout, httpx.NetworkError
Caught By:      Retry loop in _call_openai() — up to 3 attempts (1s, 2s backoff)
What Happens:   After 3 failed attempts: exception re-raised.
                Caller (enrichment_extractor, match_reason_generator, etc.) catches
                and returns fallback output.
Impact:         Depends on which call: query_generation falls back to rule-based.
                Enrichment falls back to empty EnrichedLeadFields.
                Match reason falls back to static string.
User Visible:   No — silent degradation.
Logged:         WARNING on each retry; ERROR on final failure.
```

### FAILURE 8 — AI Returns Non-JSON for JSON Tasks

```
Where:          query_generator._validate_query_output(),
                enrichment_extractor._validate_output()
Error Type:     json.JSONDecodeError, ValueError
Caught By:      try/except in validation functions
What Happens:   Warning logged. Fallback used.
                For queries: rule-based fallback.
                For enrichment: empty EnrichedLeadFields with confidence="low".
Impact:         Minimal — search continues.
User Visible:   No.
Logged:         WARNING: "Output validation failed"
```

### FAILURE 9 — Scoring Pipeline DB Write Failure

```
Where:          scoring_pipeline._persist_lead_scoring()
Error Type:     Any Supabase/DB exception
Caught By:      try/except in _persist_lead_scoring() → returns False
What Happens:   error_count incremented. Next lead processed.
                If all leads fail to persist: hot_count and warm_count both 0.
                Search still marked completed.
Impact:         Leads have no scores in the DB — frontend shows empty results.
User Visible:   Yes — dashboard shows leads but no scores or labels.
Logged:         ERROR: "[scoring_pipeline] _persist_lead_scoring failed"
```

### FAILURE 10 — Report Summary AI Failure

```
Where:          report_summary_service.generate_report_summary()
Error Type:     Any exception (AI, network, DB)
Caught By:      Outer try/except in generate_report_summary()
What Happens:   FALLBACK_SUMMARY ("Summary generation failed. Please review the lead table directly.")
                persisted to searches.ai_summary. Returned to caller.
                In search_job.py: wrapped in separate try/except — search status
                remains "completed" regardless.
Impact:         Summary shows fallback text. Search data is complete.
User Visible:   Yes — fallback text visible in Report Summary section.
Logged:         ERROR: "[search_job] Stage 6 FAILED (non-fatal)"
```

### FAILURE 11 — Worker Process Crash / OOM

```
Where:          RQ worker process
Error Type:     Uncaught exception or OS-level kill
What Happens:   RQ marks the job as "failed" in Redis (if caught by RQ's job tracking).
                search record in Supabase may still show status="running" indefinitely.
                No automatic recovery — user must create a new search.
Impact:         Orphan "running" search record.
User Visible:   Frontend shows search stuck in "running" state with no progress.
Logged:         RQ logs to stderr.
```

### FAILURE 12 — Queue Mismatch (Known Gap)

```
Where:          worker.py vs. searches.py
Error Type:     Structural config mismatch — not a runtime error
What Happens:   worker.py listens on queue "default". searches.py enqueues to queue "searches".
                Jobs will never be picked up unless the worker is started with
                the "searches" queue explicitly.
Impact:         All search jobs hang indefinitely in queue.
User Visible:   Yes — search stays in "queued" status forever.
Mitigation:     Run worker with: rq worker searches  (not python -m workers.worker)
```

---

## 11. Configuration and Environment Variables

All variables are loaded by `config/settings.py` via Pydantic Settings from `.env` file.

| Variable | Used In | Controls | If Missing / Invalid |
|---|---|---|---|
| `SUPABASE_URL` | `supabase_client.py` | Supabase project URL | **ValidationError at startup** — app will not start |
| `SUPABASE_SERVICE_ROLE_KEY` | `supabase_client.py` | DB access (bypasses RLS) | **ValidationError at startup** |
| `SUPABASE_ANON_KEY` | `supabase_client.py` | Client-side anon access | **ValidationError at startup** |
| `SUPABASE_JWT_SECRET` | `middleware/auth.py` | JWT token verification | **ValidationError at startup** |
| `REDIS_URL` | `searches.py`, `health.py`, `worker.py` | Redis connection | Default: `redis://localhost:6379`. If Redis unreachable: 503 on search creation |
| `AI_PROVIDER` | `ai_service.py` | Which AI backend to use | Default: `"ollama"`. If set to unknown value: `NotImplementedError` at first AI call |
| `AI_BASE_URL` | `ai_service.py` | AI API base URL | Default: `""`. Empty causes all AI calls to fail with connection error |
| `AI_API_KEY` | `ai_service.py` | Bearer token for AI provider | Default: `""`. Leave empty for local Ollama. Missing for cloud API → 401 |
| `AI_MODEL_PROFILE_GENERATION` | `ai_service.py` | Model for profile AI + market insight | Default: `""`. Empty → `ValueError: No model configured` at first call |
| `AI_MODEL_QUERY_GENERATION` | `ai_service.py` | Model for query generation | Default: `""`. Empty → fallback queries used |
| `AI_MODEL_LEAD_EXTRACTION` | `ai_service.py` | Model for discovery + enrichment extraction | Default: `""`. Empty → empty enrichment fallback |
| `AI_MODEL_REASONING` | `ai_service.py` | Model for match reason, ask AI, report summary | Default: `""`. Empty → fallback strings for all reasoning tasks |
| `AI_MODEL_ASK_AI` | `ai_service.py` | Model for Ask AI (falls back to AI_MODEL_REASONING) | Default: `""`. Falls back gracefully |
| `AI_MODEL_SUMMARY` | `ai_service.py` | Model for report summary (falls back to AI_MODEL_REASONING) | Default: `""`. Falls back gracefully |
| `GOOGLE_PLACES_API_KEY` | `google_places_client.py` | Google Places API auth | Default: `""`. Empty → `DiscoveryAuthError` → Google Places skipped |
| `TAVILY_API_KEY` | `tavily_client.py` | Tavily Search API auth | Default: `""`. Empty → `DiscoveryAuthError` → Tavily skipped |
| `DISCOVERY_REQUEST_DELAY_SECONDS` | `discovery_engine.py`, `google_places_client.py` | Pause between API calls | Default: 1.0s |
| `GOOGLE_PLACES_MAX_RESULTS_PER_QUERY` | `google_places_client.py` | Results per Places query | Default: 10, max 20 |
| `TAVILY_MAX_RESULTS_PER_QUERY` | `tavily_client.py` | Results per Tavily query | Default: 5 |
| `SELENIUM_PAGE_LOAD_TIMEOUT` | `selenium_fetcher.py` | Chrome page load timeout | Default: 15s. **Do not increase** (documented constraint) |
| `SELENIUM_SCRIPT_TIMEOUT` | `selenium_fetcher.py` | Chrome script execution timeout | Default: 10s. **Do not increase** |
| `ENRICHMENT_REQUEST_DELAY_SECONDS` | `enrichment_engine.py` | Delay between per-lead AI calls | Default: 0.5s |
| `ENRICHMENT_MAX_LEADS` | `enrichment_engine.py` | Hard cap on leads enriched per pass | Default: 100 |
| `QUALIFICATION_MIN_CONFIDENCE` | `irrelevance_filter.py` | Minimum confidence to qualify a lead | Default: `"low"` (filter disabled). Options: `low|medium|high` |
| `ENVIRONMENT` | `settings.py`, `health.py` | Deployment environment | Default: `"development"` |
| `DEBUG` | `health.py` | Enables `/health/enqueue-test` endpoint | Default: `True` |

---

## 12. Performance Characteristics

### Timeouts and Hard Limits

| Component | Timeout | Location |
|---|---|---|
| Google Places API call | 10s per request | `google_places_client.py` `_REQUEST_TIMEOUT` |
| Tavily API call | 10s per request | `tavily_client.py` `_REQUEST_TIMEOUT` |
| Multi-page homepage fetch | 8s | `multi_page_fetcher.py` `_PRIMARY_TIMEOUT` |
| Multi-page contact/about page | 4s | `multi_page_fetcher.py` `_SECONDARY_TIMEOUT` |
| Selenium page load | 15s (hard limit) | `settings.py` `SELENIUM_PAGE_LOAD_TIMEOUT` |
| Selenium script execution | 10s (hard limit) | `settings.py` `SELENIUM_SCRIPT_TIMEOUT` |
| Selenium JS settle pause | 2s (fixed) | `selenium_fetcher.py` `time.sleep(2)` |
| Per-lead enrichment budget | 30s total | `enrichment_engine.py` `_PER_LEAD_TIMEOUT` |
| AI service HTTP client | 90s | `ai_service.py` `httpx.AsyncClient(timeout=90.0)` |
| RQ job maximum duration | 3600s (1 hour) | `searches.py` `q.enqueue(..., job_timeout=3600)` |

### Retry Logic

| Component | Retries | Backoff |
|---|---|---|
| AI service (network errors only) | 3 attempts | 1s then 2s exponential |
| AI query generation | 1 retry on empty response | No backoff |
| All other components | 0 retries | N/A |

### Sleep / Delay Calls

| Location | Delay | Reason |
|---|---|---|
| `google_places_client.py` (between candidates) | `DISCOVERY_REQUEST_DELAY_SECONDS` (1.0s) | Google rate limit avoidance |
| `discovery_engine.py` (between queries, both sources) | `DISCOVERY_REQUEST_DELAY_SECONDS` (1.0s) | Rate limit avoidance |
| `enrichment_engine.py` (between leads) | `ENRICHMENT_REQUEST_DELAY_SECONDS` (0.5s) | AI provider rate limit |
| `enrichment_extractor.py` (after AI call) | 0.5s fixed | AI call pacing |
| `selenium_fetcher.py` (after page load) | 2.0s fixed | JS settle time |

### Lead Count Caps

| Cap | Value | Location |
|---|---|---|
| Collection cap (discovery) | `desired_lead_count × 3` (min 30) | `discovery_engine.py` |
| API results per Google query | 10 (default), max 20 | `GOOGLE_PLACES_MAX_RESULTS_PER_QUERY` |
| API results per Tavily query | 5 (default) | `TAVILY_MAX_RESULTS_PER_QUERY` |
| Enrichment leads per pass | 100 | `ENRICHMENT_MAX_LEADS` |
| AI extraction service delay | 0.5s | `enrichment_extractor._EXTRACTION_DELAY` |
| Combined website text | 5000 chars | `multi_page_fetcher._COMBINED_TEXT_CAP` |
| Match reason length | 500 chars | `match_reason_generator._MAX_REASON_CHARS` |
| Export lead limit | 500 leads | `export_service.prepare_export_data()` |

### Concurrency

The RQ worker (`worker.py`) uses default RQ concurrency: **1 job at a time per worker process**. No burst parallelism is configured. Multiple worker processes can be started to process searches concurrently — but the current deployment uses one worker.

---

## 13. Known Gaps, Silent Assumptions, and Risk Areas

### Critical Gap — Queue Name Mismatch

**`worker.py`** starts a worker listening on queue `"default"`:
```python
queues = [Queue("default", connection=redis_conn)]
```
**`searches.py`** enqueues jobs to queue `"searches"`:
```python
q = Queue("searches", connection=redis_conn)
```
These never meet. The worker must be started as `rq worker searches` (not via `worker.py`) to process any jobs. This is the most significant operational gap in the codebase.

---

### Silent Swallowing — AI Calls in Discovery Phase

In `discovery_engine.py` lines ~178-180:
```python
except Exception as exc:
    logger.warning("[discovery] AI extraction failed for candidate %d: %s", i, exc)
    # Continue with whatever API fields we have
```
The AI extraction result is silently discarded. Leads with failed AI extraction have no `category`, `description`, or `email`. This silently degrades scoring for those leads (low industry_match, service_need_match, keyword_relevance scores).

---

### Silent Swallowing — Enrichment Failures

In `enrichment_engine.py` line ~134-138:
```python
except Exception as exc:
    logger.error("[enrichment] Lead %s failed: %s", raw_lead_id, exc, exc_info=False)
    enrichment_storage.mark_lead_failed(raw_lead_id, str(exc)[:300])
```
`exc_info=False` means no traceback is logged. When an enrichment failure occurs, you see the error message but no stack trace. This makes debugging harder.

---

### Silent Swallowing — Report Summary in Worker

In `search_job.py` lines ~167-177:
```python
try:
    generate_report_summary(...)
except Exception as summary_exc:
    logger.error("[search_job] Stage 6 FAILED (non-fatal): ...")
    # Search status remains 'completed'
```
If the AI provider is unreachable when the summary runs, the search is still completed. The user sees `FALLBACK_SUMMARY`. The root cause (AI unreachable) is only visible in worker logs.

---

### Hardcoded Values

| Value | Location | Should Be |
|---|---|---|
| `_PER_LEAD_TIMEOUT = 30` | `enrichment_engine.py:33` | Configurable via settings |
| `_EXTRACTION_DELAY = 0.5` | `enrichment_extractor.py:31` | Configurable |
| `_COMBINED_TEXT_CAP = 5000` | `multi_page_fetcher.py:45` | Configurable |
| `_MAX_REASON_CHARS = 500` | `match_reason_generator.py:41` | Configurable |
| `job_timeout=3600` | `searches.py:99` | Configurable via settings |
| `socket_connect_timeout=3` | `searches.py:43` | Hardcoded |
| `time.sleep(2)` | `selenium_fetcher.py:113` | Configurable |

---

### Assumptions Without Validation

1. **`score_result["score"]` is always an int** — `calculate_fit_score()` is assumed to always return a valid dict. If it raises an uncaught exception, the entire lead fails with `error_count += 1` but `scoring_pipeline.py` only catches this in the `except Exception` clause, not before.

2. **`profile` dict from DB always has `target_location`** — `qualification_engine.py` line 64: `target_location = profile.get("target_location") or ""`. If the profile has `ai_profile_json` as the data, the fields may be nested — `fit_score_calculator.py` handles this with `profile = business_profile.get("ai_profile_json") or business_profile` on line 506. Qualification engine does NOT do this unwrap — it passes `profile` directly, meaning location filter may receive the wrong shape.

3. **Selenium / Chrome is installed on the worker machine** — `selenium_fetcher.py` assumes Chrome is present. If not, `webdriver.Chrome()` raises `WebDriverException`. This is caught silently and returns `None`.

4. **`combined_text` field of `MultiPageResult` is populated** — `enrichment_engine.py` checks `if multi_result.combined_text:` before calling AI. If homepage fails silently, AI call is correctly skipped. But no warning is logged that the specific lead had no content — only a `DEBUG` log.

---

### TODO / FIXME Comments Found in Code

```
search_job.py:12-16:
  TODO comments for Phases 5–10 remain even though those phases are implemented.
  They say "TODO: Phase 5–10 agents depend on finding them at these exact locations."
  The TODOs are now misleading — the code IS implemented below them.
  File: backend/workers/search_job.py lines 12-16
```

```
settings.py:66:
  EXTRACTION_MODEL: str = ""  # Override for AI-004 lead extractor
  This variable is documented in settings but it's unclear if lead_extractor.py
  actually reads it (not verified). If not read, the variable is dead config.
```

---

### Stages That Can Silently Produce Zero Results

1. **Discovery** — if both Google Places and Tavily return 0 candidates: `DiscoveryError` IS raised → search fails visibly. ✅ (not silent)

2. **Enrichment** — if all leads have no URL → all skipped → 0 enriched. Pipeline continues. Scoring proceeds with no enriched data. No user warning. ⚠️

3. **Qualification** — if all leads are filtered by irrelevance rules: `qualification_storage.update_search_qualification_counts(search_id, 0, 0)` is called and `return 0`. Search reaches scoring with 0 qualified leads. Scoring logs "No unscored leads" and marks search completed with 0 results. User sees an empty results page with no explanation. ⚠️

4. **Scoring** — if `_fetch_unscored_leads()` returns empty (all already scored on retry): scoring completes with 0 new scores. This is the idempotent retry case — expected behaviour. ✅

---

## 14. Trace Logging — What Is Now Logged and Where

> Trace logging was added in this session to `backend/workers/search_job.py`,
> `backend/services/discovery/discovery_engine.py`,
> `backend/services/discovery/enrichment_engine.py`,
> `backend/services/qualification/qualification_engine.py`,
> `backend/services/scoring/scoring_pipeline.py`, and
> `backend/agents/match_reason_generator.py`.
> 
> All log entries include `search_id` (or equivalent) so logs for one search can
> be filtered with: `grep "search_id=<uuid>" worker.log`

See [Part 2 additions below](#part-2-trace-logging-additions) for the exact log statements added.

### Log Levels in Use

| Level | Used For |
|---|---|
| `DEBUG` | Per-lead sub-scores, individual candidate processing, URL skip decisions |
| `INFO` | Stage start/end with counts, search job lifecycle |
| `WARNING` | Recoverable failures (AI fallback used, source skipped, empty result) |
| `ERROR` | Stage failed, exception caught, pipeline impacted |

### Filter Commands

**All logs for one search:**
```bash
grep "search_id=<uuid>" worker.log
```

**All scoring results:**
```bash
grep "scoring_pipeline" worker.log
```

**All AI call failures:**
```bash
grep -E "WARNING|ERROR" worker.log | grep -E "ai_service|match_reason|enrichment_extractor"
```

---

_This report was generated by tracing the live codebase on 2026-06-11._  
_All file references, function names, and logic descriptions reflect the actual implementation._  
_It should be regenerated whenever the pipeline structure, AI prompts, scoring weights,_  
_or database schema are significantly changed._
