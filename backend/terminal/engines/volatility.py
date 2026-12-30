"""Volatility engine.

Produces (1) a forecast that includes news sentiment (EGARCH-X), (2) a normal forecast (EGARCH), and (3) expected
portfolio volatility. All forecasts are annualised decimals. Each is judged by a walk-forward backtest, and each is
logged so that it can later be compared with what really happened."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from scipy import stats

from .. import market_calendar as mc
from ..compact import COMPACT
from ..config import Settings
from ..db import Database
from ..util import InsufficientData, TerminalError, iso, utcnow
from . import egarchx as ex

if TYPE_CHECKING:
    from .fundamentals import FundamentalsEngine
    from .sentiment import SentimentEngine

log = logging.getLogger(__name__)
HORIZONS = {"1d": 1, "5d": 5, "21d": 21, "63d": 63}
TOL = 0.02  # the brief's +/-2, read as two volatility points
MIN_NEWS_SESSIONS = 60


def kupiec(breaches: int, n: int, p: float) -> float:
    """p-value that the breach rate equals p."""
    if n == 0:
        return float("nan")
    q = breaches / n
    ll = lambda a: (n - breaches) * np.log(max(1 - a, 1e-12)) + breaches * np.log(max(a, 1e-12))  # noqa: E731
    return float(stats.chi2.sf(max(0.0, 2 * (ll(q) - ll(p))), 1))


def qlike(f: np.ndarray, rv: np.ndarray) -> float:
    ratio = np.maximum(rv, 1e-6) ** 2 / np.maximum(f, 1e-6) ** 2
    return float(np.mean(ratio - np.log(ratio) - 1))


def _score(f: np.ndarray, rv: np.ndarray) -> dict:
    e = f - rv
    return {"rmse_pts": float(np.sqrt((e**2).mean()) * 100), "mae_pts": float(np.abs(e).mean() * 100), "bias_pts": float(e.mean() * 100),
            "within_2_pts": float((np.abs(e) <= TOL).mean()), "qlike": qlike(f, rv), "n": len(f)}


def walk_forward(r: np.ndarray, x: np.ndarray | None, h: int = 21, test: int = 252, refit: int = 63, step: int = 3) -> dict:
    """Refit on past data only, forecast h days, compare with the following h days."""
    n, lam = len(r), 0.94
    start = max(ex.MIN_OBS, n - test - h)
    if n - start < h + 40:
        raise InsufficientData("Not enough history for a walk-forward test")
    ew = np.empty(n + 1)
    ew[0] = r[:50].var()
    for t in range(n):
        ew[t + 1] = lam * ew[t] + (1 - lam) * r[t] ** 2
    A = np.sqrt(252) / 100
    f = f_full = None
    fc, naive, rw, rv, brk, exp_brk, m = [], [], [], [], 0, [], 0
    for t in range(start, n):
        if f is None or (t - start) % refit == 0:
            f = ex.fit(r[:t], None if x is None else x[:t], f)
            f_full = f.refilter(r, np.zeros((n, 0)) if x is None else x)
            thr = 2 * np.sqrt(f.nu / (f.nu - 2))
            tail = 2 * stats.t.sf(thr, f.nu)
        m += 1
        brk += abs(r[t] - f.params[0]) > 2 * np.exp(f_full.log_var[t] / 2)
        exp_brk.append(tail)
        if t + h <= n and (t - start) % step == 0:
            fc.append(np.sqrt(f_full.variance_path(h, at=t, n=1000).mean()) * A)
            naive.append(r[t - 21:t].std() * A)
            rw.append(np.sqrt(ew[t]) * A)
            rv.append(np.sqrt((r[t:t + h] ** 2).mean()) * A)
    fc, naive, rw, rv = map(np.array, (fc, naive, rw, rv))
    p = float(np.mean(exp_brk))
    return {"horizon_days": h, "model": _score(fc, rv), "trailing_21d": _score(naive, rv), "ewma": _score(rw, rv), "band_2sigma_coverage": 1 - brk / m, "band_2sigma_expected": 1 - p,
            "band_kupiec_p": kupiec(int(brk), m, p), "band_n": m, "_f": fc, "_rv": rv}


def har_features(px: pd.DataFrame, r: pd.Series, daily: pd.DataFrame) -> pd.DataFrame:
    """Log realised volatility over a day, week and month, plus range, leverage and news terms."""
    park = np.sqrt(np.log(px.High / px.Low) ** 2 / (4 * np.log(2)))
    lg = lambda s: np.log(s.clip(lower=1e-4))  # noqa: E731
    d = daily.reindex(px.index)
    return pd.DataFrame({"vol_1d": lg(park), "vol_5d": lg(np.sqrt((park**2).rolling(5).mean())), "vol_22d": lg(np.sqrt((park**2).rolling(22).mean())),
                         "vol_66d": lg(np.sqrt((r**2).rolling(66).mean())), "down_move_5d": r.clip(upper=0).rolling(5).sum(), "return_22d": r.rolling(22).sum(),
                         "relative_volume": np.log((px.Volume.rolling(5).mean() + 1) / (px.Volume.rolling(66).mean() + 1)),
                         "news_negativity_5d": d.neg.fillna(0).rolling(5).mean(), "news_count_5d": np.log1p(d.n.fillna(0).rolling(5).sum())}, index=px.index)


class VolatilityEngine:
    def __init__(self, db: Database, s: Settings, sentiment: SentimentEngine, fundamentals: FundamentalsEngine):
        self.db, self.s, self.sent, self.fund = db, s, sentiment, fundamentals

    @staticmethod
    def exogenous(daily: pd.DataFrame, idx: pd.DatetimeIndex) -> tuple[np.ndarray, int]:
        """Standardised negativity and attention. Zero, meaning normal, before news coverage starts."""
        d = daily.reindex(idx)
        cov = d.n.notna()
        n_cov = int(cov.sum())
        x = np.zeros((len(idx), 2))
        if n_cov:
            first = int(np.argmax(cov.to_numpy()))
            raw = np.column_stack([d.neg.fillna(0), np.log1p(d.n.fillna(0))])[first:]
            sd = raw.std(0)
            x[first:] = np.where(sd > 1e-9, (raw - raw.mean(0)) / np.where(sd > 1e-9, sd, 1), 0)
        return x, n_cov

    def _sentiment_link(self, daily: pd.DataFrame, sigma: pd.Series) -> dict:
        """EGARCH volatility of sentiment itself, and how it moves with the security's volatility."""
        if COMPACT:
            return {"status": "FULL_VERSION_ONLY"}
        import statsmodels.api as sm
        from arch import arch_model
        from statsmodels.tsa.stattools import grangercausalitytests
        s = daily.tone[daily.n > 0]
        s = s[s.index.isin(sigma.index)]
        if len(s) < 120 or s.std() < 1e-6:
            return {"status": "INSUFFICIENT_HISTORY", "sessions": len(s), "needed": 120}
        d = (s - s.mean()) / s.std()
        fit = arch_model(d, mean="AR", lags=1, vol="EGARCH", p=1, o=1, q=1, dist="t", rescale=False).fit(disp="off", show_warning=False)
        sv = fit.conditional_volatility.dropna().rename("sv")
        j = pd.concat([sv, sigma.rename("pv")], axis=1).dropna()
        ols = sm.OLS(np.log(j.pv), sm.add_constant(np.log(j.sv))).fit(cov_type="HAC", cov_kwds={"maxlags": 10})
        z = pd.concat([np.log(j.pv).diff(), np.log(j.sv).diff()], axis=1).dropna()
        g = grangercausalitytests(z, maxlag=[5])
        sp = stats.spearmanr(j.sv, j.pv)
        return {"status": "OK" if fit.convergence_flag == 0 else "NOT_CONVERGED", "sessions": len(j), "sentiment_vol_now": float(sv.iloc[-1]), "sentiment_vol_percentile": float((sv <= sv.iloc[-1]).mean()),
                "pearson": float(j.sv.corr(j.pv)), "spearman": float(sp.statistic), "elasticity": float(ols.params.iloc[1]), "elasticity_p_hac": float(ols.pvalues.iloc[1]),
                "granger_p_sentiment_leads": float(g[5][0]["ssr_ftest"][1]), "series": {"date": [str(i.date()) for i in j.index], "sentiment_vol": j.sv.tolist(), "price_vol": (j.pv).tolist()}}

    def _ml(self, px: pd.DataFrame, r: pd.Series, daily: pd.DataFrame, h: int = 21) -> dict:
        """HAR-style gradient boosting as an independent check on EGARCH, explained with SHAP."""
        from sklearn.ensemble import GradientBoostingRegressor
        from sklearn.model_selection import TimeSeriesSplit
        X = har_features(px, r, daily)
        fwd = np.sqrt((r**2).rolling(h).mean().shift(-h))
        ok = X.notna().all(axis=1)
        tr = ok & fwd.notna()
        Xa, y = X[tr], np.log(fwd[tr].clip(lower=1e-4))
        if len(Xa) < 500:
            raise InsufficientData("The machine learning check needs 500 labelled days")
        mk = lambda: GradientBoostingRegressor(n_estimators=120, max_depth=2, learning_rate=0.05, subsample=0.7, min_samples_leaf=25, random_state=0)  # noqa: E731
        A, P, V = np.sqrt(252), [], []
        for a, b in TimeSeriesSplit(n_splits=4, gap=h, test_size=min(100, len(Xa) // 6)).split(Xa):
            P.append(np.exp(mk().fit(Xa.iloc[a], y.iloc[a]).predict(Xa.iloc[b])) * A)
            V.append(np.exp(y.iloc[b].to_numpy()) * A)
        m = mk().fit(Xa, y)
        last = X[ok].iloc[[-1]]
        if COMPACT:
            from ..compact.trees import shap_values
            sv = shap_values(m, last.to_numpy(float)[0])
        else:
            import shap
            sv = np.asarray(shap.TreeExplainer(m).shap_values(last)).ravel()
        order = np.argsort(-np.abs(sv))
        return {"forecast": float(np.exp(m.predict(last)[0]) * A), "horizon_days": h, "oos": _score(np.concatenate(P), np.concatenate(V)),
                "drivers": [{"feature": X.columns[i], "value": float(last.iloc[0, i]), "effect_pct": float((np.exp(sv[i]) - 1) * 100)} for i in order]}

    def analyse(self, symbol: str, news: bool = True) -> dict:
        px, issues = self.fund.prices(symbol, "5y")
        r = np.log(px.AdjClose).diff().dropna()
        rp = r.to_numpy() * 100
        A = np.sqrt(self.s.trading_days) / 100
        base = ex.fit(rp)
        try:
            daily = self.sent.daily_series(symbol) if news else pd.DataFrame(columns=["tone", "n", "neg"], index=pd.DatetimeIndex([]))
        except TerminalError as e:
            daily = pd.DataFrame(columns=["tone", "n", "neg"], index=pd.DatetimeIndex([]))
            issues = [*issues, f"Sentiment unavailable: {e.message}"]
        x, cov = self.exogenous(daily, r.index)
        ann = lambda f, h: float(np.sqrt(f.variance_path(h).mean()) * A)  # noqa: E731
        bt = walk_forward(rp, None)
        sent: dict = {"status": "INSUFFICIENT_HISTORY", "news_sessions": cov, "needed": MIN_NEWS_SESSIONS}
        full = None
        if cov >= MIN_NEWS_SESSIONS:
            use = x[:, x.std(0) > 0]
            full = ex.fit(rp, use, base)
            lr, p = ex.lr_test(base, full)
            btx = walk_forward(rp, use)
            better = btx["model"]["qlike"] < bt["model"]["qlike"]
            sent = {"status": "SIGNIFICANT" if p < 0.05 and better else "NOT_SIGNIFICANT", "news_sessions": cov, "lr_stat": lr, "p_value": p, "improves_out_of_sample": better,
                    "delta": dict(zip([n for n, k in zip(("negativity", "attention"), x.std(0) > 0, strict=True) if k], full.params[5:].tolist(), strict=True)),
                    "backtest": {k: v for k, v in btx.items() if k[0] != "_"}}
        fc = {}
        for k, h in HORIZONS.items():
            b, f = ann(base, h), ann(full, h) if full else None
            fc[k] = {"days": h, "normal": b, "with_sentiment": f, "sentiment_effect_pts": (f - b) * 100 if f else None}
        preferred = "with_sentiment" if sent["status"] == "SIGNIFICANT" else "normal"
        m, best_ref = bt["model"], min(bt["trailing_21d"]["qlike"], bt["ewma"]["qlike"])
        checks = {"converged": base.converged, "bands_calibrated": bt["band_kupiec_p"] > 0.01, "beats_simple_models": m["qlike"] <= best_ref * 1.02}
        try:
            ml = self._ml(px, r, daily)
        except TerminalError as e:
            ml = {"error": e.message}
        sig = pd.Series(base.sigma[:-1] * A, index=r.index)
        try:
            link = self._sentiment_link(daily, sig)
        except (ValueError, np.linalg.LinAlgError) as e:
            link = {"status": "FAILED", "error": str(e)[:200]}
        origin = px.index[-1].date()
        realised = {f"{k}d": float(r.tail(k).std() * np.sqrt(self.s.trading_days)) for k in (21, 63, 252)}
        out = {"symbol": symbol, "as_of": origin.isoformat(), "observations": len(rp), "data_issues": issues, "forecasts": fc, "preferred": preferred,
               "params": dict(zip(("mu", "omega", "alpha", "gamma", "beta"), base.params[:5].tolist(), strict=True)) | {"nu": base.nu}, "validation": {"status": "VALIDATED" if all(checks.values()) else "CAUTION", "checks": checks,
               "tolerance_pts": TOL * 100, **{k: v for k, v in bt.items() if k[0] != "_"}, "chart": {"forecast": bt["_f"].tolist(), "realised": bt["_rv"].tolist()}}, "sentiment_model": sent, "sentiment_link": link, "ml_check": ml,
               "realised": realised, "fundamental": self.fund.volatility_inputs(symbol), "percentile_1y": float((sig.tail(252) <= sig.iloc[-1]).mean()),
               "series": {"date": [str(i.date()) for i in sig.index[-504:]], "sigma": sig.iloc[-504:].tolist()}, "simulated": self.fund.p.simulated}
        self._log(symbol, origin, fc)
        return out

    def _log(self, symbol: str, origin, fc: dict) -> None:
        for v in fc.values():
            for kind in ("normal", "with_sentiment"):
                if v[kind] is not None:
                    self.db.run("INSERT OR IGNORE INTO forecasts(symbol,kind,origin_date,horizon,forecast,model,simulated,created_at) VALUES(?,?,?,?,?,?,?,?)",
                                (symbol, kind, origin.isoformat(), v["days"], v[kind], "egarch-t" if kind == "normal" else "egarch-x-t", int(self.fund.p.simulated), iso(utcnow())))

    def resolve_forecasts(self, limit: int = 500) -> int:
        """Fill in what really happened for forecasts whose horizon has passed."""
        n = 0
        sim = int(self.fund.p.simulated)
        for s in self.db.all("SELECT DISTINCT symbol FROM forecasts WHERE realised IS NULL AND simulated=? LIMIT ?", (sim, limit)):
            sym = s["symbol"]
            try:
                r = np.log(self.fund.prices(sym, "2y")[0].AdjClose).diff().dropna()
            except TerminalError:
                continue
            for f in self.db.all("SELECT * FROM forecasts WHERE symbol=? AND realised IS NULL AND simulated=?", (sym, sim)):
                fut = r[r.index > pd.Timestamp(f["origin_date"])].head(f["horizon"])
                if len(fut) == f["horizon"]:
                    self.db.run("UPDATE forecasts SET realised=?, resolved_at=? WHERE id=?", (float(np.sqrt((fut**2).mean() * self.s.trading_days)), iso(utcnow()), f["id"]))
                    n += 1
        return n

    def scorecard(self, symbol: str | None = None) -> dict:
        """Live track record. A one-day realised value is a single squared return, so judge 5 days and longer."""
        rows = self.db.all("SELECT * FROM forecasts WHERE simulated=?" + (" AND symbol=?" if symbol else ""), (int(self.fund.p.simulated), *([symbol] if symbol else [])))
        out = []
        for kind in ("normal", "with_sentiment"):
            for h in HORIZONS.values():
                g = [r for r in rows if r["kind"] == kind and r["horizon"] == h]
                done = [r for r in g if r["realised"] is not None]
                out.append({"kind": kind, "horizon": h, "logged": len(g), "resolved": len(done),
                            **(_score(np.array([r["forecast"] for r in done]), np.array([r["realised"] for r in done])) if done else {})})
        return {"rows": out, "tolerance_pts": TOL * 100}

    def stale(self, res: dict) -> bool:
        return res["as_of"] < mc.last_completed_session(res["symbol"]).isoformat()


