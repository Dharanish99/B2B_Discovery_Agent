# Source Evaluation: Apify Actors for Indian B2B Discovery

**Status:** `NOT VALIDATED — APIFY_TOKEN required for live testing`
**Phase:** 12 — Discovery & Enrichment V2

---

## 1. JustDial Actor

### Actor Details
| Field | Value |
|-------|-------|
| Actor ID | `tugelbay/justdial-leads-extractor` |
| Config key | `APIFY_JUSTDIAL_ACTOR_ID` |
| Platform | JustDial (justdial.com) |
| Use case | Local business discovery in India — clinics, agencies, shops, services |

### Expected Input Schema
```json
{
  "city": "Pune",
  "category": "dental clinics",
  "maxItems": 50,
  "includeDetails": false
}
```
> `includeDetails=true` triggers detail page fetches. Use only in deep search mode — significantly increases runtime.

### Known Output Field Variants
The following field name variants are handled by `JustDialActorAdapter.normalize_item()` via `get_first_present()`:

| Logical Field | Attempted Keys |
|---------------|----------------|
| Business Name | `name`, `businessName`, `business_name`, `companyName`, `title` |
| Phone | `phone`, `phoneNumber`, `mobile`, `contact`, `contactNumber`, `phones` |
| Email | `email`, `emails` |
| Website | `website`, `websiteUrl`, `urlWebsite` |
| Address | `address`, `fullAddress`, `completeAddress` |
| City | `city`, `location`, `locality`, `area` |
| Category | `category`, `categories`, `businessType`, `type` |
| Rating | `rating`, `ratings`, `starRating` |
| Reviews | `reviewCount`, `reviews`, `ratingCount` |
| Source URL | `url`, `listingUrl`, `justdialUrl`, `jdUrl`, `pageUrl` |
| Verified | `verified`, `isVerified` |
| External ID | `id`, `businessId`, `jdId` |

### Base Confidence: 70
| Adjustment | Delta |
|------------|-------|
| Has phone | +10 |
| Has website | +10 |
| Has email | +8 |
| Has address | +5 |
| Has rating | +5 |
| Is verified | +5 |
| Max cap | 95 |

### Validation Status
- ☐ Actor ID confirmed working with live token
- ☐ Input schema verified with Apify console
- ☐ Output field names verified with real actor run
- ☐ Phone normalization tested on real numbers

### Blocked in Tavily
> JustDial URLs (`justdial.com`) are in Tavily's `_BLOCKED_DOMAINS` list. This is correct.  
> Apify accesses JustDial via their own actor — not by fetching `justdial.com` URLs.

---

## 2. IndiaMART Actor

### Actor Details
| Field | Value |
|-------|-------|
| Actor ID | `thirdwatch/indiamart-supplier-scraper` |
| Config key | `APIFY_INDIAMART_ACTOR_ID` |
| Platform | IndiaMART (indiamart.com) |
| Use case | B2B suppliers, manufacturers, exporters, wholesalers, distributors |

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

### B2B-Specific Fields Stored in `normalized_payload`
- `gstNumber` — GST registration (strong India business trust signal)
- `price`, `minOrderQuantity` — pricing context
- `turnover`, `employeeCount`, `yearOfEstablishment` — company size signals
- `products` — product catalog list (up to N items)
- `product_or_service` — primary product/service name

### Base Confidence: 72
| Adjustment | Delta |
|------------|-------|
| Has phone | +10 |
| Has website | +10 |
| Has email | +8 |
| Has address | +5 |
| Has product/service | +10 |
| Has location | +5 |
| Has GST | +5 |
| Is verified | +5 |
| Max cap | 95 |

### Validation Status
- ☐ Actor ID confirmed working with live token
- ☐ Input schema verified with Apify console
- ☐ Output field names verified with real actor run
- ☐ GST field normalization tested

### Blocked in Tavily
> IndiaMART URLs (`indiamart.com`) are in Tavily's `_BLOCKED_DOMAINS` list. This is correct.  
> Apify accesses IndiaMART via their own actor — not by scraping `indiamart.com` URLs.

---

## 3. Planned Future Actors (Not Yet Implemented)

| Platform | Stub Class | Flag |
|----------|------------|------|
| Tracxn | `StartupSourceStubAdapter` | `STARTUP_SOURCES_ENABLED` |
| Startup India (DPIIT) | `StartupSourceStubAdapter` | `STARTUP_SOURCES_ENABLED` |
| Reddit / Quora signals | `ForumSignalStubAdapter` | `FORUM_SIGNALS_ENABLED` |

---

## 4. Adding a New Apify Actor

1. Find the actor on [apify.com/store](https://apify.com/store)
2. Create `backend/services/discovery/adapters/yourplatform_actor_adapter.py`
3. Subclass `ApifyActorAdapter`, implement `actor_id`, `source_type`, `source_platform`, `build_input()`, `normalize_item()`
4. Add a new `source_type` constant to `normalization/source_type.py`
5. Add new `APIFY_YOURPLATFORM_ACTOR_ID` and `APIFY_YOURPLATFORM_ENABLED` settings
6. Register in `provider_registry.py:build_default_registry()`
7. Update source router rules if needed
8. Add sample input/output to `docs/source_samples/`
9. Add tests
