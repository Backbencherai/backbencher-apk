"""Command bar: company or ticker text in, every tradable security of the matching companies out."""
from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass

from rapidfuzz import fuzz

from ..data.provider import MarketDataProvider
from ..db import Database
from ..util import DataUnavailable, TTLCache, utcnow

NOISE = re.compile(r"\b(limited|ltd|the|company|co|corp|corporation|inc|plc|india|industries|enterprises)\b|[^\w&\s]", re.I)
TYPE_MAP = {"equity": "equity", "etf": "etf", "mutualfund": "fund", "index": "index", "future": "future", "currency": "fx", "cryptocurrency": "crypto", "option": "option"}


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", NOISE.sub(" ", s.lower())).strip()


@dataclass(frozen=True, slots=True)
class Company:
    symbol: str
    name: str
    isin: str | None
    sector: str | None
    industry: str | None
    aliases: tuple[str, ...]
    adr: str | None

    @property
    def nse(self) -> str:
        return f"{self.symbol}.NS"


class SecurityMaster:
    def __init__(self, db: Database, provider: MarketDataProvider):
        self.db, self.p, self.cache = db, provider, TTLCache()
        self._lock = threading.Lock()
        self.reload()

    def reload(self) -> None:
        cos = [Company(r["symbol"], r["name"], r["isin"], r["sector"], r["industry"], tuple(json.loads(r["aliases"] or "[]")), r["adr"])
               for r in self.db.all("SELECT * FROM equities ORDER BY symbol")]
        keys = [(c, c.symbol.lower(), norm(c.name) or c.name.lower(), tuple(norm(a) or a.lower() for a in c.aliases)) for c in cos]
        with self._lock:
            self.companies, self._keys = {c.symbol: c for c in cos}, keys
            self._adr = {c.adr: c for c in cos if c.adr}

    def company(self, symbol: str) -> Company | None:
        base = symbol.upper()
        if base.endswith((".NS", ".BO")):
            return self.companies.get(base[:-3])
        return self._adr.get(base)

    def _score(self, q: str, qn: str, sym: str, name: str, aliases: tuple[str, ...]) -> float:
        if q == sym:
            return 200
        if qn and qn in aliases:
            return 190
        if qn == name:
            return 185
        best = 0.0
        if sym.startswith(q):
            best = 150 - (len(sym) - len(q))
        for t in (name, *aliases):
            if qn and t.startswith(qn):
                best = max(best, 140 - 0.2 * (len(t) - len(qn)))
            elif qn and f" {qn}" in t:
                best = max(best, 118)
        if best == 0 and len(q) >= 3:
            best = max(fuzz.ratio(q, sym), *(fuzz.WRatio(qn, t) * 0.95 for t in (name, *aliases)))
        return best

    def match(self, query: str, limit: int = 6) -> list[tuple[float, Company]]:
        q = re.sub(r"\.(ns|bo)$", "", query.strip().lower())
        qn = norm(q)
        if not q:
            return []
        hits = [(s, c) for c, sym, name, al in self._keys if (s := self._score(q, qn, sym, name, al)) >= 72]
        hits.sort(key=lambda h: (-h[0], h[1].industry is None, h[1].symbol))
        if hits and hits[0][0] >= 185:  # an exact hit suppresses fuzzy noise
            hits = [h for h in hits if h[0] >= 110]
        return hits[:limit]

    def securities(self, c: Company) -> dict:
        sec = [{"symbol": c.nse, "asset_class": "equity", "exchange": "NSE", "label": f"{c.symbol} equity", "currency": "INR"},
               {"symbol": f"{c.symbol}.BO", "asset_class": "equity", "exchange": "BSE", "label": f"{c.symbol} equity", "currency": "INR"}]
        if c.adr:
            sec.append({"symbol": c.adr, "asset_class": "adr", "exchange": "US", "label": f"{c.adr} depositary receipt", "currency": "USD"})
        today = utcnow().date().isoformat()
        for r in self.db.all("SELECT * FROM contracts WHERE underlying=? AND kind='future' AND expiry>=? ORDER BY expiry", (c.symbol, today)):
            sec.append({"symbol": r["contract_id"], "asset_class": "future", "exchange": "NFO", "label": r["name"], "currency": "INR", "as_of": r["trade_date"]})
        for r in self.db.all("SELECT expiry, COUNT(*) n, MAX(trade_date) d FROM contracts WHERE underlying=? AND kind='option' AND expiry>=? GROUP BY expiry ORDER BY expiry", (c.symbol, today)):
            sec.append({"symbol": f"CHAIN:{c.symbol}:{r['expiry']}", "asset_class": "option", "exchange": "NFO", "label": f"Option chain {r['expiry']} ({r['n']} contracts)",
                        "currency": "INR", "as_of": r["d"]})
        for r in self.db.all("SELECT * FROM bonds WHERE symbol=? AND maturity>? ORDER BY maturity", (c.symbol, today)):
            sec.append({"symbol": f"BOND:{r['isin']}", "asset_class": "bond", "exchange": r["isin"], "label": r["name"], "currency": "INR", "as_of": r["price_date"]})
        have = {s["asset_class"] for s in sec}
        gaps = [f"No {label} loaded" for k, label in (("future", "futures"), ("option", "options"), ("bond", "bonds")) if k not in have]
        return {"company": c.name, "symbol": c.symbol, "sector": c.sector, "industry": c.industry, "securities": sec, "gaps": gaps}

    def search(self, query: str, remote: bool = False) -> dict:
        query = query.strip()[:64]
        groups = [self.securities(c) | {"score": round(s, 1)} for s, c in self.match(query)]
        warning = None
        if remote and len(query) >= 2:
            seen = {x["symbol"] for g in groups for x in g["securities"]}
            try:
                hits = self.cache.get(("search", query.lower()), 3600, lambda: self.p.search(query))
            except DataUnavailable as e:
                hits, warning = [], e.message
            by_name: dict[str, dict] = {}
            for h in hits:
                if h["symbol"] in seen:
                    continue
                g = by_name.setdefault(h["name"], {"company": h["name"], "symbol": h["symbol"], "sector": h.get("sector"), "industry": h.get("industry"), "securities": [], "gaps": [], "score": 0})
                g["securities"].append({"symbol": h["symbol"], "asset_class": TYPE_MAP.get(h["type"], h["type"]), "exchange": h["exchange"], "label": h["symbol"]})
            groups += list(by_name.values())
        return {"query": query, "groups": groups, "warning": warning}

    def peers(self, symbol: str, info: dict | None = None, limit: int = 6) -> list[str]:
        c = self.company(symbol)
        if c and c.industry:
            same = [x for x in self.companies.values() if x.industry == c.industry and x.symbol != c.symbol]
            same += [x for x in self.companies.values() if len(same) < 3 and x.sector == c.sector and x.symbol != c.symbol and x not in same]
            return [x.nse for x in same[:limit]]
        if info:
            try:
                return [s for s in self.cache.get(("peers", info.get("industryKey")), 86400, lambda: self.p.industry_peers(info)) if s != symbol][:limit]
            except DataUnavailable:
                return []
        return []
