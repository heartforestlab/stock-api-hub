"""雪球公开接口封装。

覆盖：单股/批量报价、K线、分时、资金流、财报、热帖。
雪球是唯一需要 cookie 的平台：所有 v5 接口须带 ``xq_a_token``。
本类会先访问首页自动获取匿名 token（无需登录）。
"""

from __future__ import annotations

import time
from typing import Any

from ..exceptions import ParseError
from ..models import Bar, Quote
from ..utils.http import RateLimiter, make_session
from ..utils.symbols import normalize, plain_code

_BASE = "https://stock.xueqiu.com/v5"
_HOME = "https://xueqiu.com/"


def to_xueqiu(symbol: str) -> str:
    """转为雪球 symbol：A股 SH600000 / SZ000001，港股 HK00700，美股 AAPL。"""
    code = normalize(symbol)
    if code.startswith("sh"):
        return "SH" + plain_code(code)
    if code.startswith("sz"):
        return "SZ" + plain_code(code)
    if code.startswith("bj"):
        return "BJ" + plain_code(code)
    return plain_code(code)


class XueqiuProvider:
    """雪球数据提供者（自动获取匿名 token）。"""

    name = "xueqiu"

    def __init__(self, timeout: float = 10.0, min_interval: float = 0.3) -> None:
        self.timeout = timeout
        self._session = make_session("https://xueqiu.com/")
        self._limiter = RateLimiter(min_interval)
        self._token_ready = False

    def _ensure_token(self) -> None:
        """访问首页触发 xq_a_token 下发（匿名即可）。"""
        if self._token_ready and self._session.cookies.get("xq_a_token"):
            return
        try:
            self._session.get(_HOME, timeout=self.timeout)
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"雪球首页访问失败，无法获取 token: {exc}") from exc
        if not self._session.cookies.get("xq_a_token"):
            raise ParseError("雪球未下发 xq_a_token，接口可能被风控")
        self._token_ready = True

    def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        self._ensure_token()
        self._limiter.wait()
        try:
            resp = self._session.get(
                f"{_BASE}/{path}", params=params, timeout=self.timeout
            )
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"雪球接口请求失败: {exc}") from exc
        if payload.get("error_code") != 0:
            raise ParseError(f"雪球返回错误: {payload.get('error_description')}")
        return payload.get("data") or {}

    def quote(self, symbol: str) -> Quote:
        """单股详情。"""
        d = self._get("stock/quote.json", {"symbol": to_xueqiu(symbol), "extend": "detail"})
        q = d.get("quote") or {}

        def num(key: str) -> float | None:
            v = q.get(key)
            return float(v) if isinstance(v, (int, float)) else None

        return Quote(
            symbol=normalize(symbol),
            name=str(q.get("name") or ""),
            price=num("current"), prev_close=num("last_close"),
            open=num("open"), high=num("high"), low=num("low"),
            change=num("chg"), pct_chg=num("percent"),
            volume=num("volume"), amount=num("amount"),
            turnover=num("turnover_rate"),
            provider=self.name, raw=q,
        )

    def quotes(self, symbols: list[str]) -> list[Quote]:
        """批量报价。"""
        if not symbols:
            return []
        d = self._get(
            "stock/batch/quote.json",
            {"symbol": ",".join(to_xueqiu(s) for s in symbols), "extend": "detail"},
        )
        out = []
        for item in d.get("items") or []:
            q = item.get("quote") or {}
            sym = str(q.get("symbol") or "")
            try:
                norm = normalize(sym)
            except Exception:  # noqa: BLE001
                continue

            def num(key: str) -> float | None:
                v = q.get(key)
                return float(v) if isinstance(v, (int, float)) else None

            out.append(
                Quote(
                    symbol=norm, name=str(q.get("name") or ""),
                    price=num("current"), prev_close=num("last_close"),
                    open=num("open"), high=num("high"), low=num("low"),
                    change=num("chg"), pct_chg=num("percent"),
                    volume=num("volume"), amount=num("amount"),
                    turnover=num("turnover_rate"),
                    provider=self.name, raw=q,
                )
            )
        return out

    def kline(
        self,
        symbol: str,
        period: str = "day",
        limit: int = 120,
        adjust: str = "before",
    ) -> list[Bar]:
        """K线。period: day/week/month/60m/30m/1m；begin 为毫秒时间戳。"""
        pmap = {"day": "day", "d": "day", "week": "week", "w": "week",
                "month": "month", "m": "month", "1m": "1m", "5m": "5m",
                "30m": "30m", "60m": "60m"}
        p = pmap.get(str(period).lower(), "day")
        begin = int(time.time() * 1000)
        d = self._get(
            "stock/chart/kline.json",
            {
                "symbol": to_xueqiu(symbol),
                "begin": begin,
                "period": p,
                "type": adjust,
                "count": -abs(limit),
                "indicator": "kline",
            },
        )
        columns = d.get("column") or []
        bars = []
        for row in d.get("item") or []:
            if not isinstance(row, (list, tuple)) or len(row) < 6:
                continue
            rec = dict(zip(columns, row))
            try:
                import datetime as _dt
                ts = rec.get("timestamp")
                date = (
                    _dt.datetime.fromtimestamp(ts / 1000).strftime("%Y-%m-%d")
                    if ts else ""
                )
                bars.append(
                    Bar(
                        date=date,
                        open=float(rec["open"]), high=float(rec["high"]),
                        low=float(rec["low"]), close=float(rec["close"]),
                        volume=float(rec.get("volume", 0)),
                        amount=float(rec.get("amount", 0)) if rec.get("amount") else None,
                    )
                )
            except (KeyError, ValueError, TypeError):
                continue
        return bars

    def capital_flow(self, symbol: str) -> dict[str, Any]:
        """当日资金流（逐分钟）。"""
        return self._get(
            "stock/capital/flow.json", {"symbol": to_xueqiu(symbol)}
        )
