from datetime import date

import httpx
import pytest

from data_sync.client import SensorBioClient, SensorBioError


def make_client(handler, max_retries=2):
    sleeps: list[float] = []
    client = SensorBioClient(api_key="test-key", base_url="https://api.test", min_interval_s=0,
                             max_retries=max_retries, transport=httpx.MockTransport(handler),
                             sleep=sleeps.append)
    return client, sleeps


def test_sends_api_key_and_parses_json():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers["authorization"]
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json={"activity": {"value": 1}})

    client, _ = make_client(handler)
    assert client.scores("u1", date(2026, 12, 3)) == {"activity": {"value": 1}}
    assert seen["auth"] == "APIKey test-key"
    assert seen["params"] == {"user_id": "u1", "date": "2026-12-03"}


def test_steps_requests_daily_granularity():
    def handler(request):
        assert request.url.params["granularity"] == "day"
        return httpx.Response(200, json={"metrics": []})

    client, _ = make_client(handler)
    assert client.steps("u1", date(2026, 12, 3)) == {"metrics": []}


def test_204_returns_none():
    client, _ = make_client(lambda r: httpx.Response(204))
    assert client.sleep("u1", date(2026, 12, 3)) is None


def test_retries_transient_errors_then_succeeds():
    responses = iter([httpx.Response(503), httpx.Response(429, headers={"retry-after": "1"}),
                      httpx.Response(200, json={"ok": True})])
    client, sleeps = make_client(lambda r: next(responses))
    assert client.get("/v1/scores", {}) == {"ok": True}
    assert 1.0 in sleeps  # honoured Retry-After


def test_gives_up_after_max_retries():
    client, _ = make_client(lambda r: httpx.Response(500), max_retries=1)
    with pytest.raises(SensorBioError) as err:
        client.get("/v1/scores", {})
    assert err.value.status == 500


def test_network_errors_are_retried_and_reported():
    def handler(request):
        raise httpx.ConnectError("down")

    client, _ = make_client(handler, max_retries=1)
    with pytest.raises(SensorBioError) as err:
        client.get("/v1/scores", {})
    assert err.value.status is None


def test_client_error_message_has_no_body_or_user_id():
    client, _ = make_client(lambda r: httpx.Response(400, json={"secret_value": 123}))
    with pytest.raises(SensorBioError) as err:
        client.scores("user-abc", date(2026, 12, 3))
    message = str(err.value)
    assert "123" not in message and "user-abc" not in message and "400" in message


def test_user_names_paginates_and_keeps_only_names():
    def handler(request):
        page = int(request.url.params["page"])
        user = {"id": f"u{page}", "name": f"Name {page}", "email": "x@example.com", "weight": 70}
        return httpx.Response(200, json={"users": [user], "pagination": {"available_pages": 2}})

    client, _ = make_client(handler)
    assert client.user_names() == {"u1": "Name 1", "u2": "Name 2"}


def test_activities_follow_pages_and_filter_window():
    pages = {
        "0": {"data": [{"name": "A", "timestamp": 5}, {"name": "B", "timestamp": 10}],
              "links": {"next": "https://api.test/v1/activities?last-timestamp=10&limit=100"}},
        "10": {"data": [{"name": "C", "timestamp": 20}, {"name": "D", "timestamp": 99}],
               "links": {"next": "https://api.test/v1/activities?last-timestamp=99&limit=100"}},
    }

    def handler(request):
        return httpx.Response(200, json=pages[request.url.params["last-timestamp"]])

    client, _ = make_client(handler)
    names = [a["name"] for a in client.activities("u1", since_ms=0, until_ms=50)]
    assert names == ["A", "B", "C"]  # D is past the window, and paging stopped there


def test_activities_stop_when_no_next_link():
    client, _ = make_client(lambda r: httpx.Response(200, json={"data": [], "links": {}}))
    assert list(client.activities("u1", 0, 100)) == []


def test_request_url_loggers_are_silenced():
    import logging
    import data_sync.client  # noqa: F401
    assert all(logging.getLogger(n).getEffectiveLevel() >= logging.WARNING for n in ("httpx", "httpcore"))
