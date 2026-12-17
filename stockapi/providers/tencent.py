"""腾讯财经公开接口封装。

覆盖：实时快照（含五档）、实时资金流、日/周/月复权 K 线、分时、代码搜索。
返回 GBK 编码文本，快照按 ``~`` 分隔。
"""

from __future__ import annotations

import re
from typing import Any

from ..exceptions import ParseError
from ..models import Bar, CapitalFlow, Quote
from ..utils.http import RateLimiter, TTLCache, cached, make_session
from ..utils.symbols import normalize, to_tencent

_BASE = "https://qt.gtimg.cn/q="
_IFZQ = "https://web.ifzq.gtimg.cn/appstock/app"


class TencentProvider:
    """腾讯财经数据提供者。"""

    name = "tencent"

    def __init__(self, timeout: float = 10.0, min_interval: float = 0.12) -> None:
        self.timeout = timeout
        self._session = make_session("https://gu.qq.com/")
        self._limiter = RateLimiter(min_interval)
        self._cache = TTLCache()

    def _fetch_text(self, url: str) -> str:
        self._limiter.wait()
        try:
            resp = self._session.get(url, timeout=self.timeout)
            resp.encoding = "gbk"
            resp.raise_for_status()
            return resp.text
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"腾讯接口请求失败: {exc}") from exc

    def quote(self, symbol: str) -> Quote:
        """个股实时快照（含五档），字段按 ``~`` 索引解析。"""
        sym = to_tencent(symbol)
        text = self._fetch_text(_BASE + sym)
        m = re.search(rf'v_{sym}="([^"]*)"', text)
        if not m:
            raise ParseError(f"腾讯未返回 {sym} 的快照")
        f = m.group(1).split("~")

        def num(i: int) -> float | None:
            if i >= len(f) or f[i] in ("", "-"):
                return None
            try:
                return float(f[i])
            except ValueError:
                return None

        price, prev = num(3), num(4)
        change = num(31)
        pct = num(32)
        # 腾讯 volume 单位为手，转为股；amount 单位为万元，转为元
        vol_hands, amt_wan = num(36), num(37)
        return Quote(
            symbol=normalize(symbol),
            name=f[1] if len(f) > 1 else "",
            price=price,
            prev_close=prev,
            open=num(5),
            high=num(33),
            low=num(34),
            change=change,
            pct_chg=pct,
            volume=vol_hands * 100 if vol_hands is not None else None,
            amount=amt_wan * 10000 if amt_wan is not None else None,
            turnover=num(38),
            timestamp=f[30] if len(f) > 30 else "",
            provider=self.name,
            raw=f,
        )

    def quotes(self, symbols: list[str]) -> list[Quote]:
        """批量快照。"""
        if not symbols:
            return []
        syms = ",".join(to_tencent(s) for s in symbols)
        text = self._fetch_text(_BASE + syms)
        out = []
        for sym, content in re.findall(r'v_((?:sh|sz|bj)\d{6})="([^"]*)"', text):
            f = content.split("~")

            def num(i: int) -> float | None:
                if i >= len(f) or f[i] in ("", "-"):
                    return None
                try:
                    return float(f[i])
                except ValueError:
                    return None

            vol, amt = num(36), num(37)
            out.append(
                Quote(
                    symbol=normalize(sym),
                    name=f[1] if len(f) > 1 else "",
                    price=num(3), prev_close=num(4), open=num(5),
                    high=num(33), low=num(34), change=num(31), pct_chg=num(32),
                    volume=vol * 100 if vol is not None else None,
                    amount=amt * 10000 if amt is not None else None,
                    turnover=num(38),
                    timestamp=f[30] if len(f) > 30 else "",
                    provider=self.name,
                    raw=f,
                )
            )
        return out

    def capital_flow(self, symbol: str) -> CapitalFlow:
        """实时资金流（ff_ 前缀，文本格式，字段相对简略）。"""
        sym = to_tencent(symbol)
        text = self._fetch_text(_BASE + "ff_" + sym)
        m = re.search(rf'v_ff_{sym}="([^"]*)"', text)
        if not m:
            raise ParseError(f"腾讯未返回 {sym} 的资金流")
        fields = m.group(1).split("^")
        nums: list[float] = []
        for item in fields:
            part = item.split("~")
            for token in part:
                try:
                    nums.append(float(token))
                except ValueError:
                    continue
        return CapitalFlow(
            symbol=normalize(symbol),
            main_net=nums[0] if nums else None,
            provider=self.name,
            raw=m.group(1),
        )

    def kline(
        self,
        symbol: str,
        period: str = "day",
        adjust: str = "qfq",
        limit: int = 120,
    ) -> list[Bar]:
        """日/周/月复权 K 线。注意响应字段名是 ``qfqday``。"""
        sym = to_tencent(symbol)
        pmap = {"day": "day", "d": "day", "week": "week", "w": "week", "month": "month", "m": "month"}
        p = pmap.get(str(period).lower(), "day")
        fq = "" if str(adjust).lower() in ("", "none", "hfq") else "qfq"
        url = (
            f"{_IFZQ}/fqkline/get?param="
            f"{sym},{p},,,{limit},{fq}"
        )
        self._limiter.wait()
        try:
            resp = self._session.get(url, timeout=self.timeout)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"腾讯 K 线请求失败: {exc}") from exc
        node = ((payload.get("data") or {}).get(sym) or {})
        rows = node.get(f"qfq{p}") or node.get(p) or []
        bars = []
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) < 6:
                continue
            try:
                # 腾讯 K 线成交量单位为手，转为股
                bars.append(
                    Bar(
                        date=str(row[0]),
                        open=float(row[1]), close=float(row[2]),
                        high=float(row[3]), low=float(row[4]),
                        volume=float(row[5]) * 100,
                    )
                )
            except (ValueError, TypeError):
                continue
        return bars

    def minute(self, symbol: str) -> list[dict[str, Any]]:
        """当日分时。"""
        sym = to_tencent(symbol)
        self._limiter.wait()
        try:
            resp = self._session.get(f"{_IFZQ}/minute/query?code={sym}", timeout=self.timeout)
            resp.raise_for_status()
            payload = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"腾讯分时请求失败: {exc}") from exc
        data = (payload.get("data") or {}).get(sym) or {}
        return data.get("data") or []
