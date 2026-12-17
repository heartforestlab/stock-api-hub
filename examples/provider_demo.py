"""各平台单独调用示例。

直接运行：python examples/provider_demo.py

说明：各平台接口可能受网络 / 代理 / 风控 / 上游变更影响而临时不可用，
本示例对每个平台独立捕获异常，单个平台失败不影响其他平台演示。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stockapi import (
    EastMoneyProvider,
    NeteaseProvider,
    SinaProvider,
    THSProvider,
    TencentProvider,
    XueqiuProvider,
)


def demo(name, fn):
    """独立执行一个平台的演示，失败仅提示不影响整体。"""
    print(f"\n===== {name} =====")
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        print(f"[跳过] {name} 暂不可用（网络/代理/风控/接口变更）: {type(exc).__name__}: {exc}")


def eastmoney():
    em = EastMoneyProvider()
    print("快照:", em.quote("sh600519").as_dict())
    print("资金流:", em.capital_flow("600519").as_dict())
    print("板块资金(前2):", em.sector_flow("industry", limit=5)[:2])
    print("日线(近3):", [b.as_dict() for b in em.kline("sh600519", limit=3)])


def tencent():
    tx = TencentProvider()
    print("快照:", tx.quote("600519").as_dict())
    print("周线:", [b.as_dict() for b in tx.kline("sh600519", period="week", limit=3)])


def sina():
    sina = SinaProvider()
    print("快照:", sina.quote("600519").as_dict())
    print("复权因子(前2):", sina.adjust_factor("600519")[:2])


def netease():
    ne = NeteaseProvider()
    print("快照:", ne.quote("600519").as_dict())
    print("历史CSV(前2):", [b.as_dict() for b in ne.history_csv("600519", "2025-01-01", "2025-12-31")][:2])


def ths():
    ths = THSProvider()
    print("K线(前2):", [b.as_dict() for b in ths.kline("600519")][:2])


def xueqiu():
    xq = XueqiuProvider()  # 自动获取匿名 token
    print("快照:", xq.quote("600519").as_dict())


if __name__ == "__main__":
    demo("东方财富", eastmoney)
    demo("腾讯财经", tencent)
    demo("新浪财经", sina)
    demo("网易财经", netease)
    demo("同花顺", ths)
    demo("雪球", xueqiu)
