"""Deterministic fake market for tests and demos. Every payload it touches is tagged as simulated.

Daily returns follow an EGARCH(1,1) whose log variance also responds to the previous day's news tone, so the
volatility engine can be checked against known parameters."""
from __future__ import annotations

import asyncio
import hashlib
from datetime import timedelta
from functools import lru_cache

import numpy as np
import pandas as pd

from .. import market_calendar as mc
from ..util import DataUnavailable, utcnow
from .provider import MarketDataProvider, Quote, RawArticle, Statements

POS = ["{n} beats estimates as quarterly profit rises strongly", "{n} wins large order, shares gain", "{n} upgraded on robust demand outlook",
       "{n} reports record revenue and improved margins"]
NEG = ["{n} faces regulatory probe over governance lapses", "{n} misses profit estimates as costs surge", "{n} downgraded on weak demand",
       "{n} auditor resigns, raising accounting fraud concerns"]
NEU = ["{n} to hold earnings call next week", "{n} schedules annual general meeting", "{n} announces board meeting date"]
SENT_DELTA = 0.18  # true loading of |negative news| on log variance


def _rng(*k) -> np.random.Generator:
    return np.random.default_rng(int(hashlib.sha256("|".join(map(str, k)).encode()).hexdigest()[:16], 16))


@lru_cache(maxsize=256)
def _path(symbol: str, end: str) -> tuple[pd.DataFrame, pd.Series]:
    cal = mc._cal(mc.calendar_code(symbol) or "XNYS")
    ses = cal.sessions[(cal.sessions >= "2019-01-01") & (cal.sessions <= end)]
    n = len(ses)
    r, m = _rng(symbol), _rng("market", mc.calendar_code(symbol))
    mkt, z0 = m.standard_normal(3000)[:n], r.standard_t(7, 3000)[:n] / np.sqrt(7 / 5)
    news = r.choice([-1, 0, 1], 3000, p=[0.25, 0.45, 0.30])[:n]
    beta = 0 if symbol.startswith("^") else r.uniform(0.3, 0.6)
    lv = om = np.log(0.012**2 if symbol.startswith("^") else r.uniform(0.013, 0.02) ** 2)
    ret, sig = np.empty(n), np.empty(n)
    for t in range(n):
        z = beta * mkt[t] + np.sqrt(1 - beta**2) * z0[t] if beta else mkt[t]
        sig[t] = np.exp(lv / 2)
        ret[t] = 0.0004 + sig[t] * z
        lv = om * 0.06 + 0.94 * lv + 0.14 * (abs(z) - 0.79) - 0.06 * z + SENT_DELTA * ((news[t] < 0) - 0.25)
    c = r.uniform(300, 3500) * np.exp(np.cumsum(ret))
    o = np.r_[c[0], c[:-1]] * np.exp(sig * 0.25 * r.standard_normal(3000)[:n])
    w = np.abs(r.standard_normal((3000, 2))[:n]) * sig[:, None] * 0.5
    df = pd.DataFrame({"Open": o, "High": np.maximum(o, c) * (1 + w[:, 0]), "Low": np.minimum(o, c) * (1 - w[:, 1]), "Close": c,
                       "Volume": (2e6 * np.exp(0.4 * r.standard_normal(3000)[:n])).round(), "AdjClose": c}, index=pd.DatetimeIndex(ses))
    return df, pd.Series(news, index=ses)


class SimulatedProvider(MarketDataProvider):
    name = "simulated"
    simulated = True
    names: dict[str, str] = {}

    def _df(self, s):
        if s.startswith("NOSUCH"):
            raise DataUnavailable(f"No data for {s}")
        return _path(s, str(mc.last_completed_session(s)))

    def _name(self, s):
        return self.names.get(s, s.split(".")[0])

    def search(self, query):
        return []

    def history(self, symbol, period="5y", interval="1d"):
        df = self._df(symbol)[0]
        n = {"5d": 5, "1mo": 21, "3mo": 63, "6mo": 126, "1y": 252, "2y": 504, "3y": 756, "5y": 1260}.get(period, len(df))
        return df.tail(n).copy()

    def quote(self, symbol):
        df = self._df(symbol)[0]
        now = utcnow()
        k = 1 + 0.004 * np.sin(now.timestamp() / 7 + len(symbol)) + 0.0004 * _rng(symbol, int(now.timestamp())).standard_normal()
        last = df.iloc[-1]
        # The price swings within 0.6% of the close, so the day's range is widened to always contain it
        return Quote(symbol, round(float(last.Close * k), 2), now, now, "simulated", "poll", float(last.Close), float(last.Open),
                     float(max(last.High, last.Close * 1.006)), float(min(last.Low, last.Close * 0.994)), float(last.Volume), currency="INR" if mc.calendar_code(symbol) == "XBOM" else "USD")

    def info(self, symbol):
        px, r = float(self._df(symbol)[0].Close.iloc[-1]), _rng(symbol, "info")
        return {"symbol": symbol, "longName": self._name(symbol), "currency": "INR", "financialCurrency": "INR", "sector": "Simulated", "industry": "Simulated",
                "sharesOutstanding": 1e9, "marketCap": px * 1e9, "beta": float(r.uniform(0.6, 1.4)), "currentPrice": px,
                "targetMeanPrice": px * float(r.uniform(0.9, 1.2)), "numberOfAnalystOpinions": 20, "longBusinessSummary": "Simulated company."}

    def statements(self, symbol):
        px, r = float(self._df(symbol)[0].Close.iloc[-1]) * 1e9, _rng(symbol, "fin")
        yrs = pd.to_datetime([f"{y}-03-31" for y in range(utcnow().year if utcnow().month > 5 else utcnow().year - 1, 0, -1)][:4])
        g, m = r.uniform(0.02, 0.18), r.uniform(0.06, 0.22)
        rev = px * r.uniform(0.3, 0.8) / (1 + g) ** np.arange(4) * (1 + 0.03 * r.standard_normal(4))
        ni = rev * m * (1 + 0.05 * r.standard_normal(4))
        inc = pd.DataFrame({"Total Revenue": rev, "Gross Profit": rev * .42, "EBITDA": ni * 1.9, "EBIT": ni * 1.55, "Operating Income": ni * 1.5, "Interest Expense": ni * .12,
                            "Pretax Income": ni / .75, "Tax Provision": ni / .75 * .25, "Net Income": ni, "Diluted EPS": ni / 1e9, "Diluted Average Shares": 1e9}, index=yrs).T
        ta = rev * r.uniform(0.9, 1.6)
        bal = pd.DataFrame({"Total Assets": ta, "Current Assets": ta * .4, "Current Liabilities": ta * .26, "Inventory": ta * .1, "Accounts Receivable": ta * .09,
                            "Cash And Cash Equivalents": ta * .09, "Total Debt": ta * r.uniform(.05, .3), "Stockholders Equity": ta * .52,
                            "Total Liabilities Net Minority Interest": ta * .47, "Retained Earnings": ta * .33, "Ordinary Shares Number": 1e9, "Working Capital": ta * .14}, index=yrs).T
        cf = pd.DataFrame({"Operating Cash Flow": ni * 1.25, "Capital Expenditure": -ni * .45, "Free Cash Flow": ni * .8, "Cash Dividends Paid": -ni * .3}, index=yrs).T
        q = pd.date_range(end=yrs[0], periods=5, freq="QE")[::-1]
        qi = pd.DataFrame({"Total Revenue": rev[0] / 4 * (1 + .04 * r.standard_normal(5)), "Net Income": ni[0] / 4 * (1 + .1 * r.standard_normal(5))}, index=q).T
        return Statements(inc, bal, cf, qi, "INR")

    def _articles(self, symbol, after, before):
        s, out = self._df(symbol)[1], []
        cal, r = mc._cal(mc.calendar_code(symbol) or "XNYS"), _rng(symbol, "news")
        pick = r.integers(0, 4, 3000)
        for i, (d, k) in enumerate(s.items()):
            when = cal.closes.loc[d].to_pydatetime() - timedelta(hours=2)
            if after <= when <= before:
                t = {1: POS, -1: NEG, 0: NEU}[k]
                title = t[pick[i] % len(t)].format(n=self._name(symbol)) + f" ({d.date()})"
                out.append(RawArticle(title, when, f"https://example.invalid/{symbol}/{d.date()}", "", "Simulated Wire", "simulated"))
        return out

    def news(self, symbol, count=50):
        return self._articles(symbol, utcnow() - timedelta(days=60), utcnow())[-count:]

    def web_news(self, query, after, before=None):
        key = query.split('"')[1] if '"' in query else query
        for s, n in self.names.items():
            if key.lower() in n.lower():
                return self._articles(s, after, before or utcnow())
        return []

    def expiries(self, symbol):
        return []

    def option_chain(self, symbol, expiry):
        raise DataUnavailable("The simulated provider has no option chains")

    def industry_peers(self, info):
        return []

    async def stream(self, symbols, on_tick):
        while True:
            for s in list(symbols()):
                try:
                    q = await asyncio.to_thread(self.quote, s)
                except DataUnavailable:
                    continue
                q.transport = "stream"
                await on_tick(q)
            await asyncio.sleep(1)


