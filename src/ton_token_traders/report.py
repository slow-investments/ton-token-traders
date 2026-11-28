"""Aggregation of trades per wallet and rendering of the buyers/sellers report."""

import csv
from collections.abc import Iterable
from dataclasses import dataclass

from .addresses import to_friendly
from .trades import BUY, Trade

_NANO = 10**9


@dataclass
class TraderStats:
    trader: str  # raw address
    bought: int = 0  # token units
    sold: int = 0
    buys: int = 0  # number of swaps
    sells: int = 0
    ton_spent: int = 0  # nanotons, only swaps directly against TON
    ton_received: int = 0

    @property
    def net(self) -> int:
        """Token units accumulated (positive) or distributed (negative) over the period."""
        return self.bought - self.sold


def aggregate(trades: Iterable[Trade]) -> list[TraderStats]:
    """Sum up trades per wallet."""
    by_trader: dict[str, TraderStats] = {}
    for trade in trades:
        stats = by_trader.setdefault(trade.trader, TraderStats(trade.trader))
        if trade.side == BUY:
            stats.bought += trade.token_amount
            stats.buys += 1
            stats.ton_spent += trade.ton_amount or 0
        else:
            stats.sold += trade.token_amount
            stats.sells += 1
            stats.ton_received += trade.ton_amount or 0
    return list(by_trader.values())


def _amount(units: int, decimals: int) -> str:
    return f"{units / 10**decimals:,.2f}"


def _wallet(address: str) -> str:
    return to_friendly(address, bounceable=False)


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    """Render a text table: first two columns left-aligned, the rest right-aligned."""
    widths = [max(len(row[i]) for row in [headers, *rows]) for i in range(len(headers))]

    def line(cells: list[str]) -> str:
        parts = [cell.ljust(width) if i < 2 else cell.rjust(width) for i, (cell, width) in enumerate(zip(cells, widths))]
        return "  ".join(parts).rstrip()

    return [line(headers), "  ".join("-" * width for width in widths), *(line(row) for row in rows)]


def format_report(stats: list[TraderStats], *, symbol: str, decimals: int, top: int) -> str:
    """Render the summary plus the top buyers and top sellers tables."""
    buyers = sorted((s for s in stats if s.bought), key=lambda s: s.bought, reverse=True)
    sellers = sorted((s for s in stats if s.sold), key=lambda s: s.sold, reverse=True)

    lines = [
        f"Traders: {len(stats)}  (buyers: {len(buyers)}, sellers: {len(sellers)})",
        f"Bought:  {_amount(sum(s.bought for s in stats), decimals)} {symbol}"
        f" in {sum(s.buys for s in stats)} swaps, {_amount(sum(s.ton_spent for s in stats), 9)} TON spent",
        f"Sold:    {_amount(sum(s.sold for s in stats), decimals)} {symbol}"
        f" in {sum(s.sells for s in stats)} swaps, {_amount(sum(s.ton_received for s in stats), 9)} TON received",
    ]

    sections = [
        (f"Top buyers ({min(top, len(buyers))} of {len(buyers)})", buyers, "Bought", "Buys", "TON spent"),
        (f"Top sellers ({min(top, len(sellers))} of {len(sellers)})", sellers, "Sold", "Sells", "TON received"),
    ]
    for title, traders, amount_header, count_header, ton_header in sections:
        lines += ["", title]
        if not traders:
            lines.append("  none")
            continue
        rows = []
        for rank, s in enumerate(traders[:top], start=1):
            is_buy = amount_header == "Bought"
            rows.append(
                [
                    str(rank),
                    _wallet(s.trader),
                    _amount(s.bought if is_buy else s.sold, decimals),
                    str(s.buys if is_buy else s.sells),
                    _amount(s.ton_spent if is_buy else s.ton_received, 9),
                    f"{s.net / 10**decimals:+,.2f}",
                ]
            )
        headers = ["#", "Wallet", f"{amount_header} {symbol}", count_header, ton_header, f"Net {symbol}"]
        lines += _table(headers, rows)

    lines += ["", "TON columns count only swaps made directly against TON; Net = bought - sold over the period."]
    return "\n".join(lines)


def write_csv(path: str, stats: list[TraderStats], *, decimals: int) -> None:
    """Write every trader's totals to a CSV file, largest turnover first."""
    scale = 10**decimals
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["wallet", "bought", "sold", "net", "buys", "sells", "ton_spent", "ton_received"])
        for s in sorted(stats, key=lambda s: s.bought + s.sold, reverse=True):
            writer.writerow(
                [
                    _wallet(s.trader),
                    s.bought / scale,
                    s.sold / scale,
                    s.net / scale,
                    s.buys,
                    s.sells,
                    s.ton_spent / _NANO,
                    s.ton_received / _NANO,
                ]
            )
