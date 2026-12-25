"""Exchange sessions and holidays. NSE and BSE share the XBOM calendar."""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from functools import lru_cache

import exchange_calendars as xc
import pandas as pd

from .util import utcnow

SUFFIX = {".NS": "XBOM", ".BO": "XBOM", ".L": "XLON", ".T": "XTKS", ".HK": "XHKG", ".DE": "XFRA", ".PA": "XPAR",
          ".TO": "XTSE", ".AX": "XASX", ".SS": "XSHG", ".SZ": "XSHG", ".KS": "XKRX", ".SI": "XSES", ".SW": "XSWX", ".AS": "XAMS"}
INDIAN_INDICES = ("^NSE", "^BSESN", "^CNX", "^INDIAVIX")


def calendar_code(symbol: str) -> str | None:
    """None means the instrument has no exchange session we model (FX, crypto, futures)."""
    s = symbol.upper()
    if s.startswith(INDIAN_INDICES):
        return "XBOM"
    if s.endswith(("=X", "=F")) or s.endswith("-USD"):
        return None
    for suf, c in SUFFIX.items():
        if s.endswith(suf):
            return c
    if "." in s and len(s.rsplit(".", 1)[1]) > 1:
        return None
    return "XNYS"


@lru_cache(maxsize=32)
def _cal(code: str):
    return xc.get_calendar(code)


def session_state(symbol: str, now: datetime | None = None) -> dict:
    now = now or utcnow()
    code = calendar_code(symbol)
    if code is None:
        return {"open": True, "calendar": None, "next_open": None, "last_close": None}
    c = _cal(code)
    t = pd.Timestamp(now).tz_convert("UTC").floor("min")
    if t >= c.last_minute or t <= c.first_minute:  # outside the published calendar: refuse to guess
        return {"open": False, "calendar": code, "next_open": None, "last_close": None, "calendar_expired": True}
    return {"open": bool(c.is_open_on_minute(t)), "calendar": code,
            "next_open": c.next_open(t).to_pydatetime(), "last_close": c.previous_close(t).to_pydatetime()}


def last_completed_session(symbol: str, now: datetime | None = None, settle_min: int = 20) -> date:
    """Latest session whose daily bar is final. Bars after this date are partial and unfit for models."""
    now = now or utcnow()
    code = calendar_code(symbol)
    if code is None:
        return (now.astimezone(UTC) - timedelta(days=1)).date()
    c = _cal(code)
    close = c.previous_close(pd.Timestamp(now - timedelta(minutes=settle_min)).tz_convert("UTC").floor("min"))
    return c.minute_to_session(close, direction="previous").date()


def sessions_after(symbol: str, d: date, n: int) -> list[date]:
    c = _cal(calendar_code(symbol) or "XNYS")
    s = c.sessions[c.sessions > pd.Timestamp(d)][:n]
    return [x.date() for x in s]


def effective_session(symbol: str, published: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Session in which news could first affect the close. After-close news maps to the next session,
    so sentiment never leaks backwards into a bar that had already finished."""
    c = _cal(calendar_code(symbol) or "XNYS")
    closes = pd.DatetimeIndex(c.closes)
    closes = closes.tz_localize("UTC") if closes.tz is None else closes.tz_convert("UTC")
    idx = closes.searchsorted(published.tz_convert("UTC"), side="left")
    idx = idx.clip(max=len(c.sessions) - 1)
    return pd.DatetimeIndex(c.sessions[idx])
