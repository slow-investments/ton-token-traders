"""Command-line entry point."""

import argparse
import time

from .period import parse_period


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
    args = build_parser().parse_args(argv)
    end = int(time.time())
    start = end - args.period
    print(f"token:  {args.token}")
    print(f"period: {time.strftime('%Y-%m-%d %H:%M', time.gmtime(start))}"
          f" … {time.strftime('%Y-%m-%d %H:%M', time.gmtime(end))} UTC")
    return 0
