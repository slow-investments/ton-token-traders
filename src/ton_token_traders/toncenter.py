"""Access to the TON Center v3 indexer API: jetton metadata and parsed on-chain actions."""

import os
from collections.abc import Iterator
from dataclasses import dataclass

from .http import JsonApi

TONCENTER_URL = "https://toncenter.com/api/v3"
API_KEY_ENV = "TONCENTER_API_KEY"
# Without an API key TON Center allows about one request per second.
_MIN_INTERVAL_ANONYMOUS = 1.1
_MIN_INTERVAL_WITH_KEY = 0.15
PAGE_SIZE = 1000


@dataclass(frozen=True)
class JettonInfo:
    address: str  # raw form
    symbol: str
    name: str
    decimals: int


def toncenter_api(api_key: str | None = None) -> JsonApi:
    api_key = api_key or os.environ.get(API_KEY_ENV)
    if api_key:
        return JsonApi(TONCENTER_URL, min_interval=_MIN_INTERVAL_WITH_KEY, headers={"X-API-Key": api_key})
    return JsonApi(TONCENTER_URL, min_interval=_MIN_INTERVAL_ANONYMOUS)


def fetch_jetton_info(api: JsonApi, token: str) -> JettonInfo | None:
    """Return the jetton's metadata, or None if the address is not a known jetton master."""
    masters = api.get("/jetton/masters", {"address": token, "limit": 1}).get("jetton_masters") or []
    if not masters:
        return None
    content = masters[0].get("jetton_content") or {}
    try:
        decimals = int(content.get("decimals") or 9)
    except ValueError:
        decimals = 9
    return JettonInfo(
        address=masters[0]["address"],
        symbol=content.get("symbol") or "?",
        name=content.get("name") or "?",
        decimals=decimals,
    )


def iter_pages(
    api: JsonApi, path: str, key: str, params: dict, *, page_size: int = PAGE_SIZE
) -> Iterator[dict]:
    """Yield whole response pages of an offset-paginated endpoint until ``key`` runs out.

    Whole pages are yielded (not rows) because each carries its own ``address_book``.
    """
    offset = 0
    while True:
        page = api.get(path, {**params, "limit": page_size, "offset": offset})
        rows = page.get(key) or []
        if rows:
            yield page
        if len(rows) < page_size:
            return
        offset += page_size


def iter_actions(
    api: JsonApi,
    account: str,
    start: int,
    end: int,
    *,
    action_type: str = "jetton_swap",
    page_size: int = PAGE_SIZE,
) -> Iterator[dict]:
    """Yield the account's actions of one type finished within [start, end], oldest first."""
    params = {
        "account": account,
        "action_type": action_type,
        "start_utime": start,
        "end_utime": end,
        "limit": page_size,
        "sort": "asc",
    }
    cursor = None
    while True:
        page = api.get("/actions", {**params, "cursor": cursor} if cursor else params)
        actions = page.get("actions") or []
        yield from actions
        cursor = page.get("next_cursor")
        if not cursor or not actions:
            return
