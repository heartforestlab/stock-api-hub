"""数据模型测试（离线）。"""

from stockapi.models import Bar, CapitalFlow, Quote


def test_quote_as_dict():
    q = Quote(symbol="sh600519", name="贵州茅台", price=1500.0, pct_chg=1.5, provider="test")
    d = q.as_dict()
    assert d["symbol"] == "sh600519"
    assert d["price"] == 1500.0
    assert d["pct_chg"] == 1.5
    assert "raw" not in d


def test_bar_as_dict():
    b = Bar(date="2026-01-01", open=10, high=11, low=9, close=10.5, volume=1000)
    d = b.as_dict()
    assert d["close"] == 10.5
    assert d["volume"] == 1000


def test_capital_flow_as_dict():
    c = CapitalFlow(symbol="sz000001", main_net=1e8, provider="test")
    assert c.as_dict()["main_net"] == 1e8
