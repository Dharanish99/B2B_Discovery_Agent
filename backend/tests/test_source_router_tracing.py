from types import SimpleNamespace

from services.discovery.source_router import SourceRouter


def test_source_router_records_selected_and_skipped_sources(monkeypatch):
    settings = SimpleNamespace(
        APIFY_ENABLED=False,
        APIFY_JUSTDIAL_ENABLED=False,
        APIFY_INDIAMART_ENABLED=False,
        APIFY_TOKEN="",
        DEEP_SEARCH_ENABLED=False,
        FORUM_SIGNALS_ENABLED=False,
        STARTUP_SOURCES_ENABLED=False,
        TRACXN_ENABLED=False,
        TRACXN_API_KEY="",
        TRACXN_API_BASE_URL="",
        STARTUP_INDIA_ENABLED=False,
        APIFY_TRACXN_ENABLED=False,
    )
    monkeypatch.setattr("config.settings.get_settings", lambda: settings)

    recorded = []

    class Trace:
        def record_decision(self, **kwargs):
            recorded.append(kwargs)

    monkeypatch.setattr("services.observability.search_trace_service.get_search_trace_service", lambda: Trace())

    decision = SourceRouter().select_sources(
        {"target_industries": ["manufacturer", "supplier"]},
        search_mode="normal",
        search_id="search-1",
    )

    assert decision.search_type == "b2b_supplier_or_manufacturer"
    assert recorded
    metadata = recorded[0]["metadata"]
    assert metadata["detected_search_type"] == "b2b_supplier_or_manufacturer"
    assert "google_places" in metadata["selected_sources"]
    assert any(item["source"] == "apify_indiamart" for item in metadata["skipped_sources"])
