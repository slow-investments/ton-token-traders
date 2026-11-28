from ton_token_traders.ledger import AddressInfo, Movement, load_ledger
from ton_token_traders.toncenter import iter_pages

TOKEN = "0:" + "7" * 64
ALICE = "0:" + "A" * 64
BOB = "0:" + "B" * 64
CAROL = "0:" + "C" * 64
POOL = "0:" + "D" * 64


class FakeApi:
    """Routes requests by path; ``wallets`` answers both the top query and owner lookups."""

    def __init__(self, *, top, transfers=(), burns=(), mints=(), owner_balances=None, address_book=None):
        self.top = list(top)
        self.transfers = list(transfers)
        self.burns = list(burns)
        self.mints = list(mints)
        self.owner_balances = owner_balances or {}
        self.address_book = address_book or {}
        self.calls = []

    def get(self, path, params=None):
        self.calls.append((path, params))
        if path == "/jetton/wallets":
            if "owner_address" in params:
                owners = [o for o in params["owner_address"] if o in self.owner_balances]
                return {"jetton_wallets": [{"owner": o, "balance": str(self.owner_balances[o])} for o in owners]}
            wallets = [{"owner": owner.lower(), "balance": str(balance)} for owner, balance in self.top]
            return {"jetton_wallets": wallets[: params["limit"]], "address_book": self.address_book}
        if path == "/jetton/transfers":
            return {"jetton_transfers": self.transfers[params["offset"] : params["offset"] + params["limit"]]}
        if path == "/jetton/burns":
            return {"jetton_burns": self.burns[params["offset"] : params["offset"] + params["limit"]]}
        if path == "/actions":
            return {"actions": self.mints, "next_cursor": None}
        raise AssertionError(path)


def transfer(time, source, destination, amount, *, aborted=False):
    return {
        "transaction_now": time,
        "source": source,
        "destination": destination,
        "amount": str(amount),
        "transaction_aborted": aborted,
        "trace_id": f"trace{time}",
    }


def test_iter_pages_reads_until_a_short_page():
    api = FakeApi(top=[], transfers=[transfer(t, ALICE, BOB, 1) for t in range(5)])
    pages = list(iter_pages(api, "/jetton/transfers", "jetton_transfers", {"x": 1}, page_size=2))
    assert [len(page["jetton_transfers"]) for page in pages] == [2, 2, 1]
    assert [params["offset"] for _, params in api.calls] == [0, 2, 4]


def test_ledger_collects_balances_and_movements():
    api = FakeApi(
        top=[(ALICE, 500), (POOL, 300)],
        transfers=[transfer(20, ALICE, BOB, 40), transfer(10, POOL.lower(), ALICE, 100), transfer(15, BOB, ALICE, 1, aborted=True)],
        burns=[{"transaction_now": 30, "owner": BOB, "amount": "5", "trace_id": "burn"}],
        mints=[
            {"success": True, "trace_end_utime": 5, "trace_id": "mint", "details": {"asset": TOKEN, "receiver": CAROL, "amount": "1000"}},
            {"success": False, "trace_end_utime": 6, "trace_id": "bad", "details": {"asset": TOKEN, "receiver": CAROL, "amount": "7"}},
        ],
        owner_balances={BOB: 35},
        address_book={POOL: {"domain": None, "interfaces": ["dedust_vault"]}, ALICE.lower(): {"domain": "alice.ton", "interfaces": ["wallet_v4r2"]}},
    )
    ledger = load_ledger(api, TOKEN, 0, 100)

    assert ledger.movements == [
        Movement(5, None, CAROL, 1000, "mint"),
        Movement(10, POOL, ALICE, 100, "trace10"),
        Movement(20, ALICE, BOB, 40, "trace20"),
        Movement(30, BOB, None, 5, "burn"),
    ]
    # Bob was fetched by owner; Carol has no jetton wallet any more, so her balance is zero.
    assert ledger.balances == {ALICE: 500, POOL: 300, BOB: 35, CAROL: 0}
    assert ledger.addresses[POOL] == AddressInfo(None, ("dedust_vault",))
    assert ledger.addresses[ALICE] == AddressInfo("alice.ton", ("wallet_v4r2",))
    assert ledger.unlisted_max == 0  # the whole holder list fitted into the top page


def test_unlisted_max_is_the_smallest_loaded_balance_when_the_top_is_truncated():
    api = FakeApi(top=[(ALICE, 500), (BOB, 300), (CAROL, 200)])
    ledger = load_ledger(api, TOKEN, 0, 100, top_limit=2)
    assert ledger.balances == {ALICE: 500, BOB: 300}
    assert ledger.unlisted_max == 300


def test_owner_lookups_are_batched():
    senders = ["0:" + f"{i:064X}" for i in range(120)]
    api = FakeApi(top=[(ALICE, 1)], transfers=[transfer(i, sender, ALICE, 1) for i, sender in enumerate(senders)])
    load_ledger(api, TOKEN, 0, 1000)
    batches = [len(params["owner_address"]) for path, params in api.calls if "owner_address" in (params or {})]
    assert batches == [50, 50, 20]
