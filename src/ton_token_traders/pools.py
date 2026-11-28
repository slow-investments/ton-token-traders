"""Discovery of the DEX liquidity pools that trade a jetton (via the GeckoTerminal API)."""

from dataclasses import dataclass

from .addresses import to_friendly, to_raw
from .http import JsonApi

GECKOTERMINAL_URL = "https://api.geckoterminal.com/api/v2"
# The free GeckoTerminal API allows about 30 requests per minute.
GECKOTERMINAL_MIN_INTERVAL = 2.1
_MAX_PAGES = 10


@dataclass(frozen=True)
class Pool:
    address: str  # raw form
    name: str
    dex: str
    reserve_usd: float


def geckoterminal_api() -> JsonApi:
    return JsonApi(GECKOTERMINAL_URL, min_interval=GECKOTERMINAL_MIN_INTERVAL)


def parse_pools(payload: dict) -> list[Pool]:
    """Extract pools from one page of a GeckoTerminal ``/tokens/{address}/pools`` response."""
    pools = []
    for item in payload.get("data") or []:
        attributes = item["attributes"]
        dex = ((item.get("relationships") or {}).get("dex") or {}).get("data") or {}
        pools.append(
            Pool(
                address=to_raw(attributes["address"]),
                name=attributes.get("name") or "?",
                dex=dex.get("id") or "?",
                reserve_usd=float(attributes.get("reserve_in_usd") or 0),
            )
        )
    return pools


def find_pools(api: JsonApi, token: str) -> list[Pool]:
    """Return every known pool of the token, largest reserve first."""
    path = f"/networks/ton/tokens/{to_friendly(token)}/pools"
    found: dict[str, Pool] = {}
    for page in range(1, _MAX_PAGES + 1):
        pools = parse_pools(api.get(path, {"page": page}))
        if not pools:
            break
        for pool in pools:
            found.setdefault(pool.address, pool)
    return sorted(found.values(), key=lambda pool: pool.reserve_usd, reverse=True)
