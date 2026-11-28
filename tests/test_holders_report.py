import json

from ton_token_traders.holders import build_history
from ton_token_traders.holders_report import format_duration, format_history, history_to_dict
from ton_token_traders.labels import friendly
from ton_token_traders.ledger import AddressInfo, Ledger, Movement
from ton_token_traders.toncenter import JettonInfo

UNIT = 10**9
A, B, C, E, POOL = ("0:" + letter * 64 for letter in "ABCEF")
JETTON = JettonInfo("0:" + "7" * 64, "ARBUZ", "Arbuz", 9)
ADDRESSES = {
    A: AddressInfo("alice.ton", ("wallet_v4r2",)),
    B: AddressInfo(None, ("wallet_v5r1",)),
    POOL: AddressInfo(None, ("dedust_vault",)),
}


def make_data(*, excluded=frozenset({POOL}), top=3):
    # Start: A 100, B 90, C 80, POOL 1031.  C buys 30 and takes first place,
    # B hands 85 to newcomer E, A buys 1.  End: C 110, A 101, E 85, B 5.
    ledger = Ledger(
        balances={A: 101 * UNIT, B: 5 * UNIT, C: 110 * UNIT, E: 85 * UNIT, POOL: 1000 * UNIT},
        movements=[
            Movement(5, POOL, C, 30 * UNIT, "t1"),
            Movement(6, B, E, 85 * UNIT, "t2"),
            Movement(7, POOL, A, 1 * UNIT, "t3"),
        ],
        addresses=ADDRESSES,
    )
    history = build_history(ledger, [0, 10, 20], top, dex={POOL}, excluded=excluded)
    return history_to_dict(history, JETTON, ADDRESSES, step=10)


def key(address):
    return friendly(address, ADDRESSES.get(address))


def test_format_duration():
    assert [format_duration(s) for s in (3600, 10800, 86400, 7 * 86400, 14 * 86400, 5400, 61)] == ["1h", "3h", "1d", "1w", "2w", "90m", "61s"]


def test_dict_is_json_serialisable_and_uses_whole_tokens():
    data = make_data()
    assert json.loads(json.dumps(data)) == data
    assert data["token"]["symbol"] == "ARBUZ"
    assert data["period"] == {"from": 0, "to": 20, "step": 10}
    assert [entry["balance"] for entry in data["snapshots"][0]["top"]] == [100.0, 90.0, 80.0]
    assert [entry["holder"] for entry in data["snapshots"][-1]["top"]] == [key(C), key(A), key(E)]


def test_holders_are_described():
    holders = make_data()["holders"]
    assert holders[key(A)] == {"name": "alice.ton", "kind": "wallet", "domain": "alice.ton"}
    assert holders[key(E)]["kind"] == "unknown"
    assert set(holders) == {key(A), key(B), key(C), key(E)}


def test_tracks_cover_every_snapshot_even_outside_the_top():
    tracks = make_data()["tracks"]
    assert tracks[key(E)] == [{"rank": None, "balance": 0.0}, {"rank": 3, "balance": 85.0}, {"rank": 3, "balance": 85.0}]
    assert tracks[key(B)] == [{"rank": 2, "balance": 90.0}, {"rank": 4, "balance": 5.0}, {"rank": 4, "balance": 5.0}]


def test_changes_carry_the_cause():
    first, second = make_data()["intervals"]
    assert second["changes"] == []
    by_holder = {change["holder"]: change for change in first["changes"]}
    bought = by_holder[key(C)]
    assert (bought["kind"], bought["rank_from"], bought["rank_to"], bought["delta"], bought["bought"]) == ("up", 3, 1, 30.0, 30.0)
    received = by_holder[key(E)]
    assert received["kind"] == "entered"
    assert received["partners"] == [{"holder": key(B), "name": holders_name(B), "amount": 85.0}]


def holders_name(address):
    return make_data()["holders"][key(address)]["name"]


def test_text_report():
    text = format_history(make_data())
    assert "Period:   1970-01-01 00:00 … 1970-01-01 00:00 UTC, 3 snapshots every 10s" in text
    assert "↑ #3 -> #1" in text and "bought 30.00" in text
    assert "+ new #3 (was none)" in text and f"received 85.00 from {holders_name(B)}" in text
    assert "- out, now #4 (was #2)" in text and "sent 85.00 to" in text
    assert "1970-01-01 00:00 -> 1970-01-01 00:00: no changes" in text
    # Final top order in the summary table: C, A, E, then B who left the top.
    table = text.split("Changes between snapshots")[0]
    assert table.index(holders_name(C)) < table.index("alice.ton") < table.index(holders_name(E)) < table.index(holders_name(B))
    assert "(#4)" in table


def test_pool_and_displaced_holders_get_their_own_wording():
    text = format_history(make_data(excluded=frozenset(), top=2))
    assert "DeDust · " in text
    assert "in 0.00, out 31.00 (trades and liquidity)" in text


def test_holder_moved_only_by_others_is_explained():
    text = format_history(make_data())
    line = next(line for line in text.splitlines() if "↓ #1 -> #2" in line)
    assert "bought 1.00" in line  # A did change its balance
    ledger = Ledger(balances={A: 10 * UNIT, B: 20 * UNIT}, movements=[Movement(5, POOL, B, 15 * UNIT, "t")])
    history = build_history(ledger, [0, 10], 2, dex={POOL}, excluded={POOL})
    data = history_to_dict(history, JETTON, ADDRESSES, step=10)
    assert data["intervals"][0]["changes"][1]["cause"] == "balance unchanged, moved by others"
    assert "  ~ shifted by others, balance unchanged: alice.ton #1 -> #2" in format_history(data)


def test_warnings_are_shown():
    ledger = Ledger(balances={A: 10, B: 0}, movements=[Movement(8, B, A, 45)])
    data = history_to_dict(build_history(ledger, [0, 10], 1), JETTON, ADDRESSES, step=10)
    assert "Warning:  " in format_history(data)
