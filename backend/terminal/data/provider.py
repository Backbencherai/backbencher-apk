"""Provider contract. To move to a licensed feed (Kite, Upstox, Bloomberg B-PIPE...), implement this class
and select it in config; no engine talks to a vendor directly."""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime

import pandas as pd

from ..util import InsufficientData, iso


@dataclass(slots=True)
class Quote:
    symbol: str
    price: float
    exchange_time: datetime
    received_at: datetime
    source: str
    transport: str  # "stream" or "poll"
    previous_close: float | None = None
    open: float | None = None
    day_high: float | None = None
    day_low: float | None = None
    volume: float | None = None
    bid: float | None = None
    ask: float | None = None
    currency: str | None = None

    def merged(self, old: Quote | None) -> Quote:
        """Stream ticks are partial. Carry session fields forward from the last quote of the same day."""
        if old and old.exchange_time.date() == self.exchange_time.date():
            for f in ("previous_close", "open", "day_high", "day_low", "volume", "currency"):
                if getattr(self, f) is None:
                    setattr(self, f, getattr(old, f))
        return self

    def to_dict(self) -> dict:
        d = asdict(self)
        d["exchange_time"], d["received_at"] = iso(self.exchange_time), iso(self.received_at)
        if self.previous_close:
            d["change"] = self.price - self.previous_close
            d["change_pct"] = (self.price / self.previous_close - 1) * 100
        return d


@dataclass(slots=True)
class RawArticle:
    title: str
    published_at: datetime | None
    url: str = ""
    summary: str = ""
    publisher: str = ""
    provider: str = ""


@dataclass(slots=True)
class Statements:
    """Rows are line items, columns are period ends (newest first), in `currency`."""
    income: pd.DataFrame
    balance: pd.DataFrame
    cashflow: pd.DataFrame
    quarterly_income: pd.DataFrame
    currency: str | None
    quarterly_balance: pd.DataFrame = field(default_factory=pd.DataFrame)


TickHandler = Callable[[Quote], Awaitable[None]]


class MarketDataProvider(ABC):
    name: str
    simulated = False

    @abstractmethod
    def search(self, query: str) -> list[dict]: ...
    @abstractmethod
    def quote(self, symbol: str) -> Quote: ...
    @abstractmethod
    def history(self, symbol: str, period: str = "5y", interval: str = "1d") -> pd.DataFrame:
        """OHLCV on split-adjusted traded prices plus AdjClose (total return). Use AdjClose for returns only."""
    @abstractmethod
    def info(self, symbol: str) -> dict: ...
    @abstractmethod
    def statements(self, symbol: str) -> Statements: ...
    @abstractmethod
    def news(self, symbol: str, count: int = 50) -> list[RawArticle]: ...
    @abstractmethod
    def web_news(self, query: str, after: datetime, before: datetime | None = None) -> list[RawArticle]: ...
    @abstractmethod
    def expiries(self, symbol: str) -> list[str]: ...
    @abstractmethod
    def option_chain(self, symbol: str, expiry: str) -> pd.DataFrame: ...
    @abstractmethod
    def industry_peers(self, info: dict) -> list[str]: ...
    @abstractmethod
    async def stream(self, symbols: Callable[[], set[str]], on_tick: TickHandler) -> None:
        """Run until cancelled. `symbols` is re-read so that subscriptions can change while connected."""


def validate_ohlcv(df: pd.DataFrame, symbol: str) -> tuple[pd.DataFrame, list[str]]:
    """Reject or repair malformed bars, and say what was done."""
    issues: list[str] = []
    if df is None or df.empty:
        raise InsufficientData(f"No price history for {symbol}")
    need = ["Open", "High", "Low", "Close", "Volume", "AdjClose"]
    miss = [c for c in need if c not in df]
    if miss:
        raise InsufficientData(f"Price history for {symbol} lacks {', '.join(miss)}")
    df = df[need].astype(float)
    if not df.index.is_monotonic_increasing:
        df = df.sort_index()
        issues.append("Bars were out of order and were sorted")
    dup = df.index.duplicated(keep="last")
    if dup.any():
        df = df[~dup]
        issues.append(f"Removed {int(dup.sum())} duplicate bars")
    px = df[["Open", "High", "Low", "Close", "AdjClose"]]
    bad = px.isna().any(axis=1) | (px <= 0).any(axis=1)
    if bad.any():
        df = df[~bad]
        issues.append(f"Removed {int(bad.sum())} bars with missing or non-positive prices")
    if df.empty:
        raise InsufficientData(f"No valid price bars for {symbol}")
    hi, lo = df[["Open", "High", "Low", "Close"]].max(axis=1), df[["Open", "High", "Low", "Close"]].min(axis=1)
    inc = (df["High"] < hi * (1 - 1e-6)) | (df["Low"] > lo * (1 + 1e-6))
    if inc.any():
        df["High"], df["Low"] = hi, lo
        issues.append(f"Repaired {int(inc.sum())} bars whose high/low did not contain open/close")
    df["Volume"] = df["Volume"].fillna(0)
    jumps = df["AdjClose"].pct_change().abs() > 0.40
    if jumps.any():
        days = ", ".join(str(d.date()) for d in df.index[jumps][:3])
        issues.append(f"{int(jumps.sum())} moves above 40% in one bar ({days}): check for an unadjusted corporate action")
    return df, issues


def is_reset(symbol: str, price: float, prev: float | None, last: float) -> bool:
    """Yahoo sometimes reports an index at exactly yesterday's close when it is somewhere else (`last`).
    Only for indices: a share really can close exactly where it did the day before."""
    return symbol.startswith("^") and bool(prev) and abs(price / prev - 1) < 1e-6 and abs(last / prev - 1) > 2e-4
