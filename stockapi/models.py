"""统一数据模型。

不同平台的字段命名、单位、编码差异很大，这里定义统一输出结构，
让上层用同一套字段访问各平台数据。每个模型均保留 ``raw`` 字段存放原始返回，
便于核对与回溯。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Quote:
    """实时快照（统一口径）。

    价格单位：元；成交量 ``volume`` 统一为股；成交额 ``amount`` 统一为元。
    """

    symbol: str
    name: str = ""
    price: float | None = None
    prev_close: float | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    change: float | None = None
    pct_chg: float | None = None
    volume: float | None = None
    amount: float | None = None
    turnover: float | None = None
    timestamp: str = ""
    provider: str = ""
    raw: Any = field(default=None, repr=False)

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "price": self.price,
            "prev_close": self.prev_close,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "change": self.change,
            "pct_chg": self.pct_chg,
            "volume": self.volume,
            "amount": self.amount,
            "turnover": self.turnover,
            "timestamp": self.timestamp,
            "provider": self.provider,
        }


@dataclass
class Bar:
    """一根 K 线。volume 统一为股，amount 统一为元。"""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None
    amount: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "open": self.open,
            "high": self.high,
            "low": self.low,
            "close": self.close,
            "volume": self.volume,
            "amount": self.amount,
        }


@dataclass
class CapitalFlow:
    """资金流快照。金额统一为元。"""

    symbol: str
    main_net: float | None = None
    super_large_net: float | None = None
    large_net: float | None = None
    medium_net: float | None = None
    small_net: float | None = None
    timestamp: str = ""
    provider: str = ""
    raw: Any = field(default=None, repr=False)

    def as_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "main_net": self.main_net,
            "super_large_net": self.super_large_net,
            "large_net": self.large_net,
            "medium_net": self.medium_net,
            "small_net": self.small_net,
            "timestamp": self.timestamp,
            "provider": self.provider,
        }
