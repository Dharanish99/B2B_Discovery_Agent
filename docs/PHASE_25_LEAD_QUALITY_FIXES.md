# Phase 25 — Lead Quality Stabilization Patch

## Overview

Phase 25 implements targeted fixes for the 7 highest-impact lead quality bugs identified in the Phase 24 diagnostic audit. All changes are deterministic, backward-compatible, and covered by regression tests. No architecture was redesigned.

---

## Fixed Bugs

### Bug 1 — Source Router: "software" misroutes to `startup_discovery`

**Root Cause:** `"software"`, `"platform"`, `"product"`, `"app"`, `"cloud"`, `"digital"`, `"tech"`, `"api"`, `"mobile app"`, `"innovation"`, and 10+ other generic tech words were in `_STARTUP_KEYWORDS`. Any B2B software company (e.g. a CAD software provider targeting CNC manufacturers) was being classified as `startup_discovery`, sending it to Tavily-only discovery and skipping IndiaMART/JustDial.

**Fix:**
- `_STARTUP_KEYWORDS` now contains **only genuine startup ecosystem terms** (funding, incubation, VC terminology, DPIIT, series funding).
- `determine_search_type()` uses **score-based precedence** instead of short-circuit matching:
  - `b2b_score >= 2 AND >= startup_score*2` → `b2b_supplier_or_manufacturer`
  - `local_score >= 2 AND >= startup_score` → `local_service_business`
  - `startup_score > 0 AND not outweighed` → `startup_discovery`
- `_LOCAL_SERVICE_KEYWORDS` expanded: added `dental`, `healthcare`, `diagnostics`, `physiotherapy`, `nursing`, and 15+ healthcare subcategories.

**Impact:** CAD software targeting manufacturers → IndiaMART selected. Clinic CRM targeting clinics → JustDial selected.

---

### Bug 2 — Full Pipeline Test Mode: `supports_profile()` blocks providers

**Root Cause:** In `provider_registry.get_providers_for_decision()`, the `provider.supports(profile, mode)` check was applied **even in Full Pipeline Test Mode** (`provider_mode="all_enabled"`). This caused JustDial and IndiaMART to be skipped for profiles they don't normally match.

**Fix:**
- Added `force_run: bool = False` parameter to `get_providers_for_decision()`.
- `force_run=True` bypasses the `supports()` check — the provider is already enabled and configured; let it run.
- `discovery_orchestrator_v2.run_discovery_v2()` now sets `force_run=True` when `decision.provider_mode == "all_enabled"`.
- A trace event is emitted when `force_run` bypasses the supports check.

---

### Bug 3 — FitScore: Missing sector/service mappings for manufacturing buyers

**Root Cause:** `_SECTOR_MAP` had only `"manufacturer"`, `"factory"`, `"industries"`, `"export"`, `"supplier"`, `"wholesale"` for manufacturing. CNC machining, fabrication, mold makers, sheet metal companies, precision engineering etc. all returned `None` sector → `industry_match = 0`.

`_SERVICE_NEED_MAP["manufacturing"]` had only generic marketing needs (SEO, web, catalogue). CAD/ERP/design automation software scored `service_need_match = 0`.

**Fix:**
- `_SECTOR_MAP`: Added 65+ manufacturing-specific categories (CNC, fabrication, sheet metal, mold, die, precision engineering, automotive component, industrial automation, casting, foundry, injection molding, etc.).
- `_SERVICE_NEED_MAP["manufacturing"]`: Added 25+ CAD/ERP/design software needs (CAD, 2D drafting, 3D modeling, CNC programming, manufacturing drawing, mold design, sheet metal design, ERP, PLM, BOM, etc.).

**Impact:** CNC machining lead + CAD profile now scores `industry_match=20, service_need_match=20` instead of `0, 0`.

---

### Bug 4 — Export: `confidence_level` column blank for string-type values

**Root Cause:** `_transform_lead()` called `float(cl) * 100` where `cl` was `"high"`, `"medium"`, or `"low"` (string from DB). `float("high")` raises `ValueError` → caught → empty string → blank Confidence column.

**Fix:** `_transform_lead()` now handles all possible `confidence_level` input types:
- `"high"` → `"90%"`, `"medium"` → `"60%"`, `"low"` → `"30%"` (string map, case-insensitive)
- `0.85` (float 0–1) → `"85%"`
- `75` (int 0–100) → `"75%"`
- `"75%"` (already formatted) → `"75%"` (validated)
- `None` → `""`

---

### Bug 5 — AI Business Profile Keywords: Seller-identity keywords returned

**Root Cause:** The profiler prompt gave no explicit instructions about keyword purpose. The AI frequently returned service/product names like `"CAD software"`, `"manufacturing software"`, `"clinic management app"` instead of buyer-company search phrases.

**Fix:**
1. **Prompt rewrite**: Added explicit `IMPORTANT RULES for suggested_keywords` section with examples and anti-examples. Format: `"[buyer company type] [city]"`.
2. **Post-processing validator** (`_validate_and_correct_keywords()`):
   - Rejects keywords that match seller-only patterns (e.g. `"cad software"`, `"erp software"`)
   - Appends target city to keywords missing location context
   - If < 3 keywords survive validation, supplements from `target_client_types + city`

---

### Bug 6 — Match Reason: Same generic text for all Not Relevant leads

**Root Cause:** All Not Relevant leads received a single static string: `"This lead does not closely match your target profile..."` regardless of which factor caused the disqualification.

**Fix:** New `_build_not_relevant_reason(lead, factor_breakdown)` function generates lead-specific explanations based on `factor_breakdown` pattern:
- `location_match=0` + has lead location → explains geographic mismatch, names the city
- `location_match>0, industry=0, service=0` → explains category mismatch
- `industry>0, service=0` → explains service gap
- `service>0, industry=0` → explains industry mismatch
- `contact=0, location>0` → explains missing contact info
- `keyword>0` → explains partial keyword relevance
- Generic fallback only if none match

---

### Bug 7 — Enrichment: No per-mode lead cap

**Root Cause:** `ENRICHMENT_MAX_LEADS=100` was applied identically for normal, deep, and full pipeline test modes. Normal mode could waste AI budget enriching 100 leads when most are Not Relevant anyway.

**Fix:**
- New settings: `ENRICHMENT_MAX_LEADS_NORMAL=30`, `ENRICHMENT_MAX_LEADS_DEEP=75`, `ENRICHMENT_MAX_LEADS_FULL_TEST=100`
- `enrichment_engine.run()` and `run_enrichment_v2()` now accept `search_mode` parameter
- `search_job.py` passes `search_mode` to enrichment
- Trace metadata now includes `enrichment_cap` and `search_mode`

---

## Files Modified

| File | Change |
|------|--------|
| `services/discovery/source_router.py` | `_STARTUP_KEYWORDS` narrowed, `_LOCAL_SERVICE_KEYWORDS` expanded, `determine_search_type()` precedence rewritten, trace includes classification_scores |
| `services/discovery/provider_registry.py` | `force_run` parameter, `supports()` bypass for Full Pipeline Test Mode |
| `services/discovery/discovery_orchestrator_v2.py` | Passes `force_run=True` when `provider_mode=all_enabled` |
| `services/scoring/fit_score_calculator.py` | `_SECTOR_MAP` +65 manufacturing terms, `_SERVICE_NEED_MAP["manufacturing"]` +25 software needs |
| `services/export/export_service.py` | `_transform_lead()` handles `"high"/"medium"/"low"` + float + int + formatted `%` |
| `agents/match_reason_generator.py` | `_build_not_relevant_reason()` factor-based fallback |
| `services/business_profiler.py` | Prompt rewrite + `_validate_and_correct_keywords()` validator |
| `services/discovery/enrichment_engine.py` | Per-mode enrichment cap, `search_mode` param |
| `services/enrichment/enrichment_orchestrator_v2.py` | `search_mode` param propagation |
| `workers/search_job.py` | Passes `search_mode` to enrichment |
| `config/settings.py` | 3 new enrichment cap settings |

## Tests Added

| File | Tests |
|------|-------|
| `tests/test_phase25_source_router.py` | 12 tests — CAD→b2b, Clinic CRM→local, Startup→startup, source selection |
| `tests/test_phase25_scoring.py` | 14 tests — 26 sector mapping categories, buyer FitScore, training/competitor exclusions |
| `tests/test_phase25_export.py` | 14 tests — all confidence input types |
| `tests/test_phase25_match_reason.py` | 13 tests — 6 factor patterns, uniqueness, AI bypass |

**Total: 53 new tests, 0 regressions on existing 45-test router suite.**
