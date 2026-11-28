import pytest

from ton_token_traders.holders import (
    check_snapshots,
    default_step,
    reconstruct_balances,
    snapshot_times,
    take_snapshots,
)
from ton_token_traders.ledger import Ledger, Movement

HOUR, DAY = 3600, 86400
A, B, C, POOL = "0:A", "0:B", "0:C", "0:POOL"


@pytest.mark.parametrize(
    ("period", "step"),
    [(7 * DAY, DAY), (DAY, 3 * HOUR), (14 * DAY, 2 * DAY), (3 * DAY, 12 * HOUR), (HOUR, HOUR), (30 * DAY, 7 * DAY), (400 * DAY, 400 * DAY)],
)
def test_default_step(period, step):
    assert default_step(period) == step


def test_snapshot_times_end_exactly_at_the_end():
    assert snapshot_times(0, 30, 10) == [0, 10, 20, 30]
    assert snapshot_times(0, 25, 10) == [0, 10, 20, 25]
    assert snapshot_times(0, 10, 10) == [0, 10]


@pytest.mark.parametrize(("start", "end", "step"), [(0, 10, 0), (10, 10, 5), (0, 1000, 1)])
def test_snapshot_times_rejects_bad_input(start, end, step):
    with pytest.raises(ValueError):
        snapshot_times(start, end, step)


def make_ledger():
    # Now: A 100, B 50, C 0, POOL 850. History, oldest first:
    #   t=15  POOL -> A 60   (A bought)
    #   t=25  B -> C 30
    #   t=35  C -> POOL 30   (C sold everything)
    return Ledger(
        balances={A: 100, B: 50, C: 0, POOL: 850},
        movements=[Movement(15, POOL, A, 60), Movement(25, B, C, 30), Movement(35, C, POOL, 30)],
    )


def test_reconstruct_balances_undoes_later_movements():
    at_10, at_20, at_30, at_40 = reconstruct_balances(make_ledger(), [10, 20, 30, 40])
    assert at_40 == {A: 100, B: 50, POOL: 850}  # zero balances are dropped
    assert at_30 == {A: 100, B: 50, C: 30, POOL: 820}
    assert at_20 == {A: 100, B: 80, POOL: 820}
    assert at_10 == {A: 40, B: 80, POOL: 880}


def test_a_movement_at_the_snapshot_moment_is_already_included():
    (at_15,) = reconstruct_balances(make_ledger(), [15])
    assert at_15[A] == 100


def test_total_supply_is_conserved_by_transfers_and_changed_by_mint_and_burn():
    # A had 60; 50 were minted to A, A sent 40 to B, B burned 10.
    ledger = Ledger(balances={A: 70, B: 30}, movements=[Movement(10, None, A, 50), Movement(20, A, B, 40), Movement(30, B, None, 10)])
    before_mint, after_mint, after_transfer, after_burn = reconstruct_balances(ledger, [5, 15, 25, 35])
    assert before_mint == {A: 60}
    assert after_mint == {A: 110}
    assert after_transfer == {A: 70, B: 40}
    assert after_burn == {A: 70, B: 30}


def test_snapshots_rank_holders_and_follow_their_moves():
    first, _, _, last = take_snapshots(make_ledger(), [10, 20, 30, 40])
    assert first.ranking == (POOL, B, A)
    assert last.ranking == (POOL, A, B)
    assert (first.rank(A), last.rank(A)) == (3, 2)
    assert last.rank(C) is None
    assert last.top(2) == (POOL, A)


def test_excluded_holders_are_not_ranked():
    snapshot = take_snapshots(make_ledger(), [40], excluded={POOL})[0]
    assert snapshot.ranking == (A, B)
    assert snapshot.balances[POOL] == 850


def test_equal_balances_are_ordered_by_address():
    snapshot = take_snapshots(Ledger(balances={B: 5, A: 5}), [1])[0]
    assert snapshot.ranking == (A, B)


def test_no_warnings_for_a_consistent_fully_loaded_ledger():
    ledger = make_ledger()
    assert check_snapshots(ledger, take_snapshots(ledger, [10, 40]), top=2) == []


def test_negative_past_balance_is_reported():
    # A received 45 at t=40 but holds only 10 now: an earlier outgoing movement is missing.
    ledger = Ledger(balances={A: 10, B: 0}, movements=[Movement(40, B, A, 45)])
    warnings = check_snapshots(ledger, take_snapshots(ledger, [35, 50]), top=1)
    assert len(warnings) == 1 and "negative balance" in warnings[0]


def test_top_reaching_below_the_loaded_holders_is_reported():
    ledger = Ledger(balances={A: 100, B: 50}, unlisted_max=50)
    snapshots = take_snapshots(ledger, [1])
    assert check_snapshots(ledger, snapshots, top=1) == []
    assert "may be missing" in check_snapshots(ledger, snapshots, top=2)[0]
    assert "may be missing" in check_snapshots(ledger, snapshots, top=5)[0]
