# Backend Trace Audit

Phase 22 audit of current backend observability before adding structured search traces.

## Current Logger Configuration

- `backend/main.py` configures Python `logging.basicConfig` at DEBUG when `settings.DEBUG=true`, otherwise INFO.
- Modules use `logging.getLogger(__name__)`.
- Existing logs are console/process logs only. They are not stored per search and cannot be filtered by provider, stage, severity, or search owner.

## Search Worker Logs

- `backend/workers/search_job.py` has `_log()` for structured-looking key/value console lines.
- It logs stage starts/completions for query generation, discovery, enrichment, qualification, scoring, report summary, forum intelligence, and final completion/failure.
- Failures are logged with traceback at the top-level worker handler.

## Discovery Logs

- `backend/services/discovery/discovery_orchestrator_v2.py` logs router decision, provider success/failure, raw lead counts, valid lead count, cross-source matching, and source confidence updates.
- Discovery V1 and fetchers log network/API failures, but these logs are not persisted to the search.

## Provider Logs

- `provider_registry.py` logs registered, selected, disabled, unsupported, and missing providers.
- Provider modules for Google Places, Tavily, JustDial, IndiaMART, Tracxn, Startup India, and Apify log availability checks and run summaries.
- Apify provider wrappers log actor failures and zero-result cases, but the information is difficult to correlate after the fact.

## Enrichment And Fetch Logs

- `enrichment_engine.py` logs enrichment pass start/completion and per-lead failures.
- `FetchStrategyRouter` logs static fetch sufficiency, Playwright fallback, failures, and circuit breaker activation.
- `StaticFetcher` and `PlaywrightFetcher` log low-level fetch behavior. URLs are sometimes logged but raw HTML is not intended for normal logs.

## Scoring Logs

- `scoring_pipeline.py` logs start/completion and per-lead score at debug level.
- `fit_score_calculator.py` logs factor breakdown at debug level.
- No persistent distribution or factor average exists before this phase.

## Hidden Or Graceful Failures

- Provider registry catches import/check failures and continues.
- Discovery V2 catches individual provider exceptions and continues.
- Enrichment V2 catches website, directory, and cross-source validation failures and continues.
- Report summary and forum intelligence failures are non-blocking in the worker.
- Export preparation/build failures return API errors but were not attached to search history.

## Existing Source Transparency

- Phase 20 stores `searches.detected_search_type`, `selected_sources`, `skipped_sources`, and `source_router_decision`.
- That explains final routing state but not event timing, provider failures, counts, enrichment behavior, scoring distribution, or export behavior.

## Safe Trace Insertion Points

- Worker stage boundaries in `search_job.py`.
- Capability snapshot and provider loop in `discovery_orchestrator_v2.py`.
- Router decision in `source_router.py`.
- Registry selection/skips in `provider_registry.py`.
- Aggregate enrichment counts in `enrichment_engine.py` and `enrichment_orchestrator_v2.py`.
- Playwright fallback decisions in `FetchStrategyRouter`.
- Qualification aggregate counts in `qualification_engine.py`.
- Scoring distribution in `scoring_pipeline.py`.
- Export request/success/failure in `export_routes.py`.

Trace writes must remain best-effort and must never change pipeline behavior.
