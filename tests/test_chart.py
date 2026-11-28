import json
import re

from ton_token_traders.chart import render_chart

DATA = {
    "token": {"address": "EQAM2KWDp9lN0YvxvfSbI0ryjBXwM70rakpNIHbuETatRWA1", "symbol": "A<b>&Z", "name": "x", "decimals": 9},
    "top": 2,
    "period": {"from": 0, "to": 86400, "step": 86400},
    "warnings": [],
    "holders": {"UQ1": {"name": "</script><script>alert(1)</script>", "kind": "wallet", "domain": None}},
    "snapshots": [{"time": 0, "top": [{"rank": 1, "holder": "UQ1", "balance": 1.5}]}, {"time": 86400, "top": []}],
    "tracks": {"UQ1": [{"rank": 1, "balance": 1.5}, {"rank": None, "balance": 0.0}]},
    "intervals": [{"from": 0, "to": 86400, "changes": []}],
}


def embedded_json(page):
    return re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1)


def test_page_is_standalone_and_embeds_the_data():
    page = render_chart(DATA)
    assert page.startswith("<!doctype html>")
    assert "__DATA__" not in page and "__TITLE__" not in page
    assert "http" not in re.sub(r"https://tonviewer\.com/|http://www\.w3\.org/2000/svg", "", page)  # nothing is loaded from the network
    assert json.loads(embedded_json(page)) == DATA


def test_title_is_escaped():
    assert "<title>A&lt;b&gt;&amp;Z · top 2 holders</title>" in render_chart(DATA)


def test_untrusted_names_cannot_break_out_of_the_data_block():
    page = render_chart(DATA)
    assert "</script><script>alert(1)" not in page
    assert page.count("</script>") == 2  # the data block and the chart code, nothing injected
