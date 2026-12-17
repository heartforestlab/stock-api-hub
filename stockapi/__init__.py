"""stockapi — A 股公开数据接口统一封装库。

一行代码获取行情，屏蔽各平台字段、编码、单位差异。

快速开始::

    from stockapi import StockAPI

    api = StockAPI()
    quote = api.quote("600519")            # 自动降级：东财 → 腾讯 → 新浪 → 网易
    bars = api.kline("600519", limit=100)  # 日线，统一为 Bar 对象
    print(quote.price, quote.pct_chg)

也可直接使用某个平台::

    from stockapi import EastMoneyProvider
    em = EastMoneyProvider()
    print(em.quote("sh600519").price)

免责声明：本库封装的是各平台网页端公开异步接口，非官方开放 API，
无 SLA 保证，仅供个人学习与研究使用，不构成投资建议。
"""

from .exceptions import (
    NetworkError,
    ParseError,
    RateLimitError,
    StockAPIError,
    UnsupportedSymbolError,
)
from .models import Bar, CapitalFlow, Quote
from .providers import (
    EastMoneyProvider,
    NeteaseProvider,
    SinaProvider,
    THSProvider,
    TencentProvider,
    XueqiuProvider,
)

__version__ = "0.1.0"

__all__ = [
    "StockAPI",
    "Quote", "Bar", "CapitalFlow",
    "EastMoneyProvider", "TencentProvider", "SinaProvider",
    "NeteaseProvider", "THSProvider", "XueqiuProvider",
    "StockAPIError", "NetworkError", "ParseError",
    "RateLimitError", "UnsupportedSymbolError",
]


class StockAPI:
    """统一门面：自动按优先级降级各平台，返回统一数据模型。

    默认行情优先级：东财 → 腾讯 → 新浪 → 网易。
    雪球需 cookie，默认不参与自动降级，可通过显式 provider 使用。
    """

    def __init__(self, quote_order: list[str] | None = None) -> None:
        self._providers: dict[str, object] = {}
        self.quote_order = quote_order or ["eastmoney", "tencent", "sina", "netease"]

    def _get(self, name: str):
        if name not in self._providers:
            factory = {
                "eastmoney": EastMoneyProvider,
                "tencent": TencentProvider,
                "sina": SinaProvider,
                "netease": NeteaseProvider,
                "ths": THSProvider,
                "xueqiu": XueqiuProvider,
            }.get(name)
            if not factory:
                raise ValueError(f"未知数据源: {name}")
            self._providers[name] = factory()
        return self._providers[name]

    def quote(self, symbol: str) -> Quote:
        """实时快照，按优先级自动降级。"""
        errors = []
        for name in self.quote_order:
            try:
                return self._get(name).quote(symbol)  # type: ignore[attr-defined]
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {exc}")
        raise StockAPIError("; ".join(errors))

    def kline(self, symbol: str, **kwargs) -> list[Bar]:
        """日线 K 线，按优先级自动降级，返回非空结果。"""
        errors = []
        for name in self.quote_order:
            try:
                bars = self._get(name).kline(symbol, **kwargs)  # type: ignore[attr-defined]
                if bars:
                    return bars
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {exc}")
        raise StockAPIError("; ".join(errors) or "所有数据源均未返回 K 线")
