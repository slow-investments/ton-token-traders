import pytest

from ton_token_traders.addresses import to_friendly, to_raw

# ARBUZ jetton master, as shown by explorers.
FRIENDLY = "EQAM2KWDp9lN0YvxvfSbI0ryjBXwM70rakpNIHbuETatRWA1"
RAW = "0:0CD8A583A7D94DD18BF1BDF49B234AF28C15F033BD2B6A4A4D2076EE1136AD45"


def test_friendly_to_raw():
    assert to_raw(FRIENDLY) == RAW


def test_raw_is_normalized_to_upper_case():
    assert to_raw(RAW.lower()) == RAW


def test_raw_to_friendly():
    assert to_friendly(RAW) == FRIENDLY


def test_non_bounceable_form_round_trips():
    non_bounceable = to_friendly(RAW, bounceable=False)
    assert non_bounceable.startswith("UQ")
    assert to_raw(non_bounceable) == RAW


def test_masterchain_address_round_trips():
    raw = "-1:" + "5" * 64
    assert to_raw(to_friendly(raw)) == raw


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "not-an-address",
        "0:1234",
        "x:" + "0" * 64,
        FRIENDLY[:-1] + "2",  # broken checksum
        FRIENDLY[:-4],
    ],
)
def test_invalid_addresses_are_rejected(bad):
    with pytest.raises(ValueError):
        to_raw(bad)
