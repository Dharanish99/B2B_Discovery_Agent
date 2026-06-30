# Forum Source Evaluation — Phase 18

## Overview

This document describes the forum intelligence sources evaluated for Phase 18.
It covers what was selected, why, known limitations, and activation requirements.

---

## Selected Sources

### 1. Reddit (Primary — Apify)

| Attribute | Value |
|---|---|
| Actor | `automation-lab/reddit-scraper` |
| Backup actor | `trudax/reddit-scraper` |
| Data type | Threads, comments, link posts |
| License | Public data (public subreddits only) |
| Cookie required | No |
| Status | **Available (disabled by default)** |

**Why Reddit:**
- Highest volume of B2B buyer intent discussions in English.
- Subreddits like r/india, r/entrepreneur, r/SaaS, r/IndiaInvesting have active B2B buyers.
- Public posts are fully indexable.
- Strong demand-intent phrase density ("looking for", "recommend", "need").

**Activation:**
```env
FORUM_SIGNALS_ENABLED=true
FORUM_REDDIT_ENABLED=true
APIFY_ENABLED=true
APIFY_TOKEN=<your token>
```

---

### 2. Discourse (Available — Apify)

| Attribute | Value |
|---|---|
| Actor | `automation-lab/discourse-scraper` |
| Data type | Topic threads, replies |
| License | Public data (public forums only) |
| Cookie required | No |
| Status | **Available (disabled by default)** |

**Why Discourse:**
- Developer/SaaS/startup ecosystems use Discourse (Basecamp, Ghost, Notion community forums).
- High-quality B2B software demand signals.
- Supports configurable `startUrls` so you can target specific communities.

**Activation:**
```env
FORUM_SIGNALS_ENABLED=true
FORUM_DISCOURSE_ENABLED=true
FORUM_DISCOURSE_START_URLS=["https://community.example.com"]
```

---

### 3. Quora (Experimental — Apify)

| Attribute | Value |
|---|---|
| Actor | `automation-lab/quora-scraper` |
| Data type | Questions, answers |
| Cookie required | **Possibly Yes** |
| Status | **Experimental — disabled by default** |

**Risks:**
- Some Quora actors require session cookies to bypass Quora's aggressive bot detection.
- Cookie-based scraping is strictly gated behind `FORUM_ALLOW_COOKIE_BASED_SCRAPING=true`.
- Do NOT enable unless you have reviewed the specific actor's data collection approach.
- Quora may change its anti-scraping posture at any time.

**Activation (with explicit risk acceptance):**
```env
FORUM_SIGNALS_ENABLED=true
FORUM_QUORA_ENABLED=true
FORUM_ALLOW_COOKIE_BASED_SCRAPING=true  # Only if actor confirmed public
```

---

### 4. Tavily Forum Fallback (Default On)

| Attribute | Value |
|---|---|
| Method | Tavily web search with `site:` prefix |
| Data type | Indexed web snippets |
| Cookie required | No |
| Status | **Enabled by default when FORUM_SIGNALS_ENABLED=true** |

**Why Tavily Fallback:**
- Requires no Apify token.
- Works immediately with existing `TAVILY_API_KEY`.
- Provides coverage even when Apify sources are disabled.
- Uses structured queries: `site:reddit.com "need CRM for clinic"`.

---

## Rejected Sources

| Source | Reason for Rejection |
|---|---|
| LinkedIn Groups | Login required, TOS violation |
| Facebook Groups | Login required, TOS violation |
| Stack Overflow | Technical Q&A — not B2B demand signals |
| Twitter/X API | Paid-only API, high cost for value |
| Hacker News | Primarily developer content, US-focused |
| Product Hunt | New product announcements, not buyer demand |

---

## Data Flow

```
Forum Provider → Raw item dict
  → Actor Adapter (normalize, strip HTML, mask author)
  → ForumSignalNormalizer (PainPointExtractor + BuyingIntentScorer)
  → ForumSignalNormalized (stored in forum_signals table)
  → ForumSummaryBuilder → searches table
  → ResultContextBuilder → Ask AI / Report Summary
```

---

## Privacy Invariants

1. **Forum posts are NOT leads.** `forum_signals` is never joined to `qualified_leads`.
2. **Author masking.** `author_label` stores only a generic string (max 20 chars). Profile URLs are never stored.
3. **No personal data.** The system does not store Reddit usernames, Quora author bios, or any personal profile data.
4. **No outreach.** Forum signals are market insight data only. No CRM integration, no email outreach.
5. **Public data only.** Login-only forums, cookie-based scraping, and CAPTCHA bypass are strictly forbidden unless explicitly configured.

---

## Activation Checklist

- [ ] Run `018_forum_signals_schema.sql` in Supabase SQL Editor
- [ ] Set `FORUM_SIGNALS_ENABLED=true` in `.env`
- [ ] Set at least one platform flag (`FORUM_REDDIT_ENABLED=true` or `FORUM_TAVILY_FALLBACK_ENABLED=true`)
- [ ] For Apify sources: set `APIFY_ENABLED=true` and `APIFY_TOKEN`
- [ ] Run probe script: `python backend/scripts/probe_reddit_actor.py`
- [ ] Verify forum_signals table is populated after a search
- [ ] Verify qualified_leads table is unchanged
