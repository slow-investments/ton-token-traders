from ton_token_traders.toncenter import JettonInfo, fetch_jetton_info, iter_actions

TOKEN = "0:0CD8A583A7D94DD18BF1BDF49B234AF28C15F033BD2B6A4A4D2076EE1136AD45"


class FakeApi:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def get(self, path, params=None):
        self.calls.append((path, params))
        return self.responses.pop(0)


def test_fetch_jetton_info():
    api = FakeApi(
        [{"jetton_masters": [{"address": TOKEN, "jetton_content": {"symbol": "ARBUZ", "name": "ARBUZ", "decimals": "9"}}]}]
    )
    assert fetch_jetton_info(api, TOKEN) == JettonInfo(TOKEN, "ARBUZ", "ARBUZ", 9)


def test_fetch_jetton_info_defaults_when_metadata_is_missing():
    api = FakeApi([{"jetton_masters": [{"address": TOKEN, "jetton_content": None}]}])
    assert fetch_jetton_info(api, TOKEN) == JettonInfo(TOKEN, "?", "?", 9)


def test_fetch_jetton_info_returns_none_for_unknown_address():
    assert fetch_jetton_info(FakeApi([{"jetton_masters": []}]), TOKEN) is None


def test_iter_actions_follows_cursor():
    api = FakeApi(
        [
            {"actions": [{"action_id": "a"}, {"action_id": "b"}], "next_cursor": "CUR"},
            {"actions": [{"action_id": "c"}], "next_cursor": None},
        ]
    )
    actions = list(iter_actions(api, "POOL", 100, 200, page_size=2))
    assert [action["action_id"] for action in actions] == ["a", "b", "c"]
    first, second = (params for _, params in api.calls)
    assert first == {
        "account": "POOL",
        "action_type": "jetton_swap",
        "start_utime": 100,
        "end_utime": 200,
        "limit": 2,
        "sort": "asc",
    }
    assert second == {**first, "cursor": "CUR"}


def test_iter_actions_stops_on_empty_page():
    api = FakeApi([{"actions": [], "next_cursor": "CUR"}])
    assert list(iter_actions(api, "POOL", 100, 200)) == []
    assert len(api.calls) == 1
