# Startup Source Evaluation — Phase 17

This document evaluates the three startup-specific data sources added in Phase 17,
their current status, configuration requirements, limitations, and operational decisions.

---

## 1. Tracxn Official API

### Status
**Skeleton implemented** — API contract not yet confirmed.

### What it does
Provides structured startup data: sector, funding stage, investors, founders, website,
founded year, employee range. High data quality (base_confidence = 82).

### Config required
```env
STARTUP_SOURCES_ENABLED=true
TRACXN_ENABLED=true
TRACXN_API_KEY=your_key_here         # Never commit
TRACXN_API_BASE_URL=https://tracxn.com/api/v2   # Confirm from official docs
```

### Limitations
- **Official API contract is NOT confirmed** as of Phase 17 implementation.
- The correct endpoint path, auth scheme (Bearer/X-API-Key/OAuth), and request schema
  must be verified from official Tracxn documentation before enabling.
- The `TracxnProvider.discover()` method returns `success=False` with a clear error
  until the `TODO` block in `tracxn_provider.py` is implemented.

### Decision
Safe to deploy. Returns `success=False` cleanly until fully configured.
Enable only after official API access is obtained.

### How to enable
1. Obtain Tracxn API key and endpoint documentation.
2. Set `TRACXN_ENABLED=true`, `TRACXN_API_KEY`, `TRACXN_API_BASE_URL`.
3. Implement the API call in `tracxn_provider.py` (see the `TODO:` block).
4. Run `probe_tracxn_source.py` to validate.

---

## 2. Startup India

### Status
**Fully implemented** — three modes available.

### Modes

| Mode | Leads created | Config required |
|---|---|---|
| `validation_only` (default) | 0 (expected) | None |
| `dataset_file` | Yes, if file has company rows | `STARTUP_INDIA_DATASET_PATH` |
| `api` | Skeleton — not live | `STARTUP_INDIA_API_BASE_URL` |

### Config required (dataset_file mode)
```env
STARTUP_SOURCES_ENABLED=true
STARTUP_INDIA_ENABLED=true
STARTUP_INDIA_SOURCE_MODE=dataset_file
STARTUP_INDIA_DATASET_PATH=/absolute/path/to/companies.csv
```

### Data format supported
- **CSV**: Must have a column named `startup_name`, `company_name`, `companyName`, or `name`
  for company-level rows. Aggregate-only datasets (state/sector totals) produce 0 leads.
- **JSON**: Supports array format `[{...}, ...]` and object-with-items format
  `{"data": [...], ...}`.

### Limitations
- No public Startup India API is confirmed as of Phase 17.
- Do NOT use the `api` mode without an official, publicly documented endpoint.
- Do NOT reverse-engineer private portal APIs.
- Datasets with only aggregate data (total counts per state/sector) produce 0 leads.
  This is correct behavior, not an error.
- DPIIT recognition is only set to `True` when a recognition number or explicit
  `dpiitRecognized=True` flag is present in the data.

### Decision
Safe for production. `validation_only` mode works immediately with no config.
`dataset_file` mode is the recommended path for creating startup leads from Startup India.

### Where to get the dataset
- Startup India portal: https://www.startupindia.gov.in/
- Open government datasets: https://data.gov.in/
- Look for company-level exports with startup names and recognition status.

---

## 3. Apify Tracxn Actor (Experimental)

### Status
**Experimental** — disabled by default. Not the primary startup source.

### Actor ID
`fresh_cliff/tracxn-scraper-api`

### Config required
```env
STARTUP_SOURCES_ENABLED=true
APIFY_ENABLED=true
APIFY_TOKEN=your_token_here           # Existing Apify token
APIFY_TRACXN_ENABLED=true
APIFY_TRACXN_MAX_ITEMS=25
```

### Limitations
- **EXPERIMENTAL**: This is an unofficial community scraper. Schema may change without notice.
- base_confidence = 60 (lower than official Tracxn API at 82).
- Actor availability depends on the community author maintaining it.
- Prefer official Tracxn API access when available.
- Logs `EXPERIMENTAL_WARNING` on every run.

### Decision
Use only as last-resort fallback when official Tracxn access is unavailable.
Validate actor output using `probe_apify_tracxn_actor.py` before enabling in production.

---

## 4. Tavily Startup Fallback

### Status
**Active** — always runs as primary source for `startup_discovery` searches.

### How it works
When `STARTUP_SOURCES_ENABLED=false` OR when all startup-specific sources are disabled/
misconfigured, Tavily continues to return startup-related results for startup queries.

The `StartupQueryBuilder` generates startup-ecosystem-specific search terms
(e.g., "AI startups in Bengaluru") that are passed to the existing Tavily provider.

### Decision
No additional config required. Works out of the box.

---

## Startup Source Confidence

`startup_source_confidence` (0-100) is a data trustworthiness score, separate from `fit_score`.

| Source | Base Score |
|---|---|
| Tracxn Official | 82 |
| Startup India | 75 |
| Website Scrape | 65 |
| Apify Tracxn | 60 |
| Google Places | 55 |
| Tavily | 50 |
| Unknown | 30 |

Adjustments: +10 for website, +10 for 2+ sources, +8 for sector, +8 for DPIIT, etc.
Capped 0–100. Never replaces or modifies `fit_score`.

---

## Cross-Source Matching for Startups

New startup-specific match signals added in Phase 17:

| Signal | Strength | Description |
|---|---|---|
| Same CIN | Very Strong | Company Identification Number match |
| Same DPIIT number | Very Strong | DPIIT recognition number match |
| Same website domain | Strong | Domain consistent across sources |
| Same phone | Strong | Phone number match |
| Name similarity ≥ 0.90 + same location | Probable | Name + city match |

Startup enrichment data is merged into the canonical lead during cross-source matching.
`dpiit_recognized=True` is sticky — once confirmed, it stays confirmed.

---

## Probe Scripts

```bash
# Check Tracxn config and document API gap
python backend/scripts/probe_tracxn_source.py

# Check Startup India config and inspect dataset file
python backend/scripts/probe_startup_india_source.py

# Check Apify Tracxn config and run probe with maxItems=3
python backend/scripts/probe_apify_tracxn_actor.py
```

---

## Database Migration

Run `database/migrations/017_startup_discovery_schema.sql` in Supabase SQL Editor
before enabling `STARTUP_SOURCES_ENABLED=true`.

This adds 12 nullable startup columns to `raw_leads` and `qualified_leads`.
Safe to run on existing data — all columns default to null.
