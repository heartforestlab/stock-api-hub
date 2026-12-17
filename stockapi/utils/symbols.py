"""证券代码规范化。

统一内部代码格式为 ``sh600519`` / ``sz000001`` / ``bj430047``，
并提供各平台所需格式的转换函数。
"""

from __future__ import annotations

import re

from ..exceptions import UnsupportedSymbolError

_CODE_RE = re.compile(r"^(sh|sz|bj)?(\d{6})$")
_INDEX_CODES = {"000001", "000002", "000688", "399001", "399006", "399102"}


def normalize(symbol: str) -> str:
    """把各种写法统一为 ``sh600519`` 形式。"""
    raw = str(symbol or "").strip().lower().replace(".", "").replace("_", "")
    m = _CODE_RE.match(raw)
    if not m:
        raise UnsupportedSymbolError(f"无法识别的证券代码: {symbol!r}")
    prefix, digits = m.groups()
    if prefix:
        return f"{prefix}{digits}"
    if digits.startswith(("600", "601", "603", "605", "688", "689", "900")):
        return f"sh{digits}"
    if digits.startswith(("000", "001", "002", "003", "300", "301", "200", "399")):
        return f"sz{digits}"
    if digits.startswith(("43", "83", "87", "88", "92")):
        return f"bj{digits}"
    raise UnsupportedSymbolError(f"无法判断市场的代码: {symbol!r}")


def to_eastmoney(symbol: str) -> str:
    """转为东财 secid，如 ``1.600519`` / ``0.000001``。"""
    code = normalize(symbol)
    market = "1" if code.startswith(("sh", "bj")) else "0"
    return f"{market}.{code[2:]}"


def to_tencent(symbol: str) -> str:
    """转为腾讯格式，即 normalize 结果，如 ``sh600519``。"""
    return normalize(symbol)


def to_sina(symbol: str) -> str:
    """转为新浪格式，同腾讯，如 ``sh600519``。"""
    return normalize(symbol)


def to_ths(symbol: str) -> str:
    """转为同花顺格式，如 ``hs_600519``。"""
    code = normalize(symbol)
    return f"hs_{code[2:]}"


def plain_code(symbol: str) -> str:
    """返回纯 6 位数字代码。"""
    return normalize(symbol)[2:]
