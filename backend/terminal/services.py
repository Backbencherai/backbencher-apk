"""Wires the engines together. Engines talk to each other only through the methods passed in here."""
from __future__ import annotations

import logging
import shutil
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

from .auth import Auth, SharedPassword
from .compact import COMPACT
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
SEED_DB = Path(__file__).parent / "seed" / "reference.sqlite"  # NSE lists shipped in the Vercel bundle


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
        path = s.data_dir / ("simulated.db" if self.p.simulated else "terminal.db")
        if COMPACT and not self.p.simulated and SEED_DB.exists() and not path.exists():
            shutil.copyfile(SEED_DB, path)
        self.db = Database(path)
        ref.seed_equities(self.db)
        self.auth = SharedPassword(s) if COMPACT else Auth(self.db, s)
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
        self.port = PortfolioEngine(s, self.fund.prices, lambda x: self.volatility(x, quick=True), self.fund.to_base)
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
        if not COMPACT:
            self.start_backfill(sym)
        return f

    def _pending(self, sym: str, quick: bool) -> bool:
        """Compact hosting: older news is not in yet, and the caller would rather have this month's answer now."""
        return COMPACT and quick and self.s.google_news and not self.cache._peek(("backfill", sym))[0]

    def sentiment(self, sym: str, quick: bool = False) -> dict:
        def go():
            self.news.refresh(sym)
            return self.sent.analyse(sym)
        if self._pending(sym, quick):
            return self._run(("sent-quick", sym), 90, go) | {"history_pending": True}
        self.start_backfill(sym)
        return self._run(("sent", sym), 90, go)

    def volatility(self, sym: str, quick: bool = False) -> dict:
        def go():
            try:
                self.news.refresh(sym)
            except TerminalError as e:
                log.info("news refresh failed for %s: %s", sym, e)
            return self.vol.analyse(sym)
        if self._pending(sym, quick):
            return self._run(("vol-quick", sym), 1800, lambda: self.vol.analyse(sym, news=False)) | {"history_pending": True}
        self.start_backfill(sym)
        return self._run(("vol", sym), 1800, go)

    def start_backfill(self, sym: str) -> None:
        """Fetch older headlines once a day per symbol, off the request path.

        Compact hosts freeze between requests, so there the caller waits for it instead."""
        if COMPACT:
            if self.s.google_news:
                self.cache.get(("backfill", sym), 6 * 3600, lambda: self._backfill_now(sym))
            return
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

    def _backfill_now(self, sym: str) -> bool:
        try:
            self.news.backfill(sym)
            self.sent.score_backlog(sym)
        except TerminalError as e:
            log.info("backfill failed for %s: %s", sym, e)
            return False
        return True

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
            # The latest file appears some hours after the close. Until then the newest earlier one is used.
            for back in range(6):
                if got := ref.fetch_bhavcopy(self.db, last_completed_session("RELIANCE.NS", utcnow() - timedelta(days=back))):
                    log.info("loaded the F&O bhavcopy: %s", got)
                    break
        except (TerminalError, ValueError) as e:
            log.warning("F&O bhavcopy not loaded: %s", e)

    # ---- live prices for browsers that hold their own stream ------------------------------------------------
    def quotes(self, syms: list[str]) -> list[dict]:
        """Latest price and session of each symbol. One that cannot be fetched is left out, never guessed."""
        def one(x: str) -> dict | None:
            try:
                return self.hub.describe(self.cache.get(("spot", x), 5, lambda: self.p.quote(x)))
            except TerminalError as e:
                log.info("quote %s: %s", x, e)
                return None
        with ThreadPoolExecutor(8) as ex:
            return [q for q in ex.map(one, syms) if q]

    def market(self, syms: list[str]) -> list[dict]:
        """Home screen: a quote and the latest session's path for each symbol."""
        def path(x: str) -> list[float]:
            try:
                return self.cache.get(("path", x), 120, lambda: self.p.history(x, "1d", "5m").Close.dropna().round(4).tolist())
            except TerminalError:
                return []
        with ThreadPoolExecutor(8) as ex:
            paths = ex.map(path, syms)
            q = {d["symbol"]: d for d in self.quotes(syms)}
            out = []
            for x, p in zip(syms, paths, strict=True):
                c = self.master.company(x)
                out.append({"symbol": x, "name": c.name if c else x, "quote": q.get(x), "path": p})
            return out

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
        return self.value(self.db.all("SELECT symbol, quantity, avg_price FROM positions WHERE user_id=? ORDER BY symbol", (uid,)))

    def value(self, rows: list[dict]) -> list[dict]:
        out = []
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(self.spot, [r["symbol"] for r in rows]))  # fills the price cache in parallel
        for r in rows:
            px = self.spot(r["symbol"])
            try:
                k = self.fund.to_base(r["symbol"])
            except TerminalError:
                k = None
            ok = px is not None and k is not None
            out.append(r | {"price": px, "value": px * k * r["quantity"] if ok else None, "pnl": (px - r["avg_price"]) * k * r["quantity"] if ok else None})
        return out

    def recommend(self, sym: str, equity: float, horizon: str, user: dict, own: list[dict] | None = None) -> dict:
        pos = self.positions(user["id"]) if own is None else self.value(own)
        if bad := [p["symbol"] for p in pos if p["value"] is None]:
            raise DataUnavailable(f"No price or exchange rate for your holding {bad[0]}, so portfolio risk cannot be measured")
        r = self.rec.recommend(sym, equity, horizon, {p["symbol"]: p["value"] for p in pos}, user["username"])
        self.db.audit(user["username"], "recommendation", id=r["id"], symbol=sym, action=r["action"])
        self.cache.get(("lastrec", user["id"], sym), 0, lambda: None)
        self.cache._put(("lastrec", user["id"], sym), 3600, True, r)
        return r

    def chart(self, sym: str, bars: int, overlays: tuple[str, ...], uid: int, strategy: bool, drawn: dict | None = None) -> dict:
        px, _ = self.fund.prices(sym)
        rec = drawn
        if strategy and not COMPACT:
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
