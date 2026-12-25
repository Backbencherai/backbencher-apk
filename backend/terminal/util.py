from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import numpy as np
import pandas as pd


class TerminalError(Exception):
    status = 400
    code = "error"

    def __init__(self, message: str, **detail: Any):
        super().__init__(message)
        self.message, self.detail = message, detail


class DataUnavailable(TerminalError):
    """The source has no usable data. Callers must surface this and never substitute a value."""
    status, code = 503, "data_unavailable"


class InsufficientData(TerminalError):
    status, code = 422, "insufficient_data"


class InvalidInput(TerminalError):
    status, code = 422, "invalid_input"


class NotPermitted(TerminalError):
    status, code = 403, "not_permitted"


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(UTC).isoformat(timespec="seconds") if dt else None


def parse_iso(s: str) -> datetime:
    d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def num(x: Any) -> float | None:
    """Finite float, or None. Missing data stays missing."""
    if x is None or isinstance(x, bool):
        return None
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def div(a: Any, b: Any) -> float | None:
    a, b = num(a), num(b)
    return None if a is None or b is None or b == 0 else a / b


def clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def clean(o: Any) -> Any:
    """Convert to strict JSON types. NaN and infinity become null."""
    if o is None or isinstance(o, (str, bool, int)):
        return o
    if isinstance(o, (float, np.floating)):
        return float(o) if math.isfinite(o) else None
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple, set, np.ndarray, pd.Index)):
        return [clean(v) for v in o]
    if o is pd.NaT:
        return None
    if isinstance(o, (datetime, date)):
        return o.isoformat()
    if isinstance(o, pd.Series):
        return clean(o.to_dict())
    return str(o)


MPL_LOCK = threading.Lock()  # pyplot keeps global state and is not thread safe
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)


class TTLCache:
    """Thread-safe TTL cache with single-flight loads and short negative caching of failures."""

    def __init__(self, max_items: int = 2000, error_ttl: float = 10.0):
        self._d: dict[Any, tuple[float, bool, Any]] = {}
        self._locks: dict[Any, threading.Lock] = {}
        self._guard = threading.Lock()
        self.max_items, self.error_ttl = max_items, error_ttl

    def _peek(self, key: Any) -> tuple[bool, Any]:
        hit = self._d.get(key)
        if hit and hit[0] > time.monotonic():
            if hit[1]:
                return True, hit[2]
            raise hit[2]
        return False, None

    def get(self, key: Any, ttl: float, load: Callable[[], Any]) -> Any:
        ok, v = self._peek(key)
        if ok:
            return v
        with self._guard:
            lock = self._locks.setdefault(key, threading.Lock())
        with lock:
            ok, v = self._peek(key)
            if ok:
                return v
            try:
                v = load()
            except TerminalError as e:
                self._put(key, self.error_ttl, False, e)
                raise
            self._put(key, ttl, True, v)
            return v

    def _put(self, key: Any, ttl: float, ok: bool, v: Any) -> None:
        with self._guard:
            if len(self._d) >= self.max_items:
                now = time.monotonic()
                for k in [k for k, e in self._d.items() if e[0] <= now]:
                    del self._d[k]
                while len(self._d) >= self.max_items:
                    del self._d[next(iter(self._d))]
                for k in [k for k, lk in self._locks.items() if k not in self._d and not lk.locked()]:
                    del self._locks[k]
            self._d[key] = (time.monotonic() + ttl, ok, v)

    def forget(self, key: Any) -> None:
        with self._guard:
            self._d.pop(key, None)

    def drop(self, prefix: str | None = None) -> None:
        with self._guard:
            if prefix is None:
                self._d.clear()
            else:
                for k in [k for k in self._d if isinstance(k, tuple) and k and k[0] == prefix]:
                    del self._d[k]
