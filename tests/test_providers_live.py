"""真实接口连通性测试（需联网，失败不阻断，仅提示）。

运行方式：:

    pytest tests/test_providers_live.py -v -s

这些测试访问真实公开接口，可能因网络/风控/接口变更而失败，
用于人工核对接口是否仍可用，不作为 CI 强校验。
"""

import pytest

from stockapi import (
    EastMoneyProvider,
    NeteaseProvider,
    SinaProvider,
    TencentProvider,
)


def _check(provider, method, symbol, label):
    try:
        data = method(symbol)
        assert data is not None, f"{label} 返回空"
        print(f"[OK] {label}: {data}")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"{label} 暂不可用（网络/风控/接口变更）: {exc}")


def test_eastmoney_quote():
    em = EastMoneyProvider()
    _check(em, em.quote, "600519", "东财快照")


def test_eastmoney_kline():
    em = EastMoneyProvider()
    try:
        bars = em.kline("sh600519", limit=10)
        assert len(bars) > 0
        print(f"[OK] 东财K线: {len(bars)} 根, 最新 {bars[-1].as_dict()}")
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"东财K线暂不可用: {exc}")


def test_tencent_quote():
    tx = TencentProvider()
    _check(tx, tx.quote, "600519", "腾讯快照")


def test_sina_quote():
    sina = SinaProvider()
    _check(sina, sina.quote, "600519", "新浪快照")


def test_netease_quote():
    ne = NeteaseProvider()
    _check(ne, ne.quote, "600519", "网易快照")
