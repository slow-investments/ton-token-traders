"""Command-line entry point."""

import argparse
import sys
import time

from .addresses import to_friendly, to_raw
from .http import ApiError
from .period import parse_period
from .pools import Pool, find_pools, geckoterminal_api
from .report import aggregate, format_report, write_csv
from .toncenter import API_KEY_ENV, fetch_jetton_info, toncenter_api
from .trades import collect_trades


def _period_arg(text: str) -> int:
    try:
        return parse_period(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("token", help="jetton master address (EQ…/UQ… or raw 0:… form)")
    parser.add_argument(
        "-p",
        "--period",
        type=_period_arg,
        default=parse_period("7d"),
        metavar="PERIOD",
        help="how far back to look: a number followed by h, d or w (default: 7d)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ton-token-traders",
        description="Analyse who trades and who holds a TON jetton.",
        epilog=f"Set {API_KEY_ENV} to use a TON Center API key (higher rate limit than anonymous access).",
    )
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    traders = commands.add_parser(
        "traders",
        help="who bought and who sold the jetton on DEXes",
        description="Show who bought and who sold a TON jetton on DEXes over a given period.",
    )
    _add_common_arguments(traders)
    traders.add_argument("-n", "--top", type=int, default=20, metavar="N", help="rows per table (default: 20)")
    traders.add_argument("--csv", metavar="FILE", help="also write the totals of every trader to a CSV file")
    traders.set_defaults(run=run_traders)
    return parser


def _format_time(timestamp: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(timestamp))


def _log(message: str) -> None:
    """Progress goes to stderr so that stdout holds only the report."""
    print(message, file=sys.stderr, flush=True)


def run_traders(args: argparse.Namespace, token: str) -> int:
    end = int(time.time())
    start = end - args.period
    toncenter = toncenter_api()

    jetton = fetch_jetton_info(toncenter, token)
    if jetton is None:
        print(f"error: {to_friendly(token)} is not a known jetton master", file=sys.stderr)
        return 1

    _log("Looking up DEX pools…")
    pools = find_pools(geckoterminal_api(), token)
    if not pools:
        print(f"No DEX pools found for {jetton.symbol}.")
        return 0

    _log(f"Scanning swaps in {len(pools)} pools…")

    def on_pool(pool: Pool, swaps: int) -> None:
        _log(f"  {pool.dex:<12} {pool.name:<28} {swaps:>6} swaps")

    scan = collect_trades(toncenter, pools, token, start, end, on_pool=on_pool)
    stats = aggregate(scan.trades)

    print(f"Token:   {jetton.symbol} ({jetton.name})  {to_friendly(token)}")
    print(f"Period:  {_format_time(start)} … {_format_time(end)} UTC")
    print(f"Pools:   {len(pools)}")
    print(f"Swaps:   {len(scan.trades)} trades"
          f"  (skipped: {scan.failed} failed, {scan.transit} routed through the token)")
    print(format_report(stats, symbol=jetton.symbol, decimals=jetton.decimals, top=args.top))

    if args.csv:
        write_csv(args.csv, stats, decimals=jetton.decimals)
        _log(f"Saved {len(stats)} traders to {args.csv}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.top < 1:
        parser.error("--top must be at least 1")
    try:
        token = to_raw(args.token)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        return args.run(args, token)
    except ApiError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
