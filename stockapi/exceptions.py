"""库异常定义。"""


class StockAPIError(Exception):
    """所有数据获取失败的基类。"""


class NetworkError(StockAPIError):
    """网络请求或上游返回异常。"""


class ParseError(StockAPIError):
    """上游返回格式异常或字段校验失败。"""


class UnsupportedSymbolError(StockAPIError):
    """证券代码格式不受支持。"""


class RateLimitError(StockAPIError):
    """触发平台风控或限频。"""
