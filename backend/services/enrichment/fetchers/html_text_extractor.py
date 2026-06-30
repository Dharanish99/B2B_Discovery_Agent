"""
HTML Text Extractor — Phase 16 fetcher utility.

Pure functions for extracting structured content from raw HTML.
Used by both StaticFetcher and PlaywrightFetcher to produce FetchResult.text.

Functions:
    extract_visible_text(html)      → clean human-readable text
    extract_title(html)             → page <title> or None
    extract_meta_description(html)  → <meta description> or None
    is_probably_js_shell(html, text)→ True if page is an empty JS app shell
    trim_html(html, max_chars)      → html truncated safely at max_chars
"""

from __future__ import annotations

import re
from typing import Optional

from bs4 import BeautifulSoup

# Tags that produce no visible text and should be removed before extraction
_NOISE_TAGS = ["script", "style", "noscript", "svg", "canvas", "iframe", "meta", "link"]

# Content containers tried in priority order
_CONTENT_SELECTORS = [
    "main",
    "article",
    "section",
    "[class*='content']",
    "[class*='body']",
    "[role='main']",
]

# Patterns that indicate the page is a JS-rendered shell with no meaningful text
_JS_SHELL_PATTERNS = [
    re.compile(r'id=["\']root["\']', re.IGNORECASE),
    re.compile(r'id=["\']app["\']', re.IGNORECASE),
    re.compile(r'__NEXT_DATA__', re.IGNORECASE),
    re.compile(r'window\.__INITIAL_STATE__', re.IGNORECASE),
    re.compile(r'window\.__REDUX_STATE__', re.IGNORECASE),
    re.compile(r'<noscript>.*?enable javascript.*?</noscript>', re.IGNORECASE | re.DOTALL),
]

_JS_SHELL_TEXT_PHRASES = [
    "enable javascript",
    "please enable javascript",
    "loading...",
    "loading…",
    "you need to enable javascript",
]


def extract_visible_text(html: str) -> str:
    """
    Parse HTML and return cleaned readable visible text.

    Removes scripts, styles, noscript, svg, canvas, iframes.
    Prefers main/article/section over full body.
    Collapses whitespace.
    """
    if not html:
        return ""
    try:
        soup = BeautifulSoup(html, "lxml")

        # Remove noise tags
        for tag in soup(_NOISE_TAGS):
            tag.decompose()

        # Prefer content containers
        text = ""
        for selector in _CONTENT_SELECTORS:
            target = soup.select_one(selector)
            if target:
                candidate = target.get_text(separator=" ", strip=True)
                if len(candidate) > len(text):
                    text = candidate

        # Fall back to body or full document
        if not text:
            body = soup.find("body")
            text = body.get_text(separator=" ", strip=True) if body else soup.get_text(separator=" ", strip=True)

        # Collapse whitespace
        return re.sub(r"\s+", " ", text).strip()
    except Exception:
        return ""


def extract_title(html: str) -> Optional[str]:
    """Extract the page <title> tag content."""
    if not html:
        return None
    try:
        soup = BeautifulSoup(html, "lxml")
        title_tag = soup.find("title")
        if title_tag:
            return title_tag.get_text(strip=True)[:200] or None
        return None
    except Exception:
        return None


def extract_meta_description(html: str) -> Optional[str]:
    """Extract the <meta name='description'> content."""
    if not html:
        return None
    try:
        soup = BeautifulSoup(html, "lxml")
        meta = soup.find("meta", attrs={"name": re.compile(r"^description$", re.IGNORECASE)})
        if meta and meta.get("content"):
            return str(meta["content"])[:300] or None
        return None
    except Exception:
        return None


def is_probably_js_shell(html: str, text: str) -> bool:
    """
    Heuristic: return True if the page is a JavaScript app shell with no content.

    Uses a combination of:
    - Extracted text length below threshold
    - Known shell patterns in the raw HTML (id="root", __NEXT_DATA__, etc.)
    - Phrase match in extracted text (enable javascript, loading...)
    - High script-to-text ratio
    """
    if not html:
        return False

    # Very short visible text is a strong signal
    if len(text) < 100:
        return True

    # Check for known JS shell HTML patterns
    for pattern in _JS_SHELL_PATTERNS:
        if pattern.search(html):
            # Confirm by checking text is also sparse
            if len(text) < 500:
                return True

    # Check for JS-shell phrases in extracted text
    text_lower = text.lower()
    for phrase in _JS_SHELL_TEXT_PHRASES:
        if phrase in text_lower:
            return True

    # High script-to-text ratio heuristic
    try:
        soup = BeautifulSoup(html, "lxml")
        script_chars = sum(len(s.get_text()) for s in soup.find_all("script"))
        total_chars = max(len(html), 1)
        if script_chars / total_chars > 0.7 and len(text) < 300:
            return True
    except Exception:
        pass

    return False


def trim_html(html: str, max_chars: int) -> str:
    """Truncate HTML to max_chars — used to limit storage size."""
    if not html or len(html) <= max_chars:
        return html
    # Try to truncate at a tag boundary
    truncated = html[:max_chars]
    last_tag = truncated.rfind("<")
    if last_tag > max_chars - 200:
        return truncated[:last_tag]
    return truncated
