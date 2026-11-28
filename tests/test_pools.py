from ton_token_traders.addresses import to_raw
from ton_token_traders.pools import Pool, find_pools, parse_pools

TOKEN = "EQAM2KWDp9lN0YvxvfSbI0ryjBXwM70rakpNIHbuETatRWA1"
POOL_A = "EQChrWJNhwrazRcwYZU74S0DQuqJK6FT40xk7uKNLVmjZ9Da"
POOL_B = "EQCQYn1W68q_wx-S6owa0rRbryE77FOT-y_KgzKWmb5A6TKS"


def pool_item(address, name, dex, reserve):
    return {
        "attributes": {"address": address, "name": name, "reserve_in_usd": reserve},
        "relationships": {"dex": {"data": {"id": dex, "type": "dex"}}},
    }


class FakeApi:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def get(self, path, params=None):
        self.calls.append((path, params))
        return {"data": self.pages.get(params["page"], [])}


def test_parse_pools():
    payload = {"data": [pool_item(POOL_A, "ARBUZ / TON 0.25%", "dedust", "1296.46")]}
    assert parse_pools(payload) == [Pool(to_raw(POOL_A), "ARBUZ / TON 0.25%", "dedust", 1296.46)]


def test_parse_pools_tolerates_missing_fields():
    payload = {"data": [{"attributes": {"address": POOL_A, "reserve_in_usd": None}}]}
    assert parse_pools(payload) == [Pool(to_raw(POOL_A), "?", "?", 0.0)]


def test_find_pools_reads_all_pages_and_sorts_by_reserve():
    api = FakeApi(
        {
            1: [pool_item(POOL_A, "ARBUZ / TON", "dedust", "10")],
            2: [pool_item(POOL_B, "ARBUZ / TON", "stonfi", "500"), pool_item(POOL_A, "dup", "dedust", "10")],
        }
    )
    pools = find_pools(api, to_raw(TOKEN))
    assert [pool.address for pool in pools] == [to_raw(POOL_B), to_raw(POOL_A)]
    assert [params["page"] for _, params in api.calls] == [1, 2, 3]
    assert api.calls[0][0] == f"/networks/ton/tokens/{TOKEN}/pools"
