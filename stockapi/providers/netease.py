"""网易财经公开接口封装。

覆盖：实时快照（JSONP，含五档）、整段历史日线 CSV 下载（不复权）。
历史 CSV 是网易独有能力，可回溯至上市首日。
"""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from ..exceptions import ParseError
from ..models import Bar, Quote
from ..utils.http import RateLimiter, make_session
from ..utils.symbols import normalize, plain_code

_FEED = "https://api.money.126.net/data/feed/"
_CSV = "http://quotes.money.163.com/service/chddata.html"


def _netease_code(symbol: str) -> str:
    code = normalize(symbol)
    prefix = "0" if code.startswith("sh") else ("1" if code.startswith("sz") else "2")
    return prefix + plain_code(code)


class NeteaseProvider:
    """网易财经数据提供者。"""

    name = "netease"

    def __init__(self, timeout: float = 10.0, min_interval: float = 0.15) -> None:
        self.timeout = timeout
        self._session = make_session("http://quotes.money.163.com/")
        self._limiter = RateLimiter(min_interval)

    def _fetch(self, url: str, *, encoding: str | None = None) -> str:
        self._limiter.wait()
        try:
            resp = self._session.get(url, timeout=self.timeout)
            if encoding:
                resp.encoding = encoding
            resp.raise_for_status()
            return resp.text
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"网易接口请求失败: {exc}") from exc

    def quote(self, symbol: str) -> Quote:
        """实时快照（JSONP 剥壳后解析）。"""
        code = _netease_code(symbol)
        text = self._fetch(f"{_FEED}{code},money.api")
        m = re.search(r"\((.*)\)\s*;?\s*$", text, re.S)
        if not m:
            raise ParseError("网易快照 JSONP 格式异常")
        try:
            d = json.loads(m.group(1))
        except json.JSONDecodeError as exc:
            raise ParseError(f"网易快照解析失败: {exc}") from exc
        price = d.get("price")
        prev = d.get("yestclose")
        pct = d.get("percent")
        if isinstance(pct, (int, float)):
            pct = pct * 100  # 网易 percent 是小数
        return Quote(
            symbol=normalize(symbol),
            name=str(d.get("name") or ""),
            price=price, prev_close=prev, open=d.get("open"),
            high=d.get("high"), low=d.get("low"),
            change=d.get("updown"), pct_chg=pct,
            volume=d.get("volume"),  # 股
            amount=d.get("turnover"),  # 元
            timestamp=str(d.get("time") or ""),
            provider=self.name,
            raw=d,
        )

    def quotes(self, symbols: list[str]) -> list[Quote]:
        """批量快照。"""
        if not symbols:
            return []
        codes = ",".join(_netease_code(s) for s in symbols)
        text = self._fetch(f"{_FEED}{codes},money.api")
        m = re.search(r"\((.*)\)\s*;?\s*$", text, re.S)
        if not m:
            raise ParseError("网易快照 JSONP 格式异常")
        try:
            data = json.loads(m.group(1))
        except json.JSONDecodeError as exc:
            raise ParseError(f"网易快照解析失败: {exc}") from exc
        out = []
        for d in data.values():
            if not isinstance(d, dict) or "price" not in d:
                continue
            pct = d.get("percent")
            if isinstance(pct, (int, float)):
                pct = pct * 100
            out.append(
                Quote(
                    symbol=normalize(str(d.get("symbol", ""))[2:] or str(d.get("code", ""))),
                    name=str(d.get("name") or ""),
                    price=d.get("price"), prev_close=d.get("yestclose"),
                    open=d.get("open"), high=d.get("high"), low=d.get("low"),
                    change=d.get("updown"), pct_chg=pct,
                    volume=d.get("volume"), amount=d.get("turnover"),
                    timestamp=str(d.get("time") or ""),
                    provider=self.name, raw=d,
                )
            )
        return out

    def history_csv(
        self,
        symbol: str,
        start: str = "1990-01-01",
        end: str = "2030-12-31",
    ) -> list[Bar]:
        """整段历史日线 CSV（不复权），可回溯上市首日。"""
        params = (
            f"?code={_netease_code(symbol)}"
            f"&start={start.replace('-', '')}&end={end.replace('-', '')}"
            "&fields=TCLOSE;HIGH;LOW;TOPEN;LCLOSE;CHG;PCHG;"
            "TURNOVER;VOTURNOVER;VATURNOVER;TCAP;MCAP"
        )
        text = self._fetch(_CSV + params, encoding="gbk")
        reader = csv.DictReader(io.StringIO(text))
        bars = []
        for row in reader:
            try:
                bars.append(
                    Bar(
                        date=str(row.get("日期") or ""),
                        open=float(row["开盘价"]), high=float(row["最高价"]),
                        low=float(row["最低价"]), close=float(row["收盘价"]),
                        volume=float(row.get("成交量") or 0),  # 股
                        amount=float(row.get("成交金额") or 0),  # 元
                    )
                )
            except (KeyError, ValueError, TypeError):
                continue
        return bars
