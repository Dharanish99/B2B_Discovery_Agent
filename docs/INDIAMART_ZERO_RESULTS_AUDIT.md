"""
INDIAMART ZERO RESULTS AUDIT — Phase 26

Generated: 2026-06-17
Audited files:
  backend/services/discovery/providers/indiamart_provider.py
  backend/services/discovery/adapters/indiamart_actor_adapter.py
  backend/services/discovery/providers/apify_provider.py
  backend/config/settings.py
  backend/services/discovery/discovery_orchestrator_v2.py
  backend/scripts/probe_indiamart_actor.py

================================================================
SECTION 1: INDIAMART PROVIDER FILE PATH AND ACTOR CONFIG
================================================================

Provider file:
  backend/services/discovery/providers/indiamart_provider.py

Adapter file:
  backend/services/discovery/adapters/indiamart_actor_adapter.py

Actor ID (from settings.py / .env):
  APIFY_INDIAMART_ACTOR_ID = "thirdwatch/indiamart-supplier-scraper"
  (Default: "thirdwatch/indiamart-supplier-scraper")

Env variables used:
  APIFY_ENABLED=true             — master Apify switch
  APIFY_TOKEN=<redacted>         — never logged
  APIFY_INDIAMART_ENABLED=true   — IndiaMART-specific gate
  APIFY_INDIAMART_ACTOR_ID       — actor ID
  APIFY_INDIAMART_MAX_ITEMS=25   — max results per query
  APIFY_INDIAMART_TIMEOUT_SECONDS=180
  APIFY_INDIAMART_INPUT_MODE=validated_queries

================================================================
SECTION 2: HOW ACTOR INPUT IS BUILT (CURRENT BROKEN BEHAVIOR)
================================================================

In indiamart_actor_adapter.py::build_input():

  location = query_plan["target_location"] or business_profile["target_location"]
  queries  = self.build_indiamart_queries(business_profile)

  return {
    "queries": queries[:5],
    "category": "all",
    "location": location,
    "maxResultsPerQuery": max_items,
  }

In build_indiamart_queries():
  Priority order: suggested_keywords → target_industries → services_offered → business_type

  For a CAD software company ("DesignForge CAD Solutions"):
    suggested_keywords = ["CAD software Coimbatore", "2D drafting software",
                          "mold design software", "manufacturing automation"]
    target_industries  = ["Manufacturing", "CNC machining", "fabrication"]

  The function picks suggested_keywords FIRST.
  Result sent to IndiaMART actor:
    "queries": ["CAD software Coimbatore", "2D drafting software", "mold design software", ...]

  ROOT CAUSE: "CAD software", "2D drafting software", "mold design software" are
  SELLER PRODUCT NAMES, not IndiaMART supplier categories.
  IndiaMART is a buyer-to-supplier directory. Searching for "CAD software" on IndiaMART
  returns software resellers and software companies — these are COMPETITORS, not BUYERS.
  If the actor finds no matching category for "CAD software", it returns 0 results.

================================================================
SECTION 3: QUERY LIST ANALYSIS
================================================================

Current queries sent (CAD software profile):
  BAD ❌: "CAD software Coimbatore"    — returns CAD resellers, not buyers
  BAD ❌: "2D drafting software"        — returns software vendors
  BAD ❌: "mold design software"        — returns software companies
  BAD ❌: "manufacturing software"      — returns ERP vendors
  OK  ✓: "CNC machining"              — would return machine shops (buyers)

Correct queries should be:
  GOOD ✓: "CNC machining companies Coimbatore"
  GOOD ✓: "precision engineering Coimbatore"
  GOOD ✓: "sheet metal fabrication Coimbatore"
  GOOD ✓: "mold manufacturers Coimbatore"
  GOOD ✓: "automotive component manufacturers Coimbatore"
  GOOD ✓: "machine parts manufacturers Coimbatore"
  GOOD ✓: "industrial equipment manufacturers Coimbatore"
  GOOD ✓: "fabrication workshops Coimbatore"
  GOOD ✓: "tool room manufacturers Coimbatore"

================================================================
SECTION 4: LOCATION HANDLING
================================================================

Location IS passed correctly:
  "location": "Coimbatore"  (from business_profile["target_location"])

Location is NOT appended to individual query strings (just the "location" key).
The thirdwatch actor uses "location" as a separate field, not embedded in query.

================================================================
SECTION 5: ACTOR SCHEMA KNOWN STATUS
================================================================

The build_input() docstring claims:
  Validated live actor input schema:
  { "queries": ["..."], "category": "all", "location": "", "maxResultsPerQuery": 25 }

The default actor is: thirdwatch/indiamart-supplier-scraper

Schema confirmed in adapter (Phase 14). The "queries" key is the validated one.
Note: The probe script and provider code have a mismatch:
  - Adapter sends: "queries" key
  - Provider reads: "searchQueries" key for query_count calculation
  → This is a BUG in query_count logging (always shows 1, not the real count)

================================================================
SECTION 6: DATASET FETCH FLOW
================================================================

Flow in indiamart_provider.py::discover():
  1. build_input() → actor_input dict
  2. ApifyClientWrapper.run_actor_and_get_items(actor_id, actor_input, limit)
     → internally calls client.actor(actor_id).call(run_input=actor_input)
     → then client.dataset(dataset_id).list_items(limit=limit)
  3. raw_items = list[dict]
  4. adapter.normalize_items(raw_items, search_id)

If actor returns 0 dataset items, raw_items = [] → raw_count = 0 → zero results.

================================================================
SECTION 7: TRACE VISIBILITY (CURRENT STATE = POOR)
================================================================

The trace currently records:
  [1] provider_started  → message="Provider started", metadata={query_count, search_mode, desired_lead_count}
  [2] provider_completed (zero results) → counts={raw_items:0, normalized:0, rejected:0}

MISSING trace events between [1] and [2]:
  ❌ No record of actor input built (queries, location, mode, input_keys)
  ❌ No record of whether Apify actor actually started
  ❌ No record of actor run status (SUCCEEDED / FAILED / TIMED_OUT)
  ❌ No record of defaultDatasetId from run response
  ❌ No record of dataset fetch result count
  ❌ No record of adapter normalization counts
  ❌ No zero-result diagnostic event

This makes it IMPOSSIBLE to diagnose zero-result causes from trace alone.

================================================================
SECTION 8: WHY raw_items=0, rejected=0
================================================================

Possible causes (in priority order):

A. [MOST LIKELY] Actor receives bad queries ("CAD software") → returns empty dataset
   IndiaMART has no suppliers listed under "CAD software" as a product category.

B. Actor schema mismatch on "category" field:
   Sending "category": "all" may be invalid for this actor version.
   Some IndiaMART actors require no category field.

C. Location mismatch:
   "Coimbatore" may need to be "Coimbatore, Tamil Nadu" for the actor to match city.

D. Actor quota / rate limit:
   Apify free tier limits may cause actor to return 0 without error.

E. Dataset fetch timing:
   Actor completes but dataset_id not found → list_items returns 0.

F. Adapter rejects all items:
   Items exist but business_name is missing → all rejected.
   (Less likely since rejected=0 in trace means normalize_items got 0 items to process)

CONCLUSION: Root cause is A — bad queries. Fix: use buyer industry terms, not seller product names.

================================================================
SECTION 9: FIXES IMPLEMENTED (Phase 26)
================================================================

1. build_indiamart_queries() rewritten:
   - Uses target_client_types FIRST (buyer company types)
   - Falls back to target_industries
   - Appends location to each query for better IndiaMART matching
   - Filters out any term in _SELLER_SOFTWARE_TERMS

2. query_count bug fixed:
   - Now reads actor_input.get("queries") first, then "searchQueries"

3. 6 new trace events added to indiamart_provider.py:
   - indiamart_input_built
   - apify_actor_started
   - apify_actor_completed
   - apify_dataset_fetched
   - indiamart_adapter_completed
   - indiamart_zero_results_diagnostic

4. Backup actor support added:
   - APIFY_INDIAMART_BACKUP_ACTOR_ID env var
   - APIFY_INDIAMART_USE_BACKUP_ON_ZERO_RESULTS env var

5. Similar-seller filter added:
   - detect_similar_seller_lead() in services/qualification/similar_seller_filter.py
   - Filters CADD Centres, SOLIDWORKS resellers, AutoCAD training institutes
   - Does NOT filter CNC/fabrication/mold/manufacturing companies

6. Enriched metric fix:
   - leads_repository.py select now includes enrichment_status field
"""
