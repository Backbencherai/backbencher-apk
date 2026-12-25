"""News engine: collect, gate, classify and store. Nothing reaches an analyst or a model without passing the
freshness and relevance gates, and every rejection is counted with its reason."""
from __future__ import annotations

import hashlib
import logging
import re
import threading
from collections import Counter
from collections.abc import Callable
from datetime import datetime, timedelta

from rapidfuzz import fuzz

from ..config import Settings
from ..data.provider import MarketDataProvider, RawArticle
from ..db import Database
from ..instruments.search import SecurityMaster
from ..util import DataUnavailable, TTLCache, iso, parse_iso, utcnow
from .nlp import NLP

log = logging.getLogger(__name__)
CATEGORIES: list[tuple[str, re.Pattern]] = [(k, re.compile(p, re.I)) for k, p in (
    ("scandal_legal", r"\b(fraud|scam|scandal|probe|investigat\w*|raid\w*|lawsuit|sued|penalt\w+|fined|bribe\w*|money laundering|insider trading|whistle.?blower|embezzl\w*|show.?cause|arrest\w*)\b"),
    ("governance", r"\b(governance|board (?:meeting|of directors)|auditor|resign\w*|appoint\w*|CEO|CFO|chairman|managing director|promoter|pledge\w*|shareholders?' meeting|AGM|annual general meeting|proxy)\b"),
    ("earnings_call", r"\b(earnings call|conference call|con.?call|guidance|management commentary|investor (?:day|meet)|analyst meet)\b"),
    ("financials", r"\b(results?|profit|revenue|earnings|EBITDA|margins?|net income|PAT|quarter(?:ly)?|Q[1-4]|dividend|bonus issue|buyback|estimates|NPAs?)\b"),
    ("tenders_orders", r"\b(tender|order (?:win|book|worth)|wins? .{0,30}(?:orders?|contracts?)|bags? .{0,30}(?:orders?|contracts?)|contract|L1 bidder|lowest bidder|letter of (?:intent|award))\b"),
    ("deals", r"\b(acqui\w+|merger|demerger|stake|takeover|joint venture|JV|divest\w*|IPO|QIP|block deal|fund.?rais\w*)\b"),
    ("regulation", r"\b(SEBI|RBI|CCI|TRAI|USFDA|FDA|NCLT|regulat\w+|tariffs?|GST|ban(?:ned)?|licen[cs]e|policy)\b"),
    ("analyst_rating", r"\b(upgrad\w+|downgrad\w+|target price|price target|buy rating|sell rating|overweight|underweight|brokerages?)\b"))]
# How long an event of each type usually keeps mattering. See sentiment.py for how it is used.
IMPACT_HORIZON = {"financials": "mid", "earnings_call": "mid", "tenders_orders": "mid", "analyst_rating": "short", "scandal_legal": "long",
                  "governance": "long", "deals": "long", "regulation": "long", "general": "short"}


def categorise(text: str) -> str:
    return next((k for k, p in CATEGORIES if p.search(text)), "general")


def mentions(alias: str, text: str) -> bool:
    """Short all-caps aliases (ITC, SAIL, LIC) match case-sensitively, so "sail" is not Steel Authority."""
    flags = 0 if alias.isupper() and len(alias) <= 5 or " " not in alias and len(alias) <= 5 else re.I
    return re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", text, flags) is not None


def article_id(title: str) -> str:
    return hashlib.sha256(re.sub(r"\W+", " ", title.lower()).strip().encode()).hexdigest()[:24]


class NewsEngine:
    def __init__(self, db: Database, provider: MarketDataProvider, master: SecurityMaster, nlp: NLP, s: Settings, info: Callable[[str], dict]):
        self.db, self.p, self.m, self.nlp, self.s, self.info = db, provider, master, nlp, s, info
        self.cache = TTLCache(error_ttl=30)
        self.health: dict[str, dict] = {}
        self._backfilling: set[str] = set()
        self._lock = threading.Lock()

    # ---- who is this company ------------------------------------------------------------------------------
    def profile(self, symbol: str) -> dict:
        def load():
            c = self.m.company(symbol)
            info = None
            if not c or not c.industry:
                try:
                    info = self.info(symbol)
                except DataUnavailable:
                    info = {}
            name = c.name if c else (info or {}).get("longName") or symbol
            short = re.sub(r"\s*\b(limited|ltd\.?|inc\.?|corporation|corp\.?|plc|company)\b\.?,?", "", name, flags=re.I).strip(" ,.")
            al = list(dict.fromkeys([*(c.aliases if c else ()), short]))
            peers = []
            for p in self.m.peers(symbol, info):
                pc = self.m.company(p)
                nm = pc.aliases[0] if pc and pc.aliases else pc.name if pc else None
                if nm is None:
                    try:
                        nm = self.info(p).get("shortName") or p
                    except DataUnavailable:
                        continue
                peers.append({"symbol": p, "name": nm, "aliases": list(pc.aliases) if pc and pc.aliases else [nm]})
            return {"symbol": symbol, "name": name, "aliases": al, "peers": peers, "industry": (c.industry if c else None) or (info or {}).get("industry"),
                    "indian": symbol.upper().endswith((".NS", ".BO")) or bool(c)}
        return self.cache.get(("profile", symbol), 6 * 3600, load)

    # ---- gates --------------------------------------------------------------------------------------------
    @staticmethod
    def freshness(a: RawArticle, now: datetime, oldest: datetime) -> str | None:
        if a.published_at is None:
            return "no_timestamp"
        if a.published_at > now + timedelta(minutes=10):
            return "future_timestamp"
        if a.published_at < oldest:
            return "outdated"
        return None

    def _relevance(self, arts: list[RawArticle], prof: dict) -> list[tuple[str, float, str | None]]:
        texts = [f"{a.title}. {a.summary}" for a in arts]
        ents = self.nlp.entities(texts) if arts else []
        ind = prof["industry"] or ""
        ikw = [w for w in re.findall(r"[A-Za-z]{3,}", ind.lower()) if w not in ("and", "services", "general")]
        res: list[tuple[str, float, str | None]] = []
        for a, t, en in zip(arts, texts, ents, strict=True):
            hit = lambda als, a=a, t=t: 1.0 if any(mentions(x, a.title) for x in als) else 0.6 if any(mentions(x, t) for x in als) else 0.0  # noqa: E731
            c = hit(prof["aliases"])
            if c and any(any(mentions(x, e) for x in prof["aliases"]) for e in en):
                c = min(1.0, c + 0.1)
            peer = max(((hit(p["aliases"]), p["symbol"]) for p in prof["peers"]), default=(0.0, None))
            i = min(1.0, 0.4 * sum(bool(re.search(rf"\b{re.escape(w.rstrip('s'))}", t, re.I)) for w in ikw)) if ikw else 0.0
            if c:
                # A round-up that names several rivals is weaker evidence about any one of them.
                res.append(("company", c * (0.8 if peer[0] == 1.0 else 1.0), prof["symbol"]))
            elif peer[0]:
                res.append(("competitor", 0.8 * peer[0], peer[1]))
            else:
                res.append(("industry", 0.7 * i, None))
        # Semantic similarity rescues relevant industry stories that share no keyword, and demotes homonyms.
        if arts and (emb := self.nlp.embed([f"{prof['name']} {ind} company news", f"{ind} industry sector news", *texts])) is not None:
            for k, (sc, rel, ab) in enumerate(res):
                sim = float(emb[k + 2] @ emb[0 if sc == "company" else 1])
                res[k] = (sc, max(0.0, min(1.0, 0.75 * rel + 0.25 * max(0, sim) + (0.1 if sc == "industry" and sim > 0.45 else 0) - (0.2 if sim < 0.05 else 0))), ab)
        return res

    def _store(self, prof: dict, arts: list[RawArticle], oldest: datetime) -> dict:
        now, rejected = utcnow(), Counter()
        fresh = []
        for a in arts:
            if why := self.freshness(a, now, oldest):
                rejected[why] += 1
            else:
                fresh.append(a)
        fresh.sort(key=lambda a: a.published_at)
        sym, new = prof["symbol"], 0
        recent = self.db.all("SELECT a.id, a.title, a.published_at FROM articles a JOIN article_links l ON l.article_id=a.id WHERE l.symbol=? AND a.published_at>=?",
                             (sym, iso((fresh[0].published_at if fresh else now) - timedelta(days=2))))
        known = {r["id"] for r in recent}
        titles = [(r["title"].lower(), parse_iso(r["published_at"])) for r in recent]
        keep, seen = [], set()
        for a in fresh:
            k = article_id(a.title)
            if k in known or k in seen:
                continue
            tl = a.title.lower()
            nums = set(re.findall(r"\d+", tl))
            # Same story from another outlet within two days. Differing figures mean a different story.
            if any(abs(a.published_at - w) <= timedelta(days=2) and set(re.findall(r"\d+", t)) == nums and fuzz.token_sort_ratio(tl, t) >= 90 for t, w in titles):
                rejected["duplicate"] += 1
                continue
            seen.add(k)
            titles.append((tl, a.published_at))
            keep.append((k, a))
        rel = self._relevance([a for _, a in keep], prof)
        with self.db.tx() as c:
            for (k, a), (scope, r, about) in zip(keep, rel, strict=True):
                if r < self.s.news_min_relevance:
                    rejected["irrelevant"] += 1
                    continue
                c.execute("INSERT OR IGNORE INTO articles VALUES(?,?,?,?,?,?,?,?,?)", (k, a.title[:500], a.summary[:2000], a.url[:2000] if a.url.startswith(("http://", "https://")) else "",
                          a.publisher[:120], iso(a.published_at), iso(now), a.provider, int(self.p.simulated)))
                c.execute("INSERT OR IGNORE INTO article_links VALUES(?,?,?,?,?,?)", (k, sym, scope, round(r, 3), categorise(f"{a.title}. {a.summary}"), about))
                new += 1
        return {"new": new, "rejected": dict(rejected)}

    # ---- collection ---------------------------------------------------------------------------------------
    def refresh(self, symbol: str) -> dict:
        """Pull every source for the current month. Partial failure is recorded per source."""
        def load():
            prof, now = self.profile(symbol), utcnow()
            oldest = now - timedelta(days=31)
            jobs: list[tuple[str, Callable[[], list[RawArticle]]]] = [("yfinance", lambda: self.p.news(symbol))]
            if self.s.google_news:
                mk = " (stock OR shares OR company) India" if prof["indian"] else " (stock OR shares OR company)"
                jobs.append(("web:company", lambda: self.p.web_news(f'"{prof["aliases"][0]}"{mk}', oldest)))
                if prof["peers"]:
                    names = " OR ".join(f'"{p["name"]}"' for p in prof["peers"][:5])
                    jobs.append(("web:competitors", lambda: self.p.web_news(f"({names}) (results OR order OR tender OR probe OR governance OR deal)", oldest)))
                if prof["industry"]:
                    jobs.append(("web:industry", lambda: self.p.web_news(f'{prof["industry"]} industry{" India" if prof["indian"] else ""}', oldest)))
            arts, src = [], {}
            for name, fn in jobs:
                try:
                    got = fn()
                    arts += got
                    src[name] = {"ok": True, "items": len(got)}
                except DataUnavailable as e:
                    src[name] = {"ok": False, "error": e.message}
            res = self._store(prof, arts, oldest)
            old = self.health.get(symbol, {})
            any_ok = any(s["ok"] for s in src.values())
            self.health[symbol] = {"sources": src, "last_success": now if any_ok else old.get("last_success"), "last_attempt": now, "rejected": res["rejected"], "new": res["new"]}
            return res
        return self.cache.get(("refresh", symbol), max(5, self.s.news_refresh_s - 10), load)

    def backfill(self, symbol: str, months: int = 14) -> int:
        """Collect older headlines month by month, which the mid and long term buckets and EGARCH-X need."""
        with self._lock:
            if symbol in self._backfilling:
                return 0
            self._backfilling.add(symbol)
        try:
            prof, now, n = self.profile(symbol), utcnow(), 0
            for k in range(1, months + 1):
                b, a = now - timedelta(days=30 * k), now - timedelta(days=30 * (k + 1))
                have = self.db.one("SELECT COUNT(*) n FROM articles a JOIN article_links l ON l.article_id=a.id WHERE l.symbol=? AND a.published_at BETWEEN ? AND ?", (symbol, iso(a), iso(b)))["n"]
                if have < 5:
                    n += self._store(prof, self.p.web_news(f'"{prof["aliases"][0]}"', a, b), a)["new"]
            return n
        finally:
            with self._lock:
                self._backfilling.discard(symbol)

    # ---- reads --------------------------------------------------------------------------------------------
    def verdict(self, symbol: str, newest: str | None) -> dict:
        """The fail-safe. FAILED or STALE feeds block news from being treated as current downstream."""
        h, now = self.health.get(symbol), utcnow()
        if not h or not h.get("last_success"):
            st, why = "FAILED", "No news source has answered"
        elif (now - h["last_success"]).total_seconds() > self.s.news_max_feed_age_min * 60:
            st, why = "STALE", f"No source has answered since {iso(h['last_success'])}"
        elif bad := [k for k, s in h["sources"].items() if not s["ok"]]:
            st, why = "DEGRADED", "Not answering: " + ", ".join(bad)
        else:
            st, why = "FRESH", "All sources answered"
        return {"status": st, "reason": why, "last_success": h and h.get("last_success"), "newest_article": newest, "sources": h["sources"] if h else {}, "rejected": h["rejected"] if h else {}}

    def articles(self, symbol: str, since: datetime, until: datetime | None = None) -> list[dict]:
        return self.db.all("""SELECT a.*, l.scope, l.relevance, l.category, l.about FROM articles a JOIN article_links l ON l.article_id=a.id
            WHERE l.symbol=? AND a.published_at>=? AND a.published_at<=? AND a.simulated=? ORDER BY a.published_at DESC""",
                           (symbol, iso(since), iso(until or utcnow()), int(self.p.simulated)))

    def feed(self, symbol: str) -> dict:
        self.refresh(symbol)
        month = utcnow() - timedelta(days=31)
        rows, prof = self.articles(symbol, month), self.profile(symbol)
        return {"symbol": symbol, "company": prof["name"], "industry": prof["industry"], "peers": prof["peers"], "health": self.verdict(symbol, rows[0]["published_at"] if rows else None),
                "counts": dict(Counter(r["scope"] for r in rows)), "articles": rows, "window_days": 31, "simulated": self.p.simulated}
