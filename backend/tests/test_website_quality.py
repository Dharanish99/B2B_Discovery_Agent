"""
Tests for website_quality analyser (Phase 6 — Objective 2).
No HTTP calls — all inputs are provided as raw HTML strings.
"""

import pytest
from schemas.enrichment_schemas import MultiPageResult, SocialLinks


def _minimal_multi_result(
    contact=False, about=False, social_links=None
) -> MultiPageResult:
    return MultiPageResult(
        root_url="https://example.com",
        homepage_fetched=True,
        contact_page_found=contact,
        about_page_found=about,
        social_links=social_links,
    )


def _html(**kwargs) -> str:
    """
    Build an HTML string from the given signal flags.
    Supported kwargs: phone, email, ssl_url (bool), viewport, meta_desc, address_terms.
    """
    parts = ["<html><head>"]
    if kwargs.get("viewport"):
        parts.append('<meta name="viewport" content="width=device-width">')
    if kwargs.get("meta_desc"):
        parts.append('<meta name="description" content="A great accounting firm.">')
    parts.append("</head><body>")

    if kwargs.get("phone"):
        parts.append("<p>Call us: 9876543210</p>")
    if kwargs.get("email"):
        parts.append("<p>Email: info@example.com</p>")
    if kwargs.get("address_terms"):
        parts.append("<p>Located at MG Road, Coimbatore, Tamil Nadu, India, Pincode 641001</p>")

    parts.append("</body></html>")
    return "".join(parts)


class TestIndividualSignals:

    def test_phone_visible_true(self):
        from services.discovery.website_quality import analyse_website_quality

        html = _html(phone=True)
        mr = _minimal_multi_result()
        result = analyse_website_quality("https://example.com", html, mr)
        assert result.has_phone_visible is True

    def test_phone_visible_false_on_empty_html(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result()
        result = analyse_website_quality("https://example.com", "<html><body></body></html>", mr)
        assert result.has_phone_visible is False

    def test_ssl_true_for_https_url(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result()
        result = analyse_website_quality("https://example.com", "<html><body></body></html>", mr)
        assert result.has_ssl is True

    def test_ssl_false_for_http_url(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result()
        result = analyse_website_quality("http://example.com", "<html><body></body></html>", mr)
        assert result.has_ssl is False

    def test_mobile_friendly_true_with_viewport_meta(self):
        from services.discovery.website_quality import analyse_website_quality

        html = _html(viewport=True)
        mr = _minimal_multi_result()
        result = analyse_website_quality("https://example.com", html, mr)
        assert result.appears_mobile_friendly is True

    def test_mobile_friendly_false_without_viewport(self):
        from services.discovery.website_quality import analyse_website_quality

        html = "<html><head></head><body><p>No viewport</p></body></html>"
        mr = _minimal_multi_result()
        result = analyse_website_quality("https://example.com", html, mr)
        assert result.appears_mobile_friendly is False

    def test_has_contact_page_from_multi_result(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result(contact=True)
        result = analyse_website_quality(
            "https://example.com", "<html><body></body></html>", mr
        )
        assert result.has_contact_page is True

    def test_has_about_page_from_multi_result(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result(about=True)
        result = analyse_website_quality(
            "https://example.com", "<html><body></body></html>", mr
        )
        assert result.has_about_page is True

    def test_has_social_links_from_multi_result(self):
        from services.discovery.website_quality import analyse_website_quality

        social = SocialLinks(instagram="https://www.instagram.com/abc")
        mr = _minimal_multi_result(social_links=social)
        result = analyse_website_quality(
            "https://example.com", "<html><body></body></html>", mr
        )
        assert result.has_social_links is True

    def test_address_visible_needs_two_terms(self):
        from services.discovery.website_quality import analyse_website_quality

        html = _html(address_terms=True)
        mr = _minimal_multi_result()
        result = analyse_website_quality("https://example.com", html, mr)
        assert result.has_address_visible is True

    def test_meta_description_present(self):
        from services.discovery.website_quality import analyse_website_quality

        html = _html(meta_desc=True)
        mr = _minimal_multi_result()
        result = analyse_website_quality("https://example.com", html, mr)
        assert result.has_meta_description is True


class TestQualityScore:

    def test_none_html_returns_zero_score(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result()
        result = analyse_website_quality("https://example.com", None, mr)
        assert result.quality_score == 0
        assert result.page_load_success is False

    def test_empty_page_zero_score(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result()
        result = analyse_website_quality(
            "http://example.com", "<html><body></body></html>", mr
        )
        assert result.quality_score == 0

    def test_phone_ssl_contact_minimum_score(self):
        """
        A business with phone + SSL + contact page should score at least 50:
        phone(20) + ssl(15) + contact(15) = 50
        """
        from services.discovery.website_quality import analyse_website_quality

        html = _html(phone=True)
        mr = _minimal_multi_result(contact=True)
        result = analyse_website_quality("https://example.com", html, mr)
        assert result.quality_score >= 50

    def test_all_signals_score_100(self):
        """When all signals are True, score should be exactly 100."""
        from services.discovery.website_quality import analyse_website_quality

        html = _html(phone=True, email=True, viewport=True, meta_desc=True, address_terms=True)
        social = SocialLinks(instagram="https://www.instagram.com/abc")
        mr = _minimal_multi_result(contact=True, about=True, social_links=social)
        result = analyse_website_quality("https://example.com", html, mr)
        assert result.quality_score == 100

    def test_score_is_integer_between_0_and_100(self):
        from services.discovery.website_quality import analyse_website_quality

        html = _html(phone=True, viewport=True)
        mr = _minimal_multi_result(contact=True)
        result = analyse_website_quality("https://example.com", html, mr)
        assert isinstance(result.quality_score, int)
        assert 0 <= result.quality_score <= 100

    def test_page_load_success_true_when_html_provided(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result()
        result = analyse_website_quality(
            "https://example.com", "<html><body><p>hi</p></body></html>", mr
        )
        assert result.page_load_success is True

    def test_never_raises_on_malformed_html(self):
        from services.discovery.website_quality import analyse_website_quality

        mr = _minimal_multi_result()
        # Should not raise on completely broken HTML
        result = analyse_website_quality("https://x.com", "<<<NOT HTML>>>", mr)
        assert result is not None
        assert isinstance(result.quality_score, int)
