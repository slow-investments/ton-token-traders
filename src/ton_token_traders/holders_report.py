"""Rendering of the holders history: a plain data structure (for JSON and the chart) and text."""

import time

from .addresses import to_friendly
from .holders import DOWN, ENTERED, LEFT, SAME, UP, Change, History
from .labels import DEX, address_kind, display_name, friendly
from .ledger import AddressInfo
from .toncenter import JettonInfo

_MARKS = {UP: "↑", DOWN: "↓", ENTERED: "+", LEFT: "-", SAME: "="}


def format_duration(seconds: int) -> str:
    """Compact duration: 86400 -> '1d', 10800 -> '3h', 5400 -> '90m'."""
    for unit, size in (("w", 7 * 86400), ("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size and seconds % size == 0:
            return f"{seconds // size}{unit}"
    return f"{seconds}s"


def _format_time(timestamp: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(timestamp))


def history_to_dict(
    history: History, jetton: JettonInfo, addresses: dict[str, AddressInfo], *, step: int
) -> dict:
    """Convert the history into JSON-ready data; amounts are in whole tokens, holders are keyed by address."""
    scale = 10**jetton.decimals

    def amount(units: int) -> float:
        return round(units / scale, jetton.decimals)

    def key(holder: str) -> str:
        return friendly(holder, addresses.get(holder))

    def describe(holder: str) -> dict:
        info = addresses.get(holder)
        return {"name": display_name(holder, info), "kind": address_kind(info), "domain": info.domain if info else None}

    def change_to_dict(change: Change) -> dict:
        flows = change.flows
        result = {
            "holder": key(change.holder),
            "kind": change.kind,
            "rank_from": change.rank_from,
            "rank_to": change.rank_to,
            "balance_from": amount(change.balance_from),
            "balance_to": amount(change.balance_to),
            "delta": amount(change.delta),
            "bought": amount(flows.bought),
            "sold": amount(flows.sold),
            "received": amount(flows.received),
            "sent": amount(flows.sent),
            "partners": [
                {
                    "holder": key(partner) if partner else None,
                    "name": display_name(partner, addresses.get(partner)) if partner else None,
                    "amount": amount(net),
                }
                for partner, net in flows.partners
            ],
        }
        result["cause"] = _cause(result, address_kind(addresses.get(change.holder)))
        return result

    snapshots = history.snapshots
    return {
        "token": {
            "address": to_friendly(jetton.address),
            "symbol": jetton.symbol,
            "name": jetton.name,
            "decimals": jetton.decimals,
        },
        "top": history.top,
        "period": {"from": snapshots[0].time, "to": snapshots[-1].time, "step": step},
        "warnings": history.warnings,
        "holders": {key(holder): describe(holder) for holder in history.tracked},
        "snapshots": [
            {
                "time": snapshot.time,
                "top": [
                    {"rank": rank, "holder": key(holder), "balance": amount(snapshot.balances[holder])}
                    for rank, holder in enumerate(snapshot.top(history.top), start=1)
                ],
            }
            for snapshot in snapshots
        ],
        # Rank and balance of every tracked holder at every snapshot, including while outside the top.
        "tracks": {
            key(holder): [
                {"rank": snapshot.rank(holder), "balance": amount(snapshot.balances.get(holder, 0))}
                for snapshot in snapshots
            ]
            for holder in history.tracked
        },
        "intervals": [
            {"from": before.time, "to": after.time, "changes": [change_to_dict(change) for change in changes]}
            for before, after, changes in zip(snapshots, snapshots[1:], history.intervals)
        ],
    }


def _number(value: float) -> str:
    return f"{value:,.2f}"


def _signed(value: float) -> str:
    return f"{value:+,.2f}"


def _cause(change: dict, kind: str) -> str:
    """Explain a balance change: 'bought 1,000.00, received 50.00 from fond.ton'."""
    if not change["delta"] and not any(change[field] for field in ("bought", "sold", "received", "sent")):
        return "balance unchanged, moved by others"
    if kind == DEX:
        # For a pool every transfer is a trade or a liquidity operation of somebody else.
        return f"in {_number(change['received'])}, out {_number(change['sent'])} (trades and liquidity)"
    parts = []
    if change["bought"]:
        parts.append(f"bought {_number(change['bought'])}")
    if change["sold"]:
        parts.append(f"sold {_number(change['sold'])}")
    for field, sign, word in (("received", 1, "from"), ("sent", -1, "to")):
        if not change[field]:
            continue
        names = [
            partner["name"] or ("mint" if sign > 0 else "burn")
            for partner in change["partners"]
            if partner["amount"] * sign > 0
        ]
        text = f"{field} {_number(change[field])}"
        if names:
            text += f" {word} {names[0]}" + (" and others" if len(names) > 1 else "")
        parts.append(text)
    return ", ".join(parts)


def _place(rank: int | None) -> str:
    return "none" if rank is None else f"#{rank}"


def _move(change: dict, top: int) -> str:
    rank_from, rank_to, place = change["rank_from"], change["rank_to"], _place
    if change["kind"] == ENTERED:
        return f"new {place(rank_to)} (was {place(rank_from)})"
    if change["kind"] == LEFT:
        return f"out, now {place(rank_to)} (was {place(rank_from)})"
    if change["kind"] == SAME:
        return place(rank_to)
    return f"{place(rank_from)} -> {place(rank_to)}"


def format_history(data: dict) -> str:
    """Render the output of :func:`history_to_dict` as text."""
    token, period, top = data["token"], data["period"], data["top"]
    holders, tracks, snapshots = data["holders"], data["tracks"], data["snapshots"]
    symbol = token["symbol"]
    lines = [
        f"Token:    {symbol} ({token['name']})  {token['address']}",
        f"Period:   {_format_time(period['from'])} … {_format_time(period['to'])} UTC,"
        f" {len(snapshots)} snapshots every {format_duration(period['step'])}",
    ]
    lines += [f"Warning:  {warning}" for warning in data["warnings"]]

    # Holders of the final top first, then those who were in the top earlier.
    final = [entry["holder"] for entry in snapshots[-1]["top"]]
    order = final + [holder for holder in holders if holder not in final]
    rows = []
    for holder in order:
        first, last = tracks[holder][0], tracks[holder][-1]

        def place(point: dict) -> str:
            if point["rank"] is None:
                return "-"
            return f"#{point['rank']}" if point["rank"] <= top else f"(#{point['rank']})"

        rows.append(
            [
                place(first),
                place(last),
                holders[holder]["name"],
                _number(first["balance"]),
                _number(last["balance"]),
                _signed(last["balance"] - first["balance"]),
            ]
        )
    headers = ["Was", "Now", "Holder", f"{symbol} was", f"{symbol} now", "Change"]
    widths = [max(len(row[i]) for row in [headers, *rows]) for i in range(len(headers))]

    def table_line(cells: list[str]) -> str:
        return "  ".join(cell.ljust(width) if i < 3 else cell.rjust(width) for i, (cell, width) in enumerate(zip(cells, widths))).rstrip()

    lines += ["", f"Top {top} holders: start and end of the period (places in brackets are outside the top)"]
    lines += [table_line(headers), "  ".join("-" * width for width in widths), *(table_line(row) for row in rows)]

    lines += ["", "Changes between snapshots  (↑ up, ↓ down, + entered the top, - left the top, = same place, ~ moved by others)"]
    for interval in data["intervals"]:
        title = f"{_format_time(interval['from'])} -> {_format_time(interval['to'])}"
        if not interval["changes"]:
            lines.append(f"{title}: no changes")
            continue
        lines.append(title)
        for change in interval["changes"]:
            if not change["delta"]:
                continue
            lines.append(
                f"  {_MARKS[change['kind']]} {_move(change, top):<26} {holders[change['holder']]['name']:<24}"
                f" {_signed(change['delta']):>16}  {change['cause']}"
            )
        shifted = [
            f"{holders[change['holder']]['name']} {_place(change['rank_from'])} -> {_place(change['rank_to'])}"
            for change in interval["changes"]
            if not change["delta"]
        ]
        if shifted:
            lines.append("  ~ shifted by others, balance unchanged: " + ", ".join(shifted))
    return "\n".join(lines)
