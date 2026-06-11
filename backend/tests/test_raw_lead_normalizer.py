"""
Tests for raw_lead_normalizer (Phase 12).
"""

import pytest
from services.discovery.normalization.raw_lead_normalizer import (
    normalize_text,
    normalize_phone,
    normalize_email,
    normalize_website,
    normalize_business_name,
    validate_raw_lead,
    clean_empty_values,
)


# ── normalize_text ────────────────────────────────────────────────────────────

def test_normalize_text_strips_whitespace():
    assert normalize_text("  hello  ") == "hello"

def test_normalize_text_empty_string_returns_none():
    assert normalize_text("") is None

def test_normalize_text_none_returns_none():
    assert normalize_text(None) is None

def test_normalize_text_whitespace_only_returns_none():
    assert normalize_text("   ") is None


# ── normalize_phone ───────────────────────────────────────────────────────────

def test_normalize_phone_strips_noise():
    result = normalize_phone("+91-98765-43210")
    assert result is not None
    assert "9876543210" in result.replace("-", "")

def test_normalize_phone_too_short_returns_none():
    assert normalize_phone("123") is None

def test_normalize_phone_none_returns_none():
    assert normalize_phone(None) is None

def test_normalize_phone_empty_returns_none():
    assert normalize_phone("") is None

def test_normalize_phone_valid_10digit():
    result = normalize_phone("9876543210")
    assert result is not None
    assert len(result.replace(" ", "")) >= 10


# ── normalize_email ───────────────────────────────────────────────────────────

def test_normalize_email_lowercase():
    assert normalize_email("Test@Example.COM") == "test@example.com"

def test_normalize_email_no_at_returns_none():
    assert normalize_email("notanemail") is None

def test_normalize_email_no_dot_in_domain_returns_none():
    assert normalize_email("user@domain") is None

def test_normalize_email_valid():
    assert normalize_email("user@example.com") == "user@example.com"


# ── normalize_website ─────────────────────────────────────────────────────────

def test_normalize_website_adds_https():
    result = normalize_website("example.com")
    assert result is not None and result.startswith("https://")

def test_normalize_website_none_returns_none():
    assert normalize_website(None) is None

def test_normalize_website_empty_returns_none():
    assert normalize_website("") is None

def test_normalize_website_justdial_filtered_out():
    assert normalize_website("https://www.justdial.com/Pune/Dentists") is None

def test_normalize_website_indiamart_filtered_out():
    assert normalize_website("https://www.indiamart.com/supplier/xyz") is None

def test_normalize_website_valid_url_preserved():
    result = normalize_website("https://mycompany.in")
    assert result == "https://mycompany.in"


# ── normalize_business_name ───────────────────────────────────────────────────

def test_normalize_business_name_converts_allcaps():
    result = normalize_business_name("ACME DENTAL CLINIC")
    assert result == "Acme Dental Clinic"

def test_normalize_business_name_preserves_mixed_case():
    result = normalize_business_name("MyDentist Pvt Ltd")
    assert result == "MyDentist Pvt Ltd"

def test_normalize_business_name_strips_extra_spaces():
    result = normalize_business_name("  ABC   Dental  ")
    assert result is not None
    assert "  " not in result


# ── validate_raw_lead ─────────────────────────────────────────────────────────

def test_validate_raw_lead_valid():
    ok, reason = validate_raw_lead({"business_name": "Test Co", "source_type": "tavily"})
    assert ok is True
    assert reason == ""

def test_validate_raw_lead_missing_name():
    ok, reason = validate_raw_lead({"source_type": "tavily"})
    assert ok is False
    assert "business_name" in reason

def test_validate_raw_lead_empty_name():
    ok, reason = validate_raw_lead({"business_name": "  ", "source_type": "tavily"})
    assert ok is False

def test_validate_raw_lead_missing_source_type():
    ok, reason = validate_raw_lead({"business_name": "Test Co"})
    assert ok is False
    assert "source_type" in reason


# ── clean_empty_values ────────────────────────────────────────────────────────

def test_clean_empty_values_removes_none():
    result = clean_empty_values({"a": "hello", "b": None, "c": "", "d": 0})
    assert "b" not in result
    assert "c" not in result
    assert result["a"] == "hello"
    assert result["d"] == 0
