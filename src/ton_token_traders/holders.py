"""Reconstruction of the top holders of a jetton at past moments."""

from collections.abc import Collection
from dataclasses import dataclass
from functools import cached_property

from .ledger import Ledger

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
