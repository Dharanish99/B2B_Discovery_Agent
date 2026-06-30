from services.observability.redaction import redact_sensitive_data, safe_metadata, sanitize_url


def test_sensitive_keys_are_redacted():
    data = {
        "token": "abc",
        "api_key": "secret",
        "Authorization": "Bearer abc.def",
        "nested": {"APIFY_TOKEN": "apify-token"},
    }

    redacted = redact_sensitive_data(data)

    assert redacted["token"] == "[REDACTED]"
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["Authorization"] == "[REDACTED]"
    assert redacted["nested"]["APIFY_TOKEN"] == "[REDACTED]"


def test_long_html_is_trimmed_and_not_stored_raw():
    metadata = safe_metadata({"html": "<html>" + ("x" * 2000) + "</html>", "safe": "ok"})

    assert metadata["html"] == "[REDACTED]"
    assert metadata["safe"] == "ok"


def test_url_query_is_removed():
    assert sanitize_url("https://example.com/path?a=secret#frag") == "https://example.com/path"
