"""Command-line entry point."""

import argparse
import sys
import time

from .addresses import to_friendly, to_raw
from .http import ApiError
from .period import parse_period
from .pools import find_pools, geckoterminal_api


def _period_arg(text: str) -> int:
    try:
        return parse_period(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ton-token-traders",
        description="Show who bought and who sold a TON jetton on DEXes over a given period.",
    )
    parser.add_argument("token", help="jetton master address (EQ…/UQ… or raw 0:… form)")
    parser.add_argument(
        "-p",
        "--period",
        type=_period_arg,
        default=parse_period("7d"),
        metavar="PERIOD",
        help="how far back to look: a number followed by h, d or w (default: 7d)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        token = to_raw(args.token)
    except ValueError as exc:
        parser.error(str(exc))
    end = int(time.time())
    start = end - args.period
    print(f"token:  {to_friendly(token)}")
    print(f"period: {time.strftime('%Y-%m-%d %H:%M', time.gmtime(start))}"
          f" … {time.strftime('%Y-%m-%d %H:%M', time.gmtime(end))} UTC")

    try:
        pools = find_pools(geckoterminal_api(), token)
    except ApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not pools:
        print("No DEX pools found for this token.")
        return 0
    print(f"pools:  {len(pools)}")
    for pool in pools:
        print(f"  {to_friendly(pool.address)}  {pool.dex:<12} {pool.name:<28} ${pool.reserve_usd:>12,.2f}")
    return 0
