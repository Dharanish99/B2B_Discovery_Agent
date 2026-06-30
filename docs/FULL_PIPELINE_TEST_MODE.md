# Full Pipeline Test Mode — Developer Guide

> **Phase 23** | B2B Lead Discovery Engine

---

## Overview

Full Pipeline Test Mode is a **developer-only** feature that forces every enabled and configured discovery provider to run for a single search. It is designed for:

- Testing the entire discovery pipeline end-to-end with all providers active
- Verifying provider configuration (API keys, feature flags)
- Debugging source routing behavior
- Checking that Forum Intelligence, Startup sources, and Apify integrations work together

**Production behavior is unchanged.** The Dynamic Source Router continues to work exactly as before for all `normal` and `deep` searches.

---

## How It Works

```
Normal Search:
  frontend → POST /searches (search_mode=normal)
  → Source Router: dynamic classification → selects 1-3 providers based on profile
  → pipeline runs with selected providers

Full Pipeline Test:
  frontend → POST /searches (search_mode=full_pipeline_test, provider_mode=all_enabled)
  → Source Router: skips classification → selects ALL enabled/configured providers
  → pipeline runs with every provider
  → skipped providers recorded with exact reason in Backend Trace
```

---

## Setup

### 1. Run the DB Migration

Run this once in your Supabase SQL Editor:

```sql
ALTER TABLE searches
  ADD COLUMN IF NOT EXISTS provider_mode text DEFAULT 'auto';
```

Or use the migration file:
```
database/migrations/023_provider_mode_column.sql
```

### 2. Backend Configuration

In `backend/.env` (or `backend/.env.local`), set:

```env
# Master gate — NEVER true in production
ALLOW_FULL_PIPELINE_TEST_MODE=true

# Optional: also allow provider_mode=all_enabled without full_pipeline_test
ALLOW_PROVIDER_OVERRIDE=true

# Per-provider lead cap (prevents runaway API costs)
FULL_PIPELINE_TEST_MAX_LEADS_PER_PROVIDER=25

# Whether to run Forum Intelligence in test mode
FULL_PIPELINE_TEST_ALLOW_FORUM_SIGNALS=true

# Whether to include Startup sources in test mode
FULL_PIPELINE_TEST_ALLOW_STARTUP_SOURCES=true

# If true, rejects test mode requests when DEBUG=false (production guard)
FULL_PIPELINE_TEST_REQUIRE_DEBUG=true
```

### 3. Frontend Configuration

In `frontend/.env.local`:

```env
NEXT_PUBLIC_ENABLE_FULL_PIPELINE_TEST_MODE=true
```

This shows the "Full Pipeline Test" button on the profile preview page.

---

## Using It

1. Navigate to any Business Profile → **Profile Preview** page
2. In the **Search Mode** section, select **Full Pipeline Test** (amber Dev Only button)
3. A warning banner confirms test mode is active
4. Click **Start lead discovery →**
5. The backend validates `ALLOW_FULL_PIPELINE_TEST_MODE=true` before accepting the request
6. All enabled/configured providers run
7. After completion, check the **Backend Trace** panel to see:
   - Which providers were selected
   - Which providers were skipped and why
   - The full capability snapshot at time of selection

---

## Pre-flight: Provider Capabilities Endpoint

Before running a test, check which providers will run:

```bash
GET /api/v1/discovery/provider-capabilities
Authorization: Bearer <jwt>
```

Response:
```json
{
  "providers": [
    {
      "source": "google_places",
      "registered": true,
      "enabled": true,
      "configured": true,
      "can_run": true,
      "skip_reason": null
    },
    {
      "source": "apify_justdial",
      "registered": true,
      "enabled": false,
      "configured": false,
      "can_run": false,
      "skip_reason": "APIFY_ENABLED=false"
    }
  ],
  "full_pipeline_test_allowed": true,
  "provider_override_allowed": true,
  "providers_can_run": ["google_places", "tavily"],
  "providers_skipped": ["apify_justdial", "apify_indiamart", "tracxn", ...]
}
```

---

## Test Profile: DesignForge CAD Solutions

For consistent test results, create this profile:

```
Business Name:     DesignForge CAD Solutions
Business Type:     B2B SaaS
Services:          CAD automation software, Product engineering tools
Target Industries: Manufacturing, Automotive, Aerospace
Target Location:   Chennai, India
Keywords:          cad manufacturer, engineering software, product design tools
```

This profile exercises:
- Google Places (local engineering firms)
- Tavily (web search for software + manufacturing)
- IndiaMART (B2B suppliers in manufacturing)
- JustDial (local engineering companies)
- Startup sources (SaaS + engineering tools)
- Forum Intelligence (engineering pain points)

**Expected result:** 20-40 qualified leads across multiple sources, with detailed trace showing all 7 providers attempted.

---

## Safety Guarantees

| Guarantee | How enforced |
|---|---|
| Not enabled in production | `ALLOW_FULL_PIPELINE_TEST_MODE=false` by default. `FULL_PIPELINE_TEST_REQUIRE_DEBUG=true` rejects requests when `DEBUG=false` |
| Normal routing unchanged | `select_all_enabled_sources()` only called when `provider_mode=all_enabled` explicitly set |
| Forum signals not in qualified leads | Forum Intelligence writes to `forum_signals` table only |
| Per-provider cost cap | `FULL_PIPELINE_TEST_MAX_LEADS_PER_PROVIDER=25` caps each provider's lead count |
| Provider failures are non-fatal | Each provider runs in isolation; one failure does not abort others |
| Visibility into skipped sources | Every skipped provider recorded with a human-readable `skip_reason` in `source_router_decision` JSON |

---

## API Reference

### POST /api/v1/searches

```json
{
  "business_profile_id": "uuid",
  "search_mode": "full_pipeline_test",
  "provider_mode": "all_enabled",
  "desired_lead_count": 25
}
```

Returns `HTTP 403` if:
- `ALLOW_FULL_PIPELINE_TEST_MODE=false` (backend gate closed)
- `FULL_PIPELINE_TEST_REQUIRE_DEBUG=true` and `DEBUG=false` (production guard)

---

## Troubleshooting

| Error | Cause | Fix |
|---|---|---|
| `HTTP 403: Full Pipeline Test Mode is disabled` | `ALLOW_FULL_PIPELINE_TEST_MODE=false` | Set to `true` in backend `.env` |
| `HTTP 403: not allowed in non-debug environments` | `FULL_PIPELINE_TEST_REQUIRE_DEBUG=true` and `DEBUG=false` | Set `DEBUG=true` or `FULL_PIPELINE_TEST_REQUIRE_DEBUG=false` |
| "Full Pipeline Test" button not visible | `NEXT_PUBLIC_ENABLE_FULL_PIPELINE_TEST_MODE=false` | Set to `true` in `frontend/.env.local` |
| All Apify providers skipped | `APIFY_ENABLED=false` or `APIFY_TOKEN` missing | Set both in backend `.env` |
| Startup sources skipped | `STARTUP_SOURCES_ENABLED=false` | Enable in backend `.env` |
| Forum signals skipped | `FORUM_SIGNALS_ENABLED=false` | Enable in backend `.env` |

---

## Implementation Notes

- **Phase 23** added `provider_mode` column to the `searches` table (text, default `'auto'`)
- `SourceRouter.select_all_enabled_sources()` is the new routing path for `all_enabled` mode
- `provider_capability.get_provider_capability_snapshot()` returns live capability status without calling external APIs
- All Phase 23 code is backwards-compatible: existing searches with `provider_mode=NULL` default to `'auto'`
