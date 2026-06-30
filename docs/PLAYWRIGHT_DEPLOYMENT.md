# PLAYWRIGHT_DEPLOYMENT.md
# Playwright Browser Fetcher V2 — Deployment Guide

Phase 16 adds Playwright as a fallback browser fetcher for JS-rendered business websites.
**Playwright is disabled by default.** Static HTTP fetch remains the primary path.

---

## Table of Contents

1. [Overview](#overview)
2. [How It Works](#how-it-works)
3. [Local Development Setup](#local-development-setup)
4. [Render Setup](#render-setup)
5. [Docker Setup](#docker-setup)
6. [Enabling Playwright](#enabling-playwright)
7. [Configuration Reference](#configuration-reference)
8. [Disabling Playwright](#disabling-playwright)
9. [Troubleshooting](#troubleshooting)
10. [Memory and Timeout Warnings](#memory-and-timeout-warnings)

---

## Overview

The new fetch architecture:

```
FetchStrategyRouter
├── StaticFetcher   ← always first (fast, low-cost, requests-based)
└── PlaywrightFetcher ← fallback only (JS-rendered pages, feature-flagged)
```

Playwright is only used when:
- `PLAYWRIGHT_FETCHER_ENABLED=true`
- Static fetch text is shorter than `PLAYWRIGHT_MIN_TEXT_LENGTH`
- The page appears to be a JavaScript app shell (id="root", `__NEXT_DATA__`, etc.)
- The lead is high priority (if `PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS=true`)

Playwright is **never** used for:
- JustDial, IndiaMART, LinkedIn, or other blocked domains
- Login/admin/checkout/cart pages
- Sites that already return good text via static fetch
- Low-priority leads (when `PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS=true`)

---

## How It Works

1. `FetchStrategyRouter.fetch(url)` is called for every website to enrich.
2. `StaticFetcher` makes a plain `requests.get()` call (8s timeout by default).
3. The result is evaluated for quality (text length, JS shell detection).
4. If quality is good → return static result immediately.
5. If quality is poor AND `PLAYWRIGHT_FETCHER_ENABLED=true` → call `PlaywrightFetcher`.
6. `PlaywrightFetcher` launches Chromium headless, blocks images/fonts/media, waits for `networkidle`.
7. If Playwright fails → return the best available static result (no crash).
8. Per-search circuit breaker: if Playwright fails 5+ times in one search, it is disabled for remaining leads in that search.

---

## Local Development Setup

### Step 1: Install the Python package

```bash
cd backend
pip install playwright>=1.40.0
```

Or install all dependencies:

```bash
pip install -r requirements.txt
```

### Step 2: Install browser binaries

```bash
python -m playwright install chromium
```

> This downloads the Chromium binary (~150 MB) to `~/.cache/ms-playwright/`.
> You only need to do this once per machine.

### Step 3: Enable in `.env`

```env
PLAYWRIGHT_FETCHER_ENABLED=true
```

### Step 4: Test

```bash
python -c "
from services.enrichment.fetchers.playwright_fetcher import PlaywrightFetcher
r = PlaywrightFetcher().fetch('https://example.com')
print(r.success, r.text_length, r.error)
"
```

---

## Render Setup

Render (free/starter plans) runs Ubuntu. Playwright requires system dependencies.

### Build Command

Update your Render build command to install both the Python package and browser binaries:

```bash
pip install -r requirements.txt && python -m playwright install --with-deps chromium
```

> `--with-deps` installs all required system libraries (libglib, libnss, etc.) in addition to the Chromium binary.

### Environment Variables (Render Dashboard)

```env
PLAYWRIGHT_FETCHER_ENABLED=true
PLAYWRIGHT_HEADLESS=true
PLAYWRIGHT_TIMEOUT_SECONDS=20
PLAYWRIGHT_BLOCK_IMAGES=true
PLAYWRIGHT_BLOCK_FONTS=true
PLAYWRIGHT_BLOCK_MEDIA=true
PLAYWRIGHT_BLOCK_ANALYTICS=true
PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS=true
```

> **Important**: On Render free plans, Playwright may time out more frequently due to CPU/RAM constraints. Set `PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS=true` and keep `PLAYWRIGHT_MAX_PAGES_PER_LEAD=2` to reduce memory usage.

---

## Docker Setup

If your project is containerized, add Playwright installation to your `Dockerfile`.

### Option A: Install in existing image

```dockerfile
# After copying requirements.txt and installing Python deps
RUN pip install playwright>=1.40.0 && \
    python -m playwright install --with-deps chromium
```

### Option B: Use the official Playwright base image

```dockerfile
FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy
# ... rest of your Dockerfile
```

> Only switch base images if it does not disrupt your existing deployment.

### Dockerfile example snippet

```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Install Playwright browser binaries and system dependencies
RUN python -m playwright install --with-deps chromium

COPY . .
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## Enabling Playwright

Set in `backend/.env`:

```env
PLAYWRIGHT_FETCHER_ENABLED=true
```

All other Playwright settings have safe defaults. Playwright will:
- Block images, fonts, media, and analytics
- Time out after 20 seconds per page
- Automatically fall back to static result on failure
- Use the circuit breaker if it fails 5+ times in one search

---

## Configuration Reference

| Variable | Default | Description |
|---|---|---|
| `PLAYWRIGHT_FETCHER_ENABLED` | `false` | Master switch. Must be true to enable Playwright fallback. |
| `PLAYWRIGHT_BROWSER` | `chromium` | Browser type. Options: `chromium`, `firefox`, `webkit`. |
| `PLAYWRIGHT_HEADLESS` | `true` | Always true in production. |
| `PLAYWRIGHT_TIMEOUT_SECONDS` | `20` | General operation timeout. |
| `PLAYWRIGHT_NAVIGATION_TIMEOUT_SECONDS` | `20` | Page navigation timeout. |
| `PLAYWRIGHT_WAIT_UNTIL` | `networkidle` | Load state: `load`, `domcontentloaded`, `networkidle`. |
| `PLAYWRIGHT_MAX_PAGES_PER_LEAD` | `2` | Max pages fetched per lead via Playwright. |
| `PLAYWRIGHT_MAX_CONCURRENT_CONTEXTS` | `2` | Max simultaneous Playwright browser contexts. |
| `PLAYWRIGHT_BLOCK_IMAGES` | `true` | Block image resources (saves bandwidth). |
| `PLAYWRIGHT_BLOCK_FONTS` | `true` | Block font resources. |
| `PLAYWRIGHT_BLOCK_MEDIA` | `true` | Block video/audio resources. |
| `PLAYWRIGHT_BLOCK_ANALYTICS` | `true` | Block analytics/tracking domains. |
| `PLAYWRIGHT_SCREENSHOTS_ENABLED` | `false` | Store screenshots (expensive, disabled by default). |
| `PLAYWRIGHT_HTML_SNAPSHOT_ENABLED` | `false` | Store raw HTML in FetchResult (disabled by default). |
| `PLAYWRIGHT_MIN_TEXT_LENGTH` | `300` | If static text < this, try Playwright. |
| `PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS` | `true` | Only use Playwright for hot/warm leads or those missing contact data. |
| `SELENIUM_FETCHER_ENABLED` | `false` | Keep false. Selenium is deprecated. |
| `DYNAMIC_FETCHER_PROVIDER` | `playwright` | Documentation only. Playwright is always the configured fallback. |
| `WEBSITE_FETCH_TIMEOUT_SECONDS` | `8` | Static HTTP fetch timeout. |
| `WEBSITE_MAX_HTML_CHARS` | `200000` | Max HTML size stored in FetchResult. |

---

## Disabling Playwright

To disable Playwright entirely and return to static-only fetching:

```env
PLAYWRIGHT_FETCHER_ENABLED=false
```

No code changes required. The existing enrichment pipeline works identically without Playwright.
All existing discovery, scoring, and export features are unaffected.

---

## Troubleshooting

### "playwright_browser_not_installed"

```
FetchResult(success=False, error="playwright_browser_not_installed")
```

**Fix**: Install browser binaries:
```bash
python -m playwright install chromium
# OR (with system deps for Linux):
python -m playwright install --with-deps chromium
```

### "playwright_not_installed"

```
FetchResult(success=False, error="playwright_not_installed")
```

**Fix**: Install the Python package:
```bash
pip install playwright>=1.40.0
```

### "playwright_timeout"

```
FetchResult(success=False, error="playwright_timeout")
```

**Normal behavior** for slow or JS-heavy sites. The static result is returned as fallback.
If this happens frequently, consider:
- Increasing `PLAYWRIGHT_TIMEOUT_SECONDS` (max 30s recommended)
- Changing `PLAYWRIGHT_WAIT_UNTIL` from `networkidle` to `load` for faster but less complete pages

### Circuit breaker activated

```
[fetch_router] Playwright circuit breaker tripped after 5 failures for this search.
```

This is expected. Playwright failed 5 times in one search (timeouts, network errors, etc.).
The rest of the search continues with static-only results.
The circuit breaker resets automatically on the next search run.

### High memory on Render

If Render is reporting high memory usage with Playwright enabled:
- Set `PLAYWRIGHT_ONLY_FOR_PRIORITY_LEADS=true`
- Reduce `PLAYWRIGHT_MAX_PAGES_PER_LEAD=1`
- Use `PLAYWRIGHT_WAIT_UNTIL=domcontentloaded` instead of `networkidle`
- Consider disabling Playwright entirely with `PLAYWRIGHT_FETCHER_ENABLED=false`

---

## Memory and Timeout Warnings

> **Memory**: Each Chromium browser context uses ~50–100 MB of RAM.
> With `PLAYWRIGHT_MAX_CONCURRENT_CONTEXTS=2`, expect ~200 MB peak usage.
> Render free plans (512 MB) may struggle. Use Render Starter (2 GB) or higher.

> **Timeout**: `networkidle` can take up to 20 seconds on slow pages.
> If workers are timing out, switch to `PLAYWRIGHT_WAIT_UNTIL=load`.

> **No CAPTCHA bypass**: Playwright is not configured to bypass CAPTCHAs.
> Sites with aggressive bot detection will be detected and the fetch will fail gracefully.

> **No login automation**: Login pages, checkout pages, and admin panels are blocked
> at the URL-matching stage and will never be fetched with Playwright.

---

*Phase 16 — Browser Fetcher V2 | B2B Discovery Engine*
