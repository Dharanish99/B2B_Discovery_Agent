# Dynamic Pipeline Test Profiles

Use these profiles after applying `database/migrations/019_dynamic_pipeline_controls.sql`.

## Profile A - Local Service Search

Business: GrowthPulse Digital

Services: website redesign, SEO, Google Business Profile optimization, WhatsApp automation

Target: dental clinics, skin clinics, diagnostic labs

Location: Coimbatore

Expected:
- `search_type=local_service_business`
- Normal: Google Places, Tavily, JustDial if available
- Skip: IndiaMART, Tracxn, Startup India
- Deep: same core sources plus stronger validation/context when `DEEP_SEARCH_ENABLED=true`

## Profile B - B2B Supplier Search

Business: B2B Growth Systems

Services: B2B lead generation, website development, ERP landing pages

Target: packaging suppliers, corrugated box manufacturers, industrial vendors

Location: Chennai

Expected:
- `search_type=b2b_supplier_or_manufacturer`
- Normal: Google Places, Tavily, IndiaMART if available
- Skip: JustDial unless local supplier/dealer/distributor terms exist
- Skip: Tracxn by default

## Profile C - Startup Search

Business: AI Product Consulting Studio

Services: AI automation, MVP development, SaaS product engineering

Target: AI startups, SaaS startups, fintech startups

Location: Bengaluru

Expected:
- `search_type=startup_discovery`
- Normal: Tavily, Tracxn/Startup India if configured
- Skip: JustDial by default
- Skip: IndiaMART unless manufacturing/supplier startup terms exist
- Deep: adds validation/context depth without running local/supplier directories by default

## Profile D - Market Signal Search

Business: Clinic Automation SaaS

Services: appointment booking, CRM, WhatsApp reminders

Target: clinics asking for automation tools

Location: India

Expected:
- `search_type=market_signal_discovery`
- Normal: forum signals if enabled, Tavily forum fallback if configured
- Deep: more context/validation, still no forum posts inserted as qualified leads
- Do not create forum posts as leads

## Manual Checks

- Normal is selected by default on the profile preview page.
- Deep sends `search_mode=deep`.
- Progress page shows mode, detected type, selected sources, and skipped source reasons.
- Results page shows the same selected pipeline summary.
- Disabled providers appear in skipped sources and do not crash the search.
- Old searches without Phase 20 fields render as Normal Search with empty source metadata.
