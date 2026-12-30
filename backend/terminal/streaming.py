"""One upstream feed, many browser clients.

Integrity rules:
* a quote is LIVE only if the exchange timestamp is recent; receipt time is not enough,
* out-of-order ticks are dropped, and a tick that jumps more than 20% is held until a second tick confirms it,
* an index that falls back to exactly yesterday's close is a Yahoo fault and is dropped,
* if the socket is silent while the market is open, REST polling takes over and the transport field says so,
* each client holds only the newest quote per symbol, so a slow browser cannot grow server memory."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import Counter
from datetime import datetime

from .config import Settings
from .data.provider import MarketDataProvider, Quote, is_reset
from .market_calendar import session_state
from .util import TerminalError, utcnow

log = logging.getLogger(__name__)


class TickFilter:
    MAX_JUMP, CONFIRM = 0.20, 0.02

    def __init__(self):
        self.last: dict[str, Quote] = {}
        self.held: dict[str, Quote] = {}
        self.rejected: Counter[str] = Counter()

    def accept(self, q: Quote) -> Quote | None:
        old = self.last.get(q.symbol)
        if not q.price > 0:
            self.rejected["non_positive"] += 1
            return None
        if (q.exchange_time - q.received_at).total_seconds() > 60:
            self.rejected["future_timestamp"] += 1
            return None
        if old:
            if q.exchange_time < old.exchange_time:
                self.rejected["out_of_order"] += 1
                return None
            if old.previous_close and is_reset(q.symbol, q.price, old.previous_close, old.price):
                self.rejected["reset_to_previous_close"] += 1
                return None
            if abs(q.price / old.price - 1) > self.MAX_JUMP:
                h = self.held.get(q.symbol)
                if not h or h.exchange_time >= q.exchange_time or abs(q.price / h.price - 1) > self.CONFIRM:
                    self.held[q.symbol] = q
                    self.rejected["unconfirmed_jump"] += 1
                    return None
        self.held.pop(q.symbol, None)
        self.last[q.symbol] = q.merged(old)
        return self.last[q.symbol]


class Client:
    def __init__(self):
        self.symbols: set[str] = set()
        self.news_symbol: str | None = None
        self.pending: dict[str, dict] = {}
        self.events: list[dict] = []
        self.wake = asyncio.Event()

    def quote(self, d: dict) -> None:
        self.pending[d["symbol"]] = d
        self.wake.set()

    def event(self, d: dict) -> None:
        self.events = [*self.events[-99:], d]
        self.wake.set()

    async def drain(self, timeout: float) -> list[dict]:
        try:
            await asyncio.wait_for(self.wake.wait(), timeout)
        except TimeoutError:
            return []
        self.wake.clear()
        out = self.events + [{"type": "quote", "quote": q} for q in self.pending.values()]
        self.events, self.pending = [], {}
        return out


class Hub:
    def __init__(self, provider: MarketDataProvider, s: Settings):
        self.p, self.s, self.filter = provider, s, TickFilter()
        self.clients: set[Client] = set()
        self.last_stream = 0.0
        self.stream_state, self.stream_error, self.reconnects = "idle", None, 0
        self._tasks: list[asyncio.Task] = []

    def symbols(self) -> set[str]:
        return set().union(*(c.symbols for c in self.clients)) if self.clients else set()

    def describe(self, q: Quote, now: datetime | None = None) -> dict:
        now = now or utcnow()
        age = (now - q.exchange_time).total_seconds()
        st = session_state(q.symbol, now)
        if not st["open"]:
            state = "CLOSED"
            if st["last_close"] and (st["last_close"] - q.exchange_time).total_seconds() > self.s.delayed_max_age_s:
                state = "STALE"  # market is shut, and this is not even the last session's close
        else:
            state = "LIVE" if age <= self.s.live_max_age_s else "DELAYED" if age <= self.s.delayed_max_age_s else "STALE"
        return {**q.to_dict(), "state": state, "age_s": round(age, 1), "market_open": st["open"], "simulated": self.p.simulated}

    async def on_tick(self, q: Quote) -> None:
        if q.transport == "stream":
            self.last_stream = time.monotonic()
            self.stream_state, self.stream_error = "connected", None
        if ok := self.filter.accept(q):
            d = self.describe(ok)
            for c in self.clients:
                if q.symbol in c.symbols:
                    c.quote(d)

    def publish_news(self, symbol: str, payload: dict) -> None:
        for c in self.clients:
            if c.news_symbol == symbol:
                c.event({"type": "news", "symbol": symbol, **payload})

    async def _stream(self) -> None:
        delay = 1.0
        while True:
            t0 = time.monotonic()
            try:
                self.stream_state = "connecting"
                await self.p.stream(self.symbols, self.on_tick)
            except asyncio.CancelledError:
                raise
            except BaseExceptionGroup as g:
                self.stream_error = str(g.exceptions[0])[:200]
            except Exception as e:  # the feed must never take the service down
                self.stream_error = f"{type(e).__name__}: {e}"[:200]
            self.stream_state = "disconnected"
            self.reconnects += 1
            log.warning("stream lost: %s", self.stream_error)
            delay = 1.0 if time.monotonic() - t0 > 60 else min(delay * 2, 60)
            await asyncio.sleep(delay)

    async def poll_once(self, symbols: set[str]) -> None:
        async def one(s: str) -> None:
            try:
                await self.on_tick(await asyncio.to_thread(self.p.quote, s))
            except TerminalError as e:
                log.info("poll %s: %s", s, e)
        for batch in (list(symbols)[i:i + 8] for i in range(0, len(symbols), 8)):
            await asyncio.gather(*(one(s) for s in batch))

    async def _watchdog(self) -> None:
        while True:
            await asyncio.sleep(self.s.poll_interval_s)
            try:
                syms, now = self.symbols(), utcnow()
                need = set()
                for s in syms:
                    q = self.filter.last.get(s)
                    is_open = session_state(s, now)["open"]
                    if q is None or (is_open and (now - q.received_at).total_seconds() > self.s.ws_silence_s):
                        need.add(s)
                if need:
                    await self.poll_once(need)
                for c in list(self.clients):  # restate age so that a frozen price visibly goes stale
                    for s in c.symbols:
                        if q := self.filter.last.get(s):
                            c.quote(self.describe(q, now))
                    c.event({"type": "status", "feed": self.status()})
            except Exception:
                log.exception("watchdog iteration failed")

    def status(self) -> dict:
        silent = time.monotonic() - self.last_stream if self.last_stream else None
        return {"provider": self.p.name, "simulated": self.p.simulated, "stream": self.stream_state, "error": self.stream_error,
                "seconds_since_tick": round(silent, 1) if silent is not None else None, "reconnects": self.reconnects,
                "rejected_ticks": dict(self.filter.rejected), "clients": len(self.clients), "symbols": len(self.symbols())}

    def start(self) -> None:
        self._tasks = [asyncio.create_task(self._stream()), asyncio.create_task(self._watchdog())]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
