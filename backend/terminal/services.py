"""Wires the engines together. Engines talk to each other only through the methods passed in here."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date

from .auth import Auth
from .config import Settings
from .data.provider import MarketDataProvider
from .db import Database
from .engines import derivatives as dv
from .engines import technicals as ta_
from .engines.fundamentals import FundamentalsEngine
from .engines.news import NewsEngine
from .engines.nlp import NLP
from .engines.portfolio import PortfolioEngine
from .engines.recommendation import RecommendationEngine
from .engines.sentiment import SentimentEngine
from .engines.training import TrainingEngine
from .engines.volatility import VolatilityEngine
from .instruments import reference as ref
from .instruments.search import SecurityMaster
from .market_calendar import last_completed_session, session_state
from .streaming import Hub
from .util import DataUnavailable, InvalidInput, TerminalError, TTLCache, iso, parse_iso, utcnow

log = logging.getLogger(__name__)


def make_provider(s: Settings) -> MarketDataProvider:
    if s.data_provider == "simulated":
        from .data.simulated import SimulatedProvider
        log.warning("SIMULATED DATA PROVIDER IS ON. Nothing shown is a real price.")
        return SimulatedProvider()
    from .data.yahoo import YahooProvider
    return YahooProvider()


class Services:
    def __init__(self, s: Settings, provider: MarketDataProvider | None = None):
        self.s = s
        self.p = provider or make_provider(s)
        # Simulated data gets its own database, so it can never mix with real records.
        self.db = Database(s.data_dir / ("simulated.db" if self.p.simulated else "terminal.db"))
        ref.seed_equities(self.db)
        self.auth = Auth(self.db, s)
        self.master = SecurityMaster(self.db, self.p)
        if self.p.simulated:
            self.p.names = {c.nse: c.name for c in self.master.companies.values()}
        self.nlp = NLP(s)
        self.cache = TTLCache(500)
        self._heavy = threading.BoundedSemaphore(s.heavy_workers)
        self._tl = threading.local()
        self.bg = ThreadPoolExecutor(2, thread_name_prefix="bg")
        self._backfilled: dict[str, date] = {}
        self.on_event: Callable[[str, dict], None] = lambda symbol, payload: None
        self.fund = FundamentalsEngine(self.p, self.master, s, lambda e: self.training.champion(e))
        self.training = TrainingEngine(self.db, s, self.master, self.fund, self._promoted)
        self.news = NewsEngine(self.db, self.p, self.master, self.nlp, s, self.fund.info)
        self.sent = SentimentEngine(self.db, self.news, self.nlp)
        self.vol = VolatilityEngine(self.db, s, self.sent, self.fund)
        self.port = PortfolioEngine(s, self.fund.prices, self.volatility, self.fund.to_base)
        self.rec = RecommendationEngine(self.db, s, self.fundamentals, self.technicals, self.volatility, self.sentiment, lambda x: self.fund.prices(x), self.port.expected_volatility, self.p.simulated, self.fund.to_base)
        self.hub = Hub(self.p, s)

    def _promoted(self) -> None:
        self.cache.drop()

    @contextmanager
    def heavy(self):
        """Limit concurrent heavy jobs. Re-entrant per thread, because a portfolio job runs volatility jobs."""
        if getattr(self._tl, "busy", False):
            yield
            return
        with self._heavy:
            self._tl.busy = True
            try:
                yield
            finally:
                self._tl.busy = False

    def _run(self, key: tuple, ttl: float, fn: Callable):
        ok, v = self.cache._peek(key)
        if ok:
            return v
        # The permit is taken before the cache's key lock. The other order can deadlock: a job holding a permit
        # could wait for a key whose owner is itself waiting for a permit.
        with self.heavy():
            return self.cache.get(key, ttl, fn)

    # ---- engine reads, cached ------------------------------------------------------------------------------
    def fundamentals(self, sym: str) -> dict:
        return self.cache.get(("fund", sym), 1800, lambda: self.fund.basic(sym))

    def weights(self) -> dict[str, float]:
        return (self.training.champion("technical") or {}).get("weights") or ta_.DEFAULT_WEIGHTS

    def technicals(self, sym: str) -> dict:
        def go():
            px, iss = self.fund.prices(sym)
            trained = self.training.champion("technical") is not None
            return ta_.analyse(px, self.weights(), self.s.round_trip_cost_bps) | {"symbol": sym, "data_issues": iss, "model": "trained" if trained else "default", "simulated": self.p.simulated}
        return self.cache.get(("tech", sym), 600, go)

    def feed(self, sym: str) -> dict:
        f = self.news.feed(sym)
        self.start_backfill(sym)
        return f

    def sentiment(self, sym: str) -> dict:
        def go():
            self.news.refresh(sym)
            return self.sent.analyse(sym)
        self.start_backfill(sym)
        return self._run(("sent", sym), 90, go)

    def volatility(self, sym: str) -> dict:
        def go():
            try:
                self.news.refresh(sym)
            except TerminalError as e:
                log.info("news refresh failed for %s: %s", sym, e)
            return self.vol.analyse(sym)
        self.start_backfill(sym)
        return self._run(("vol", sym), 1800, go)

    def start_backfill(self, sym: str) -> None:
        """Fetch older headlines once a day per symbol, off the request path."""
        if not self.s.google_news or self._backfilled.get(sym) == utcnow().date():
            return
        self._backfilled[sym] = utcnow().date()

        def go():
            try:
                n = self.news.backfill(sym)
            except TerminalError as e:
                self._backfilled.pop(sym, None)
                log.info("backfill failed for %s: %s", sym, e)
                n = 0
            if n + self.sent.score_backlog(sym):
                self.cache.forget(("sent", sym)); self.cache.forget(("vol", sym))
                self.on_event(sym, {"backfilled": max(n, 1), "new": 0})
        self.bg.submit(go)

    def warm(self) -> None:
        """Load the language models before the first analyst needs them."""
        _ = self.nlp.finbert, self.nlp.embedder, self.nlp.spacy, self.nlp.stopwords

    def update_reference(self) -> None:
        """Keep the NSE company list (weekly) and F&O contracts (daily) current. A failure leaves the old data in place."""
        if self.p.simulated or not self.s.auto_reference:
            return
        last = self.db.one("SELECT MAX(updated_at) d FROM equities WHERE source='nse'")["d"]
        if not last or (utcnow() - parse_iso(last)).days >= 7:
            try:
                log.info("loaded %d NSE companies", ref.import_nse_master(self.db))
                self.master.reload()
                self.news.cache.drop()
            except TerminalError as e:
                log.warning("%s", e.message)
        try:
            if got := ref.fetch_bhavcopy(self.db, last_completed_session("RELIANCE.NS")):
                log.info("loaded the F&O bhavcopy: %s", got)
        except (TerminalError, ValueError) as e:
            log.warning("F&O bhavcopy not loaded: %s", e)

    # ---- instruments ---------------------------------------------------------------------------------------
    def spot(self, sym: str) -> float | None:
        q = self.hub.filter.last.get(sym)
        if q and (utcnow() - q.received_at).total_seconds() < 120:
            return q.price
        try:
            return self.cache.get(("spot", sym), 20, lambda: self.p.quote(sym)).price
        except TerminalError:
            return None

    def instrument(self, sym: str) -> dict:
        if sym.startswith("BOND:"):
            return self._bond(sym[5:])
        if sym.startswith("CHAIN:"):
            _, u, e = (sym.split(":") + ["", ""])[:3]
            return self._chain(u, e)
        if sym.startswith("NFO:"):
            return self._contract(sym)
        info, warn = {}, None
        try:
            info = self.fund.info(sym)
        except DataUnavailable as e:
            warn = e.message
        c = self.master.company(sym)
        q = self.cache.get(("spot", sym), 20, lambda: self.p.quote(sym))
        keep = ("fiftyTwoWeekHigh", "fiftyTwoWeekLow", "averageVolume", "marketCap", "beta", "trailingPE", "fullExchangeName", "currency", "sector", "industry", "sharesOutstanding", "heldPercentInsiders", "heldPercentInstitutions")
        kind = {"ETF": "etf", "INDEX": "index", "MUTUALFUND": "fund", "FUTURE": "future", "CURRENCY": "fx", "CRYPTOCURRENCY": "crypto"}.get(info.get("quoteType", "EQUITY"), "equity")
        return {"symbol": sym, "asset_class": kind, "name": info.get("longName") or info.get("shortName") or (c and c.name) or sym, "details": {k: info.get(k) for k in keep}, "quote": self.hub.describe(q), "warning": warn, "session": session_state(sym), "streaming": True}

    def _bond(self, isin: str) -> dict:
        b = self.db.one("SELECT * FROM bonds WHERE isin=?", (isin,))
        if not b:
            raise InvalidInput("That bond is not loaded")
        a = dv.bond_analytics(b["clean_price"], b["coupon_pct"], b["coupon_freq"], date.fromisoformat(b["maturity"]), date.fromisoformat(b["price_date"]), b["day_count"], b["face_value"])
        g = self.db.all("SELECT * FROM bonds WHERE issuer=? AND isin<>? ORDER BY maturity LIMIT 20", (b["issuer"], isin))
        return {"symbol": f"BOND:{isin}", "asset_class": "bond", "name": b["name"], "details": b, "analytics": a, "age_days": ref.days_old(b["price_date"]), "streaming": False, "same_issuer": g,
                "note": f"Price from {b['source']} dated {b['price_date']}. There is no live feed for Indian bonds in this setup."}

    def _contract(self, cid: str) -> dict:
        c = self.db.one("SELECT * FROM contracts WHERE contract_id=?", (cid,))
        if not c:
            raise InvalidInput("That contract is not loaded")
        days = (date.fromisoformat(c["expiry"]) - utcnow().date()).days
        und = f"{c['underlying']}.NS" if c["underlying"] in self.master.companies else {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK"}.get(c["underlying"])
        spot = self.spot(und) if und else None
        px = c["settle"] or c["close"]
        out = {"symbol": cid, "asset_class": c["kind"], "name": c["name"], "details": c, "underlying_symbol": und, "live_underlying": spot, "days_to_expiry": days, "age_days": ref.days_old(c["trade_date"]), "streaming": False,
               "note": f"End-of-day values from the {c['trade_date']} bhavcopy. Model values use the live underlying price."}
        tdays = (date.fromisoformat(c["expiry"]) - date.fromisoformat(c["trade_date"])).days
        if c["kind"] == "future" and c["underlying_price"] and px and tdays > 0:
            out["analytics"] = {"basis": px - c["underlying_price"], "annualised_basis_pct": (px / c["underlying_price"] - 1) * 365 / tdays * 100}
        elif c["kind"] == "option" and days > 0:
            iv = dv.implied_vol(px, c["underlying_price"], c["strike"], tdays, self.s.risk_free_rate, c["option_type"])
            out["analytics"] = {"implied_vol_pct": iv and iv * 100, **(dv.option_price(spot or c["underlying_price"], c["strike"], days, self.s.risk_free_rate, iv, c["option_type"]) if iv else {})}
        return out

    def _chain(self, u: str, exp: str) -> dict:
        rows = self.db.all("SELECT * FROM contracts WHERE underlying=? AND kind='option' AND expiry=? ORDER BY strike", (u, exp))
        if not rows:
            raise InvalidInput("That option chain is not loaded")
        days, tdays = (date.fromisoformat(exp) - utcnow().date()).days, (date.fromisoformat(exp) - date.fromisoformat(rows[0]["trade_date"])).days
        spot = (self.spot(f"{u}.NS") if u in self.master.companies else None) or rows[0]["underlying_price"]
        ks: dict[float, dict] = {}
        for r in rows:
            iv = dv.implied_vol(r["settle"] or r["close"], r["underlying_price"], r["strike"], tdays, self.s.risk_free_rate, r["option_type"])
            g = dv.option_price(spot, r["strike"], days, self.s.risk_free_rate, iv, r["option_type"]) if iv and days > 0 and spot else {}
            ks.setdefault(r["strike"], {"strike": r["strike"]})[r["option_type"]] = {k: r[k] for k in ("contract_id", "close", "open_interest", "oi_change", "volume")} | {"iv": iv, "model_price": g.get("price"), "delta": g.get("delta")}
        coi, poi = (sum(r["open_interest"] or 0 for r in rows if r["option_type"] == t) for t in ("CE", "PE"))
        pain = min(ks, key=lambda x: sum((r["open_interest"] or 0) * (max(x - r["strike"], 0) if r["option_type"] == "CE" else max(r["strike"] - x, 0)) for r in rows))
        return {"symbol": f"CHAIN:{u}:{exp}", "asset_class": "option_chain", "name": f"{u} options {exp}", "spot": spot, "days_to_expiry": days, "lot_size": rows[0]["lot_size"], "rows": list(ks.values()), "put_call_oi": poi / coi if coi else None, "max_pain": pain,
                "age_days": ref.days_old(rows[0]["trade_date"]), "streaming": False, "note": f"Prices and open interest are end of day, {rows[0]['trade_date']}. Model price is revalued at the live underlying."}

    # ---- positions and recommendations --------------------------------------------------------------------
    def positions(self, uid: int) -> list[dict]:
        out = []
        for r in self.db.all("SELECT symbol, quantity, avg_price FROM positions WHERE user_id=? ORDER BY symbol", (uid,)):
            px = self.spot(r["symbol"])
            try:
                k = self.fund.to_base(r["symbol"])
            except TerminalError:
                k = None
            ok = px is not None and k is not None
            out.append(r | {"price": px, "value": px * k * r["quantity"] if ok else None, "pnl": (px - r["avg_price"]) * k * r["quantity"] if ok else None})
        return out

    def recommend(self, sym: str, equity: float, horizon: str, user: dict) -> dict:
        pos = self.positions(user["id"])
        if bad := [p["symbol"] for p in pos if p["value"] is None]:
            raise DataUnavailable(f"No price or exchange rate for your holding {bad[0]}, so portfolio risk cannot be measured")
        r = self.rec.recommend(sym, equity, horizon, {p["symbol"]: p["value"] for p in pos}, user["username"])
        self.db.audit(user["username"], "recommendation", id=r["id"], symbol=sym, action=r["action"])
        self.cache.get(("lastrec", user["id"], sym), 0, lambda: None)
        self.cache._put(("lastrec", user["id"], sym), 3600, True, r)
        return r

    def chart(self, sym: str, bars: int, overlays: tuple[str, ...], uid: int, strategy: bool) -> dict:
        px, _ = self.fund.prices(sym)
        rec = None
        if strategy:
            ok, rec = self.cache._peek(("lastrec", uid, sym))
            rec = rec if ok else None
        return ta_.figure(px, self.technicals(sym), bars, overlays, (rec or {}).get("strategy"), (rec or {}).get("cone"))

    def nightly(self) -> None:
        n = self.vol.resolve_forecasts()
        if n:
            log.info("resolved %d forecasts", n)
        if not self.p.simulated:
            newest = self.db.one("SELECT MAX(updated_at) d FROM equities WHERE source='nse'")["d"]
            if not newest or newest < iso(utcnow())[:10]:
                try:
                    ref.import_nse_master(self.db)
                    self.master.reload()
                except TerminalError as e:
                    log.warning("NSE master refresh failed: %s", e)
