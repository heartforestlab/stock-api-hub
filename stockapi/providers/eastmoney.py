"""东方财富公开接口封装。

覆盖：实时快照、批量报价、K线、分时、资金流、板块/榜单、情绪股池、龙虎榜/财报。

注意：这些是网页前端公开异步接口，非官方开放 API，无 SLA。
字段编号在 ``stock/get`` 与 ``clist/get`` 两套体系间不通用，本模块分别处理。
"""

from __future__ import annotations

from typing import Any

from ..exceptions import ParseError
from ..models import Bar, CapitalFlow, Quote
from ..utils.http import RateLimiter, TTLCache, make_session
from ..utils.symbols import normalize, plain_code, to_eastmoney

_BASE_PUSH2 = "https://push2.eastmoney.com/api/qt"
_BASE_HIS = "https://push2his.eastmoney.com/api/qt"
_BASE_EX = "https://push2ex.eastmoney.com"
_BASE_DC = "https://datacenter-web.eastmoney.com/api/data/v1/get"

# 网页匿名凭证串（非申请 token）
UT = "bd1d9ddb04089700cf9c27f6f7426281"
UT_EX = "7eea3edcaed734bea9cbfc24409ed989"


class EastMoneyProvider:
    """东方财富数据提供者。

    示例::

        em = EastMoneyProvider()
        q = em.quote("600519")
        bars = em.kline("sh600519", period="day", limit=100)
    """

    name = "eastmoney"

    def __init__(self, timeout: float = 10.0, min_interval: float = 0.2) -> None:
        self.timeout = timeout
        self._session = make_session("https://quote.eastmoney.com/")
        self._limiter = RateLimiter(min_interval)
        self._cache = TTLCache()

    def _get(self, url: str, params: dict[str, Any], *, referer: str | None = None) -> dict[str, Any]:
        self._limiter.wait()
        headers = {"Referer": referer} if referer else None
        try:
            resp = self._session.get(url, params=params, headers=headers, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001
            raise ParseError(f"东方财富接口请求失败: {exc}") from exc

    # ---------- 行情 ----------
    def quote(self, symbol: str) -> Quote:
        """个股实时快照。"""
        secid = to_eastmoney(symbol)
        payload = self._get(
            f"{_BASE_PUSH2}/stock/get",
            {
                "secid": secid,
                "fields": "f43,f44,f45,f46,f47,f48,f50,f51,f52,f57,f58,f60,f116,f117,f168,f169,f170,f171",
                "ut": UT,
                "fltt": 2,
                "invt": 2,
            },
        )
        d = payload.get("data") or {}
        if not d:
            raise ParseError("东方财富未返回快照数据")

        def num(key: str) -> float | None:
            v = d.get(key)
            return float(v) if isinstance(v, (int, float)) else None

        price, prev = num("f43"), num("f60")
        change = price - prev if price is not None and prev is not None else num("f169")
        pct = num("f170")
        return Quote(
            symbol=normalize(symbol),
            name=str(d.get("f58") or ""),
            price=price,
            prev_close=prev,
            open=num("f46"),
            high=num("f44"),
            low=num("f45"),
            change=change,
            pct_chg=pct,
            volume=num("f47"),          # 手，转换见下方说明
            amount=num("f48"),          # 元
            turnover=num("f168"),
            provider=self.name,
            raw=d,
        )

    def quotes(self, symbols: list[str]) -> list[Quote]:
        """批量报价。"""
        if not symbols:
            return []
        secids = ",".join(to_eastmoney(s) for s in symbols)
        payload = self._get(
            f"{_BASE_PUSH2}/ulist.np/get",
            {
                "secids": secids,
                "fields": "f2,f3,f4,f5,f6,f8,f12,f14,f20,f21,f62,f184",
                "ut": UT,
                "fltt": 2,
                "invt": 2,
            },
        )
        diff = (payload.get("data") or {}).get("diff") or []
        if isinstance(diff, dict):
            diff = list(diff.values())
        out = []
        for d in diff:
            code = str(d.get("f12") or "")

            def num(key: str) -> float | None:
                v = d.get(key)
                return float(v) if isinstance(v, (int, float)) else None

            out.append(
                Quote(
                    symbol=normalize(code) if code else "",
                    name=str(d.get("f14") or ""),
                    price=num("f2"),
                    pct_chg=num("f3"),
                    change=num("f4"),
                    volume=num("f5"),
                    amount=num("f6"),
                    turnover=num("f8"),
                    provider=self.name,
                    raw=d,
                )
            )
        return out

    def kline(
        self,
        symbol: str,
        period: str = "day",
        adjust: str = "qfq",
        limit: int = 120,
        start: str = "",
        end: str = "",
    ) -> list[Bar]:
        """历史 K 线。

        period: 1/5/15/30/60 分, day/101 日, week/102 周, month/103 月。
        adjust: ``""`` 不复权 / ``qfq`` 前复权 / ``hfq`` 后复权。

        注意：前复权（qfq）在分红送转较多的老股票上，上市初期可能出现
        负价格（历史价格被向前复权调整所致），属数据特性而非错误。
        如需绝对价格请用 ``adjust=""`` 不复权。
        """
        klt_map = {
            "1": 1, "5": 5, "15": 15, "30": 30, "60": 60,
            "min": 1, "day": 101, "101": 101, "d": 101,
            "week": 102, "102": 102, "w": 102,
            "month": 103, "103": 103, "m": 103,
        }
        fqt_map = {"": 0, "none": 0, "qfq": 1, "hfq": 2}
        # 东财在 beg/end 均为空时忽略 lmt 并返回全部历史；用 lmt 配合 end=今天
        # 取最近 N 根更可靠。若调用方给了 start，则尊重日期区间。
        from datetime import datetime

        beg = start.replace("-", "")
        end_s = end.replace("-", "") or datetime.now().strftime("%Y%m%d")
        payload = self._get(
            f"{_BASE_HIS}/stock/kline/get",
            {
                "secid": to_eastmoney(symbol),
                "klt": klt_map.get(str(period).lower(), 101),
                "fqt": fqt_map.get(str(adjust).lower(), 1),
                "beg": beg,
                "end": end_s,
                "lmt": limit if not beg else 1000000,
                "fields1": "f1,f2,f3,f4,f5,f6",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",
                "ut": UT,
            },
        )
        klines = ((payload.get("data") or {}).get("klines") or [])
        bars: list[Bar] = []
        for line in klines:
            p = str(line).split(",")
            if len(p) < 6:
                continue
            try:
                bars.append(
                    Bar(
                        date=p[0],
                        open=float(p[1]), close=float(p[2]),
                        high=float(p[3]), low=float(p[4]),
                        volume=float(p[5]),
                        amount=float(p[6]) if len(p) > 6 and p[6] else None,
                    )
                )
            except ValueError:
                continue
        # 未指定明确起始日时，只返回最近 limit 根（东财空 beg 会返回全量）
        if not start and limit and len(bars) > limit:
            bars = bars[-limit:]
        return bars

    def capital_flow(self, symbol: str) -> CapitalFlow:
        """个股当日资金流（主力/超大/大/中/小单）。"""
        payload = self._get(
            f"{_BASE_PUSH2}/stock/fflow/kline/get",
            {
                "secid": to_eastmoney(symbol),
                "lmt": 0,
                "klt": 1,
                "fields1": "f1,f2,f3,f7",
                "fields2": "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63",
                "ut": UT,
            },
            referer="https://data.eastmoney.com/",
        )
        klines = ((payload.get("data") or {}).get("klines") or [])
        if not klines:
            raise ParseError("东方财富未返回资金流数据")
        p = str(klines[-1]).split(",")
        vals = [float(x) if x not in ("", "-") else None for x in p[1:6]]

        def pick(i: int) -> float | None:
            return vals[i] if i < len(vals) else None

        return CapitalFlow(
            symbol=normalize(symbol),
            main_net=pick(0),
            small_net=pick(1),
            medium_net=pick(2),
            large_net=pick(3),
            super_large_net=pick(4),
            timestamp=p[0] if p else "",
            provider=self.name,
            raw=klines[-1],
        )

    # ---------- 榜单 / 股池 / 财报 ----------
    def sector_flow(self, board: str = "industry", limit: int = 100) -> list[dict[str, Any]]:
        """板块资金流排行。board: industry / concept。"""
        fs = "m:90+t:3+f:!50" if board == "concept" else "m:90+t:2+f:!50"
        payload = self._get(
            f"{_BASE_PUSH2}/clist/get",
            {
                "pn": 1, "pz": limit, "po": 1, "np": 1,
                "ut": UT, "fltt": 2, "invt": 2,
                "fid": "f62", "fs": fs,
                "fields": "f12,f14,f3,f62,f184,f66,f104,f105,f128,f140",
            },
            referer="https://data.eastmoney.com/",
        )
        diff = (payload.get("data") or {}).get("diff") or []
        if isinstance(diff, dict):
            diff = list(diff.values())
        return list(diff)

    def limit_up_pool(self, date: str, pool: str = "zt") -> list[dict[str, Any]]:
        """情绪股池。pool: zt涨停 / zb炸板 / dt跌停 / qs强势 / cx次新 / yzt昨涨停。"""
        url_map = {
            "zt": f"{_BASE_EX}/getTopicZTPool",
            "zb": f"{_BASE_EX}/getTopicZBPool",
            "dt": f"{_BASE_EX}/getTopicDTPool",
            "qs": f"{_BASE_EX}/getTopicQSPool",
            "cx": f"{_BASE_EX}/getTopicCXPool",
            "yzt": f"{_BASE_EX}/getYesterdayZTPool",
        }
        url = url_map.get(pool)
        if not url:
            raise ParseError(f"未知股池类型: {pool}")
        payload = self._get(
            url,
            {
                "ut": UT_EX,
                "dpt": "wz.ztzt",
                "date": date.replace("-", ""),
                "sort": "fbt:asc",
                "Pageindex": 0,
                "pagesize": 200,
            },
            referer="https://quote.eastmoney.com/",
        )
        return ((payload.get("data") or {}).get("pool") or [])

    def datacenter(
        self,
        report_name: str,
        *,
        filter_expr: str = "",
        columns: str = "ALL",
        page: int = 1,
        size: int = 50,
        sort_columns: str = "",
        sort_types: str = "-1",
    ) -> list[dict[str, Any]]:
        """通用数据中心查询（龙虎榜/财报/分红/股东数等）。

        常用 report_name：
        - ``RPT_DAILYBILLBOARD_DETAILS`` 龙虎榜明细
        - ``RPT_LICO_FN_CPD`` 业绩报表
        - ``RPT_DMSK_FN_BALANCE`` / ``INCOME`` / ``CASHFLOW`` 三大报表
        - ``RPT_SHAREBONUS_DET`` 分红
        """
        params: dict[str, Any] = {
            "reportName": report_name,
            "columns": columns,
            "pageNumber": page,
            "pageSize": size,
            "source": "WEB",
            "client": "WEB",
        }
        if filter_expr:
            params["filter"] = filter_expr
        if sort_columns:
            params["sortColumns"] = sort_columns
            params["sortTypes"] = sort_types
        payload = self._get(_BASE_DC, params, referer="https://data.eastmoney.com/")
        result = payload.get("result")
        if not isinstance(result, dict):
            raise ParseError(f"数据中心报表 {report_name} 无数据或报表名已失效")
        return result.get("data") or []

    def dragon_tiger(self, trade_date: str, code: str = "") -> list[dict[str, Any]]:
        """龙虎榜明细。trade_date 形如 ``2026-11-27``。"""
        parts = [f"(TRADE_DATE='{trade_date}')"]
        if code:
            parts.append(f"(SECURITY_CODE='{plain_code(code)}')")
        return self.datacenter(
            "RPT_DAILYBILLBOARD_DETAILS",
            filter_expr="".join(parts),
            sort_columns="TRADE_DATE,SECURITY_CODE",
        )
