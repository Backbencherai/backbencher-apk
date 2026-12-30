"""Sentiment engine.

Two views of the same scored articles are reported, because the brief defines the segments by age but also
describes mid-term news as quarterly reports and earnings calls:
* by_age: short is up to 3 months, mid is over 3 to 6 months, long is over 1 year. Articles aged 6 to 12 months
  belong to no segment in the brief, so they are shown as "unassigned" rather than folded in quietly.
* by_impact: the current month only, grouped by how long that type of event usually matters."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from .. import market_calendar as mc
from ..db import Database
from ..util import clip, iso, parse_iso, utcnow
from .news import IMPACT_HORIZON, NewsEngine
from .nlp import NLP

FULL, LEXICON = "finbert+lm-v1", "lm-only-v1"
SHORT_D, MID_D, LONG_D = 91, 182, 365
MIN_ARTICLES = 5


def bucket_of(age_days: float) -> str:
    return "short" if age_days <= SHORT_D else "mid" if age_days <= MID_D else "long" if age_days > LONG_D else "unassigned"


def stories(rows: list[dict], vec: np.ndarray, days: float = 4, same: float = 0.62) -> list[int]:
    """Group headlines about one event: close in meaning to the story's first headline and within a few days of its latest."""
    out, lead = [0] * len(rows), []
    for i in sorted(range(len(rows)), key=lambda k: (rows[k]["published_at"], rows[k].get("title", ""))):
        t = parse_iso(rows[i]["published_at"])
        near = [(float(vec[i] @ vec[s["i"]]), k) for k, s in enumerate(lead) if rows[s["i"]]["scope"] == rows[i]["scope"] and t - s["last"] <= timedelta(days=days)]
        best = max(near, default=(0.0, -1))
        if best[0] >= same:
            out[i] = best[1]
            lead[best[1]]["last"] = t
        else:
            out[i] = len(lead)
            lead.append({"i": i, "last": t})
    return out


def _collapse(rows: list[dict]) -> list[dict]:
    """One row per story, so that an event printed by thirty papers is one piece of evidence and not thirty.
    Wide coverage still counts for more, but only logarithmically."""
    g = defaultdict(list)
    for i, r in enumerate(rows):
        g[r.get("story", f"single{i}")].append(r)
    return [{"score": float(np.mean([r["score"] for r in x])), "confidence": float(np.mean([r["confidence"] for r in x])), "published_at": max(r["published_at"] for r in x),
             "relevance": max(r["relevance"] for r in x) * (1 + np.log(len(x)))} for x in g.values()]


def aggregate(rows: list[dict], half_life: float | None, now: datetime) -> dict:
    """Weighted mean of stories on -1..1 with a standard error based on effective sample size."""
    if not rows:
        return {"score": None, "n": 0, "stories": 0, "label": "NO DATA", "reliable": False}
    n, rows = len(rows), _collapse(rows)
    w = np.array([r["relevance"] * max(0.05, r["confidence"]) * (0.5 ** ((now - parse_iso(r["published_at"])).total_seconds() / 86400 / half_life) if half_life else 1.0) for r in rows])
    x = np.array([r["score"] for r in rows])
    m = float(np.average(x, weights=w))
    neff = float(w.sum() ** 2 / (w**2).sum())
    sd = float(np.sqrt(np.average((x - m) ** 2, weights=w)))
    se = sd / np.sqrt(neff) if neff > 1 else None
    sig = se is not None and len(rows) >= MIN_ARTICLES and abs(m) > 1.96 * se
    return {"score": m, "std_error": se, "dispersion": sd, "n": n, "stories": len(rows), "n_effective": neff, "positive": int((x > 0.15).sum()), "negative": int((x < -0.15).sum()),
            "label": "POSITIVE" if m > 0.15 else "NEGATIVE" if m < -0.15 else "NEUTRAL", "significant": sig, "reliable": len(rows) >= MIN_ARTICLES}


class SentimentEngine:
    def __init__(self, db: Database, news: NewsEngine, nlp: NLP):
        self.db, self.news, self.nlp = db, news, nlp

    def score_texts(self, texts: list[str], names: tuple[str, ...] = (), background: bool = False) -> tuple[str, list[dict]]:
        fb = self.nlp.finbert_scores(texts, background)
        out = []
        for i, t in enumerate(texts):
            lm, hits = self.nlp.lm_score(t, names)
            if fb is None:
                out.append({"score": lm * min(1.0, hits / 2), "confidence": min(0.6, 0.2 * hits), "detail": {"lm": lm, "lm_hits": hits}})
            else:
                p = fb[i]
                f = p["positive"] - p["negative"]
                wl = 0.2 if hits else 0.0  # the lexicon has a vote only when it recognised something
                out.append({"score": (1 - wl) * f + wl * lm, "confidence": max(p.values()) * (0.7 if hits and f * lm < -0.1 else 1.0),
                            "detail": {**p, "lm": lm, "lm_hits": hits, "models_disagree": bool(hits and f * lm < -0.1)}})
        return (LEXICON if fb is None else FULL), out

    def score_backlog(self, symbol: str) -> int:
        """Score older headlines. Slow on a CPU, so this runs in the background only."""
        since, before = utcnow() - timedelta(days=3 * 365), self.db.one("SELECT COUNT(*) n FROM sentiment")["n"]
        self.scored(symbol, since, backlog=True)
        return self.db.one("SELECT COUNT(*) n FROM sentiment")["n"] - before

    def scored(self, symbol: str, since: datetime, backlog: bool = False) -> tuple[str, list[dict]]:
        """Articles with scores. Old ones that FinBERT has not reached yet are left out unless `backlog` is set."""
        rows = self.news.articles(symbol, since)
        model = LEXICON if self.nlp.finbert is None else FULL
        have: dict[str, dict] = {}
        ids = [r["id"] for r in rows]
        for i in range(0, len(ids), 500):
            q = ids[i:i + 500]
            have |= {r["article_id"]: r for r in self.db.all(f"SELECT * FROM sentiment WHERE model=? AND article_id IN({','.join('?' * len(q))})", (model, *q))}
        todo = [r for r in rows if r["id"] not in have]
        if model == FULL and not backlog:
            cut = iso(utcnow() - timedelta(days=32))
            todo = [r for r in todo if r["published_at"] >= cut]
            rows = [r for r in rows if r["id"] in have or r["published_at"] >= cut]
        if todo:
            prof = self.news.profile(symbol)
            names = (prof["name"], *prof["aliases"], *(a for p in prof["peers"] for a in p["aliases"]))
            _, sc = self.score_texts([f"{r['title']}. {r['summary'] or ''}".strip() for r in todo], names, backlog)
            with self.db.tx() as c:
                for r, s in zip(todo, sc, strict=True):
                    c.execute("INSERT OR REPLACE INTO sentiment VALUES(?,?,?,?,?,?)", (r["id"], model, s["score"], s["confidence"], json.dumps(s["detail"]), iso(utcnow())))
                    have[r["id"]] = {"score": s["score"], "confidence": s["confidence"], "detail": json.dumps(s["detail"])}
        return model, [{**r, "score": have[r["id"]]["score"], "confidence": have[r["id"]]["confidence"], "detail": json.loads(have[r["id"]]["detail"])} for r in rows]

    def analyse(self, symbol: str) -> dict:
        now = utcnow()
        model, rows = self.scored(symbol, now - timedelta(days=3 * 365))
        month = [r for r in rows if parse_iso(r["published_at"]) >= now - timedelta(days=31)]
        if month and (vec := self.nlp.embed([r["title"] for r in month])) is not None:
            for r, k in zip(month, stories(month, vec), strict=True):
                r["story"] = k
        co = [r for r in rows if r["scope"] == "company"]
        co_m = [r for r in month if r["scope"] == "company"]
        by_age = defaultdict(list)
        for r in co:
            by_age[bucket_of((now - parse_iso(r["published_at"])).total_seconds() / 86400)].append(r)
        ages = {"short": 21, "mid": None, "long": None, "unassigned": None}
        cat, imp = defaultdict(list), defaultdict(list)
        for r in co_m:
            cat[r["category"]].append(r)
            imp[IMPACT_HORIZON[r["category"]]].append(r)
        peers = [r for r in month if r["scope"] == "competitor"]
        me, them = aggregate(co_m, 10, now), aggregate(peers, 10, now)
        w1 = aggregate([r for r in co_m if parse_iso(r["published_at"]) >= now - timedelta(days=7)], None, now)
        prior = aggregate([r for r in co_m if parse_iso(r["published_at"]) < now - timedelta(days=7)], None, now)
        kw_pos, kw_neg = Counter(), Counter()
        own = {w for a in self.news.profile(symbol)["aliases"] for w in a.lower().split()}
        for r in co_m:
            words = set(self.nlp.keywords(r["title"])) - own
            (kw_pos if r["score"] > 0.15 else kw_neg if r["score"] < -0.15 else Counter()).update(words)
        ents = Counter(e for es in self.nlp.entities([r["title"] for r in co_m[:200]]) for e in es if not any(o in e.lower() for o in own))
        health = self.news.verdict(symbol, rows[0]["published_at"] if rows else None)
        daily = self.daily_series(symbol, rows)
        return {"symbol": symbol, "model": model, "degraded": model == LEXICON, "models": self.nlp.status(), "feed": health, "usable": health["status"] in ("FRESH", "DEGRADED") and me["reliable"],
                "overall": me, "by_age": {k: aggregate(by_age[k], h, now) for k, h in ages.items()}, "by_impact": {k: aggregate(imp[k], 10, now) for k in ("short", "mid", "long")},
                "by_category": {k: aggregate(v, 10, now) for k, v in sorted(cat.items())}, "competitors": them, "industry": aggregate([r for r in month if r["scope"] == "industry"], 10, now),
                "relative_to_competitors": me["score"] - them["score"] if me["score"] is not None and them["score"] is not None else None,
                "momentum": w1["score"] - prior["score"] if w1["score"] is not None and prior["score"] is not None else None,
                "themes": {"positive": kw_pos.most_common(10), "negative": kw_neg.most_common(10)}, "entities": ents.most_common(12),
                "daily": [{"date": str(d.date()), "score": r.tone, "n": int(r.n)} for d, r in daily.tail(130).iterrows()],
                "articles": [{k: r[k] for k in ("id", "title", "url", "publisher", "published_at", "scope", "category", "relevance", "score", "confidence", "detail")} for r in month[:250]],
                "simulated": self.news.p.simulated}

    def daily_series(self, symbol: str, rows: list[dict] | None = None) -> pd.DataFrame:
        """Company tone per trading session, using effective_session so that no future news enters a bar."""
        cols = ["tone", "n", "neg"]
        if rows is None:
            _, rows = self.scored(symbol, utcnow() - timedelta(days=3 * 365))
        rows = [r for r in rows if r["scope"] == "company"]
        if not rows:
            return pd.DataFrame(columns=cols, index=pd.DatetimeIndex([]))
        df = pd.DataFrame({"s": [r["score"] for r in rows], "w": [r["relevance"] * max(0.05, r["confidence"]) for r in rows]},
                          index=mc.effective_session(symbol, pd.DatetimeIndex([parse_iso(r["published_at"]) for r in rows])))
        g = df.assign(sw=df.s * df.w).groupby(level=0)
        tone = g.sw.sum() / g.w.sum()
        return pd.DataFrame({"tone": tone.map(lambda v: clip(v, -1, 1)), "n": g.size(), "neg": (-tone).clip(lower=0)})
