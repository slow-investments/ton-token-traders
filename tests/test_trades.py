from ton_token_traders.pools import Pool
from ton_token_traders.trades import BUY, SELL, TradeScan, classify_swap, collect_trades, scan_actions

TOKEN = "0:0CD8A583A7D94DD18BF1BDF49B234AF28C15F033BD2B6A4A4D2076EE1136AD45"
OTHER = "0:F83F7D94D74B2736821ABE8ABA7183D3411F367B00233B6D1EA6282B59102EA7"
PTON_V1 = "0:8CDC1D7640AD5EE326527FC1AD0514F468B30DC84B0173F0E155F451B4E11F7C"
TRADER = "0:E5DEC278A129FBC1276EE965A73482CA62D17AF21ADC753AE40D0CE7D7D2CB0B"


def swap(
    action_id, asset_in, amount_in, asset_out, amount_out, *, success=True, time=1000, dex="dedust", declared=None
):
    """Build a jetton_swap action; ``declared`` overrides the route's (asset_in, asset_out)."""
    declared_in, declared_out = declared or (asset_in, asset_out)
    return {
        "action_id": action_id,
        "type": "jetton_swap",
        "success": success,
        "trace_end_utime": time,
        "details": {
            "dex": dex,
            "sender": TRADER.lower(),
            "asset_in": declared_in,
            "asset_out": declared_out,
            "dex_incoming_transfer": {"asset": asset_in, "amount": str(amount_in)},
            "dex_outgoing_transfer": {"asset": asset_out, "amount": str(amount_out)},
        },
    }


def test_buy_for_ton():
    trade = classify_swap(swap("a", None, 5_000_000_000, TOKEN, 200_000_000_000), TOKEN)
    assert (trade.side, trade.token_amount, trade.ton_amount) == (BUY, 200_000_000_000, 5_000_000_000)
    assert trade.trader == TRADER
    assert trade.time == 1000
    assert trade.dex == "dedust"


def test_sell_for_ton():
    trade = classify_swap(swap("a", TOKEN, 200_000_000_000, None, 4_900_000_000), TOKEN)
    assert (trade.side, trade.token_amount, trade.ton_amount) == (SELL, 200_000_000_000, 4_900_000_000)


def test_proxy_ton_counts_as_ton():
    buy = classify_swap(swap("a", PTON_V1, 1_000, TOKEN, 50_000, dex="stonfi"), TOKEN)
    sell = classify_swap(swap("b", TOKEN, 50_000, PTON_V1.lower(), 900, dex="stonfi"), TOKEN)
    assert (buy.side, buy.ton_amount) == (BUY, 1_000)
    assert (sell.side, sell.ton_amount) == (SELL, 900)


def test_trade_against_another_jetton_has_no_ton_amount():
    trade = classify_swap(swap("a", OTHER, 777, TOKEN, 50_000), TOKEN)
    assert (trade.side, trade.token_amount, trade.ton_amount) == (BUY, 50_000, None)


def test_route_through_the_token_is_not_a_trade():
    # TON -> TOKEN -> OTHER -> TON arbitrage: the token is only an intermediate hop.
    assert classify_swap(swap("a", None, 375_186_000, None, 399_393_572), TOKEN) is None
    assert classify_swap(swap("b", OTHER, 1, None, 2), TOKEN) is None


def test_declared_route_is_used_when_transfers_carry_no_asset():
    action = swap("a", None, 10, None, 100, declared=(None, TOKEN))
    del action["details"]["dex_incoming_transfer"]["asset"]
    del action["details"]["dex_outgoing_transfer"]["asset"]
    assert classify_swap(action, TOKEN).side == BUY


def test_broken_route_that_leaves_the_trader_with_the_token_is_a_buy():
    # Declared TON -> TOKEN -> OTHER -> TON; the second hop failed, so the trader kept the token.
    action = swap("a", None, 333_041_000, TOKEN, 15_207_308_159, success=False, declared=(None, None))
    scan = TradeScan()
    scan_actions([action], TOKEN, scan, set())
    assert [(t.side, t.token_amount, t.ton_amount) for t in scan.trades] == [(BUY, 15_207_308_159, 333_041_000)]
    assert (scan.failed, scan.transit) == (0, 0)


def test_broken_route_that_ends_in_another_asset_is_not_a_trade():
    # Declared TON -> TOKEN -> OTHER -> TON, stopped at OTHER: the token was only passed through.
    action = swap("a", None, 5_000_000_000, OTHER, 663, success=False, declared=(None, None))
    scan = TradeScan()
    scan_actions([action], TOKEN, scan, set())
    assert (scan.trades, scan.failed, scan.transit) == ([], 0, 1)


def test_scan_actions_counts_failed_transit_and_duplicates():
    actions = [
        swap("buy", None, 10, TOKEN, 100),
        swap("buy", None, 10, TOKEN, 100),  # same action seen via another pool
        swap("failed", TOKEN, 100, TOKEN, 100, success=False),
        swap("transit", None, 10, None, 11),
        {"action_id": "x", "type": "call_contract", "success": True},
    ]
    scan, seen = TradeScan(), set()
    scan_actions(actions, TOKEN, scan, seen)
    assert [trade.action_id for trade in scan.trades] == ["buy"]
    assert (scan.failed, scan.transit) == (1, 1)
    assert seen == {"buy", "failed", "transit"}


class FakeApi:
    def __init__(self, by_account):
        self.by_account = by_account

    def get(self, path, params=None):
        return {"actions": self.by_account[params["account"]], "next_cursor": None}


def test_collect_trades_merges_pools_and_sorts_by_time():
    api = FakeApi(
        {
            "P1": [swap("late", None, 10, TOKEN, 100, time=300), swap("shared", TOKEN, 5, None, 1, time=200)],
            "P2": [swap("shared", TOKEN, 5, None, 1, time=200), swap("early", None, 10, TOKEN, 100, time=100)],
        }
    )
    pools = [Pool("P1", "A / TON", "dedust", 1.0), Pool("P2", "A / TON", "stonfi", 1.0)]
    progress = []
    scan = collect_trades(api, pools, TOKEN, 0, 1000, on_pool=lambda pool, count: progress.append((pool.address, count)))
    assert [trade.action_id for trade in scan.trades] == ["early", "shared", "late"]
    assert progress == [("P1", 2), ("P2", 1)]
