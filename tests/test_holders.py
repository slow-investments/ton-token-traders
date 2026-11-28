import pytest

from ton_token_traders.holders import (
    DOWN,
    ENTERED,
    LEFT,
    SAME,
    UP,
    Flows,
    build_history,
    check_snapshots,
    default_step,
    interval_flows,
    reconstruct_balances,
    snapshot_times,
    take_snapshots,
)
from ton_token_traders.ledger import Ledger, Movement

HOUR, DAY = 3600, 86400
A, B, C, D, E, POOL = "0:A", "0:B", "0:C", "0:D", "0:E", "0:POOL"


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


# --- changes between snapshots ---


def test_flows_separate_dex_trades_from_plain_transfers():
    movements = [
        Movement(10, POOL, A, 100, "t1"),  # A bought 100
        Movement(11, A, POOL, 30, "t2"),  # A sold 30
        Movement(12, B, A, 5, "t3"),  # B sent A 5
        Movement(13, A, C, 20, "t4"),  # A sent C 20
    ]
    flows = interval_flows(movements, 0, 20, dex={POOL})
    assert flows[A] == Flows(bought=100, sold=30, received=5, sent=20, partners=((C, -20), (B, 5)))
    assert flows[B] == Flows(sent=5, partners=((A, -5),))
    assert flows[C] == Flows(received=20, partners=((A, 20),))


def test_reverted_swap_leaves_no_trace():
    # A sends 50 to the pool and gets the same 50 back within one transaction chain.
    movements = [Movement(10, A, POOL, 50, "t1"), Movement(10, POOL, A, 50, "t1")]
    assert A not in interval_flows(movements, 0, 20, dex={POOL})


def test_dex_trades_are_netted_per_chain_not_across_chains():
    movements = [Movement(10, POOL, A, 50, "t1"), Movement(11, A, POOL, 50, "t2")]
    assert interval_flows(movements, 0, 20, dex={POOL})[A] == Flows(bought=50, sold=50)


def test_flows_respect_the_interval_bounds():
    movements = [Movement(10, B, A, 1, "t1"), Movement(20, B, A, 2, "t2"), Movement(21, B, A, 4, "t3")]
    assert interval_flows(movements, 10, 20)[A].received == 2


def test_the_pool_itself_sees_only_plain_flows():
    movements = [Movement(10, POOL, A, 100, "t1"), Movement(11, B, POOL, 40, "t2")]
    assert interval_flows(movements, 0, 20, dex={POOL})[POOL] == Flows(received=40, sent=100, partners=((A, -100), (B, 40)))


def test_mint_and_burn_have_no_partner_address():
    movements = [Movement(10, None, A, 70), Movement(11, A, None, 20)]
    assert interval_flows(movements, 0, 20)[A] == Flows(received=70, sent=20, partners=((None, 50),))


def history_ledger():
    # Start (t=0):  A 100, B 90, C 80, D 10, E 0;  POOL is a DEX vault and is excluded from the ranking.
    #   t=5   POOL -> C 30      C buys and overtakes A and B
    #   t=6   B -> E 85         B hands almost everything to newcomer E
    #   t=7   POOL -> A 1       A buys a little, keeping second place
    # End (t=10):   C 110, A 101, E 85, D 10, B 5
    return Ledger(
        balances={A: 101, B: 5, C: 110, D: 10, E: 85, POOL: 1000},
        movements=[Movement(5, POOL, C, 30, "t1"), Movement(6, B, E, 85, "t2"), Movement(7, POOL, A, 1, "t3")],
    )


def test_history_reports_every_kind_of_change():
    history = build_history(history_ledger(), [0, 10], top=3, dex={POOL}, excluded={POOL})
    assert history.snapshots[0].top(3) == (A, B, C)
    assert history.snapshots[1].top(3) == (C, A, E)
    assert history.tracked == (A, B, C, E)
    assert history.warnings == []

    (changes,) = history.intervals
    by_holder = {change.holder: change for change in changes}
    assert [change.holder for change in changes] == [C, A, E, B]  # new top order first, then those who left

    assert (by_holder[C].kind, by_holder[C].rank_from, by_holder[C].rank_to, by_holder[C].delta) == (UP, 3, 1, 30)
    assert by_holder[C].flows.bought == 30
    assert (by_holder[A].kind, by_holder[A].rank_from, by_holder[A].rank_to, by_holder[A].delta) == (DOWN, 1, 2, 1)
    assert (by_holder[E].kind, by_holder[E].rank_from, by_holder[E].rank_to) == (ENTERED, None, 3)
    assert by_holder[E].flows == Flows(received=85, partners=((B, 85),))
    assert (by_holder[B].kind, by_holder[B].rank_from, by_holder[B].rank_to, by_holder[B].delta) == (LEFT, 2, 5, -85)


def test_balance_change_without_a_move_is_reported_as_same():
    ledger = Ledger(balances={A: 120, B: 50}, movements=[Movement(5, POOL, A, 20, "t1")])
    (changes,) = build_history(ledger, [0, 10], top=2, dex={POOL}).intervals
    assert [(change.holder, change.kind, change.delta) for change in changes] == [(A, SAME, 20)]


def test_quiet_interval_has_no_changes():
    ledger = Ledger(balances={A: 120, B: 50}, movements=[Movement(5, POOL, A, 20, "t1")])
    history = build_history(ledger, [0, 10, 20], top=2, dex={POOL})
    assert [len(changes) for changes in history.intervals] == [1, 0]
