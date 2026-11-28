"""Minimal JSON-over-HTTP client with rate limiting and retries (standard library only)."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

_RETRY_STATUSES = {429, 500, 502, 503, 504}


class ApiError(RuntimeError):
    """A request failed and retrying did not help."""


class JsonApi:
    """GET JSON from one API host, keeping a minimum interval between requests."""

    def __init__(
        self,
        base_url: str,
        *,
        min_interval: float = 0.0,
        headers: dict[str, str] | None = None,
        retries: int = 5,
        timeout: float = 60.0,
        urlopen=urllib.request.urlopen,
        sleep=time.sleep,
        clock=time.monotonic,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.min_interval = min_interval
        self.headers = {"User-Agent": "ton-token-traders", "Accept": "application/json", **(headers or {})}
        self.retries = retries
        self.timeout = timeout
        self._urlopen = urlopen
        self._sleep = sleep
        self._clock = clock
        self._last_request: float | None = None

    def get(self, path: str, params: dict | None = None):
        url = f"{self.base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params, doseq=True)
        request = urllib.request.Request(url, headers=self.headers)

        for attempt in range(self.retries + 1):
            self._throttle()
            try:
                with self._urlopen(request, timeout=self.timeout) as response:
                    return json.load(response)
            except urllib.error.HTTPError as exc:
                if exc.code not in _RETRY_STATUSES or attempt == self.retries:
                    detail = exc.read().decode("utf-8", "replace")[:300]
                    raise ApiError(f"GET {url} failed: HTTP {exc.code} {detail}") from exc
                delay = _retry_after(exc) or 2.0 * (attempt + 1)
            except (urllib.error.URLError, TimeoutError) as exc:
                if attempt == self.retries:
                    raise ApiError(f"GET {url} failed: {exc}") from exc
                delay = 2.0 * (attempt + 1)
            self._sleep(delay)
        raise AssertionError("unreachable")

    def _throttle(self) -> None:
        now = self._clock()
        if self._last_request is not None:
            wait = self.min_interval - (now - self._last_request)
            if wait > 0:
                self._sleep(wait)
                now += wait
        self._last_request = now


def _retry_after(exc: urllib.error.HTTPError) -> float | None:
    value = exc.headers.get("Retry-After") if exc.headers else None
    try:
        return min(float(value), 60.0) if value else None
    except ValueError:
        return None
