"""
Tests for html_text_extractor — Phase 16.
"""

import pytest
from services.enrichment.fetchers.html_text_extractor import (
    extract_meta_description,
    extract_title,
    extract_visible_text,
    is_probably_js_shell,
    trim_html,
)


class TestExtractVisibleText:
    def test_removes_script_tags(self):
        html = "<html><body><script>var x = 1;</script><p>Hello World</p></body></html>"
        text = extract_visible_text(html)
        assert "var x" not in text
        assert "Hello World" in text

    def test_removes_style_tags(self):
        html = "<html><body><style>body{color:red}</style><p>Content</p></body></html>"
        text = extract_visible_text(html)
        assert "color:red" not in text
        assert "Content" in text

    def test_removes_noscript(self):
        html = "<html><body><noscript>Enable JavaScript</noscript><p>Real content</p></body></html>"
        text = extract_visible_text(html)
        assert "Real content" in text

    def test_prefers_main_container(self):
        html = """<html><body>
            <nav>Navigation</nav>
            <main>Main content here</main>
            <footer>Footer</footer>
        </body></html>"""
        text = extract_visible_text(html)
        assert "Main content here" in text

    def test_falls_back_to_body(self):
        html = "<html><body><p>Body content</p></body></html>"
        text = extract_visible_text(html)
        assert "Body content" in text

    def test_collapses_whitespace(self):
        html = "<html><body><p>Hello   World   Here</p></body></html>"
        text = extract_visible_text(html)
        assert "  " not in text  # No double spaces
        assert "Hello World Here" in text

    def test_empty_html_returns_empty(self):
        assert extract_visible_text("") == ""
        assert extract_visible_text("   ") == ""

    def test_handles_no_body(self):
        html = "<p>Just a paragraph</p>"
        text = extract_visible_text(html)
        assert "Just a paragraph" in text


class TestExtractTitle:
    def test_extracts_title(self):
        html = "<html><head><title>My Business Page</title></head><body></body></html>"
        assert extract_title(html) == "My Business Page"

    def test_returns_none_when_no_title(self):
        html = "<html><body><p>No title</p></body></html>"
        assert extract_title(html) is None

    def test_strips_whitespace(self):
        html = "<html><head><title>  Trimmed Title  </title></head></html>"
        assert extract_title(html) == "Trimmed Title"

    def test_empty_html_returns_none(self):
        assert extract_title("") is None

    def test_truncates_long_titles(self):
        html = f"<html><head><title>{'A' * 300}</title></head></html>"
        title = extract_title(html)
        assert title is not None
        assert len(title) <= 200


class TestExtractMetaDescription:
    def test_extracts_meta_description(self):
        html = '<html><head><meta name="description" content="Test description"></head></html>'
        assert extract_meta_description(html) == "Test description"

    def test_returns_none_when_no_meta(self):
        html = "<html><body><p>No meta</p></body></html>"
        assert extract_meta_description(html) is None

    def test_case_insensitive_name(self):
        html = '<html><head><meta name="Description" content="Case test"></head></html>'
        assert extract_meta_description(html) == "Case test"

    def test_empty_html_returns_none(self):
        assert extract_meta_description("") is None


class TestIsProbablyJsShell:
    def test_detects_react_root(self):
        html = '<html><body><div id="root"></div></body></html>'
        text = ""
        assert is_probably_js_shell(html, text) is True

    def test_detects_next_data(self):
        html = '<html><body><script id="__NEXT_DATA__">{}</script></body></html>'
        text = "some small text"
        assert is_probably_js_shell(html, text) is True

    def test_very_short_text_is_shell(self):
        html = "<html><body><p>Hi</p></body></html>"
        text = "Hi"
        assert is_probably_js_shell(html, text) is True

    def test_detects_enable_javascript_phrase(self):
        html = "<html><body></body></html>"
        text = "please enable javascript to use this site"
        assert is_probably_js_shell(html, text) is True

    def test_normal_page_is_not_shell(self):
        html = "<html><body><p>" + "Real content about a business. " * 20 + "</p></body></html>"
        text = "Real content about a business. " * 20
        assert is_probably_js_shell(html, text) is False

    def test_empty_html_not_shell(self):
        assert is_probably_js_shell("", "") is False


class TestTrimHtml:
    def test_returns_html_under_limit(self):
        html = "<p>Short content</p>"
        assert trim_html(html, 1000) == html

    def test_truncates_long_html(self):
        html = "A" * 10_000
        trimmed = trim_html(html, 5_000)
        assert len(trimmed) <= 5_000

    def test_empty_html_returns_empty(self):
        assert trim_html("", 1000) == ""

    def test_none_html_returns_none(self):
        assert trim_html(None, 1000) is None
