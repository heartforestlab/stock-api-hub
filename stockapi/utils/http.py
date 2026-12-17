"""共享 HTTP 会话、缓存与限频工具。

所有平台接口封装共用这里的会话管理，统一处理：
- User-Agent / Referer 请求头
- 超时与重试
- GBK / UTF-8 编码
- 简单的内存 TTL 缓存与最小请求间隔
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


def make_session(referer: str | None = None, *, retries: int = 2) -> requests.Session:
    """创建带重试与浏览器请求头的会话。"""
    session = requests.Session()
    session.headers.update({"User-Agent": DEFAULT_UA, "Accept": "*/*"})
    if referer:
        session.headers.update({"Referer": referer})
    retry = Retry(
        total=retries,
        backoff_factor=0.3,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


class TTLCache:
    """线程安全的内存 TTL 缓存。"""

    def __init__(self) -> None:
        self._data: dict[Any, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: Any, ttl: float) -> Any | None:
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return None
            ts, value = item
            if now - ts >= ttl:
                self._data.pop(key, None)
                return None
            return value

    def set(self, key: Any, value: Any) -> None:
        with self._lock:
            self._data[key] = (time.monotonic(), value)


class RateLimiter:
    """简单的最小间隔限频器，避免触发平台风控。"""

    def __init__(self, min_interval: float = 0.15) -> None:
        self.min_interval = min_interval
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            delta = self.min_interval - (now - self._last)
            if delta > 0:
                time.sleep(delta)
            self._last = time.monotonic()


def cached(ttl: float, cache: TTLCache, key_fn: Callable[..., Any]):
    """方法级 TTL 缓存装饰器（同步函数）。"""

    def decorator(func):
        def wrapper(*args, **kwargs):
            key = key_fn(*args, **kwargs)
            hit = cache.get(key, ttl)
            if hit is not None:
                return hit
            result = func(*args, **kwargs)
            cache.set(key, result)
            return result

        wrapper.__name__ = func.__name__
        wrapper.__doc__ = func.__doc__
        return wrapper

    return decorator
