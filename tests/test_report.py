import csv

from ton_token_traders.addresses import to_friendly
from ton_token_traders.report import aggregate, format_report, write_csv
from ton_token_traders.trades import BUY, SELL, Trade

ALICE = "0:" + "A" * 64
BOB = "0:" + "B" * 64
UNIT = 10**9


def trade(trader, side, tokens, ton=None, action_id="x"):
    return Trade(action_id, 1000, trader, side, tokens * UNIT, None if ton is None else ton * UNIT, "dedust")


TRADES = [
    trade(ALICE, BUY, 100, ton=2),
    trade(ALICE, BUY, 50, ton=1),
    trade(ALICE, SELL, 30, ton=None),  # sold for another jetton
    trade(BOB, SELL, 500, ton=9),
]


def by_trader(trades):
    return {stats.trader: stats for stats in aggregate(trades)}


def test_aggregate_sums_per_wallet():
    stats = by_trader(TRADES)
    alice, bob = stats[ALICE], stats[BOB]
    assert (alice.bought, alice.sold, alice.buys, alice.sells) == (150 * UNIT, 30 * UNIT, 2, 1)
    assert (alice.ton_spent, alice.ton_received, alice.net) == (3 * UNIT, 0, 120 * UNIT)
    assert (bob.bought, bob.sold, bob.ton_received, bob.net) == (0, 500 * UNIT, 9 * UNIT, -500 * UNIT)


def test_report_lists_buyers_and_sellers_by_volume():
    report = format_report(aggregate(TRADES), symbol="ARBUZ", decimals=9, top=10)
    assert "Traders: 2  (buyers: 1, sellers: 2)" in report
    assert "Bought:  150.00 ARBUZ in 2 swaps, 3.00 TON spent" in report
    assert "Sold:    530.00 ARBUZ in 2 swaps, 9.00 TON received" in report

    buyers, sellers = report.split("Top sellers")
    alice, bob = (to_friendly(address, bounceable=False) for address in (ALICE, BOB))
    assert alice in buyers and bob not in buyers
    assert "+120.00" in buyers
    assert sellers.index(bob) < sellers.index(alice)  # Bob sold more, so he is listed first
    assert "-500.00" in sellers


def test_report_respects_top_limit():
    report = format_report(aggregate(TRADES), symbol="ARBUZ", decimals=9, top=1)
    assert "Top sellers (1 of 2)" in report
    assert to_friendly(ALICE, bounceable=False) not in report.split("Top sellers")[1]


def test_report_without_trades():
    report = format_report([], symbol="ARBUZ", decimals=9, top=10)
    assert "Traders: 0" in report
    assert report.count("none") == 2


def test_write_csv(tmp_path):
    path = tmp_path / "traders.csv"
    write_csv(str(path), aggregate(TRADES), decimals=9)
    with open(path, newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert [row["wallet"] for row in rows] == [to_friendly(a, bounceable=False) for a in (BOB, ALICE)]
    alice = rows[1]
    assert (float(alice["bought"]), float(alice["sold"]), float(alice["net"])) == (150.0, 30.0, 120.0)
    assert (alice["buys"], alice["sells"], float(alice["ton_spent"])) == ("2", "1", 3.0)
