"""Turning indexed swap actions into buys and sells of one jetton."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from .http import JsonApi
from .pools import Pool
from .toncenter import iter_actions

BUY = "buy"
SELL = "sell"

# Jetton wrappers that DEXes use in place of native TON; a swap against one is a swap against TON.
PROXY_TON = frozenset(
    {
        "0:8CDC1D7640AD5EE326527FC1AD0514F468B30DC84B0173F0E155F451B4E11F7C",  # STON.fi v1 pTON
    }
)


@dataclass(frozen=True)
class Trade:
    action_id: str
    time: int  # unix time
    trader: str  # raw address of the wallet that initiated the swap
    side: str  # BUY or SELL, from the trader's point of view
    token_amount: int  # in the jetton's smallest units
    ton_amount: int | None  # nanotons paid or received; None when the other asset is not TON
    dex: str


@dataclass
class TradeScan:
    """Result of scanning pools: the trades plus counters of what was left out."""

    trades: list[Trade] = field(default_factory=list)
    failed: int = 0  # swaps that reverted (the input asset was returned)
    transit: int = 0  # swaps that touched the jetton's pools without the trader buying or selling it


def _asset(address: str | None) -> str | None:
    """Normalize an asset id: None means native TON."""
    if address is None:
        return None
    address = address.upper()
    return None if address in PROXY_TON else address


def swap_assets(action: dict) -> tuple[str | None, str | None]:
    """Return the assets the trader actually gave and received (None means TON).

    These are taken from the transfers, not from the declared route: when a multi-hop
    route breaks half-way the trader is left with an intermediate asset, and when a
    swap reverts the trader gets the input asset back.
    """
    details = action["details"]
    given = details["dex_incoming_transfer"].get("asset", details.get("asset_in"))
    received = details["dex_outgoing_transfer"].get("asset", details.get("asset_out"))
    return _asset(given), _asset(received)


def classify_swap(action: dict, token: str) -> Trade | None:
    """Interpret a ``jetton_swap`` action as a buy or a sell of ``token``.

    Returns None when the trader neither ends up with the token nor gives it away,
    e.g. the token was only an intermediate hop of the route or the swap was refunded.
    """
    details = action["details"]
    asset_in, asset_out = swap_assets(action)
    amount_in = int(details["dex_incoming_transfer"]["amount"])
    amount_out = int(details["dex_outgoing_transfer"]["amount"])

    if asset_out == token and asset_in != token:
        side, token_amount, other_asset, other_amount = BUY, amount_out, asset_in, amount_in
    elif asset_in == token and asset_out != token:
        side, token_amount, other_asset, other_amount = SELL, amount_in, asset_out, amount_out
    else:
        return None

    return Trade(
        action_id=action["action_id"],
        time=int(action["trace_end_utime"]),
        trader=details["sender"].upper(),
        side=side,
        token_amount=token_amount,
        ton_amount=other_amount if other_asset is None else None,
        dex=details.get("dex") or "?",
    )


def scan_actions(actions: Iterable[dict], token: str, scan: TradeScan, seen: set[str]) -> None:
    """Classify actions into ``scan``, skipping ones already seen (shared between pools)."""
    for action in actions:
        if action.get("type") != "jetton_swap" or action["action_id"] in seen:
            continue
        seen.add(action["action_id"])
        if not action.get("success"):
            given, received = swap_assets(action)
            if given == received:  # reverted: the trader got the input asset back
                scan.failed += 1
                continue
            # Otherwise a multi-hop route broke half-way and the trader kept an
            # intermediate asset: a real exchange, classified like any other.
        trade = classify_swap(action, token)
        if trade is None:
            scan.transit += 1
        else:
            scan.trades.append(trade)


def collect_trades(
    api: JsonApi,
    pools: Iterable[Pool],
    token: str,
    start: int,
    end: int,
    *,
    on_pool: Callable[[Pool, int], None] | None = None,
) -> TradeScan:
    """Scan the swaps of every pool within [start, end] and return the token's trades by time."""
    scan = TradeScan()
    seen: set[str] = set()
    for pool in pools:
        before = len(seen)
        scan_actions(iter_actions(api, pool.address, start, end), token, scan, seen)
        if on_pool:
            on_pool(pool, len(seen) - before)
    scan.trades.sort(key=lambda trade: trade.time)
    return scan
