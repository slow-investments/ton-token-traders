"""Reconstruction of the top holders of a jetton at past moments and of how the top changed."""

from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from functools import cached_property

from .ledger import Ledger, Movement

_HOUR = 3600
_DAY = 24 * _HOUR
# Candidate distances between snapshots; the default is the finest one that keeps the chart readable.
_NICE_STEPS = (_HOUR, 2 * _HOUR, 3 * _HOUR, 4 * _HOUR, 6 * _HOUR, 12 * _HOUR, _DAY, 2 * _DAY, 3 * _DAY, 7 * _DAY, 14 * _DAY)
_DEFAULT_MAX_INTERVALS = 8
MAX_SNAPSHOTS = 60


def default_step(period: int) -> int:
    """Pick the smallest round step that splits the period into at most eight intervals."""
    for step in _NICE_STEPS:
        if period <= step * _DEFAULT_MAX_INTERVALS:
            return min(step, period)
    return period


def snapshot_times(start: int, end: int, step: int) -> list[int]:
    """Moments from ``start`` to ``end`` every ``step`` seconds; ``end`` is always the last one."""
    if step <= 0:
        raise ValueError("step must be positive")
    if end <= start:
        raise ValueError("the period must not be empty")
    if (end - start) / step > MAX_SNAPSHOTS - 1:
        raise ValueError(f"too many snapshots: at most {MAX_SNAPSHOTS}, use a larger step")
    times = list(range(start, end, step))
    times.append(end)
    return times


@dataclass(frozen=True)
class Snapshot:
    time: int
    balances: dict[str, int]  # every known holder with a non-zero balance
    ranking: tuple[str, ...]  # holders by balance, largest first

    def rank(self, holder: str) -> int | None:
        """1-based position of the holder, or None if it holds nothing (or is excluded)."""
        return self._ranks.get(holder)

    @cached_property
    def _ranks(self) -> dict[str, int]:
        return {holder: index for index, holder in enumerate(self.ranking, start=1)}

    def top(self, count: int) -> tuple[str, ...]:
        return self.ranking[:count]


def reconstruct_balances(ledger: Ledger, times: list[int]) -> list[dict[str, int]]:
    """Balances of all known holders at each of the given moments (ascending).

    Works backwards from the current balances, undoing every movement that
    happened after the moment in question.
    """
    balances = dict(ledger.balances)
    pending = sorted(ledger.movements, key=lambda movement: movement.time)
    result: list[dict[str, int]] = []
    for moment in reversed(times):
        while pending and pending[-1].time > moment:
            movement = pending.pop()
            if movement.destination:
                balances[movement.destination] = balances.get(movement.destination, 0) - movement.amount
            if movement.source:
                balances[movement.source] = balances.get(movement.source, 0) + movement.amount
        result.append({holder: balance for holder, balance in balances.items() if balance != 0})
    result.reverse()
    return result


def take_snapshots(ledger: Ledger, times: list[int], *, excluded: Collection[str] = ()) -> list[Snapshot]:
    """Rank the holders at each moment; ``excluded`` holders keep a balance but get no rank."""
    snapshots = []
    for moment, balances in zip(times, reconstruct_balances(ledger, times)):
        ranked = sorted(
            (holder for holder, balance in balances.items() if balance > 0 and holder not in excluded),
            key=lambda holder: (-balances[holder], holder),
        )
        snapshots.append(Snapshot(moment, balances, tuple(ranked)))
    return snapshots


def check_snapshots(ledger: Ledger, snapshots: list[Snapshot], top: int) -> list[str]:
    """Return warnings about anything that makes the reconstructed tops unreliable."""
    warnings = []
    negative = {holder for snapshot in snapshots for holder, balance in snapshot.balances.items() if balance < 0}
    if negative:
        warnings.append(
            f"{len(negative)} holder(s) get a negative balance in the past: "
            "some movements of the jetton are missing from the indexer, past tops may be inaccurate"
        )
    if ledger.unlisted_max:
        for snapshot in snapshots:
            in_top = snapshot.top(top)
            if len(in_top) < top or snapshot.balances[in_top[-1]] <= ledger.unlisted_max:
                warnings.append(
                    f"the top {top} reaches below the {len(ledger.balances)} largest holders that were loaded: "
                    "holders without any movement in the period may be missing from it"
                )
                break
    return warnings


ENTERED = "entered"  # was outside the top, now inside
LEFT = "left"  # was inside the top, now outside
UP = "up"
DOWN = "down"
SAME = "same"  # same place, different balance


@dataclass(frozen=True)
class Flows:
    """Why a holder's balance changed over an interval, in the jetton's smallest units."""

    bought: int = 0  # net received from DEX contracts, per transaction chain
    sold: int = 0  # net given to DEX contracts
    received: int = 0  # plain incoming transfers (and mints)
    sent: int = 0  # plain outgoing transfers (and burns)
    # Largest plain-transfer partners as (address, net amount); the address is None for mint/burn.
    partners: tuple[tuple[str | None, int], ...] = ()


@dataclass(frozen=True)
class Change:
    holder: str
    kind: str
    rank_from: int | None  # None: held nothing
    rank_to: int | None
    balance_from: int
    balance_to: int
    flows: Flows

    @property
    def delta(self) -> int:
        return self.balance_to - self.balance_from


@dataclass
class History:
    top: int
    snapshots: list[Snapshot]
    intervals: list[list[Change]]  # intervals[i] describes snapshots[i] -> snapshots[i + 1]
    tracked: tuple[str, ...]  # everyone who was in the top at any snapshot
    warnings: list[str]


_MAX_PARTNERS = 3


def interval_flows(
    movements: Iterable[Movement], after: int, until: int, dex: Collection[str] = ()
) -> dict[str, Flows]:
    """Break down every holder's balance change within (after, until] by its cause.

    Exchanges with DEX contracts are netted per transaction chain, so a reverted swap
    (tokens sent and returned) or a route passing through the jetton leaves no trace.
    """
    dex_net: dict[tuple[str, object], int] = defaultdict(int)
    received: dict[str, int] = defaultdict(int)
    sent: dict[str, int] = defaultdict(int)
    partners: dict[str, dict[str | None, int]] = defaultdict(lambda: defaultdict(int))

    for index, movement in enumerate(movements):
        if not after < movement.time <= until:
            continue
        chain = movement.trace_id or ("single", index)
        for holder, other, amount in (
            (movement.destination, movement.source, movement.amount),
            (movement.source, movement.destination, -movement.amount),
        ):
            if holder is None:
                continue
            if other in dex and holder not in dex:
                dex_net[holder, chain] += amount
                continue
            partners[holder][other] += amount
            if amount > 0:
                received[holder] += amount
            else:
                sent[holder] -= amount

    bought: dict[str, int] = defaultdict(int)
    sold: dict[str, int] = defaultdict(int)
    for (holder, _), net in dex_net.items():
        if net > 0:
            bought[holder] += net
        elif net < 0:
            sold[holder] -= net

    flows = {}
    for holder in {*bought, *sold, *received, *sent}:
        largest = sorted(
            ((other, net) for other, net in partners[holder].items() if net),
            key=lambda item: (-abs(item[1]), item[0] or ""),
        )
        flows[holder] = Flows(bought[holder], sold[holder], received[holder], sent[holder], tuple(largest[:_MAX_PARTNERS]))
    return flows


def _change_kind(rank_from: int | None, rank_to: int | None, top: int) -> str:
    was_in = rank_from is not None and rank_from <= top
    is_in = rank_to is not None and rank_to <= top
    if not was_in:
        return ENTERED
    if not is_in:
        return LEFT
    if rank_to < rank_from:
        return UP
    return DOWN if rank_to > rank_from else SAME


def interval_changes(
    before: Snapshot, after: Snapshot, top: int, movements: Iterable[Movement], dex: Collection[str] = ()
) -> list[Change]:
    """What happened to the holders that are in the top at either end of the interval."""
    flows = interval_flows(movements, before.time, after.time, dex)
    changes = []
    for holder in dict.fromkeys((*after.top(top), *before.top(top))):
        rank_from, rank_to = before.rank(holder), after.rank(holder)
        balance_from, balance_to = before.balances.get(holder, 0), after.balances.get(holder, 0)
        if rank_from == rank_to and balance_from == balance_to:
            continue
        kind = _change_kind(rank_from, rank_to, top)
        changes.append(Change(holder, kind, rank_from, rank_to, balance_from, balance_to, flows.get(holder, Flows())))
    return changes


def build_history(
    ledger: Ledger,
    times: list[int],
    top: int,
    *,
    dex: Collection[str] = (),
    excluded: Collection[str] = (),
) -> History:
    """Snapshots of the top holders at ``times`` and the changes between consecutive ones."""
    snapshots = take_snapshots(ledger, times, excluded=excluded)
    intervals = [
        interval_changes(before, after, top, ledger.movements, dex)
        for before, after in zip(snapshots, snapshots[1:])
    ]
    tracked = tuple(dict.fromkeys(holder for snapshot in snapshots for holder in snapshot.top(top)))
    return History(top, snapshots, intervals, tracked, check_snapshots(ledger, snapshots, top))
