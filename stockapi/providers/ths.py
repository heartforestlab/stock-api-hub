"""同花顺公开接口封装。

覆盖：K线、人气热榜、涨停原因池。
接口多为 JSONP，需带 Referer；限频严格，建议 ≥1s 间隔。
"""

from __future__ import annotations

import json
import re
from typing import Any

from ..exceptions import ParseError
from ..models import Bar
from ..utils.http import RateLimiter, make_session
from ..utils.symbols import normalize, plain_code, to_ths

_KLINE = "https://d.10jqka.com.cn/v6/line/{sym}/{period}/last.js"
_HOT = "https://dq.10jqka.com.cn/fuyao/hot_list_data/out/hot_list/v1/stock"
_ZT = "https://data.10jqka.com.cn/dataapi/limit_up/limit_up_pool"


class THSProvider:
    """同花顺数据提供者。"""

    name = "ths"

    def __init__(self, timeout: float = 10.0, min_interval: float = 1.0) -> None:
        self.timeout = timeout
        self._session = make_session("https://stockpage.10jqka.com.cn/")
        self._limiter = RateLimiter(min_interval)

    def _fetch(self, url: str, *, referer: str | None = None) -> str:
        self._limiter.wait()
        headers = {"Referer": referer} if referer else None
        try:
            resp = self._session.get(url, timeout=self.timeout, headers=headers)
            resp.raise_for_status()
            return resp.text
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"同花顺接口请求失败: {exc}") from exc

    def kline(self, symbol: str, period: str = "day") -> list[Bar]:
        """K线。period: day/week/month/min（窗口固定，不可翻页）。"""
        pmap = {"day": "01", "d": "01", "week": "11", "w": "11",
                "month": "12", "m": "12", "min": "41", "60": "41"}
        p = pmap.get(str(period).lower(), "01")
        sym = to_ths(symbol)
        text = self._fetch(_KLINE.format(sym=sym, period=p))
        m = re.search(r"\((\{.*\})\)\s*;?\s*$", text, re.S)
        if not m:
            raise ParseError("同花顺 K 线 JSONP 格式异常")
        try:
            payload = json.loads(m.group(1))
        except json.JSONDecodeError as exc:
            raise ParseError(f"同花顺 K 线解析失败: {exc}") from exc
        bars = []
        for line in str(payload.get("data", "")).split(";"):
            f = line.split(",")
            if len(f) < 8 or not re.fullmatch(r"\d{8}", f[0]):
                continue
            try:
                # 同花顺成交量单位为股，成交额为元
                bars.append(
                    Bar(
                        date=f"{f[0][:4]}-{f[0][4:6]}-{f[0][6:]}",
                        open=float(f[1]), high=float(f[2]), low=float(f[3]),
                        close=float(f[4]), volume=float(f[5]),
                        amount=float(f[6]) if f[6] else None,
                    )
                )
            except ValueError:
                continue
        return bars

    def hot_list(self, limit: int = 50, list_type: str = "normal") -> list[dict[str, Any]]:
        """人气热榜。list_type 对应平台榜单分类。"""
        text = self._fetch(
            _HOT,
            referer="https://eq.10jqka.com.cn/",
        )
        # 该接口返回标准 JSON
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ParseError(f"同花顺热榜解析失败: {exc}") from exc
        items = ((payload.get("data") or {}).get("stock_list") or [])
        out = []
        for row in items:
            code = str(row.get("code") or "")
            if not code.isdigit():
                continue
            try:
                out.append(normalize(code))
            except ParseError:
                continue
        # 返回结构化榜单（含排名与名称）
        result = []
        for row in items[:limit]:
            code = str(row.get("code") or "")
            try:
                sym = normalize(code)
            except Exception:  # noqa: BLE001
                continue
            tag = row.get("tag") or {}
            result.append(
                {
                    "symbol": sym,
                    "name": str(row.get("name") or ""),
                    "rank": row.get("order"),
                    "concepts": tag.get("concept_tag") if isinstance(tag, dict) else [],
                    "reason": str(row.get("analyse_title") or ""),
                    "raw": row,
                }
            )
        return result

    def limit_up_reasons(self, date: str, limit: int = 200) -> list[dict[str, Any]]:
        """涨停原因题材。date 形如 ``2026-11-27``。"""
        text = self._fetch(
            _ZT,
            referer="https://data.10jqka.com.cn/",
        )
        # 该接口为 JSONP 或 JSON，兼容两种
        if text.strip().startswith("{"):
            payload = json.loads(text)
        else:
            m = re.search(r"\((\{.*\})\)\s*;?\s*$", text, re.S)
            if not m:
                raise ParseError("同花顺涨停池格式异常")
            payload = json.loads(m.group(1))
        info = ((payload.get("data") or {}).get("info") or [])
        out = []
        for row in info[:limit]:
            code = str(row.get("code") or "")
            try:
                sym = normalize(code)
            except Exception:  # noqa: BLE001
                continue
            reason = str(row.get("reason_type") or "")
            out.append(
                {
                    "symbol": sym,
                    "reason": reason,
                    "themes": [t.strip() for t in reason.split("+") if t.strip()],
                    "board_type": str(row.get("limit_up_type") or ""),
                    "raw": row,
                }
            )
        return out
