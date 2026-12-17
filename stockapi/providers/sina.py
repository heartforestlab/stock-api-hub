"""新浪财经公开接口封装。

覆盖：实时快照（含五档，GBK）、K线、复权因子、日度资金流。
快照必须带 Referer，否则 403。
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..exceptions import ParseError
from ..models import Bar, CapitalFlow, Quote
from ..utils.http import RateLimiter, make_session
from ..utils.symbols import normalize, to_sina

_HQ = "https://hq.sinajs.cn/list="
_KLINE = (
    "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "CN_MarketData.getKLineData"
)
_FLOW = (
    "https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
    "MoneyFlow.ssl_qsfx_zjlrqs"
)


class SinaProvider:
    """新浪财经数据提供者。"""

    name = "sina"

    def __init__(self, timeout: float = 10.0, min_interval: float = 0.15) -> None:
        self.timeout = timeout
        self._session = make_session("https://finance.sina.com.cn/")
        self._limiter = RateLimiter(min_interval)

    def _fetch(self, url: str, *, gbK: bool = False) -> str:
        self._limiter.wait()
        try:
            resp = self._session.get(url, timeout=self.timeout)
            if gbK:
                resp.encoding = "gbk"
            resp.raise_for_status()
            return resp.text
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"新浪接口请求失败: {exc}") from exc

    def quote(self, symbol: str) -> Quote:
        """实时快照（含五档）。"""
        sym = to_sina(symbol)
        text = self._fetch(_HQ + sym, gbK=True)
        m = re.search(rf'var hq_str_{sym}="([^"]*)"', text)
        if not m or not m.group(1):
            raise ParseError(f"新浪未返回 {sym} 的快照")
        f = m.group(1).split(",")

        def num(i: int) -> float | None:
            if i >= len(f) or f[i] == "":
                return None
            try:
                return float(f[i])
            except ValueError:
                return None

        price, prev = num(3), num(2)
        vol, amt = num(8), num(9)  # 股 / 元
        return Quote(
            symbol=normalize(symbol),
            name=f[0] if f else "",
            price=price, prev_close=prev, open=num(1),
            high=num(4), low=num(5),
            change=price - prev if price is not None and prev is not None else None,
            pct_chg=(price / prev - 1) * 100 if price and prev else None,
            volume=vol, amount=amt,
            timestamp=f"{f[30]} {f[31]}" if len(f) > 31 else "",
            provider=self.name,
            raw=f,
        )

    def quotes(self, symbols: list[str]) -> list[Quote]:
        """批量快照。"""
        if not symbols:
            return []
        text = self._fetch(_HQ + ",".join(to_sina(s) for s in symbols), gbK=True)
        out = []
        for m in re.finditer(r'var hq_str_((?:sh|sz|bj)\d{6})="([^"]*)"', text):
            sym, content = m.group(1), m.group(2)
            if not content:
                continue
            f = content.split(",")

            def num(i: int) -> float | None:
                if i >= len(f) or f[i] == "":
                    return None
                try:
                    return float(f[i])
                except ValueError:
                    return None

            price, prev = num(3), num(2)
            out.append(
                Quote(
                    symbol=normalize(sym), name=f[0],
                    price=price, prev_close=prev, open=num(1),
                    high=num(4), low=num(5),
                    pct_chg=(price / prev - 1) * 100 if price and prev else None,
                    volume=num(8), amount=num(9),
                    timestamp=f"{f[30]} {f[31]}" if len(f) > 31 else "",
                    provider=self.name, raw=f,
                )
            )
        return out

    def kline(
        self,
        symbol: str,
        period: str = "day",
        limit: int = 500,
    ) -> list[Bar]:
        """历史 K 线。scale: 5/15/30/60 分, 240 日, 1200 周。"""
        scale_map = {
            "5": 5, "15": 15, "30": 30, "60": 60,
            "day": 240, "240": 240, "d": 240,
            "week": 1200, "1200": 1200, "w": 1200,
        }
        scale = scale_map.get(str(period).lower(), 240)
        url = (
            f"{_KLINE}?symbol={to_sina(symbol)}&scale={scale}"
            f"&ma=no&datalen={min(limit, 1023)}"
        )
        text = self._fetch(url)
        try:
            rows = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ParseError(f"新浪 K 线返回非标准 JSON: {exc}") from exc
        bars = []
        for row in rows or []:
            try:
                bars.append(
                    Bar(
                        date=str(row.get("day", ""))[:10],
                        open=float(row["open"]), high=float(row["high"]),
                        low=float(row["low"]), close=float(row["close"]),
                        volume=float(row.get("volume", 0)),  # 股
                    )
                )
            except (KeyError, ValueError, TypeError):
                continue
        return bars

    def adjust_factor(self, symbol: str, forward: bool = True) -> list[dict[str, Any]]:
        """复权因子（仅列除权日）。forward=True 前复权 qfq.js，否则后复权 hfq.js。"""
        sym = to_sina(symbol)
        name = "qfq" if forward else "hfq"
        url = f"https://finance.sina.com.cn/realstock/company/{sym}/{name}.js"
        text = self._fetch(url)
        # 响应形如 var sh600519qfq={"total":33,"data":[...]} /* 校验注释 */
        # 末尾可能带 /*...*/ 注释块，先去掉再匹配 JSON 对象
        cleaned = re.sub(r"/\*.*?\*/", "", text, flags=re.S).strip()
        m = re.search(r"=\s*(\{.*\})\s*;?\s*$", cleaned, re.S)
        if not m:
            raise ParseError("新浪复权因子格式异常")
        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError as exc:
            raise ParseError(f"新浪复权因子 JSON 解析失败: {exc}") from exc
        return data.get("data") or []

    def capital_flow_history(self, symbol: str, days: int = 10) -> list[dict[str, Any]]:
        """日度资金流历史（口径：超大单+大单，与东财不可直接比较）。"""
        url = (
            f"{_FLOW}?page=1&num={days}&sort=opendate&asc=0"
            f"&daima={to_sina(symbol)}"
        )
        text = self._fetch(url)
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            m = re.search(r"\((.*)\)", text, re.S)
            if not m:
                raise ParseError("新浪资金流返回格式异常")
            payload = json.loads(m.group(1))
        return payload if isinstance(payload, list) else (payload.get("data") or [])
