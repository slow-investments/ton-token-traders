import pytest

from ton_token_traders.period import parse_period


@pytest.mark.parametrize(
    ("text", "seconds"),
    [("1h", 3600), ("24h", 86400), ("7d", 7 * 86400), ("2w", 14 * 86400), (" 3D ", 3 * 86400)],
)
def test_parse_period(text, seconds):
    assert parse_period(text) == seconds


@pytest.mark.parametrize("text", ["", "7", "d", "7m", "0d", "-1d", "1.5d", "week"])
def test_parse_period_rejects_bad_input(text):
    with pytest.raises(ValueError):
        parse_period(text)
