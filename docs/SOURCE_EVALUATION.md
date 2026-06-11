# Source Evaluation: Apify Actors for Indian B2B Discovery

**Phase 12 Foundation · Phase 13 JustDial Hardening**

---

## JustDial via Apify

### Overview
| Field | Value |
|-------|-------|
| **Purpose** | Local business lead discovery in India (clinics, restaurants, salons, agencies, etc.) |
| **Primary Actor ID** | `tugelbay/justdial-leads-extractor` |
| **Backup Actor IDs** | `thirdwatch/justdial-business-scraper`, `codingfrontend/justdial-business-lead-extractor` |
| **Config Key** | `APIFY_JUSTDIAL_ACTOR_ID` |
| **Feature Flag** | `APIFY_JUSTDIAL_ENABLED` |
| **Status** | ⚠️ Not validated with live APIFY_TOKEN — schema unconfirmed |

> [!IMPORTANT]
> Actor ID is never hardcoded in business logic. Read from `APIFY_JUSTDIAL_ACTOR_ID` in `.env`.

> [!WARNING]
> Backup actor IDs are documented here for manual failover only. They are **not** automatically tried.

### Supported Search Types
| Search Type | JustDial Selected? |
|-------------|-------------------|
| `local_service_business` | ✅ Primary source |
| `mixed` | ✅ Primary source |
| `b2b_supplier_or_manufacturer` | 🟡 Secondary only if local supplier/retailer/dealer signals present |
| `startup_discovery` | ❌ Skipped |
| `market_signal_discovery` | ❌ Skipped |

### Configurable Input Modes
Controlled by `APIFY_JUSTDIAL_INPUT_MODE` (default: `category_city`).

**Mode 1: `category_city`** (default — most actor-compatible)
```json
{
  "city": "Coimbatore",
  "category": "dental clinics",
  "maxItems": 50,
  "includeDetails": false
}
```

**Mode 2: `search_queries`**
```json
{
  "searchQueries": [
    "dental clinics in Coimbatore",
    "skin clinics in Coimbatore"
  ],
  "maxItems": 50,
  "includeDetails": false
}
```

**Mode 3: `start_urls`**
```json
{
  "startUrls": [
    { "url": "https://www.justdial.com/Coimbatore/Dental-Clinics" }
  ],
  "maxItems": 50
}
```

> Note: `start_urls` mode requires `target_location` to be set. Falls back to `category_city` if location missing.

### Output Field Mapping to RawLeadNormalized
The adapter uses `get_first_present()` — tries each key in order, uses first non-empty value.

| Logical Field | Attempted Keys (in order) |
|---------------|--------------------------|
| `business_name` | `name`, `businessName`, `business_name`, `companyName`, `title`, `storeName`, `listingName` |
| `category` | `category`, `categories`, `businessType`, `type`, `subCategory`, `tags` |
| `address` | `address`, `fullAddress`, `completeAddress`, `formattedAddress` |
| `location` | `city`, `location`, `locality`, `area`, `region` |
| `phone` | `phone`, `phoneNumber`, `mobile`, `contact`, `contactNumber`, `mobileNumber`, `phones[]`, `phoneNumbers[]` |
| `email` | `email`, `emailAddress`, `emails[]` |
| `website` | `website`, `websiteUrl`, `urlWebsite`, `officialWebsite` |
| `source_url` | `url`, `listingUrl`, `justdialUrl`, `jdUrl`, `pageUrl`, `profileUrl` |
| `rating` | `rating`, `ratings`, `starRating`, `averageRating` |
| `review_count` | `reviewCount`, `reviews`, `ratingCount`, `numberOfReviews` |
| `verified` | `verified`, `isVerified`, `jdVerified`, `claimed` |
| `working_hours` | `workingHours`, `hours`, `timings` |
| `external_id` | `id`, `businessId`, `jdId`, `listingId` |
| `photos_count` | `photos[]`, `imageUrls[]`, `images[]` (count only) |

### Source Confidence Scoring (JustDial base: 70)
| Signal | Delta |
|--------|-------|
| Base score | +70 |
| Has phone | +10 |
| Has website | +10 |
| Has email | +8 |
| Has address | +8 |
| Has rating | +5 |
| Is verified | +5 |
| Has working hours | +5 |
| Has review count | +5 |
| Name-only (no contact/address/website) | -10 |
| Found in 2 sources | +5 |
| Found in 3+ sources | +10 |
| Same phone across sources | +10 |
| Same website domain across sources | +10 |
| Conflicting phone | -15 |
| Conflicting website | -15 |
| Conflicting location | -10 |
| **Max cap** | 100 |

> `source_confidence` is data trust (completeness, cross-source verification).
> `fit_score` is business relevance. These are always separate — never combined.

### Known Missing/Optional Fields
- `working_hours` — not present in all listings. Preserved if found.
- `email` — rare in JustDial listings. Don't assume presence.
- `website` — sometimes absent for small local businesses.
- `photos` — count only stored, no URLs in normalized lead.

### Known Failure Modes
| Failure | Behavior |
|---------|----------|
| `APIFY_TOKEN` missing | Provider disabled, search continues |
| Actor timeout | `ProviderRunResult(success=False)`, search continues |
| Actor returns 0 items | `success=True`, `raw_count=0`, search continues |
| Actor rejects input | Error returned, search continues. Update input mode config. |
| SDK not installed | `ProviderRunResult(success=False, errors=["apify-client not installed"])` |
| Item missing `business_name` | Item rejected (logged at DEBUG), normalization continues |
| Invalid rating string | `rating=None`, no exception |

### Detail Mode
`APIFY_JUSTDIAL_DETAIL_MODE=true` triggers `includeDetails: true` in actor input (only for deep search).

> ⚠️ Detail mode fetches individual listing pages — significantly slower and more expensive.
> Default: `false`. Only enable for deep search on top leads.

### Cost / Rate Notes
- Apify charges per compute unit. `maxItems=50` with `includeDetails=false` is cheap.
- Recommended: start with `maxItems=10` during initial validation.
- Actor run timeout: 180 seconds (configurable via `APIFY_JUSTDIAL_TIMEOUT_SECONDS`).

### Validation Status
| Check | Status |
|-------|--------|
| Actor ID confirmed working | ☐ NOT validated — APIFY_TOKEN missing |
| Input schema verified | ☐ NOT validated |
| Output field names verified | ☐ NOT validated |
| Phone normalization tested on real numbers | ☐ NOT validated |
| Probe script run with live token | ☐ NOT run |

**To validate**: Set `APIFY_TOKEN` in `.env` and run:
```bash
cd backend
python scripts/probe_justdial_actor.py
```

### Date Validated
Not yet validated.

### Decision
JustDial integration is **enabled behind feature flags**. Activate when APIFY_TOKEN is available:
```env
DISCOVERY_V2_ENABLED=true
APIFY_ENABLED=true
APIFY_TOKEN=your_token_here
APIFY_JUSTDIAL_ENABLED=true
```

---

## IndiaMART via Apify

### Actor Details
| Field | Value |
|-------|-------|
| Actor ID | `thirdwatch/indiamart-supplier-scraper` |
| Config key | `APIFY_INDIAMART_ACTOR_ID` |
| Platform | IndiaMART (indiamart.com) |
| Use case | B2B suppliers, manufacturers, exporters, wholesalers, distributors |
| Status | ⚠️ Foundation only (Phase 12) — not production-ready |

### Expected Input Schema
```json
{
  "query": "steel pipe manufacturer",
  "city": "Rajkot",
  "maxItems": 50
}
```

### Known Output Field Variants
| Logical Field | Attempted Keys |
|---------------|----------------|
| Company Name | `company`, `companyName`, `supplierName`, `sellerName`, `businessName`, `name` |
| Product | `productName`, `product`, `title`, `itemName`, `service` |
| Products List | `products`, `productList`, `catalog`, `items` |
| Category | `category`, `productCategory`, `industry` |
| City | `city`, `location`, `supplierLocation` |
| Address | `address`, `supplierAddress` |
| Phone | `phone`, `mobile`, `contact`, `contactNumber`, `phoneNumber` |
| Email | `email`, `emails` |
| Website | `website`, `companyWebsite` |
| Source URL | `url`, `productUrl`, `supplierUrl`, `profileUrl`, `indiamartUrl` |
| Verified | `verified`, `isVerified`, `trustSeal`, `gstVerified` |
| GST Number | `gstNumber`, `gst` |
| External ID | `id`, `supplierId`, `glId` |

### Base Confidence: 72 (Phase 12 foundation)
IndiaMART production hardening is deferred to a future phase.

---

## Blocked Domains in Tavily
These domains are blocked from Tavily web search (they are accessed via Apify actors, not Tavily):
- `justdial.com` — accessed via JustDial Apify actor
- `indiamart.com` — accessed via IndiaMART Apify actor

---

## Planned Future Actors (Not Yet Implemented)

| Platform | Stub Class | Flag |
|----------|------------|------|
| Tracxn | `StartupSourceStubAdapter` | `STARTUP_SOURCES_ENABLED` |
| Startup India (DPIIT) | `StartupSourceStubAdapter` | `STARTUP_SOURCES_ENABLED` |
| Reddit / Quora signals | `ForumSignalStubAdapter` | `FORUM_SIGNALS_ENABLED` |

---

## Adding a New Apify Actor

1. Find the actor on [apify.com/store](https://apify.com/store)
2. Create `backend/services/discovery/adapters/yourplatform_actor_adapter.py`
3. Subclass `ApifyActorAdapter`, implement `actor_id`, `source_type`, `source_platform`, `build_input()`, `normalize_item()`
4. Add a new `source_type` constant to `normalization/source_type.py`
5. Add `APIFY_YOURPLATFORM_ACTOR_ID` and `APIFY_YOURPLATFORM_ENABLED` settings
6. Register in `provider_registry.py:build_default_registry()`
7. Update source router rules if needed
8. Add sample input/output to `docs/source_samples/`
9. Add tests
10. Update this document
