"""Loading a jetton's current balances and every movement of it over a period.

Together these allow the balance of any holder to be reconstructed at any moment of
the period: start from the current balance and undo the movements that came later.
"""

from dataclasses import dataclass, field

from .http import JsonApi
from .toncenter import iter_actions, iter_pages

TOP_LIMIT = 1000  # how many of the largest current holders are loaded
_OWNERS_PER_REQUEST = 50  # keeps the request URL comfortably short


@dataclass(frozen=True)
class Movement:
    """A change of balances: a transfer, a mint (no source) or a burn (no destination)."""

    time: int  # unix time
    source: str | None
    destination: str | None
    amount: int  # in the jetton's smallest units
    trace_id: str | None = None


@dataclass(frozen=True)
class AddressInfo:
    domain: str | None = None  # .ton DNS name, if the address has one
    interfaces: tuple[str, ...] = ()  # contract types recognised by the indexer


@dataclass
class Ledger:
    balances: dict[str, int] = field(default_factory=dict)  # current balance per owner
    movements: list[Movement] = field(default_factory=list)  # within the period, oldest first
    addresses: dict[str, AddressInfo] = field(default_factory=dict)
    # Largest balance a holder may have while being absent from ``balances``:
    # such a holder made no movements in the period and is below the loaded top.
    unlisted_max: int = 0


def _remember_addresses(ledger: Ledger, address_book: dict | None) -> None:
    for address, entry in (address_book or {}).items():
        ledger.addresses[address.upper()] = AddressInfo(
            domain=entry.get("domain") or None,
            interfaces=tuple(entry.get("interfaces") or ()),
        )


def _upper(address: str | None) -> str | None:
    return address.upper() if address else None


def _load_top_balances(api: JsonApi, token: str, ledger: Ledger, limit: int) -> None:
    page = api.get(
        "/jetton/wallets",
        {"jetton_address": token, "exclude_zero_balance": "true", "sort": "desc", "limit": limit},
    )
    wallets = page.get("jetton_wallets") or []
    _add_balances(ledger, wallets)
    _remember_addresses(ledger, page.get("address_book"))
    if len(wallets) == limit:
        ledger.unlisted_max = min(int(wallet["balance"]) for wallet in wallets)


def _add_balances(ledger: Ledger, wallets: list[dict]) -> None:
    for wallet in wallets:
        owner = wallet["owner"].upper()
        ledger.balances[owner] = ledger.balances.get(owner, 0) + int(wallet["balance"])


def _load_movements(api: JsonApi, token: str, start: int, end: int, ledger: Ledger) -> None:
    window = {"jetton_master": token, "start_utime": start, "end_utime": end, "sort": "asc"}

    for page in iter_pages(api, "/jetton/transfers", "jetton_transfers", window):
        _remember_addresses(ledger, page.get("address_book"))
        for row in page["jetton_transfers"]:
            if not row.get("transaction_aborted"):
                ledger.movements.append(
                    Movement(
                        time=int(row["transaction_now"]),
                        source=_upper(row.get("source")),
                        destination=_upper(row.get("destination")),
                        amount=int(row["amount"]),
                        trace_id=row.get("trace_id"),
                    )
                )

    for page in iter_pages(api, "/jetton/burns", "jetton_burns", window):
        _remember_addresses(ledger, page.get("address_book"))
        for row in page["jetton_burns"]:
            if not row.get("transaction_aborted"):
                ledger.movements.append(
                    Movement(int(row["transaction_now"]), _upper(row.get("owner")), None, int(row["amount"]), row.get("trace_id"))
                )

    for action in iter_actions(api, token, start, end, action_type="jetton_mint"):
        details = action.get("details") or {}
        if action.get("success") and (details.get("asset") or "").upper() == token:
            ledger.movements.append(
                Movement(int(action["trace_end_utime"]), None, _upper(details.get("receiver")), int(details["amount"]), action.get("trace_id"))
            )

    ledger.movements.sort(key=lambda movement: movement.time)


def _load_missing_balances(api: JsonApi, token: str, ledger: Ledger) -> None:
    """Fetch the current balance of everyone who moved the jetton but is not in the top."""
    owners = {
        owner
        for movement in ledger.movements
        for owner in (movement.source, movement.destination)
        if owner and owner not in ledger.balances
    }
    missing = sorted(owners)
    for index in range(0, len(missing), _OWNERS_PER_REQUEST):
        batch = missing[index : index + _OWNERS_PER_REQUEST]
        page = api.get("/jetton/wallets", {"owner_address": batch, "jetton_address": token, "limit": TOP_LIMIT})
        _add_balances(ledger, page.get("jetton_wallets") or [])
        _remember_addresses(ledger, page.get("address_book"))
    for owner in missing:
        ledger.balances.setdefault(owner, 0)  # no jetton wallet any more: nothing left


def load_ledger(api: JsonApi, token: str, start: int, end: int, *, top_limit: int = TOP_LIMIT) -> Ledger:
    """Load current balances and the movements within [start, end].

    ``end`` should be the present moment: balances are always the current ones, so
    movements later than ``end`` would be silently left out of the reconstruction.
    """
    ledger = Ledger()
    _load_top_balances(api, token, ledger, top_limit)
    _load_movements(api, token, start, end, ledger)
    _load_missing_balances(api, token, ledger)
    return ledger
