# Search Trace System

Phase 22 adds a structured, per-search backend trace for pipeline debugging.

## What It Records

- Search lifecycle and worker stage starts/completions.
- Capability snapshot such as Apify enabled, IndiaMART enabled, token present, Playwright enabled, and forum/startup flags.
- Source Router detected type, search mode, selected sources, skipped sources, and matched classification terms.
- Provider registry selection, disabled providers, missing providers, unsupported providers, and provider check failures.
- Provider run start/completion/zero-results/graceful failures.
- Normalization, raw lead persistence, cross-source matching, and source confidence counts.
- Enrichment, website enrichment, directory enrichment, and Playwright fallback behavior.
- Qualification counts and filter reason counts.
- FitScore distribution, factor averages, common low-score factors, and all-Not-Relevant warnings.
- Match reason generation counts.
- CSV/Excel export requests and generation outcomes.

## Configuration

Backend flags:

```env
SEARCH_TRACE_ENABLED=true
SEARCH_TRACE_STORE_DB=true
SEARCH_TRACE_LOG_CONSOLE=true
SEARCH_TRACE_VERBOSE=false
SEARCH_TRACE_INCLUDE_DEBUG=false
SEARCH_TRACE_MAX_EVENTS_PER_SEARCH=500
SEARCH_TRACE_REDACT_SENSITIVE=true
TRACE_REDACT_KEYS=api_key,token,password,authorization,cookie,secret,APIFY_TOKEN,TRACXN_API_KEY
```

Run migration:

```sql
database/migrations/020_search_trace_events.sql
```

## How To View

API:

```text
GET /api/v1/searches/{search_id}/trace
GET /api/v1/searches/{search_id}/trace/summary
```

Both require auth and enforce search ownership.

Frontend:

- Results page includes a collapsed `Backend Trace` section.

CLI:

```powershell
python backend/scripts/print_search_trace.py SEARCH_ID
```

## Reading Selected And Skipped Sources

Check the `source_router` event first:

- `detected_search_type`
- `search_mode`
- `selected_sources`
- `skipped_sources`
- `classification_signals.matched_terms`

Then check `provider_registry` and `provider_run` events to see whether selected providers were available and whether they actually returned leads.

## Diagnosing Provider Failures

- `disabled`: feature flag or capability disabled.
- `skipped`: router/registry intentionally skipped the source.
- `failed` with `status=partial`: provider failed gracefully and the search continued.
- `zero_results`: provider ran successfully but returned no usable leads.

Secrets are not stored. Token presence is represented as booleans such as `APIFY_TOKEN_PRESENT`.

## Diagnosing All Not Relevant Leads

Open the `scoring` event:

- `total_scored`
- `hot`, `warm`, `low_priority`, `not_relevant`
- `min_score`, `max_score`, `average_score`
- `factor_averages`
- `common_low_score_reasons`

If every lead is Not Relevant, the summary includes `All leads were labelled Not Relevant.`

## Diagnosing Missing Enrichment Or Emails

Open `website_enrichment`, `directory_enrichment`, and `playwright_fetch` events:

- `websites_attempted`
- `website_successes`
- `emails_found`
- `phones_found`
- `playwright_enabled`
- fallback skipped/attempted events

Email visibility is counted from website quality signals; full emails are not stored in trace events.

## Diagnosing Apify Not Running

Check:

- `capability_snapshot.APIFY_ENABLED`
- `capability_snapshot.APIFY_TOKEN_PRESENT`
- `capability_snapshot.APIFY_INDIAMART_ENABLED`
- router `skipped_sources`
- registry `disabled/skipped` events
- provider run events for `apify_indiamart`, `apify_justdial`, or `apify_tracxn`

## Security And Redaction

Trace events do not store full raw payloads, full HTML, full AI prompts, cookies, authorization headers, passwords, tokens, or API keys. Long strings are trimmed. URL query strings are removed.

Trace write failures are logged as warnings and do not break searches.

## How To Debug The CAD Software Test Search

1. Check `detected_search_type`.
2. Check `selected_sources`.
3. Check `skipped_sources`.
4. Check IndiaMART status in provider results.
5. Check provider raw/normalized counts.
6. Check enrichment email extraction counts.
7. Check scoring distribution.
8. Check factor averages and common low-score reasons.
9. Export Excel and check the `export` trace event for V2 field presence.
