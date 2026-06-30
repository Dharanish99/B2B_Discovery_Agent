# Dynamic Pipeline Audit

## 1. Environment Flags Found

| Flag | Read In | Controls | Role | Default | Safety |
|---|---|---|---|---|---|
| `DISCOVERY_V2_ENABLED` | `backend/workers/search_job.py` | Whether worker uses Discovery V2 or legacy discovery engine | Global capability switch | `false` | Safe fallback to V1 |
| `APIFY_ENABLED` | `source_router.py`, Apify providers/adapters | Master availability for Apify-backed providers | Global capability switch | `false` | Safe when false; providers skipped |
| `APIFY_JUSTDIAL_ENABLED` | `source_router.py`, `justdial_provider.py` | JustDial availability | Global capability switch | `false` | Safe when false; now skipped with reason |
| `APIFY_INDIAMART_ENABLED` | `source_router.py`, `indiamart_provider.py` | IndiaMART availability | Global capability switch | `false` | Safe when false; now skipped with reason |
| `STARTUP_SOURCES_ENABLED` | `source_router.py`, startup providers | Master startup source availability | Global capability switch | `false` | Safe when false; startup providers skipped |
| `TRACXN_ENABLED`, `TRACXN_API_KEY`, `TRACXN_API_BASE_URL` | `source_router.py`, `tracxn_provider.py` | Tracxn availability/configuration | Global capability/config switch | disabled/empty | Safe; missing credentials become skip reasons |
| `STARTUP_INDIA_ENABLED` | `source_router.py`, `startup_india_provider.py` | Startup India availability | Global capability switch | `false` | Safe; skipped when disabled |
| `APIFY_TRACXN_ENABLED` | `source_router.py`, `apify_tracxn_provider.py` | Experimental Apify Tracxn availability | Global capability switch | `false` | Safe; skipped unless explicitly enabled |
| `FORUM_SIGNALS_ENABLED` | `search_job.py`, `source_router.py`, forum services | Forum market intelligence availability | Global capability switch | `false` | Fixed: no longer runs for every search automatically |
| `FORUM_TAVILY_FALLBACK_ENABLED` and platform forum flags | forum provider registry | Which forum providers can run | Global capability switches | Tavily fallback `true`; others `false` | Safe; forum layer never creates qualified leads |
| `PLAYWRIGHT_FETCHER_ENABLED` | enrichment fetch strategy | Playwright fallback availability | Global capability switch | `false` | Safe; static fetch remains default |
| `DEEP_SEARCH_ENABLED` | `source_router.py` | Whether deep validation extras can activate | Global capability switch | `false` | Safe; `search_mode=deep` is stored, extras skipped if disabled |

## 2. Frontend Search Flow

- Search start page: `frontend/app/(protected)/profile/[id]/preview/page.tsx`
- API client: `frontend/lib/api/searches.ts`
- Previous form fields: profile review only; start button called `createSearch({ business_profile_id })`.
- Current form fields: adds a two-option Search Mode control: Normal Search / Deep Search.
- Current request payload includes `search_mode: "normal" | "deep"`.
- No provider-specific frontend controls were added. The frontend sends intent, not direct provider commands.
- Selected/skipped sources are shown on progress and results pages after the backend router decision is available.

## 3. Backend Search Creation

- Route: `POST /api/v1/searches/` in `backend/routes/searches.py`
- Schema: `SearchCreateRequest` in `backend/schemas/search_schemas.py`
- Current behavior: accepts `search_mode`, defaults to `normal`, validates with `Literal["normal", "deep"]`.
- Persistence: `backend/services/search_service.py` stores `search_mode`, initializes `selected_sources` and `skipped_sources`.
- Worker handoff: RQ still receives only `search_id`, but worker fetches `search_mode` from the search row.

## 4. Worker Pipeline

- Entrypoint: `backend/workers/search_job.py`, `run_search_job(search_id)`
- It fetches `searches` joined with `business_profiles`.
- Fixed: passes stored `search_mode` into `run_discovery_v2`.
- Fixed: forum intelligence no longer runs solely because `FORUM_SIGNALS_ENABLED=true`; it now reuses Source Router selection and runs only when `forum_signal` is selected.
- Router decision transparency is persisted by Discovery V2.

## 5. Source Router

- File: `backend/services/discovery/source_router.py`
- Search types: `local_service_business`, `b2b_supplier_or_manufacturer`, `startup_discovery`, `market_signal_discovery`, `mixed`.
- Detection uses business profile fields and nested `ai_profile_json`.
- Env flags are treated as availability switches.
- Normal vs Deep is handled by `search_mode`.
- Deep Search adds validation/context sources only when `DEEP_SEARCH_ENABLED=true`; it does not blindly run every provider.
- Startup discovery skips JustDial and IndiaMART by default unless manufacturing/supplier context exists.
- Supplier discovery prefers IndiaMART and skips JustDial unless local distributor/dealer terms exist.

## 6. Provider Registry

- File: `backend/services/discovery/provider_registry.py`
- Registered providers: Google Places, Tavily, JustDial, IndiaMART, Tracxn, Startup India, Apify Tracxn where imports/config allow.
- Disabled, unsupported, missing, and errored providers are skipped safely.
- Registry now writes skip reasons back into `decision.skipped_sources`.
- Non-lead sources such as `forum_signal` are not executed as lead providers.

## 7. Current Problem Summary

- Works correctly: Source Router exists and can classify profile types; providers expose `is_enabled()` and `supports()`.
- Partially worked: router accepted `search_mode`, but the worker hardcoded `normal`.
- Missing: frontend Normal/Deep control, backend `search_mode` persistence, pipeline transparency columns, progress/results visibility.
- Broken/risky: forum intelligence ran for every search when globally enabled; fixed to be router-selected.
- Risk remaining: existing databases must run migration `019_dynamic_pipeline_controls.sql` before testing this phase.

## 8. Required Fixes Implemented

- Added migration for `search_mode`, `detected_search_type`, `selected_sources`, `skipped_sources`, `source_router_decision`.
- Added frontend Normal/Deep Search control.
- Added backend request validation and persistence for `search_mode`.
- Worker now passes `search_mode` to Discovery V2.
- Discovery V2 persists Source Router decisions.
- Source Router now uses AI profile JSON and avoids broad provider fan-out.
- Forum stage now runs only when the router selects forum signals.
- Progress/results pages show selected mode, detected type, selected sources, and skipped source reasons.
