# Database Schema Documentation

> **Source of Truth:** SQL migration files in `database/migrations/`  
> **Database:** Supabase (PostgreSQL 15+)  
> **Last Updated:** Phase 2

---

## Overview

The B2B Lead Intelligence Platform uses a **single Supabase PostgreSQL database**. All tables follow these conventions:

| Convention | Value |
|-----------|-------|
| Primary Keys | `UUID DEFAULT gen_random_uuid()` |
| Timestamps | `TIMESTAMPTZ DEFAULT NOW()` |
| Soft Deletes | Not used — hard deletes with CASCADE |
| Enums | PostgreSQL native enum types |
| JSON Fields | `JSONB` (binary JSON, indexed) |

---

## Entity Relationship Diagram

```
auth.users (Supabase managed)
     │
     │ user_id (no FK — RLS enforced)
     ▼
business_profiles
     │
     │ business_profile_id
     │ ON DELETE CASCADE
     ▼
searches
     │
     ├─── raw_leads (search_id, CASCADE)
     │         │
     │         │ raw_lead_id
     │         │ ON DELETE SET NULL
     │         ▼
     ├─── qualified_leads (search_id, CASCADE)
     │
     └─── export_records (search_id, CASCADE)
```

**Cascade rules:**
- Delete a `business_profile` → deletes all its `searches` (and transitively, all leads/exports)
- Delete a `search` → deletes all its `raw_leads`, `qualified_leads`, `export_records`
- Delete a `raw_lead` → sets `qualified_leads.raw_lead_id = NULL` (preserves qualified output)

---

## Tables

### `business_profiles`

Stores AI-generated business profiles. Each profile defines who the user is looking for (their ideal client).

| Column | Type | Nullable | Default | Description |
|--------|------|----------|---------|-------------|
| `id` | UUID | NO | `gen_random_uuid()` | Primary key |
| `user_id` | UUID | NO | — | Supabase Auth user ID |
| `business_name` | TEXT | NO | — | User's business name |
| `business_description` | TEXT | YES | — | Free-text description |
| `services` | TEXT[] | YES | — | Array of services offered |
| `target_client_types` | TEXT[] | YES | — | Types of clients sought |
| `target_industries` | TEXT[] | YES | — | Target industry sectors |
| `target_location` | TEXT | NO | — | Geographic target area |
| `suggested_keywords` | TEXT[] | YES | — | AI-generated search keywords |
| `excluded_keywords` | TEXT[] | YES | — | Keywords to avoid |
| `ai_profile_json` | JSONB | YES | — | Full structured AI profile output |
| `ideal_client_summary` | TEXT | YES | — | Human-readable ideal client description |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` | Row creation time |
| `updated_at` | TIMESTAMPTZ | NO | `NOW()` | Last modification time |

**Indexes:**
- `idx_business_profiles_user_id` on `(user_id)`

---

### `searches`

Represents a single lead discovery run. Tracks lifecycle from creation through completion or failure.

| Column | Type | Nullable | Default | Description |
|--------|------|----------|---------|-------------|
| `id` | UUID | NO | `gen_random_uuid()` | Primary key |
| `user_id` | UUID | NO | — | Owner (matches business_profile owner) |
| `business_profile_id` | UUID | NO | — | FK → `business_profiles(id) CASCADE` |
| `location` | TEXT | NO | — | Target search location |
| `target_industries` | TEXT[] | YES | — | Industry filter for this search |
| `status` | `search_status` | NO | `'queued'` | Lifecycle state |
| `progress_stage` | TEXT | YES | — | Current pipeline stage (human-readable) |
| `raw_leads_found` | INTEGER | NO | `0` | Running count of raw leads discovered |
| `qualified_leads` | INTEGER | NO | `0` | Count after AI filtering |
| `duplicates_removed` | INTEGER | NO | `0` | Count of duplicate leads removed |
| `export_file_link` | TEXT | YES | — | Link to generated export |
| `ai_report_summary` | TEXT | YES | — | AI-generated search summary |
| `failure_reason` | TEXT | YES | — | Error message if status = 'failed' |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` | Row creation time |
| `updated_at` | TIMESTAMPTZ | NO | `NOW()` | Last update time |

**Enum — `search_status`:**
```
'queued' → 'running' → 'completed'
                     → 'failed'
```

**Indexes:**
- `idx_searches_user_id` on `(user_id)`
- `idx_searches_business_profile_id` on `(business_profile_id)`
- `idx_searches_status` on `(status)`
- `idx_searches_created_at` on `(created_at DESC)`

---

### `raw_leads`

All businesses discovered during a search, before AI qualification. Every row must have a `source_url` for traceability.

| Column | Type | Nullable | Default | Description |
|--------|------|----------|---------|-------------|
| `id` | UUID | NO | `gen_random_uuid()` | Primary key |
| `search_id` | UUID | NO | — | FK → `searches(id) CASCADE` |
| `business_name` | TEXT | NO | — | Name of the discovered business |
| `category` | TEXT | YES | — | Business category from source |
| `location` | TEXT | YES | — | City/area |
| `address` | TEXT | YES | — | Full street address |
| `website` | TEXT | YES | — | Business website URL |
| `phone` | TEXT | YES | — | Contact phone number |
| `email` | TEXT | YES | — | Contact email |
| `source_url` | TEXT | **NO** | — | **Required.** Original URL of this lead |
| `source_type` | TEXT | **NO** | — | Source: `google_places`, `tavily`, `directory`, `website` |
| `search_query_used` | TEXT | YES | — | The exact query that surfaced this lead |
| `description` | TEXT | YES | — | Business description from source |
| `confidence_level` | TEXT | YES | `'low'` | Initial quality: `high`, `medium`, `low` |
| `raw_data_json` | JSONB | YES | — | Original unmodified API/scrape response |
| `date_found` | TIMESTAMPTZ | NO | `NOW()` | When discovered |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` | Row insertion time |

**Constraints:**
- `source_url NOT NULL` — every lead must be traceable to a source
- `confidence_level CHECK IN ('high', 'medium', 'low')`

**Indexes:**
- `idx_raw_leads_search_id` on `(search_id)`
- `idx_raw_leads_source_type` on `(source_type)`
- `idx_raw_leads_date_found` on `(date_found DESC)`

---

### `qualified_leads`

AI-scored leads after the qualification pipeline. These are the actionable output shown to users in the results dashboard.

| Column | Type | Nullable | Default | Description |
|--------|------|----------|---------|-------------|
| `id` | UUID | NO | `gen_random_uuid()` | Primary key |
| `search_id` | UUID | NO | — | FK → `searches(id) CASCADE` |
| `raw_lead_id` | UUID | YES | — | FK → `raw_leads(id) SET NULL` |
| `business_name` | TEXT | NO | — | Business name (carried from raw lead) |
| `category` | TEXT | YES | — | Business category |
| `description` | TEXT | YES | — | Enriched description |
| `location` | TEXT | YES | — | City/area |
| `address` | TEXT | YES | — | Full address |
| `website` | TEXT | YES | — | Website URL |
| `phone` | TEXT | YES | — | Phone |
| `email` | TEXT | YES | — | Email |
| `source_url` | TEXT | **NO** | — | **Required.** Carried from raw lead |
| `source_type` | TEXT | YES | — | Carried from raw lead |
| `fit_score` | INTEGER | YES | — | AI fit score 0–100 |
| `label` | TEXT | YES | — | `hot`, `warm`, `low_priority`, `not_relevant` |
| `match_reason` | TEXT | YES | — | AI explanation for the score |
| `suggested_action` | TEXT | YES | — | Recommended next step |
| `confidence_level` | TEXT | YES | `'medium'` | `high`, `medium`, `low` |
| `duplicate_group_id` | UUID | YES | — | Groups duplicate leads |
| `is_canonical` | BOOLEAN | NO | `TRUE` | Best record in duplicate group |
| `rank` | INTEGER | YES | — | Display order (lower = higher priority) |
| `date_found` | TIMESTAMPTZ | YES | — | Carried from raw lead |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` | Row insertion time |

**Constraints:**
- `fit_score CHECK (fit_score >= 0 AND fit_score <= 100)`
- `label CHECK IN ('hot', 'warm', 'low_priority', 'not_relevant')`
- `confidence_level CHECK IN ('high', 'medium', 'low')`

**Indexes:**
- `idx_qualified_leads_search_id` on `(search_id)`
- `idx_qualified_leads_fit_score` on `(fit_score DESC NULLS LAST)`
- `idx_qualified_leads_label` on `(label)`
- `idx_qualified_leads_duplicate_group` on `(duplicate_group_id)` WHERE NOT NULL
- `idx_qualified_leads_canonical` on `(search_id, is_canonical)` WHERE `is_canonical = TRUE`

---

### `export_records`

Tracks file export requests. Actual files stored in Supabase Storage; this table holds metadata and status.

| Column | Type | Nullable | Default | Description |
|--------|------|----------|---------|-------------|
| `id` | UUID | NO | `gen_random_uuid()` | Primary key |
| `search_id` | UUID | NO | — | FK → `searches(id) CASCADE` |
| `user_id` | UUID | NO | — | Owner (denormalized for RLS efficiency) |
| `file_type` | `export_file_type` | NO | — | `csv` or `xlsx` |
| `storage_path` | TEXT | YES | — | Supabase Storage object path |
| `download_url` | TEXT | YES | — | Signed download URL |
| `status` | `export_status` | NO | `'pending'` | Lifecycle state |
| `generated_at` | TIMESTAMPTZ | YES | — | When file was generated |
| `failure_reason` | TEXT | YES | — | Error details if status = 'failed' |
| `created_at` | TIMESTAMPTZ | NO | `NOW()` | Row creation time |

**Enum — `export_status`:** `pending` → `generating` → `ready` / `failed`

**Enum — `export_file_type`:** `csv`, `xlsx`

**Indexes:**
- `idx_export_records_search_id` on `(search_id)`
- `idx_export_records_user_id` on `(user_id)`
- `idx_export_records_status` on `(status)` WHERE status IN `('pending', 'generating')`

---

## Row Level Security (RLS)

All 5 tables have RLS enabled. The following policies are active:

| Table | Policy Name | Rule |
|-------|------------|------|
| `business_profiles` | Users can manage own business profiles | `auth.uid() = user_id` |
| `searches` | Users can manage own searches | `auth.uid() = user_id` |
| `raw_leads` | Users can access raw leads from own searches | `search_id IN (SELECT id FROM searches WHERE user_id = auth.uid())` |
| `qualified_leads` | Users can access qualified leads from own searches | `search_id IN (SELECT id FROM searches WHERE user_id = auth.uid())` |
| `export_records` | Users can manage own export records | `auth.uid() = user_id` |

### Service Role Key — RLS Bypass

> ⚠️ **The backend uses `SUPABASE_SERVICE_ROLE_KEY`, which bypasses ALL RLS policies.**

This is intentional and required for background worker operations:

| Operation | Why Service Role is Needed |
|-----------|---------------------------|
| Worker inserting `raw_leads` | Inserting on behalf of a user (no auth session) |
| Worker inserting `qualified_leads` | Post-processing without user session |
| Worker updating `searches.status` | Lifecycle management across users |
| Worker updating progress counters | High-frequency updates during search pipeline |

**Frontend:** Uses `NEXT_PUBLIC_SUPABASE_ANON_KEY` — subject to all RLS policies. Users see only their own data.

**NEVER expose `SUPABASE_SERVICE_ROLE_KEY` to the browser or frontend code.**

---

## Migration Files

| File | Migration | Tables/Changes |
|------|-----------|----------------|
| [001_create_business_profiles.sql](./migrations/001_create_business_profiles.sql) | DB-002 | Creates `business_profiles` |
| [002_create_searches.sql](./migrations/002_create_searches.sql) | DB-003 | Creates `search_status` enum + `searches` |
| [003_create_raw_leads.sql](./migrations/003_create_raw_leads.sql) | DB-004 | Creates `raw_leads` |
| [004_create_qualified_leads.sql](./migrations/004_create_qualified_leads.sql) | DB-005 | Creates `qualified_leads` |
| [005_create_export_records.sql](./migrations/005_create_export_records.sql) | DB-006 | Creates `export_status`, `export_file_type` enums + `export_records` |
| [006_enable_rls_policies.sql](./migrations/006_enable_rls_policies.sql) | DB-007 | Enables RLS + creates all 5 access policies |

### Applying Migrations

**Recommended: Supabase SQL Editor**
1. Open [Supabase Dashboard](https://app.supabase.com) → Your Project → SQL Editor
2. Open each migration file and paste its contents
3. Click **Run** for each file (in order: 001 → 006)

**Alternative: Migration Runner**
```bash
cd backend
.venv\Scripts\Activate.ps1
cd ..
python database/run_migrations.py
```

> Note: The runner requires an `exec_sql` RPC function in your Supabase project. If not available, use the SQL Editor method above.

---

## Extension Requirements

| Extension | Required | Notes |
|-----------|----------|-------|
| `pgcrypto` | Recommended | Enables `gen_random_uuid()` on older instances. PostgreSQL 14+ has it built-in. |

To enable manually if needed:
```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;
```

---

## Data Flow

```
User Creates Business Profile
        │
        ▼
User Triggers Search (status: queued)
        │
        ▼ [RQ Worker picks up job]
Discover Raw Leads → INSERT into raw_leads
        │
        ▼ [AI pipeline runs]
Score & Filter → INSERT into qualified_leads
        │
        ▼ [Search complete]
Update search status → completed
        │
        ▼ [User exports]
Generate file → INSERT into export_records (pending → ready)
```
