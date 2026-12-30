"""Fundamentals engine, advanced mode: MPT, Sharpe, VaR and portfolio construction.

Covariance uses Ledoit-Wolf correlations with each asset's volatility replaced by the volatility engine's forecast.
Expected returns are CAPM equilibrium returns: average past returns are far too noisy to optimise on."""
from __future__ import annotations

import logging
import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd
from scipy import stats

from ..compact import COMPACT, optimise
from ..config import Settings
from ..util import InsufficientData, InvalidInput, TerminalError
from .volatility import kupiec

log = logging.getLogger(__name__)


def var_table(r: np.ndarray, w_vol: float) -> dict:
    """One-day losses as positive fractions. `forecast` rescales history to the forecast volatility."""
    out = {}
    scaled = r / r.std() * w_vol / np.sqrt(252) if r.std() > 0 else r
    s, k = stats.skew(r), stats.kurtosis(r)
    for c in (0.95, 0.99):
        q, z = np.quantile(r, 1 - c), stats.norm.ppf(1 - c)
        zc = z + (z**2 - 1) * s / 6 + (z**3 - 3 * z) * k / 24 - (2 * z**3 - 5 * z) * s**2 / 36
        qs = np.quantile(scaled, 1 - c)
        out[f"{c:.0%}"] = {"historical": float(-q), "parametric": float(-(r.mean() + z * r.std())), "cornish_fisher": float(-(r.mean() + zc * r.std())), "forecast": float(-qs),
                           "expected_shortfall": float(-r[r <= q].mean()), "expected_shortfall_forecast": float(-scaled[scaled <= qs].mean())}
    return out


def var_backtest(r: np.ndarray, c: float = 0.95, win: int = 250) -> dict | None:
    if len(r) < win + 100:
        return None
    v = pd.Series(r).rolling(win).quantile(1 - c).shift().to_numpy()
    ok = ~np.isnan(v)
    b, n = int((r[ok] < v[ok]).sum()), int(ok.sum())
    return {"breaches": b, "days": n, "expected": (1 - c) * n, "kupiec_p": kupiec(b, n, 1 - c)}


class PortfolioEngine:
    def __init__(self, s: Settings, prices: Callable, vol: Callable[[str], dict], to_base: Callable[[str], float] = lambda s: 1.0):
        self.s, self.prices, self.vol, self.fx = s, prices, vol, to_base

    def _panel(self, symbols: list[str], period: str = "3y") -> pd.DataFrame:
        """Aligned total-return prices. Pairs of exchanges are joined on common dates only."""
        px = pd.concat({s: self.prices(s, period)[0].AdjClose for s in symbols}, axis=1, join="inner").dropna()
        if len(px) < 252:
            raise InsufficientData(f"Only {len(px)} common trading days across these securities, and 252 are needed")
        return px

    def _cov(self, rets: pd.DataFrame, vols: dict[str, float]) -> pd.DataFrame:
        if COMPACT:
            S, psd = optimise.covariance(rets, self.s.trading_days), optimise.psd
        else:
            from pypfopt import risk_models
            S, psd = risk_models.CovarianceShrinkage(rets, returns_data=True, frequency=self.s.trading_days).ledoit_wolf(), risk_models.fix_nonpositive_semidefinite
        sd = np.sqrt(np.diag(S))
        v = np.array([vols.get(c) or sd[i] for i, c in enumerate(rets.columns)])
        return psd(pd.DataFrame(S.to_numpy() / np.outer(sd, sd) * np.outer(v, v), rets.columns, rets.columns))

    def _weights(self, mu: pd.Series, S: pd.DataFrame, rets: pd.DataFrame, cap: float, riskfolio: bool = True) -> dict[str, dict | str]:
        if COMPACT:
            return self._weights_compact(mu, S, rets, cap, riskfolio)
        from pypfopt import EfficientFrontier
        out: dict = {}

        def ef(name, go):
            try:
                e = EfficientFrontier(mu, S, weight_bounds=(0, cap))
                go(e)
                out[name] = dict(e.clean_weights())
            except Exception as x:  # infeasible or not solved: report it and never fall back to other weights
                out[name] = f"Not solved: {str(x)[:140]}"
        ef("max_sharpe", lambda e: e.max_sharpe(risk_free_rate=self.s.risk_free_rate))
        ef("min_volatility", lambda e: e.min_volatility())
        if riskfolio:
            import riskfolio as rp

            def rf(name, go):
                try:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore")
                        w = go()
                    if w is None:
                        raise ValueError("the solver returned nothing")
                    v = w["weights"]
                    out[name] = {k: float(max(x, 0)) for k, x in (v / v.sum()).items()}
                except Exception as x:
                    out[name] = f"Not solved: {str(x)[:140]}"

            def port():
                p = rp.Portfolio(returns=rets)
                p.assets_stats(method_mu="hist", method_cov="ledoit")
                p.cov = S / self.s.trading_days
                p.mu = pd.DataFrame([mu.to_numpy() / self.s.trading_days], columns=S.columns)
                p.upperlng = cap
                return p
            rf("risk_parity", lambda: port().rp_optimization(model="Classic", rm="MV", hist=True))
            rf("min_cvar", lambda: port().optimization(model="Classic", rm="CVaR", obj="MinRisk", hist=True))
            if len(rets.columns) >= 3:
                rf("hierarchical_risk_parity", lambda: rp.HCPortfolio(returns=rets).optimization(model="HRP", codependence="pearson", rm="MV", linkage="ward", leaf_order=True))
        out["equal_weight"] = {c: 1 / len(rets.columns) for c in rets.columns}
        return out

    def _weights_compact(self, mu: pd.Series, S: pd.DataFrame, rets: pd.DataFrame, cap: float, more: bool) -> dict[str, dict | str]:
        jobs = {"max_sharpe": lambda: optimise.max_sharpe(mu, S, cap, self.s.risk_free_rate), "min_volatility": lambda: optimise.min_volatility(S, cap)}
        if more:
            jobs |= {"risk_parity": lambda: optimise.risk_parity(S), "min_cvar": lambda: optimise.min_cvar(rets, cap)}
            if len(rets.columns) >= 3:
                jobs["hierarchical_risk_parity"] = lambda: optimise.hierarchical_risk_parity(rets)
        out: dict = {}
        for name, go in jobs.items():
            try:
                out[name] = go()
            except (ValueError, np.linalg.LinAlgError) as x:
                out[name] = f"Not solved: {str(x)[:140]}"
        return out | {"equal_weight": {c: 1 / len(rets.columns) for c in rets.columns}}

    def _walk_forward(self, rets: pd.DataFrame, betas_mkt: pd.Series, cap: float) -> dict:
        """Refit every 21 days on the previous 252 and hold. This is the honest comparison between methods."""
        acc: dict[str, list[pd.Series]] = {}
        prev: dict[str, pd.Series] = {}
        c = self.s.round_trip_cost_bps / 2 / 1e4
        for t in range(252, len(rets) - 5, 21):
            tr, te = rets.iloc[t - 252:t], rets.iloc[t:t + 21]
            b = tr.apply(lambda x, tr=tr: np.cov(x, betas_mkt.reindex(tr.index))[0, 1] / betas_mkt.reindex(tr.index).var())
            for k, w in self._weights(self.s.risk_free_rate + b * self.s.equity_risk_premium, self._cov(tr, {}), tr, cap, riskfolio=False).items():
                if isinstance(w, str):
                    continue
                w = pd.Series(w).reindex(rets.columns).fillna(0)
                g = (te * w).sum(axis=1)
                g.iloc[0] -= (w - prev.get(k, w * 0)).abs().sum() * c
                prev[k] = w
                acc.setdefault(k, []).append(g)
        out = {}
        for k, v in acc.items():
            s = pd.concat(v)
            eq = (1 + s).cumprod()
            out[k] = {"annual_return": float(eq.iloc[-1] ** (252 / len(s)) - 1), "volatility": float(s.std() * np.sqrt(252)), "sharpe": float((s.mean() * 252 - self.s.risk_free_rate) / (s.std() * np.sqrt(252))),
                      "max_drawdown": float((eq / eq.cummax() - 1).min()), "days": len(s)}
        return out

    def _metrics(self, r: pd.Series, bench: pd.Series) -> dict:
        if COMPACT:
            return optimise.metrics(r, bench, self.s.risk_free_rate)
        import quantstats as qs
        rf = self.s.risk_free_rate
        st = qs.stats
        g = st.greeks(r, bench, periods=252)
        f = lambda x: float(x) if np.isfinite(x) else None  # noqa: E731
        return {"cagr": f((1 + r).prod() ** (252 / len(r)) - 1), "volatility": f(st.volatility(r, periods=252)), "sharpe": f(st.sharpe(r, rf=rf, periods=252)), "sortino": f(st.sortino(r, rf=rf, periods=252)),
                "max_drawdown": f(st.max_drawdown(r)), "calmar": f(st.calmar(r)), "beta": f(g["beta"]), "alpha": f(g["alpha"]), "information_ratio": f((r - bench).mean() / (r - bench).std() * np.sqrt(252)),
                "tracking_error": f((r - bench).std() * np.sqrt(252)), "win_rate": f((r > 0).mean())}

    def analyse(self, symbols: list[str], capital: float, basis: str = "preferred", max_weight: float = 0.4, current: dict[str, float] | None = None) -> dict:
        symbols = list(dict.fromkeys(symbols))
        if not 2 <= len(symbols) <= 25:
            raise InvalidInput("Choose between 2 and 25 securities")
        if basis not in ("preferred", "normal", "with_sentiment"):
            raise InvalidInput("Unknown volatility basis")
        if max_weight * len(symbols) < 1:
            raise InvalidInput(f"With {len(symbols)} securities the weight cap must be at least {1 / len(symbols):.0%}")
        px = self._panel(symbols)
        bench = self.prices(self.s.benchmark, "3y")[0].AdjClose.pct_change().dropna()
        rets = px.pct_change().dropna()
        rets = rets[rets.index.isin(bench.index)]
        bench = bench.reindex(rets.index)
        vols, used, warn = {}, {}, []
        for s in symbols:
            try:
                v = self.vol(s)
                k = v["preferred"] if basis == "preferred" else basis
                f = v["forecasts"]["21d"]
                if f[k] is None:
                    k = "normal"
                    warn.append(f"{s}: no sentiment forecast yet, so the normal forecast was used")
                vols[s], used[s] = f[k], {"basis": k, "normal": f["normal"], "with_sentiment": f["with_sentiment"], "validation": v["validation"]["status"]}
            except TerminalError as e:
                warn.append(f"{s}: no volatility forecast ({e.message}), so historical volatility was used")
                used[s] = {"basis": "historical"}
        S = self._cov(rets, vols)
        beta = rets.apply(lambda x: np.cov(x, bench)[0, 1] / bench.var())
        mu = self.s.risk_free_rate + beta * self.s.equity_risk_premium
        W = self._weights(mu, S, rets, max_weight)
        if current:
            tot = sum(current.values())
            if tot > 0:
                W["current_holdings"] = {s: current.get(s, 0) / tot for s in symbols}
        last = px.iloc[-1]
        rate = {x: self.fx(x) for x in symbols}
        last = {x: float(last[x]) * rate[x] for x in symbols}
        if any(r != 1 for r in rate.values()):
            warn.append("Foreign securities are sized in rupees at today's rate. Their volatility leaves out currency moves")
        plans = {}
        for k, w in W.items():
            if isinstance(w, str):
                plans[k] = {"error": w}
                continue
            ws = pd.Series(w).reindex(rets.columns).fillna(0)
            vol = float(np.sqrt(ws @ S @ ws))
            pr = (rets * ws).sum(axis=1)
            cont = (S @ ws) * ws / vol**2 if vol > 0 else ws * 0
            sh = {s: int(capital * ws[s] // last[s]) for s in symbols}
            plans[k] = {"weights": ws.to_dict(), "risk_contribution": cont.to_dict(), "shares": sh, "cash_left": float(capital - sum(sh[s] * last[s] for s in symbols)), "expected_return": float(mu @ ws), "forecast_volatility": vol,
                        "sharpe": float((mu @ ws - self.s.risk_free_rate) / vol), "var_1d": var_table(pr.to_numpy(), vol), "var_backtest": var_backtest(pr.to_numpy()), "history": self._metrics(pr, bench),
                        "above_cap": [s for s in symbols if ws[s] > max_weight + 0.005]}
        return {"as_of": str(px.index[-1].date()), "symbols": symbols, "capital": capital, "days": len(rets), "benchmark": self.s.benchmark, "volatility_used": used, "plans": plans, "frontier": self._frontier(mu, S, max_weight),
                "walk_forward": self._walk_forward(rets, bench, max_weight), "correlation": rets.corr().round(3).to_dict(), "assets": {s: {"expected_return": float(mu[s]), "volatility": float(np.sqrt(S.loc[s, s])), "beta": float(beta[s])} for s in symbols},
                "assumptions": {"risk_free_rate": self.s.risk_free_rate, "equity_risk_premium": self.s.equity_risk_premium, "expected_returns": "CAPM"}, "warnings": warn}

    def _frontier(self, mu: pd.Series, S: pd.DataFrame, cap: float) -> list[dict]:
        if COMPACT:
            try:
                return optimise.frontier(mu, S, cap)
            except ValueError as x:
                log.info("frontier not solved: %s", x)
                return []
        from pypfopt import EfficientFrontier
        try:
            e = EfficientFrontier(mu, S, weight_bounds=(0, cap))
            e.min_volatility()
            lo = e.portfolio_performance()[0]
            hi = float(np.dot(np.sort(mu)[::-1], [max(0.0, min(cap, 1 - cap * i)) for i in range(len(mu))]))
        except Exception as x:
            log.info("frontier not solved: %s", x)
            return []
        pts = []
        for t in np.linspace(lo, hi - 1e-6, 20):
            try:  # the solver can give up at the very top, where only one portfolio is feasible; keep the rest
                e = EfficientFrontier(mu, S, weight_bounds=(0, cap))
                e.efficient_return(float(t))
                a, v, _ = e.portfolio_performance(risk_free_rate=self.s.risk_free_rate)
                pts.append({"return": float(a), "volatility": float(v)})
            except Exception as x:
                log.info("frontier point %.4f not solved: %s", t, x)
        return pts

    def expected_volatility(self, holdings: dict[str, float], add: dict[str, float] | None = None) -> dict:
        """Annual volatility of signed market values (cash counts as zero risk), before and after a trade."""
        after = dict(holdings)
        for k, v in (add or {}).items():
            after[k] = after.get(k, 0) + v
        syms = [s for s in after if after[s] or holdings.get(s)]
        if not syms:
            raise InsufficientData("The portfolio is empty")
        px = self._panel(syms)
        rets = px.pct_change().dropna()
        vols = {}
        for s in syms:
            try:
                v = self.vol(s)
                vols[s] = v["forecasts"]["21d"][v["preferred"]]
            except TerminalError:
                pass
        S = self._cov(rets, vols) if len(syms) > 1 else pd.DataFrame([[(vols.get(syms[0]) or float(rets.iloc[:, 0].std() * np.sqrt(252))) ** 2]], syms, syms)
        f = lambda h: float(np.sqrt(x @ S.to_numpy() @ x)) if (x := np.array([h.get(s, 0.0) for s in syms])).any() else 0.0  # noqa: E731
        return {"money_volatility_before": f(holdings), "money_volatility_after": f(after)}

    def tearsheet(self, symbols: list[str], weights: dict[str, float]) -> str:
        """QuantStats HTML report."""
        if COMPACT:
            raise InvalidInput("The QuantStats report needs the full server version")
        import tempfile
        from pathlib import Path

        import matplotlib
        matplotlib.use("Agg")
        import quantstats as qs
        rets = self._panel(symbols).pct_change().dropna()
        bench = self.prices(self.s.benchmark, "3y")[0].AdjClose.pct_change().dropna()
        pr = (rets * pd.Series(weights).reindex(rets.columns).fillna(0)).sum(axis=1)
        pr, bench = pr.align(bench, join="inner")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.html"
            qs.reports.html(pr.rename("Portfolio"), bench.rename("Benchmark"), rf=self.s.risk_free_rate, output=str(p), title="Backbencher portfolio report", periods_per_year=252)
            return p.read_text(encoding="utf-8")
