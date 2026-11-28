"""Parsing of the analysis period given on the command line."""

import re

_UNIT_SECONDS = {"h": 3600, "d": 86400, "w": 7 * 86400}
_PERIOD_RE = re.compile(r"^(\d+)([hdw])$")


def parse_period(text: str) -> int:
    """Convert a period like '24h', '7d' or '2w' into seconds."""
    match = _PERIOD_RE.match(text.strip().lower())
    if not match:
        raise ValueError(f"invalid period {text!r}: expected a number followed by h, d or w, e.g. 7d")
    count = int(match.group(1))
    if count == 0:
        raise ValueError("period must be greater than zero")
    return count * _UNIT_SECONDS[match.group(2)]
