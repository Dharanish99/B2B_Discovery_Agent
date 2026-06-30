from types import SimpleNamespace

from services.discovery.adapters.indiamart_actor_adapter import IndiaMARTActorAdapter
from services.discovery.adapters.justdial_actor_adapter import JustDialActorAdapter


def test_justdial_build_input_uses_validated_schema(monkeypatch):
    settings = SimpleNamespace(
        APIFY_JUSTDIAL_ACTOR_ID="tugelbay/justdial-leads-extractor",
        APIFY_JUSTDIAL_MAX_ITEMS=25,
        APIFY_JUSTDIAL_DETAIL_MODE=False,
    )
    monkeypatch.setattr("config.settings.get_settings", lambda: settings)

    payload = JustDialActorAdapter().build_input(
        {"suggested_keywords": ["Digital Marketing Agencies"]},
        {"target_location": "Mumbai", "search_mode": "normal"},
    )

    assert payload == {
        "category": "Digital Marketing Agencies",
        "city": "Mumbai",
        "maxItems": 25,
        "includeDetails": False,
        "proxyConfiguration": {
            "useApifyProxy": True,
            "apifyProxyGroups": ["RESIDENTIAL"],
            "apifyProxyCountry": "IN",
        },
    }


def test_indiamart_build_input_uses_validated_schema(monkeypatch):
    settings = SimpleNamespace(
        APIFY_INDIAMART_ACTOR_ID="thirdwatch/indiamart-supplier-scraper",
        APIFY_INDIAMART_MAX_ITEMS=25,
    )
    monkeypatch.setattr("config.settings.get_settings", lambda: settings)

    payload = IndiaMARTActorAdapter().build_input(
        {"suggested_keywords": ["steel pipes"], "target_location": ""},
        {"target_location": ""},
    )

    assert payload == {
        "queries": ["steel pipes"],
        "category": "all",
        "location": "",
        "maxResultsPerQuery": 25,
    }
