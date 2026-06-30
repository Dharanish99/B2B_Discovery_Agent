from types import SimpleNamespace

from services.observability.search_trace_service import SearchTraceService


def _settings(**overrides):
    defaults = {
        "SEARCH_TRACE_ENABLED": True,
        "SEARCH_TRACE_STORE_DB": True,
        "SEARCH_TRACE_LOG_CONSOLE": False,
        "SEARCH_TRACE_MAX_EVENTS_PER_SEARCH": 500,
        "TRACE_REDACT_KEYS": "token,api_key,password,authorization,cookie,secret",
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_disabled_tracing_noops(monkeypatch):
    monkeypatch.setattr("services.observability.search_trace_service.get_settings", lambda: _settings(SEARCH_TRACE_ENABLED=False))
    called = {"count": 0}
    monkeypatch.setattr("repositories.search_trace_repository.create_event", lambda event: called.__setitem__("count", called["count"] + 1))

    SearchTraceService().record_event(
        search_id="s1",
        stage="system",
        event_type="info",
        status="completed",
        severity="info",
        message="noop",
    )

    assert called["count"] == 0


def test_record_event_redacts_and_increments(monkeypatch):
    monkeypatch.setattr("services.observability.search_trace_service.get_settings", lambda: _settings())
    monkeypatch.setattr("repositories.search_trace_repository.count_events", lambda search_id: 0)
    monkeypatch.setattr("repositories.search_trace_repository.get_next_event_index", lambda search_id: 1)
    monkeypatch.setattr("repositories.search_trace_repository.update_trace_summary", lambda *args, **kwargs: None)
    created = []
    monkeypatch.setattr("repositories.search_trace_repository.create_event", lambda event: created.append(event))

    svc = SearchTraceService()
    svc.record_event(
        search_id="s2",
        stage="source_router",
        event_type="decision",
        status="completed",
        severity="info",
        message="Decision",
        metadata={"token": "secret", "safe": "value"},
    )

    assert created[0]["event_index"] >= 1
    assert created[0]["metadata"]["token"] == "[REDACTED]"
    assert created[0]["metadata"]["safe"] == "value"


def test_db_insert_failure_does_not_raise(monkeypatch):
    monkeypatch.setattr("services.observability.search_trace_service.get_settings", lambda: _settings())
    monkeypatch.setattr("repositories.search_trace_repository.count_events", lambda search_id: 0)
    monkeypatch.setattr("repositories.search_trace_repository.get_next_event_index", lambda search_id: 1)

    def _raise(_event):
        raise RuntimeError("db down")

    monkeypatch.setattr("repositories.search_trace_repository.create_event", _raise)

    SearchTraceService().record_warning("s3", "worker", "warning")
