"""Tiny stdlib HTTP client with timeouts and a global deadline, so one slow host can't stall a sync."""

from __future__ import annotations

import json
import ssl
import time
import urllib.error
import urllib.request
from typing import Any

USER_AGENT = "SeedlineBot/1.0 (+https://github.com/biswajeetdev/seedline)"
DEFAULT_TIMEOUT = 15
_deadline: float | None = None

try:  # macOS python.org builds often lack a CA bundle; certifi fixes that when present.
    import certifi
    _SSL = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    _SSL = ssl.create_default_context()


class OutOfTime(Exception):
    pass


def set_budget(seconds: float) -> None:
    global _deadline
    _deadline = time.monotonic() + seconds


def time_left() -> float:
    return float("inf") if _deadline is None else _deadline - time.monotonic()


def fetch(url: str, timeout: float = DEFAULT_TIMEOUT) -> bytes:
    if time_left() <= 0:
        raise OutOfTime(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=min(timeout, max(1.0, time_left())), context=_SSL) as r:
        return r.read()


def fetch_text(url: str, timeout: float = DEFAULT_TIMEOUT) -> str:
    return fetch(url, timeout).decode("utf-8", "replace")


def fetch_json(url: str, timeout: float = DEFAULT_TIMEOUT) -> Any:
    return json.loads(fetch(url, timeout))


def try_json(url: str, timeout: float = DEFAULT_TIMEOUT) -> Any | None:
    """JSON or None on 4xx/5xx/network error. OutOfTime still propagates."""
    try:
        return fetch_json(url, timeout)
    except OutOfTime:
        raise
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None
