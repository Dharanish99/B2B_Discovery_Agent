"""
Multi-page website fetcher (Phase 6 — DISC-004 deepened).

Extends Phase 5's single-page fetch to crawl up to 3 pages per business:
  1. Homepage (required)
  2. Contact page (if discovered in homepage links)
  3. About page (if discovered in homepage links)

Returns a MultiPageResult with combined text (max 5000 chars), social links
discovered from HTML, and the raw homepage HTML for the quality analyser.

Phase 16 update
---------------
The FetchStrategyRouter is now used for homepage and secondary page fetching.
StaticFetcher is still the primary path (same behaviour as before).
If PLAYWRIGHT_FETCHER_ENABLED=true, Playwright is used as a fallback when
the static result is too short or JS-shell-like.

The router instance is created once per call to fetch_multi_page_content()
so that the per-search circuit breaker state is shared across all pages for
that lead.

Rules:
  - Same-domain links only — never follows off-domain hrefs (AC-7)
  - Max 3 pages total — never follows arbitrary link chains
  - No Selenium in enrichment — plain requests (or Playwright fallback) only
  - All exceptions caught — partial results always returned, never raises
"""

import logging
import re
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from schemas.enrichment_schemas import MultiPageResult, SocialLinks
from services.discovery.website_fetcher import _should_skip, _MAX_TEXT_CHARS


logger = logging.getLogger(__name__)

_PRIMARY_TIMEOUT   = 6    # seconds — homepage fetch
_SECONDARY_TIMEOUT = 3    # seconds — contact/about pages
_COMBINED_TEXT_CAP = 5000 # characters — total across all pages
_PAGE_SEPARATOR    = "\n---\n"
_USER_AGENT = "Mozilla/5.0 (compatible; LeadScopeBot/1.0; +https://leadscope.ai/bot)"

# ── Secondary page discovery patterns ─────────────────────────────────────────
CONTACT_PAGE_PATHS = frozenset([
    "/contact", "/contact-us", "/contactus", "/reach-us",
    "/get-in-touch", "/enquiry", "/contact.html", "/contact.php",
    "/contacts", "/contact_us",
])

ABOUT_PAGE_PATHS = frozenset([
    "/about", "/about-us", "/aboutus", "/who-we-are",
    "/our-story", "/about.html", "/about.php", "/company",
    "/our-company",
])

# ── Social domain patterns ─────────────────────────────────────────────────────
_SOCIAL_PATTERNS = {
    "facebook":  ("facebook.com",),
    "instagram": ("instagram.com",),
    "twitter":   ("twitter.com", "x.com"),
    "youtube":   ("youtube.com",),
    "whatsapp":  ("wa.me", "api.whatsapp.com", "web.whatsapp.com"),
    "linkedin":  ("linkedin.com",),
}


def _get_root_domain(url: str) -> str:
    """Extract netloc from URL for same-domain enforcement."""
    try:
        return urlparse(url).netloc.lower()
    except Exception:
        return ""


def _normalise_href(root_url: str, href: str) -> Optional[str]:
    """Resolve href to absolute URL. Return None if it leaves the domain."""
    try:
        absolute = urljoin(root_url, href)
        root_domain = _get_root_domain(root_url)
        link_domain = _get_root_domain(absolute)
        if link_domain != root_domain:
            return None  # Off-domain — never follow
        if _should_skip(absolute):
            return None
        return absolute
    except Exception:
        return None


def _path_matches(url: str, patterns: frozenset) -> bool:
    """Check if URL path matches any known secondary page pattern."""
    try:
        path = urlparse(url).path.rstrip("/").lower()
        return path in patterns or any(path.endswith(p) for p in patterns)
    except Exception:
        return False


def _extract_text_from_html(html: str) -> str:
    """Parse HTML and return cleaned text, preferring content containers."""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "aside"]):
        tag.decompose()
    text = ""
    for selector in ["main", "article", "section", "[class*='content']"]:
        target = soup.select_one(selector)
        if target:
            text = target.get_text(separator=" ", strip=True)
            break
    if not text:
        body = soup.find("body")
        text = body.get_text(separator=" ", strip=True) if body else soup.get_text(separator=" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()[:_MAX_TEXT_CHARS]


def _extract_social_links(soup: BeautifulSoup) -> Optional[SocialLinks]:
    """Find social platform links from all <a href> tags in the page."""
    found: dict[str, Optional[str]] = {k: None for k in _SOCIAL_PATTERNS}

    for tag in soup.find_all("a", href=True):
        href = tag["href"] or ""
        if not href.startswith("http"):
            continue
        for platform, domains in _SOCIAL_PATTERNS.items():
            if found[platform] is None:
                for domain in domains:
                    if domain in href:
                        found[platform] = href
                        break

    if any(v for v in found.values()):
        return SocialLinks(**found)
    return None


def _fetch_secondary_page(url: str) -> Optional[str]:
    """Fetch a secondary page using requests only (no Selenium). 4-second timeout."""
    if not url or _should_skip(url):
        return None
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": _USER_AGENT},
            timeout=_SECONDARY_TIMEOUT,
            allow_redirects=True,
        )
        if resp.status_code != 200:
            return None
        ct = resp.headers.get("Content-Type", "")
        if "text/html" not in ct:
            return None
        soup = BeautifulSoup(resp.text, "lxml")
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
            tag.decompose()
        text = soup.get_text(separator=" ", strip=True)
        text = re.sub(r"\s+", " ", text).strip()
        return text if text else None
    except Exception as exc:
        logger.debug("[multi_page] Secondary page fetch failed for %s: %s", url, exc)
        return None


def fetch_multi_page_content(root_url: str, settings=None) -> MultiPageResult:
    """
    Fetch homepage + contact + about pages for one business website.

    Returns MultiPageResult with combined text (max 5000 chars), social links,
    and raw homepage HTML. Never raises — partial results always returned.

    Phase 16: FetchStrategyRouter is used for homepage and secondary pages.
    If PLAYWRIGHT_FETCHER_ENABLED=true, Playwright is used as a fallback when
    static content is too short or JS-shell-like.
    When PLAYWRIGHT_FETCHER_ENABLED=false (default), behaviour is identical
    to the original plain-requests implementation.
    """
    result = MultiPageResult(root_url=root_url)

    if _should_skip(root_url):
        logger.debug("[multi_page] URL blocked/invalid, skipping: %s", root_url)
        return result

    # ── Phase 16: Create per-lead FetchStrategyRouter (shares circuit breaker) ─
    try:
        from services.enrichment.fetchers.fetch_strategy_router import FetchStrategyRouter
        fetch_router = FetchStrategyRouter(settings)
    except Exception as exc:
        logger.debug("[multi_page] FetchStrategyRouter unavailable, using raw requests: %s", exc)
        fetch_router = None

    # ── Step 1: Fetch homepage once — reuse for text + HTML + quality ─────────
    homepage_html: Optional[str] = None
    homepage_text: Optional[str] = None

    if fetch_router is not None:
        try:
            hp_result = fetch_router.fetch(root_url, purpose="homepage")
            if hp_result.success and hp_result.text:
                homepage_text = hp_result.text
                homepage_html = hp_result.html   # may be None if snapshot disabled
                if homepage_html is None:
                    # Re-fetch HTML with raw requests for quality analyser
                    # (FetchStrategyRouter stores html only if snapshot enabled)
                    try:
                        resp = requests.get(
                            root_url,
                            headers={"User-Agent": _USER_AGENT},
                            timeout=_PRIMARY_TIMEOUT,
                            allow_redirects=True,
                        )
                        ct = resp.headers.get("Content-Type", "")
                        if resp.status_code == 200 and "text/html" in ct:
                            homepage_html = resp.text
                    except Exception:
                        pass
                result.raw_html = homepage_html
        except Exception as exc:
            logger.debug("[multi_page] Router homepage fetch error for %s: %s", root_url, exc)
    else:
        # Fallback: plain requests (identical to original behavior)
        try:
            resp = requests.get(
                root_url,
                headers={"User-Agent": _USER_AGENT},
                timeout=_PRIMARY_TIMEOUT,
                allow_redirects=True,
            )
            ct = resp.headers.get("Content-Type", "")
            if resp.status_code == 200 and "text/html" in ct:
                homepage_html = resp.text
                homepage_text = _extract_text_from_html(homepage_html)
                result.raw_html = homepage_html
        except requests.exceptions.Timeout:
            logger.debug("[multi_page] Homepage timeout for %s", root_url)
        except requests.exceptions.SSLError:
            logger.debug("[multi_page] SSL error for %s", root_url)
        except Exception as exc:
            logger.debug("[multi_page] Homepage fetch error for %s: %s", root_url, exc)

    if not homepage_text:
        logger.debug("[multi_page] Homepage fetch failed entirely for %s", root_url)
        return result  # page_load_success=False, all defaults

    result.homepage_fetched = True

    # ── Step 2: Discover secondary page links + social links from homepage ─────
    contact_url: Optional[str] = None
    about_url:   Optional[str] = None
    soup: Optional[BeautifulSoup] = None

    if homepage_html:
        try:
            soup = BeautifulSoup(homepage_html, "lxml")
            for tag in soup.find_all("a", href=True):
                href = tag.get("href", "")
                absolute = _normalise_href(root_url, href)
                if not absolute:
                    continue
                if contact_url is None and _path_matches(absolute, CONTACT_PAGE_PATHS):
                    contact_url = absolute
                if about_url is None and _path_matches(absolute, ABOUT_PAGE_PATHS):
                    about_url = absolute
                if contact_url and about_url:
                    break
        except Exception as exc:
            logger.debug("[multi_page] Link discovery error for %s: %s", root_url, exc)

    # ── Step 3: Social link extraction ────────────────────────────────────────
    if soup:
        result.social_links = _extract_social_links(soup)

    # ── Step 4: Fetch secondary pages ─────────────────────────────────────────
    contact_text: Optional[str] = None
    about_text:   Optional[str] = None

    if contact_url:
        if fetch_router is not None:
            try:
                cr = fetch_router.fetch(contact_url, purpose="contact")
                contact_text = cr.text if cr.success and cr.text else None
            except Exception:
                contact_text = _fetch_secondary_page(contact_url)
        else:
            contact_text = _fetch_secondary_page(contact_url)
        result.contact_page_found = contact_text is not None

    if about_url:
        if fetch_router is not None:
            try:
                ar = fetch_router.fetch(about_url, purpose="about")
                about_text = ar.text if ar.success and ar.text else None
            except Exception:
                about_text = _fetch_secondary_page(about_url)
        else:
            about_text = _fetch_secondary_page(about_url)
        result.about_page_found = about_text is not None

    # ── Step 5: Combine and cap ────────────────────────────────────────────────
    parts = [homepage_text]
    if contact_text:
        parts.append(contact_text)
    if about_text:
        parts.append(about_text)

    combined = _PAGE_SEPARATOR.join(parts)
    result.combined_text = combined[:_COMBINED_TEXT_CAP]

    logger.debug(
        "[multi_page] %s → homepage=%s contact=%s about=%s text=%d chars",
        root_url, result.homepage_fetched, result.contact_page_found,
        result.about_page_found, len(result.combined_text or ""),
    )
    return result
