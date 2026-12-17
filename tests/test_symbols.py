"""代码规范化测试（离线）。"""

import pytest

from stockapi.utils.symbols import (
    normalize,
    plain_code,
    to_eastmoney,
    to_sina,
    to_ths,
)
from stockapi.exceptions import UnsupportedSymbolError


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("600519", "sh600519"),
        ("sh600519", "sh600519"),
        ("SH.600519", "sh600519"),
        ("000001", "sz000001"),
        ("sz.000001", "sz000001"),
        ("300750", "sz300750"),
        ("688981", "sh688981"),
        ("430047", "bj430047"),
    ],
)
def test_normalize(raw, expected):
    assert normalize(raw) == expected


def test_conversions():
    assert to_eastmoney("600519") == "1.600519"
    assert to_eastmoney("000001") == "0.000001"
    assert to_sina("sh600519") == "sh600519"
    assert to_ths("600519") == "hs_600519"
    assert plain_code("SH600519") == "600519"


def test_invalid():
    with pytest.raises(UnsupportedSymbolError):
        normalize("abc")
    with pytest.raises(UnsupportedSymbolError):
        normalize("12345")
