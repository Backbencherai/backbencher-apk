"""Yahoo Finance through yfinance, and Google News RSS parsed with Beautiful Soup."""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime

import pandas as pd
import requests
import yfinance as yf
from bs4 import BeautifulSoup
from yfinance.exceptions import YFException, YFRateLimitError

from ..market_calendar import previous_session
from ..util import DataUnavailable, TTLCache, num, utcnow
from .provider import MarketDataProvider, Quote, RawArticle, Statements, TickHandler, is_reset

log = logging.getLogger(__name__)


def _retry(what: str, fn: Callable, attempts: int = 3):
    for i in range(attempts):
        try:
            return fn()
        except YFRateLimitError as e:
            raise DataUnavailable(f"Yahoo is rate limiting this server ({what})") from e
        except (YFException, requests.RequestException, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            if i == attempts - 1:
                raise DataUnavailable(f"Yahoo did not return {what}", cause=type(e).__name__) from e
            time.sleep(0.4 * 2**i + random.random() * 0.2)


def strip_html(s: str | None) -> str:
    return BeautifulSoup(s or "", "lxml").get_text(" ", strip=True)


def parse_stream_message(m: dict, now: datetime) -> Quote | None:
    price, ts = num(m.get("price")), num(m.get("time"))
    if not m.get("id") or price is None or price <= 0 or not ts:
        return None
    g = lambda k: (v if (v := num(m.get(k))) else None)  # noqa: E731  proto3 omits zero, so zero means absent
    prev = g("previous_close")
    if prev is None and num(m.get("change")) is not None:
        prev = price - num(m["change"])
    return Quote(m["id"], price, datetime.fromtimestamp(ts / 1000, UTC), now, "yahoo", "stream", prev, g("open_price"),
                 g("day_high"), g("day_low"), g("day_volume"), g("bid"), g("ask"), m.get("currency"))


def parse_yf_news(items: list[dict]) -> list[RawArticle]:
    out = []
    for it in items or []:
        c = it.get("content") or it
        ts = c.get("pubDate") or c.get("displayTime")
        try:
            when = datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else (
                datetime.fromtimestamp(it["providerPublishTime"], UTC) if it.get("providerPublishTime") else None)
        except (ValueError, TypeError):
            when = None
        url = ((c.get("canonicalUrl") or {}).get("url") or (c.get("clickThroughUrl") or {}).get("url") or it.get("link") or "")
        pub = (c.get("provider") or {}).get("displayName") or it.get("publisher") or ""
        if c.get("title"):
            out.append(RawArticle(strip_html(c["title"]), when, url, strip_html(c.get("summary") or c.get("description")), pub, "yfinance"))
    return out


def parse_rss(xml: bytes) -> list[RawArticle]:
    out = []
    for it in BeautifulSoup(xml, "xml").find_all("item"):
        t = lambda n, it=it: (it.find(n).get_text(strip=True) if it.find(n) else "")  # noqa: E731
        try:
            when = parsedate_to_datetime(t("pubDate"))
            when = when if when.tzinfo else when.replace(tzinfo=UTC)
        except (ValueError, TypeError):
            when = None
        title, pub = strip_html(t("title")), t("source")
        if pub and title.endswith(f" - {pub}"):
            title = title[: -len(pub) - 3]
        # Google's description only repeats the headline as a link, so it is not a summary.
        if title:
            out.append(RawArticle(title, when, t("link"), "", pub, "google-news"))
    return out


def previous_close(symbol: str, close: pd.Series, day: date) -> float | None:
    c = close[close.index < pd.Timestamp(day)]
    if c.empty:
        return None
    expected = previous_session(symbol, day)
    return None if expected and c.index[-1].date() != expected else float(c.iloc[-1])


class YahooProvider(MarketDataProvider):
    name = "yahoo"

    def search(self, query: str) -> list[dict]:
        r = _retry("search results", lambda: yf.Search(query, max_results=20, news_count=0, lists_count=0, raise_errors=True).quotes, 2)
        return [{"symbol": q["symbol"], "name": q.get("longname") or q.get("shortname") or q["symbol"],
                 "type": (q.get("quoteType") or "EQUITY").lower(), "exchange": q.get("exchDisp") or q.get("exchange"),
                 "sector": q.get("sector"), "industry": q.get("industry")} for q in r if q.get("symbol")]

    def __init__(self):
        self._daily = TTLCache(2000, error_ttl=60)

    def _previous_close(self, symbol: str, when: pd.Timestamp, zone: str | None) -> float | None:
        """Close of the session before the one `when` falls in, from the daily bars.

        Yahoo's own previousClose is missing for Indian securities, and its chartPreviousClose can be days old. If the
        bar of the session just before is not there, the answer is None: no change is better than a wrong one."""
        day = when.tz_convert(zone or "UTC").date()
        try:
            c = self._daily.get((symbol, day), 1800, lambda: self.history(symbol, "1mo")).Close.dropna()
        except DataUnavailable:
            return None
        return previous_close(symbol, c, day)

    def quote(self, symbol: str) -> Quote:
        def go():
            t = yf.Ticker(symbol)
            h = t.history(period="1d", interval="1m", auto_adjust=False, prepost=False)
            meta = t.history_metadata or {}
            price = num(meta.get("regularMarketPrice"))
            ts = meta.get("regularMarketTime")
            if price is None or price <= 0 or ts is None:
                raise ValueError("no regular market price")
            when = ts if isinstance(ts, datetime) else datetime.fromtimestamp(float(ts), UTC)
            op = num(h["Open"].iloc[0]) if len(h) else None
            prev = self._previous_close(symbol, pd.Timestamp(when), meta.get("exchangeTimezoneName"))
            bars = h["Close"].dropna()
            if len(bars) and is_reset(symbol, price, prev, float(bars.iloc[-1])):
                price, when = float(bars.iloc[-1]), bars.index[-1]
            return Quote(symbol, price, pd.Timestamp(when).to_pydatetime().astimezone(UTC), utcnow(), "yahoo", "poll",
                         prev, op,
                         num(meta.get("regularMarketDayHigh")), num(meta.get("regularMarketDayLow")),
                         num(meta.get("regularMarketVolume")), None, None, meta.get("currency"))
        return _retry(f"a quote for {symbol}", go, 2)

    def history(self, symbol: str, period: str = "5y", interval: str = "1d") -> pd.DataFrame:
        df = _retry(f"price history for {symbol}",
                    lambda: yf.Ticker(symbol).history(period=period, interval=interval, auto_adjust=False, actions=False, raise_errors=True))
        if df is None or df.empty:
            raise DataUnavailable(f"Yahoo has no price history for {symbol}")
        df = df.rename(columns={"Adj Close": "AdjClose"})
        if "AdjClose" not in df:
            df["AdjClose"] = df["Close"]
        if interval in ("1d", "1wk", "1mo") and df.index.tz is not None:
            df.index = df.index.tz_localize(None).normalize()  # local session date
        return df

    def info(self, symbol: str) -> dict:
        d = _retry(f"company data for {symbol}", lambda: yf.Ticker(symbol).info)
        if not d or len(d) < 5:
            raise DataUnavailable(f"Yahoo has no company data for {symbol}")
        return d

    def statements(self, symbol: str) -> Statements:
        def go():
            t = yf.Ticker(symbol)
            return Statements(t.income_stmt, t.balance_sheet, t.cashflow, t.quarterly_income_stmt,
                              self.info(symbol).get("financialCurrency"), t.quarterly_balance_sheet)
        s = _retry(f"financial statements for {symbol}", go)
        if s.income.empty and s.balance.empty:
            raise DataUnavailable(f"Yahoo has no financial statements for {symbol}")
        return s

    def news(self, symbol: str, count: int = 50) -> list[RawArticle]:
        return parse_yf_news(_retry(f"news for {symbol}", lambda: yf.Ticker(symbol).get_news(count=count, tab="all"), 2))

    def web_news(self, query: str, after: datetime, before: datetime | None = None) -> list[RawArticle]:
        q = f"{query} after:{(after - timedelta(days=1)).date()}" + (f" before:{(before + timedelta(days=1)).date()}" if before else "")

        def go():
            r = requests.get("https://news.google.com/rss/search", params={"q": q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
                             timeout=12, headers={"User-Agent": "Mozilla/5.0 (compatible; news-reader)"})
            r.raise_for_status()
            return parse_rss(r.content)
        try:
            return _retry("web news", go, 2)
        except DataUnavailable as e:
            raise DataUnavailable("Google News did not answer", **e.detail) from e

    def expiries(self, symbol: str) -> list[str]:
        return list(_retry(f"option expiries for {symbol}", lambda: yf.Ticker(symbol).options, 2) or [])

    def option_chain(self, symbol: str, expiry: str) -> pd.DataFrame:
        c = _retry(f"the option chain for {symbol}", lambda: yf.Ticker(symbol).option_chain(expiry), 2)
        parts = []
        for df, k in ((c.calls, "CE"), (c.puts, "PE")):
            parts.append(pd.DataFrame({"contract_id": df["contractSymbol"], "strike": df["strike"], "option_type": k, "last": df["lastPrice"],
                                       "bid": df["bid"], "ask": df["ask"], "volume": df["volume"], "open_interest": df["openInterest"],
                                       "last_trade": df["lastTradeDate"].astype(str)}))
        return pd.concat(parts, ignore_index=True)

    def industry_peers(self, info: dict) -> list[str]:
        k = info.get("industryKey")
        if not k:
            return []
        df = _retry("industry peers", lambda: yf.Industry(k).top_companies, 1)
        return [] if df is None else [str(s) for s in df.index[:12]]

    async def stream(self, symbols, on_tick: TickHandler) -> None:
        """Yahoo WebSocket. Raises on connection loss so that the hub can report it and back off;
        yfinance's own listen() loop reconnects silently, which would hide an outage from the analyst."""
        ws = yf.AsyncWebSocket(verbose=False)
        current: set[str] = set()
        try:
            while not (want := set(symbols())):
                await asyncio.sleep(0.25)
            await ws.subscribe(sorted(want))
            current = want

            async def sync_subs():
                nonlocal current
                while True:
                    await asyncio.sleep(0.5)
                    want = set(symbols())
                    if gone := current - want:
                        await ws.unsubscribe(sorted(gone))
                    if new := want - current:
                        await ws.subscribe(sorted(new))
                    current = want

            async def read():
                async for raw in ws._ws:
                    q = parse_stream_message(ws._decode_message(json.loads(raw).get("message", "")), utcnow())
                    if q:
                        await on_tick(q)
                raise ConnectionError("Yahoo closed the stream")

            async with asyncio.TaskGroup() as tg:
                tg.create_task(sync_subs())
                tg.create_task(read())
        finally:
            await ws.close()
