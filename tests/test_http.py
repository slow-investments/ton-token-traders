import io
import json
import urllib.error

import pytest

from ton_token_traders.http import ApiError, JsonApi


class FakeTransport:
    """Stands in for urlopen: replays queued responses and records requests and sleeps."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.urls = []
        self.sleeps = []
        self.now = 0.0

    def urlopen(self, request, timeout):
        self.urls.append(request.full_url)
        response = self.responses.pop(0)
        if isinstance(response, int):
            raise urllib.error.HTTPError(request.full_url, response, "error", {}, io.BytesIO(b"oops"))
        return io.BytesIO(json.dumps(response).encode())

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self):
        return self.now


def make_api(transport, **kwargs):
    return JsonApi(
        "https://api.example/v1/",
        urlopen=transport.urlopen,
        sleep=transport.sleep,
        clock=transport.clock,
        **kwargs,
    )


def test_get_builds_url_and_decodes_json():
    transport = FakeTransport([{"ok": True}])
    result = make_api(transport).get("/items", {"limit": 5, "type": ["a", "b"]})
    assert result == {"ok": True}
    assert transport.urls == ["https://api.example/v1/items?limit=5&type=a&type=b"]


def test_retries_on_rate_limit():
    transport = FakeTransport([429, 503, {"ok": True}])
    assert make_api(transport).get("/items") == {"ok": True}
    assert len(transport.urls) == 3
    assert transport.sleeps == [2.0, 4.0]


def test_gives_up_after_retries():
    transport = FakeTransport([429, 429, 429])
    with pytest.raises(ApiError, match="HTTP 429"):
        make_api(transport, retries=2).get("/items")


def test_client_errors_are_not_retried():
    transport = FakeTransport([404, {"ok": True}])
    with pytest.raises(ApiError, match="HTTP 404"):
        make_api(transport).get("/items")
    assert len(transport.urls) == 1


def test_requests_are_spaced_by_min_interval():
    transport = FakeTransport([{}, {}, {}])
    api = make_api(transport, min_interval=1.0)
    for _ in range(3):
        api.get("/items")
    assert transport.sleeps == [1.0, 1.0]
