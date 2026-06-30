# Phase 24 — Lead Quality Diagnostic Audit
**Date:** 2026-06-16  
**Auditor:** Antigravity IDE Agent  
**Status:** EVIDENCE ONLY — No fixes applied  
**Test Profile:** DesignForge CAD Solutions (Coimbatore)

---

## Executive Summary

The pipeline has **4 critical bugs** and **3 architectural gaps** that explain all 7 reported quality problems. The most damaging single issue is the **Source Router misclassifying CAD/software profiles as `startup_discovery`**, which immediately blocks JustDial, IndiaMART, and Google Places — reducing every search for software companies to Tavily-only. Separately, the **FitScore `_SERVICE_NEED_MAP` has no entry for IT/software-adjacent buyer profiles**, meaning `industry_match` and `service_need_match` both score 0 for every lead returned.

---

## 1. Business Profile Generation Audit

**File:** `backend/services/business_profiler.py`  
**Model used:** `gemma3:27b` (env: `AI_MODEL_PROFILE_GENERATION`)

### Prompt Analysis

The prompt template (`_build_profiler_prompt`) sends:
- business_name, business_description, services, target_client_types, target_industries, target_location, excluded_keywords

**Output schema requested:**
```json
{
  "business_type": "...",
  "services_offered": ["..."],
  "target_customer_types": ["..."],
  "target_industries": ["..."],
  "target_location": "...",
  "suggested_keywords": ["kw1", "kw2", "kw3", "kw4", "kw5"],
  "excluded_keywords": ["..."],
  "ideal_client_summary": "..."
}
```

**Schema validation:** Yes — 8 required fields checked. `AIProfileOutput` Pydantic model used.

### Critical Findings

| Question | Answer | Evidence |
|---|---|---|
| Can model hallucinate broad keywords? | **YES** | Prompt asks for 5 `suggested_keywords` with NO constraint that they must be buyer-company search terms. Model generated `"CAD CAM software"`, `"CNC programming"`, `"manufacturing software"` — these are self-referential industry terms, not buyer company search queries. |
| Does prompt tell model not to search for companies similar to the user? | **NO** | Prompt has no instruction to avoid generating keywords that would find companies selling what the user sells. No `seller_identity` / `buyer_identity` separation. |
| Does it distinguish "what the user sells" from "who should buy it"? | **NO** | The schema has no `seller_identity` field. `suggested_keywords` conflates "what the user's field is" with "who to find". |
| Are excluded keywords generated from user input? | **YES** | Excluded keywords are passed in and partially reflected in output. |
| Is buyer_identity explicitly modeled? | **NO** | No such field in `AIProfileOutput`. |

### Actual Generated Keywords (DesignForge CAD)

Live output from `generate_business_profile()`:

| Keyword | Classification | Why |
|---|---|---|
| `CAD CAM software` | ❌ BAD — Seller identity | Describes the user, not their buyers. Would find other CAD companies. |
| `CNC programming` | ⚠️ WEAK — Ambiguous | Could find CNC service providers or software vendors. Needs `+Coimbatore`. |
| `manufacturing software` | ❌ BAD — Seller identity | Would find software companies competing with the user. |
| `sheet metal design` | ⚠️ WEAK — Too generic | Should be `sheet metal fabrication companies Coimbatore`. |
| `mold design software` | ❌ BAD — Seller identity | Another software product keyword. Would find CAD competitors. |

**5/5 generated keywords are weak or bad.** 0 contain the city name. 0 are framed as buyer company searches.

**Expected good keywords (not generated):**
- `CNC machining companies Coimbatore`
- `fabrication companies Coimbatore`
- `automotive component manufacturers Coimbatore`
- `mold manufacturers Coimbatore`
- `precision engineering companies Coimbatore`

### Missing Schema Fields

The current `AIProfileOutput` schema has no:
- `search_type` — what kind of search to run
- `seller_identity` — what the user IS (for exclusion)  
- `buyer_identity` — who to find
- `excluded_similar_sellers` — companies like the user that should NOT appear
- `search_queries` — pre-built buyer-targeting search strings with city

---

## 2. Search Keyword Quality Audit

### Prompt Sent to AI (captured live)

```
Business Name: DesignForge CAD Solutions
Business Description: ...CAD software for manufacturing, CNC machining...
Services: CAD software, 2D drafting software, 3D modeling software...
Ideal Client Types: CNC machining companies, fabrication workshops...
Target Industries: Manufacturing, CNC machining, fabrication...
Target Location: Coimbatore, Tamil Nadu, India
Excluded Keywords: CAD training, CAD course, AutoCAD institute...
```

The prompt says: return `"suggested_keywords": ["keyword1", ..., "keyword5"]` — only 5, no instructions on format.

### Root Causes of Keyword Weakness

1. **No quantity guidance beyond 5** — after AI enrichment (`enrich_business_profile`) adds 10–20 keywords, many are still buyer-agnostic
2. **No format instruction** — prompt doesn't say "each keyword must be a buyer-company search query including city"
3. **No exclusion enforcement in keywords** — keywords like `"manufacturing software"` should be auto-excluded since they match the seller's own space
4. **Query generation uses `suggested_keywords` directly** — whatever keywords are generated go straight to search queries without buyer-intent transformation

---

## 3. Source Router Audit

**File:** `backend/services/discovery/source_router.py`

### Classification Logic

The router classifies profiles using keyword counting across `target_industries`, `services_offered`, `target_customer_types`, `suggested_keywords`, `business_type`, and `business_name`.

**Classification order (priority):**
1. Forum signal keywords → `market_signal_discovery`
2. Startup keywords → `startup_discovery`  
3. B2B score > local score AND b2b_score >= 2 → `b2b_supplier_or_manufacturer`
4. Local score > 0 → `local_service_business`
5. B2B score > 0 → `b2b_supplier_or_manufacturer`
6. Default → `mixed`

**Critical Bug — `software` in `_STARTUP_KEYWORDS`:**

```python
_STARTUP_KEYWORDS = frozenset({
    "startup", "saas", "software",   # ← "software" is here!
    "fintech", "edtech", ...
})
```

Any business profile that uses the word **"software"** in services, description, or business name will match `startup_discovery` BEFORE the b2b check runs — even if b2b_score is 9 and startup_score is only 1.

### Live Simulation — DesignForge CAD Profile

```
b2b_score = 9    (matches: b2b, component, equipment, fabrication, industrial, manufacturer, manufacturing, metal)
startup_score = 1 (matches: "software" ← ONE word triggers startup classification)
local_score = 1

detected_search_type = "startup_discovery"  ← WRONG
```

**Result of startup_discovery routing:**
- primary_sources: `['tavily']` only
- google_places: SKIPPED — "Less relevant for startup discovery"
- apify_justdial: SKIPPED — "startup_discovery does not target local directory businesses"
- apify_indiamart: SKIPPED — "startup_discovery does not target supplier/manufacturer listings"
- forum_signal: not included (requires FORUM_SIGNALS_ENABLED and secondary)

**Any software company (SaaS, CRM, ERP, CAD, EDA, accounting software) will always be routed to Tavily-only**, regardless of who they sell to.

### Source Routing Table

| Search Type | Primary | Secondary | Affected by CAD Bug |
|---|---|---|---|
| local_service_business | Google Places, Tavily, JustDial | — | No |
| b2b_supplier_or_manufacturer | Google Places, Tavily, IndiaMART | JustDial (if local signals) | No |
| **startup_discovery** | **Tavily only** | Tracxn, Startup India (if enabled) | **YES — all software companies** |
| market_signal_discovery | Tavily | Forum Signal | No |
| mixed | Google Places, Tavily, JustDial | IndiaMART (if signals) | No |

---

## 4. Provider Capability Audit

**File:** `backend/services/discovery/provider_capability.py`

### Live Snapshot (2026-06-16)

| Provider | Registered | Enabled | Configured | Can Run | Skip Reason |
|---|---|---|---|---|---|
| google_places | ✅ | ✅ | ✅ | ✅ CAN_RUN | — |
| tavily | ✅ | ✅ | ✅ | ✅ CAN_RUN | — |
| apify_justdial | ✅ | ✅ | ✅ | ✅ CAN_RUN | — |
| apify_indiamart | ✅ | ✅ | ✅ | ✅ CAN_RUN | — |
| tracxn | ✅ | ❌ | ❌ | ❌ BLOCKED | TRACXN_ENABLED=false |
| startup_india | ✅ | ❌ | ❌ | ❌ BLOCKED | STARTUP_INDIA_ENABLED=false |
| apify_tracxn | ✅ | ❌ | ❌ | ❌ BLOCKED | APIFY_TRACXN_ENABLED=false |
| forum_signal | ✅ | ✅ | ✅ | ✅ CAN_RUN | — |

> **Finding:** JustDial and IndiaMART are fully capable and configured. They are not running because the Source Router blocks them via classification. This is a routing bug, not a provider bug.

### Playwright

- `PLAYWRIGHT_FETCHER_ENABLED=true`
- `PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS=true` ← Only runs for Hot/Warm leads
- Since all leads score `not_relevant` (below 50), Playwright never runs
- Not a Playwright bug — it is gated on scoring, which is broken

### Forum Signals

- `FORUM_SIGNALS_ENABLED=true`
- `FORUM_REDDIT_ENABLED=false`, `FORUM_DISCOURSE_ENABLED=false`, `FORUM_QUORA_ENABLED=false`
- `FORUM_TAVILY_FALLBACK_ENABLED=true` — Tavily fallback IS enabled
- Forum signals only run in `market_signal_discovery` type or Full Pipeline Test Mode
- For normal searches of software companies → never selected (secondary branch)

---

## 5. Provider Execution Audit

Based on the most recent completed search (search_id: `d16d4c79`, 2026-06-16):

| Provider | Status | Raw Count | Normalized | Notes |
|---|---|---|---|---|
| google_places | ✅ completed | 60 | 60 | Full Pipeline Test Mode only |
| tavily | ✅ completed | 35 | 35 | Full Pipeline Test Mode only |
| apify_justdial | ⚠️ skipped | — | — | Trace: "Provider skipped" in full_pipeline_test too |
| apify_indiamart | ⚠️ skipped | — | — | Trace: "Provider skipped" in full_pipeline_test too |
| forum_signal | ⚠️ skipped | — | — | Trace: "Provider skipped" |
| tracxn | — blocked | — | — | flag=false |
| startup_india | — blocked | — | — | flag=false |

**Observation:** Even in Full Pipeline Test Mode (`all_enabled`), JustDial and IndiaMART were skipped. The provider registry's `provider_run` logic is applying profile-based filtering even in test mode. This indicates the provider adapters themselves perform a secondary `supports_profile()` check that overrides the router's decision.

---

## 6. Buyer vs Seller Confusion Audit

**Finding: The system has NO buyer/seller separation concept.**

| Concept | Schema Support | Prompt Uses It | Router Uses It | Scorer Uses It |
|---|---|---|---|---|
| seller_identity | ❌ None | ❌ No | ❌ No | ❌ No |
| buyer_identity | ❌ None | ❌ No (implicit only) | ❌ No | ❌ No |
| excluded_similar_sellers | ❌ None | ❌ No | ❌ No | ❌ No |
| buyer_need | ❌ None | ❌ No | ❌ No | ❌ No |

**For the CAD example:**

- The profile says `services: ["CAD software", "3D modeling software"]`
- The AI generates keywords like `"CAD CAM software"` and `"manufacturing software"`
- These keywords find other CAD software companies in search results
- The qualification filter has no "same-seller-type" exclusion rule
- The FitScore has no penalty for finding companies in the user's own category
- Result: CAD software vendors appear as leads for a CAD software company

**Root cause in qualification filter (`irrelevance_filter.py`):**
- No rule checks if the lead's category matches the user's own `business_type`
- The `excluded_keywords` list from the profile is used, but it only catches training/job words
- No structural check: "Is this lead doing what the user does?" is never asked

---

## 7. Qualification Audit

**File:** `backend/services/qualification/irrelevance_filter.py`

### Filter Rules (in priority order)

1. No business name → filtered
2. Job posting (2+ signals) → filtered
3. Training/educational institute → filtered (name starts with or has 2+ signals)
4. Franchise listing → filtered
5. Location mismatch → filtered (conservative — ambiguous location passes)
6. Excluded keywords (whole-word) → filtered against business_name + category only
7. Low confidence (configurable, default=disabled)

### Gaps Found

| Gap | Impact |
|---|---|
| No similar-seller filter | CAD software companies returned as leads for CAD software vendors |
| Excluded keywords only match business_name + category | Description/source_url not checked — "CAD training" in description passes |
| Location mismatch conservative | Many non-target-city leads pass through |
| No minimum content check | Leads with no description, no phone, no website all pass |

### Qualification Performance (last search)

- Input leads: 75
- Passed: 71 (94.7%)
- Filtered duplicates: 4
- Filtered irrelevant: 0
- Filter reasons: none triggered

> **Finding:** Qualification is nearly inert. 0 leads are removed for irrelevance. Every lead passes through to scoring.

---

## 8. FitScore Audit

**File:** `backend/services/scoring/fit_score_calculator.py`

### Weights and Thresholds

| Factor | Weight | Notes |
|---|---|---|
| location_match | 20 | Full/Partial/None based on city token match |
| industry_match | 20 | Requires lead category to match target_industries |
| service_need_match | 20 | Uses `_SERVICE_NEED_MAP` — hardcoded sector→service mappings |
| contact_availability | 15 | Phone + email presence |
| source_confidence | 10 | Source type based |
| website_presence | 5 | Website field non-empty |
| business_size_fit | 5 | SMB/enterprise signals |
| keyword_relevance | 5 | suggested_keywords in lead text |

**Label thresholds:**
- 85–100 → Hot Lead
- 70–84 → Warm Lead
- 50–69 → Low Priority
- 0–49 → Not Relevant

### Critical Bug — `_SERVICE_NEED_MAP` Has No Entry for B2B Software/Technology Buyers

```python
_SERVICE_NEED_MAP = {
    "healthcare": [...], "food": [...], "beauty": [...],
    "education": [...], "retail": [...], "professional": [...],
    "it": [...],        # ← "it" sector maps to: seo, digital marketing, content...
    "realestate": [...], "manufacturing": [...], "logistics": [...],
}
```

**For DesignForge CAD Solutions:**
- User sells: CAD software, 3D modeling, CNC design tools
- Lead category: "manufacturer", "fabrication", "mold manufacturer", "automotive component manufacturer"
- These map to sector `"manufacturing"` 
- `_SERVICE_NEED_MAP["manufacturing"]` = `["website", "web", "seo", "b2b marketing", "linkedin", "branding", "catalogue"]`
- User's services (`"CAD software"`, `"3D modeling software"`) are NOT in this list
- Result: `service_need_match = 0` for ALL leads

**Additionally:**
- `"CNC machining"`, `"fabrication"`, `"mold manufacturer"`, `"automotive component manufacturer"` are NOT in `_SECTOR_MAP`
- These categories return `sector = None` → both `industry_match` and `service_need_match` = 0

### Simulated Scores — 10 Test Leads

| Lead Name | Category | Score | Label | Industry | SvcNeed | KeyRel | Contact |
|---|---|---|---|---|---|---|---|
| Coimbatore CNC Machining Ltd | manufacturer | **42** | not_relevant | 0.0 | 0.0 | 0.0 | 7.5 |
| ABC Fabrication Works | fabrication | **70** | **warm** | 20.0 | 0.0 | 0.0 | 15.0 |
| Sri Vignesh Auto Components | automotive component man. | **45** | not_relevant | 0.0 | 0.0 | 0.0 | 7.5 |
| AutoCAD Institute Coimbatore | education | **38** | not_relevant | 0.0 | 0.0 | 0.0 | 7.5 |
| CAD Design Software Pvt Ltd | software | **40** | not_relevant | 0.0 | 0.0 | 0.0 | 7.5 |
| Mold Masters Coimbatore | mold manufacturer | **38** | not_relevant | 0.0 | 0.0 | 0.0 | 0.0 |
| National Steel Industries | manufacturer | **20** | not_relevant | 0.0 | 0.0 | 0.0 | 7.5 |
| Precision Engineering Works | None | **40** | not_relevant | 0.0 | 0.0 | 0.0 | 7.5 |
| TechSoft Solutions | software | **30** | not_relevant | 0.0 | 0.0 | 0.0 | 0.0 |
| Industrial Equipment Suppliers | wholesale | **38** | not_relevant | 0.0 | 0.0 | 0.0 | 7.5 |

**Observation:** "AutoCAD Institute" (a training company — should be excluded) scores 38. "Mold Masters" (an ideal buyer) also scores 38. The scoring system cannot distinguish them. Both get `not_relevant`. This is a fundamental scoring gap.

**Null profile scenario (ai_profile_json = None):**
When the business profile has no AI enrichment, the scorer falls back to raw profile fields.
- location_match: 0 (no `target_location` key)
- industry_match: 0 (no `target_industries` key in raw profile)
- service_need_match: 0 
- Max achievable: ~22 (contact + source confidence only)

---

## 9. Source Confidence Audit

**File:** `backend/services/scoring/fit_score_calculator.py` (inline `_score_source_confidence`)  
**File:** `backend/services/export/export_service.py` (transform)  
**File:** `backend/services/export/csv_builder.py` (column)

### Findings

The `confidence_level` in the export is read from the `qualified_leads.confidence_level` column. This field is populated during lead normalization from the raw source, not during enrichment. For most Tavily and Google Places leads, this is `null`.

**Transform logic:** `confidence_level: float → "XX%"`. But the actual field stored is a string (`"high"`, `"medium"`, `"low"`) not a float. The transform `int(round(float(cl) * 100))` will fail on string values and fallback to `""`.

**Why export Confidence column is blank:**
1. `raw_leads.confidence_level` stores string `"high"/"medium"/"low"` (from normalization)
2. `export_service._transform_lead()` treats it as `float` → `float("high")` throws ValueError → caught → `""`
3. Result: Confidence column is always empty in CSV/Excel export

**Source confidence in FitScore** works correctly — it reads `source_type` (not `confidence_level`) and assigns base scores. This is separate from the exported `confidence_level` column.

---

## 10. AI Match Reason Audit

**File:** `backend/agents/match_reason_generator.py`

### Key Finding

```python
if label == NOT_RELEVANT:
    return _FALLBACK_NOT_RELEVANT
```

**Every single lead labeled `not_relevant` receives this exact text:**
> "This lead does not closely match your target profile based on location, industry, and service fit criteria."

Since all 71 leads in the most recent search were labeled `not_relevant` (scores 12–45), all 71 got identical match reasons. **No AI call was made for any lead.**

This is correct behavior per the code's intent (save cost, avoid hallucinations for irrelevant leads). The fix must be in scoring, not in the match reason generator.

### AI Integration Status

- AI is called for leads scoring ≥ 50 only
- AI model: `gemma3:27b` (match_reason task)
- Prompt includes: business name, category, location, website/phone/email availability, description (truncated to 300 chars), positive factors
- Fallback: static string on any AI error
- No caching — AI called per lead per search

---

## 11. Export Audit

**Files:**  
- `backend/services/export/csv_builder.py` — EXPORT_COLUMNS  
- `backend/services/export/export_service.py` — _transform_lead  

### Columns Exported (CSV)

Rank, Business Name, Category, Location, Address, Phone, Email, Website, Source URL, Source Type, Fit Score, Label, Match Reason, Suggested Action, Confidence Level, Date Found

### Missing V2 Columns

| Column | Available in DB | Exported | Notes |
|---|---|---|---|
| source_confidence | `raw_leads.source_confidence` | ❌ No | V2 field not in EXPORT_COLUMNS |
| enrichment_summary | `raw_leads.enrichment_summary` | ❌ No | JSON blob — needs formatting |
| sources_found | `raw_leads.sources_found` | ❌ No | Multi-source data missing |
| factor_breakdown | `qualified_leads.factor_breakdown` | ❌ No | Per-factor scores missing |
| startup_enrichment | `qualified_leads.startup_enrichment` | ❌ No | Phase 17 field |

### Confidence Level Bug (confirmed)

The `confidence_level` field in `raw_leads` is a text string (`"high"`, `"medium"`, `"low"`).  
The export transform does `float(cl)` → raises `ValueError` → catches → returns `""`.  
**Result: Confidence column is always blank in export.**

---

## 12. Root Cause Ranking

### Root Cause 1 — Source Router `"software"` keyword triggers `startup_discovery` for ALL software companies

**Evidence:** Live simulation shows b2b_score=9, startup_score=1, yet `startup_discovery` is selected because `"software"` appears in `_STARTUP_KEYWORDS` and is checked BEFORE b2b scoring.

**Affected Problems:**
- Problem 2: Dynamic source selection chooses only Tavily ✅
- Problem 3: JustDial, IndiaMART, Google Places not running ✅
- Problem 4: Fewer leads → fewer high-quality leads to score

**Recommended Fix Phase:** Phase 25 — Source Router patch (remove `"software"` from `_STARTUP_KEYWORDS`, add b2b-software category, use score-based precedence)

---

### Root Cause 2 — `_SECTOR_MAP` and `_SERVICE_NEED_MAP` missing manufacturing sub-categories (cnc, fabrication, mold, automotive components)

**Evidence:** FitScore simulation shows `industry_match=0` and `service_need_match=0` for CNC machining, mold manufacturing, fabrication, automotive component leads — even for correct profiles. `_SECTOR_MAP` only maps `"manufacturer"` → `"manufacturing"`. `"fabrication"`, `"cnc"`, `"mold"`, `"automotive component"` are not mapped.

**Affected Problems:**
- Problem 4: FitScore too low, most leads become Not Relevant ✅
- Problem 5: Why this Lead is generic (0 positive factors = fallback for not_relevant) ✅

**Recommended Fix Phase:** Phase 25 — Expand `_SECTOR_MAP` and `_SERVICE_NEED_MAP` with manufacturing sub-sectors

---

### Root Cause 3 — AI profile prompt generates seller-identity keywords instead of buyer-targeting search queries

**Evidence:** For DesignForge CAD (sells CAD software), the AI generated: `"CAD CAM software"`, `"manufacturing software"`, `"mold design software"` — all describe the user's own product space. None include the city. None are framed as buyer-company searches.

**Affected Problems:**
- Problem 1: AI business profile hallucinates weak/unrelated keywords ✅
- Problem 7: Similar-seller companies returned instead of actual buyers ✅
- Problem 4: Weak keywords → irrelevant leads discovered → low scores

**Recommended Fix Phase:** Phase 25 — Add buyer/seller separation to prompt schema, add search_queries field, add excluded_similar_sellers field

---

### Root Cause 4 — `confidence_level` field type mismatch breaks export Confidence column

**Evidence:** `raw_leads.confidence_level` is TEXT (`"high"`/`"medium"`/`"low"`). `_transform_lead()` calls `float(cl)` → ValueError → `""`. Column always blank.

**Affected Problems:**
- Problem 6: Confidence calculator is blank or not working ✅

**Recommended Fix Phase:** Phase 25 — Transform string to numeric map in `_transform_lead()`

---

### Root Cause 5 — `match_reason_generator` uses static fallback for ALL `not_relevant` leads

**Evidence:** Code: `if label == NOT_RELEVANT: return _FALLBACK_NOT_RELEVANT`. Since all 71 leads score below 50, all 71 get identical static text.

**Affected Problems:**
- Problem 5: "Why this Lead" returns the same generic note for many leads ✅

**Recommended Fix Phase:** Phase 25 — Extend AI reason to low-score leads OR provide per-lead reason based on factor_breakdown

---

### Root Cause 6 — ENRICHMENT_MAX_LEADS=30 caps enrichment before all leads are processed

**Evidence:** `.env` shows `ENRICHMENT_MAX_LEADS=30`. With 75 leads, 45 receive no website enrichment → no email/phone extraction → lower contact scores → lower FitScore.

**Affected Problems:**
- Problem 4: Lower contact scores compound the existing scoring deficit

**Recommended Fix Phase:** Phase 25 — Raise cap or make it dynamic per search mode

---

### Root Cause 7 — No buyer vs. seller structural separation in schema, routing, scoring, or qualification

**Evidence:** No `seller_identity`, `buyer_identity`, `excluded_similar_sellers` fields anywhere in the schema, prompt, router, scorer, or qualification filter.

**Affected Problems:**
- Problem 7: Similar-seller companies returned as leads ✅
- Problem 4: Correct leads receive poor scores due to category mismatch

**Recommended Fix Phase:** Phase 26 — Buyer/Seller Separation Layer

---

## Appendix: Environment Flags at Time of Audit

| Flag | Value | Impact |
|---|---|---|
| APIFY_ENABLED | true | JustDial/IndiaMART configured |
| APIFY_JUSTDIAL_ENABLED | true | Ready to run |
| APIFY_INDIAMART_ENABLED | true | Ready to run |
| FORUM_SIGNALS_ENABLED | true | Ready to run |
| STARTUP_SOURCES_ENABLED | true | Master flag on |
| STARTUP_INDIA_ENABLED | false | Blocked |
| TRACXN_ENABLED | false | Blocked |
| PLAYWRIGHT_FETCHER_ENABLED | true | Ready but gated on score |
| PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS | true | Never runs — all leads score not_relevant |
| AI_MODEL_PROFILE_GENERATION | gemma3:27b | Local Ollama model |
| ENRICHMENT_MAX_LEADS | 30 | Caps enrichment at 30/75+ leads |
