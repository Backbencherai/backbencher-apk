"""Training engine: read firm workbooks, learn from them, and never let a worse model into production.

Uploads are parsed at any time. Training runs only after market hours. A trained model is a challenger until it beats
the champion on data it has not seen, and a second person approves it."""
from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable
from datetime import date, datetime

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from ..config import Settings
from ..db import Database
from ..instruments.search import SecurityMaster
from ..market_calendar import session_state
from ..util import InsufficientData, InvalidInput, NotPermitted, TerminalError, clean, clip, iso, num, utcnow
from . import derivatives as dv
from . import technicals as ta_
from .fundamentals import DEFAULT_PILLARS, FundamentalsEngine

MAX_BYTES, MAX_UNZIPPED, MAX_CELLS = 15_000_000, 150_000_000, 400_000
MIN_TECH, MIN_FUND = 40, 20
SYN = {"symbol": ("symbol", "ticker", "scrip", "stock", "company", "security", "instrument"), "date": ("date", "trade date", "entry date", "signal date", "as of", "as of date"),
       "action": ("action", "signal", "side", "buy/sell", "position", "direction", "recommendation", "call"), "entry": ("entry", "entry price", "buy price", "price", "cmp"), "target": ("target", "target price", "tp", "fair value", "intrinsic value"),
       "stop": ("stop", "stop loss", "sl", "stoploss"), "score": ("score", "rating score", "fundamental score", "points"), "rating": ("rating", "view", "analyst rating")}
ASSUME = {"wacc": (r"\bwacc\b|weighted average cost of capital|^discount rate$", 0.04, 0.30), "terminal_growth": (r"terminal growth|perpetual growth|^ltg$", 0.0, 0.08), "risk_free": (r"risk[- ]?free", 0.0, 0.15),
          "equity_risk_premium": (r"equity risk premium|market risk premium|^erp$", 0.02, 0.15), "tax_rate": (r"\btax rate\b", 0.0, 0.5), "growth": (r"^(revenue|sales|fcf) growth( rate)?$", -0.2, 0.5)}
BUY, SELL = {"buy", "long", "b", "strong buy", "accumulate", "bullish", "add"}, {"sell", "short", "s", "strong sell", "reduce", "bearish", "exit"}


def action_of(v) -> int | None:
    t = str(v).strip().lower()
    return 1 if t in BUY else -1 if t in SELL else 0 if t in ("hold", "neutral", "wait") else None


def as_date(v) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        for f in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d-%b-%y"):  # Indian day-first order
            try:
                return datetime.strptime(v.strip(), f).date()
            except ValueError:
                pass
    return None


def _header(row: list) -> dict[str, int]:
    out: dict[str, int] = {}
    for i, v in enumerate(row):
        t = re.sub(r"[_\s]+", " ", str(v or "")).strip().lower().rstrip(":")
        for k, syn in SYN.items():
            if t in syn and k not in out:
                out[k] = i
    return out


def extract_workbook(content: bytes, filename: str, resolve: Callable[[str], str | None]) -> dict:
    """Pull out signals, ratings, assumptions, option legs and payoff tables, plus the formulas behind them."""
    from openpyxl import load_workbook
    if not filename.lower().endswith(".xlsx"):
        raise InvalidInput("Upload an .xlsx workbook. Macro workbooks, old .xls files and pictures are not accepted; for a payoff chart, include the table it was drawn from.")
    if len(content) > MAX_BYTES:
        raise InvalidInput("The file is larger than 15 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise InvalidInput("The workbook expands to more than 150 MB")
            if any("vbaProject" in i.filename for i in z.infolist()):
                raise InvalidInput("Workbooks with macros are not accepted")
        vals, forms = load_workbook(io.BytesIO(content), data_only=True), load_workbook(io.BytesIO(content), data_only=False)
    except InvalidInput:
        raise
    except Exception as e:
        raise InvalidInput("The file is not a readable Excel workbook") from e
    out: dict = {"signals": [], "ratings": [], "assumptions": {}, "legs": [], "payoff_tables": [], "charts": [], "formulas": [], "sheets": [], "issues": []}
    cells = uncached = nform = 0
    for ws in vals.worksheets:
        wf = forms[ws.title]
        if (ws.max_row or 0) * (ws.max_column or 0) > MAX_CELLS:
            raise InvalidInput(f"Sheet {ws.title} is larger than {MAX_CELLS:,} cells")
        grid = [[c.value for c in r] for r in ws.iter_rows()]
        cells += sum(v is not None for r in grid for v in r)
        for r in wf.iter_rows():
            for c in r:
                if isinstance(c.value, str) and c.value.startswith("="):
                    nform += 1
                    cached = ws[c.coordinate].value
                    uncached += cached is None
                    if len(out["formulas"]) < 300:
                        left = next((str(wf.cell(c.row, k).value) for k in range(c.column - 1, 0, -1) if isinstance(wf.cell(c.row, k).value, str) and not str(wf.cell(c.row, k).value).startswith("=")), None)
                        out["formulas"].append({"cell": f"{ws.title}!{c.coordinate}", "label": left, "formula": c.value[:300], "value": cached if isinstance(cached, (int, float, str)) else str(cached) if cached is not None else None})
        for ch in getattr(wf, "_charts", []):
            refs = [s.val.numRef.f for s in getattr(ch, "series", []) if getattr(getattr(s, "val", None), "numRef", None)]
            out["charts"].append({"sheet": ws.title, "type": type(ch).__name__, "series": refs})
        kinds = set()
        for i, row in enumerate(grid):
            for j, v in enumerate(row):  # label with its value to the right
                if isinstance(v, str) and 2 < len(v) < 60:
                    for k, (pat, lo, hi) in ASSUME.items():
                        if re.search(pat, v.strip().rstrip(":").lower()) and k not in out["assumptions"]:
                            x = next((num(q) for q in row[j + 1:j + 4] if num(q) is not None), None)
                            if x is not None:
                                fmt = str(ws.cell(i + 1, j + 2).number_format)
                                x = x / 100 if x > 1 and "%" not in fmt else x
                                if lo <= x <= hi:
                                    out["assumptions"][k] = {"value": x, "cell": f"{ws.title}!row {i + 1}"}
                                    kinds.add("assumptions")
                                else:
                                    out["issues"].append(f"{ws.title} row {i + 1}: {v.strip()} = {x:g} is outside {lo:g} to {hi:g} and was ignored")
            low = [re.sub(r"[_\s]+", " ", str(v or "")).strip().lower() for v in row]
            hd = _header(row)
            if "symbol" in hd and ({"action", "score", "rating"} & set(hd) or {"target", "entry"} <= set(hd)):
                for n, r in enumerate(grid[i + 1:], start=i + 2):
                    if all(v is None for v in r):
                        break
                    g = lambda k, r=r, hd=hd: r[hd[k]] if k in hd and hd[k] < len(r) else None  # noqa: E731
                    sym, d = resolve(str(g("symbol") or "")), as_date(g("date"))
                    if not sym:
                        out["issues"].append(f"{ws.title} row {n}: security {g('symbol')!r} was not recognised")
                        continue
                    if "date" in hd and d is None:
                        out["issues"].append(f"{ws.title} row {n}: date {g('date')!r} was not understood")
                        continue
                    if d and d > utcnow().date():
                        out["issues"].append(f"{ws.title} row {n}: date {d} is in the future")
                        continue
                    a = action_of(g("action")) if g("action") is not None else None
                    if a is not None and d:
                        out["signals"].append({"symbol": sym, "date": d.isoformat(), "action": a, "entry": num(g("entry")), "target": num(g("target")), "stop": num(g("stop"))})
                        kinds.add("signals")
                    sc = num(g("score"))
                    ra = action_of(g("rating")) if g("rating") is not None else None
                    y = clip(sc, 0, 100) if sc is not None else 50 + 40 * ra if ra is not None else None
                    if y is not None:
                        out["ratings"].append({"symbol": sym, "date": d.isoformat() if d else None, "score": y})
                        kinds.add("ratings")
                    elif a is None:
                        out["issues"].append(f"{ws.title} row {n}: no usable signal, score or rating")
            col = lambda *names, low=low: next((j for j, t in enumerate(low) if t in names), None)  # noqa: E731
            cs, cp, ck, ct, cq, cd = col("strike", "strike price"), col("premium", "price", "ltp"), col("type", "option type", "ce/pe", "call/put"), col("spot", "spot price", "underlying", "underlying price", "spot at expiry", "expiry price"), col("quantity", "qty", "lots", "units"), col("side", "buy/sell", "action", "b/s")
            if cs is not None and cp is not None and ck is not None and cq is not None:
                for n, r in enumerate(grid[i + 1:], start=i + 2):
                    if all(v is None for v in r):
                        break
                    ty = {"call": "CE", "ce": "CE", "c": "CE", "put": "PE", "pe": "PE", "p": "PE", "fut": "FUT", "future": "FUT"}.get(str(r[ck]).strip().lower())
                    k, pr, q = num(r[cs]), num(r[cp]), num(r[cq])
                    side = action_of(r[cd]) if cd is not None else 1
                    if not ty or pr is None or not q or side in (None, 0) or (ty != "FUT" and not k):
                        out["issues"].append(f"{ws.title} row {n}: option leg is incomplete")
                        continue
                    out["legs"].append({"type": ty, "strike": k, "premium": pr, "quantity": q * side})
                    kinds.add("option legs")
            po = col("payoff", "p&l", "pnl", "profit", "profit/loss", "net payoff", "total payoff")
            if ct is not None and po is not None:
                pts = []
                for r in grid[i + 1:]:
                    if num(r[ct]) is None or num(r[po]) is None:
                        break
                    pts.append((num(r[ct]), num(r[po])))
                if len(pts) >= 3:
                    out["payoff_tables"].append({"sheet": ws.title, "spot": [p[0] for p in pts], "pnl": [p[1] for p in pts]})
                    kinds.add("payoff table")
        out["sheets"].append({"name": ws.title, "rows": ws.max_row, "columns": ws.max_column, "found": sorted(kinds)})
    if nform and uncached / nform > 0.2:
        raise InvalidInput(f"{uncached} of {nform} formulas have no saved result. Open the file in Excel, let it recalculate, save it, and upload it again.")
    out["formula_count"], out["cell_count"] = nform, cells
    out["payoff_check"] = [_check_payoff(t, out["legs"]) for t in out["payoff_tables"]] if out["legs"] else []
    return out


def _check_payoff(t: dict, legs: list[dict]) -> dict:
    """Recompute the sheet's payoff from its own legs, so arithmetic mistakes are caught before anyone learns from them."""
    calc = np.array(dv.payoff_at(legs, t["spot"]))
    given = np.array(t["pnl"])
    err = float(np.abs(calc - given).max())
    return {"sheet": t["sheet"], "matches": err <= 0.01 * max(1.0, float(np.abs(calc).max())), "largest_difference": err}


def _sig(x):
    return 1 / (1 + np.exp(-np.clip(x, -30, 30)))


def fit_votes(X: np.ndarray, y: np.ndarray, w: np.ndarray, prior: np.ndarray, l2: float = 8.0) -> np.ndarray:
    """Logistic regression shrunk towards the current champion's weights. Small samples barely move it."""
    from scipy.optimize import minimize
    f = lambda b: float(-(w * (y * np.log(_sig(X @ b[1:] + b[0]) + 1e-12) + (1 - y) * np.log(1 - _sig(X @ b[1:] + b[0]) + 1e-12))).sum() + l2 / 2 * ((b[1:] - prior) ** 2).sum())  # noqa: E731
    return minimize(f, np.r_[0.0, prior], method="L-BFGS-B").x


def logloss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


class TrainingEngine:
    def __init__(self, db: Database, s: Settings, master: SecurityMaster, fund: FundamentalsEngine, on_promote: Callable[[], None]):
        self.db, self.s, self.m, self.fund, self.on_promote = db, s, master, fund, on_promote

    def champion(self, engine: str) -> dict | None:
        r = self.db.one("SELECT params FROM models WHERE engine=? AND status='champion'", (engine,))
        return json.loads(r["params"]) if r else None

    def resolve(self, raw: str) -> str | None:
        t = raw.strip().upper()
        if not t:
            return None
        if self.m.company(t):
            return t
        if t in self.m.companies:
            return f"{t}.NS"
        h = self.m.match(raw, 1)
        return h[0][1].nse if h and h[0][0] >= 185 else None  # exact names only: a wrong company poisons training

    def upload(self, content: bytes, filename: str, user: str) -> dict:
        sha = hashlib.sha256(content).hexdigest()
        if d := self.db.one("SELECT id, uploaded_at FROM uploads WHERE sha256=?", (sha,)):
            raise InvalidInput(f"This exact file is already upload #{d['id']}")
        x = extract_workbook(content, filename, self.resolve)
        if not any(x[k] for k in ("signals", "ratings", "assumptions", "legs", "payoff_tables")):
            raise InvalidInput("No signals, ratings, assumptions, option legs or payoff table were recognised in this workbook", issues=x["issues"][:20])
        name = re.sub(r"[^\w. -]", "_", filename)[-120:]
        i = self.db.run("INSERT INTO uploads(filename,sha256,uploaded_by,uploaded_at,extraction,status) VALUES(?,?,?,?,?,'parsed')", (name, sha, user, iso(utcnow()), json.dumps(clean(x))))
        self.db.audit(user, "training.upload", id=i, filename=name, sha256=sha)
        return {"id": i, "filename": name, **x}

    def uploads(self) -> list[dict]:
        out = []
        for r in self.db.all("SELECT * FROM uploads ORDER BY id DESC LIMIT 100"):
            x = json.loads(r.pop("extraction"))
            out.append(r | {"summary": {k: len(x[k]) for k in ("signals", "ratings", "assumptions", "legs", "payoff_tables", "formulas", "charts", "issues")}, "extraction": x | {"formulas": x["formulas"][:40], "signals": x["signals"][:50], "ratings": x["ratings"][:50]}})
        return out

    def _data(self, ids: list[int]) -> list[dict]:
        if not ids:
            raise InvalidInput("Choose at least one upload")
        rows = self.db.all(f"SELECT * FROM uploads WHERE id IN({','.join('?' * len(ids))})", ids)
        if len(rows) != len(set(ids)):
            raise InvalidInput("An upload was not found")
        return [json.loads(r["extraction"]) for r in rows]

    def train(self, engine: str, ids: list[int], user: str) -> dict:
        if session_state("X.NS")["open"]:
            raise NotPermitted("Training runs only after market hours. The Indian market is open now.")
        data = self._data(ids)
        if engine == "technical":
            params, metrics = self._technical([s for x in data for s in x["signals"]])
        elif engine == "fundamental":
            params, metrics = self._fundamental([r for x in data for r in x["ratings"]], {k: v["value"] for x in data for k, v in x["assumptions"].items()})
        else:
            raise InvalidInput("The engine must be technical or fundamental")
        status = "challenger" if metrics["passes"] else "rejected"
        i = self.db.run("INSERT INTO models(engine,params,metrics,status,trained_by,trained_at,upload_ids) VALUES(?,?,?,?,?,?,?)", (engine, json.dumps(clean(params)), json.dumps(clean(metrics)), status, user, iso(utcnow()), json.dumps(ids)))
        self.db.audit(user, "training.train", model=i, engine=engine, uploads=ids, status=status)
        return {"id": i, "engine": engine, "status": status, "params": params, "metrics": metrics}

    def _technical(self, sig: list[dict], horizon: int = 10) -> tuple[dict, dict]:
        """Learn which votes predicted the next 10 sessions. Uploaded signals carry full weight. Other days of the same
        securities carry a quarter, which steadies the estimate. The analyst's own calls are graded, not assumed right."""
        by: dict[str, list[dict]] = {}
        for s in {(s["symbol"], s["date"]): s for s in sig}.values():
            by.setdefault(s["symbol"], []).append(s)
        names = list(ta_.DEFAULT_WEIGHTS)
        rows, skipped = [], []
        for sym, ss in by.items():
            try:
                px = self.fund.prices(sym, "10y")[0]
                v = ta_.votes(px, ta_.indicators(px))[names]
            except TerminalError as e:
                skipped.append(f"{sym}: {e.message}")
                continue
            fwd = px.AdjClose.shift(-horizon - 1) / px.AdjClose.shift(-1) - 1  # entered one session after the signal
            ok = v.notna().all(axis=1) & fwd.notna()
            pos = {px.index.searchsorted(pd.Timestamp(s["date"]), side="right") - 1: s["action"] for s in ss}
            lo, hi = min(pos), max(pos)
            for i in np.flatnonzero(ok.to_numpy()):
                if i in pos or (lo - 250 <= i <= hi and i % horizon == 0):
                    rows.append((px.index[i], v.iloc[i].to_numpy(), float(fwd.iloc[i] > 0), 1.0 if i in pos else 0.25, float(fwd.iloc[i]), pos.get(i)))
        n = sum(r[3] == 1 for r in rows)
        if n < MIN_TECH:
            raise InsufficientData(f"Technical training needs at least {MIN_TECH} dated signals with a known outcome and found {n}", skipped=skipped[:10])
        rows.sort(key=lambda r: r[0])
        D, X = np.array([r[0].to_datetime64() for r in rows]), np.array([r[1] for r in rows])
        y, w = np.array([r[2] for r in rows]), np.array([r[3] for r in rows])
        cw = (self.champion("technical") or {}).get("weights") or ta_.DEFAULT_WEIGHTS
        prior = np.array([cw[k] for k in names]) / sum(abs(x) for x in cw.values()) * 1.0
        dl, bl, dd = [], [], []
        q = np.quantile(D.astype("int64"), [0.5, 0.625, 0.75, 0.875, 1.0])
        for a, b in zip(q, q[1:], strict=False):  # expanding window with an embargo as long as the label
            tr = D.astype("int64") < a - np.timedelta64(int(horizon * 1.6) + 1, "D").astype("timedelta64[ns]").astype("int64") / _unit(D)
            te = (D.astype("int64") >= a) & (D.astype("int64") <= b)
            if tr.sum() < 30 or te.sum() < 5:
                continue
            beta = fit_votes(X[tr], y[tr], w[tr], prior)
            base = float(np.average(y[tr], weights=w[tr]))
            c0 = np.log(max(base, 0.02) / max(1 - base, 0.02))
            p_new, p_old = _sig(X[te] @ beta[1:] + beta[0]), _sig(X[te] @ prior + c0)
            dl += (logloss(p_old, y[te]) - logloss(p_new, y[te])).tolist()
            bl += (logloss(np.full(te.sum(), base), y[te]) - logloss(p_new, y[te])).tolist()
            dd += D[te].tolist()
        if len(dl) < 20:
            raise InsufficientData("The signals cover too short a period to test the model on unseen dates")
        g, lo = _block_gain(np.array(dl), np.array(dd))
        beta = fit_votes(X, y, w, prior)
        weights = {k: float(b) for k, b in zip(names, beta[1:], strict=True)}
        graded = [(r[5], r[4]) for r in rows if r[5]]
        hit = float(np.mean([(a * f) > 0 for a, f in graded])) if graded else None
        passes = lo > 0 and float(np.mean(bl)) > 0
        return {"weights": weights, "horizon": horizon}, {"passes": passes, "signals": n, "context_days": len(rows) - n, "test_points": len(dl), "log_loss_gain_vs_champion": g, "gain_lower_90": lo, "log_loss_gain_vs_base_rate": float(np.mean(bl)), "analyst_hit_rate": hit,
                "skipped": skipped, "before": {k: float(p) for k, p in zip(names, prior, strict=True)}, "verdict": "Beats the current model on unseen dates" if passes else "No reliable improvement on unseen dates, so the current model stays"}

    def _fundamental(self, ratings: list[dict], assume: dict[str, float]) -> tuple[dict, dict]:
        cur = self.champion("fundamental") or {}
        params: dict = {"pillar_weights": cur.get("pillar_weights"), "assumptions": {**(cur.get("assumptions") or {}), **assume}}
        w, t = params["assumptions"].get("wacc"), params["assumptions"].get("terminal_growth", 0.05)
        if w and w <= t + 0.01:
            raise InvalidInput("The uploaded discount rate must exceed terminal growth by more than one point")
        m: dict = {"assumptions_changed": assume, "passes": bool(assume), "ratings": 0}
        X, y, skipped, names = [], [], [], list(DEFAULT_PILLARS)
        for r in {r["symbol"]: r for r in ratings}.values():
            # Vendor statements are as of today. An old rating matched to them would leak the future.
            if r["date"] and (utcnow().date() - date.fromisoformat(r["date"])).days > 120:
                skipped.append(f"{r['symbol']}: rating is over 120 days old")
                continue
            try:
                p = self.fund.score(self.fund.core(r["symbol"]))["pillars"]
            except TerminalError as e:
                skipped.append(f"{r['symbol']}: {e.message}")
                continue
            if any(p[k] is None for k in names):
                skipped.append(f"{r['symbol']}: incomplete statements, or a financial company")
                continue
            X.append([p[k] for k in names]); y.append(r["score"])
        m |= {"ratings": len(y), "skipped": skipped}
        if len(y) >= MIN_FUND:
            Xa, ya = np.array(X), np.array(y)
            pw = cur.get("pillar_weights") or DEFAULT_PILLARS
            prior = np.array([pw[k] for k in names]) / sum(pw.values())

            def go(A, b):
                lam = 0.5 * np.sqrt(len(b)) * A.std()
                z, _ = nnls(np.vstack([A, lam * np.eye(len(names))]), np.r_[b, lam * prior])
                return z / z.sum() if z.sum() > 0 else prior
            e_new, e_old = [], []
            for i in range(len(ya)):
                k = np.arange(len(ya)) != i
                e_new.append((Xa[i] @ go(Xa[k], ya[k]) - ya[i]) ** 2)
                e_old.append((Xa[i] @ prior - ya[i]) ** 2)
            g = np.array(e_old) - np.array(e_new)
            bs = np.random.default_rng(0).choice(g, (2000, len(g))).mean(1)
            ok = float(np.quantile(bs, 0.05)) > 0
            m |= {"rmse_champion": float(np.sqrt(np.mean(e_old))), "rmse_challenger": float(np.sqrt(np.mean(e_new))), "weights_improve": ok}
            if ok:
                params["pillar_weights"] = dict(zip(names, go(Xa, ya).tolist(), strict=True))
                m["passes"] = True
        elif not assume:
            raise InsufficientData(f"Fundamental training needs {MIN_FUND} usable ratings or at least one valuation assumption, and found {len(y)} ratings", skipped=skipped[:10])
        m["verdict"] = "; ".join(filter(None, [f"{len(assume)} valuation assumptions from the workbook" if assume else None, "pillar weights match the firm's ratings better on held-out companies" if m.get("weights_improve") else "pillar weights unchanged"])).capitalize()
        return params, m

    def models(self) -> list[dict]:
        return [r | {"params": json.loads(r["params"]), "metrics": json.loads(r["metrics"]), "upload_ids": json.loads(r["upload_ids"] or "[]")} for r in self.db.all("SELECT * FROM models ORDER BY id DESC LIMIT 100")]

    def decide(self, model_id: int, approve: bool, user: str) -> dict:
        m = self.db.one("SELECT * FROM models WHERE id=?", (model_id,))
        if not m or m["status"] != "challenger":
            raise InvalidInput("Only a challenger can be approved or rejected")
        if approve and self.s.require_second_approver and m["trained_by"].lower() == user.lower():
            raise NotPermitted("The person who trained a model cannot approve it")
        with self.db.tx() as c:
            if approve:
                c.execute("UPDATE models SET status='retired' WHERE engine=? AND status='champion'", (m["engine"],))
            c.execute("UPDATE models SET status=?, approved_by=?, approved_at=? WHERE id=?", ("champion" if approve else "rejected", user, iso(utcnow()), model_id))
        self.db.audit(user, "training.approve" if approve else "training.reject", model=model_id)
        if approve:
            self.on_promote()
        return {"id": model_id, "status": "champion" if approve else "rejected"}

    def rollback(self, engine: str, user: str) -> dict:
        """Return to the previously approved model, or to the built-in defaults if there was none."""
        cur = self.db.one("SELECT * FROM models WHERE engine=? AND status='champion'", (engine,))
        if not cur:
            raise InvalidInput("The built-in default model is already in use")
        prev = self.db.one("SELECT id FROM models WHERE engine=? AND status='retired' AND id<? ORDER BY approved_at DESC LIMIT 1", (engine, cur["id"]))
        with self.db.tx() as c:
            c.execute("UPDATE models SET status='retired' WHERE id=?", (cur["id"],))
            if prev:
                c.execute("UPDATE models SET status='champion' WHERE id=?", (prev["id"],))
        self.db.audit(user, "training.rollback", engine=engine, from_model=cur["id"], to_model=prev and prev["id"])
        self.on_promote()
        return {"engine": engine, "champion": prev and prev["id"]}


def _unit(D: np.ndarray) -> int:
    """Nanoseconds per tick of this datetime64 array."""
    return int(np.timedelta64(1, np.datetime_data(D.dtype)[0]) / np.timedelta64(1, "ns"))


def _block_gain(g: np.ndarray, d: np.ndarray, n: int = 2000) -> tuple[float, float]:
    """Mean gain and its 5th percentile, resampling whole months because overlapping outcomes are correlated."""
    m = pd.Series(g).groupby(pd.to_datetime(d).to_period("M"))
    s, c = m.sum().to_numpy(), m.size().to_numpy()
    idx = np.random.default_rng(0).integers(0, len(s), (n, len(s)))
    return float(g.mean()), float(np.quantile(s[idx].sum(1) / c[idx].sum(1), 0.05))
