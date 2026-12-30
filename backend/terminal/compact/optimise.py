"""Portfolio optimisers on SciPy, in place of PyPortfolioOpt, Riskfolio-Lib and CVXPY.

Every problem here is convex, so a converged answer is the only answer. Anything that does not converge raises."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.cluster import hierarchy as hc
from scipy.optimize import linprog, minimize
from scipy.spatial.distance import squareform


def covariance(rets: pd.DataFrame, days: int) -> pd.DataFrame:
    """Ledoit-Wolf shrinkage towards constant variance, annualised."""
    from sklearn.covariance import ledoit_wolf
    x = np.nan_to_num(rets.to_numpy())
    return psd(pd.DataFrame(ledoit_wolf(x)[0] * days, rets.columns, rets.columns))


def psd(S: pd.DataFrame) -> pd.DataFrame:
    m = S.to_numpy()
    try:
        np.linalg.cholesky(m + 1e-16 * np.eye(len(m)))
        return S
    except np.linalg.LinAlgError:
        q, v = np.linalg.eigh(m)
        return pd.DataFrame(v @ np.diag(np.where(q > 0, q, 0)) @ v.T, S.index, S.columns)


def _qp(S: np.ndarray, x0: np.ndarray, cons: list[dict], bounds) -> np.ndarray:
    scale = 1 / max(float(x0 @ S @ x0), 1e-12)
    o = minimize(lambda w: scale * w @ S @ w / 2, x0, jac=lambda w: scale * S @ w, method="SLSQP", bounds=bounds, constraints=cons, options={"maxiter": 1000, "ftol": 1e-13})
    if not o.success:
        raise ValueError(o.message)
    return o.x


def _eq(a: np.ndarray, b: float) -> dict:
    return {"type": "eq", "fun": lambda w: a @ w - b, "jac": lambda w: a}


def _clean(w: np.ndarray, names) -> dict[str, float]:
    w = np.where(np.abs(w) < 1e-4, 0, w)
    return dict(zip(names, np.round(w, 5).tolist(), strict=True))


def _fill(order: np.ndarray, cap: float) -> np.ndarray:
    """Give each security in turn as much as the cap allows."""
    w, left = np.zeros(len(order)), 1.0
    for i in order:
        w[i] = min(cap, left)
        left -= w[i]
    return w


def min_volatility(S: pd.DataFrame, cap: float) -> dict[str, float]:
    n = len(S)
    return _clean(_qp(S.to_numpy(), np.full(n, 1 / n), [_eq(np.ones(n), 1)], [(0, cap)] * n), S.columns)


def max_sharpe(mu: pd.Series, S: pd.DataFrame, cap: float, rf: float) -> dict[str, float]:
    n, ex = len(S), mu.to_numpy() - rf
    if ex.max() <= 0:
        raise ValueError("at least one of the assets must have an expected return exceeding the risk-free rate")
    # y = w / (excess return), which turns the ratio into a quadratic programme
    w0 = _fill(np.argsort(-ex), cap)
    if w0 @ ex <= 0:
        raise ValueError("no portfolio within the weight cap beats the risk-free rate")
    G = cap * np.ones((n, n)) - np.eye(n)
    y = _qp(S.to_numpy(), w0 / (w0 @ ex), [_eq(ex, 1), {"type": "ineq", "fun": lambda y: G @ y, "jac": lambda y: G}], [(0, None)] * n)
    return _clean(y / y.sum(), S.columns)


def frontier(mu: pd.Series, S: pd.DataFrame, cap: float, points: int = 20) -> list[dict]:
    m, C, n = mu.to_numpy(), S.to_numpy(), len(S)
    low = np.array(list(min_volatility(S, cap).values()))
    top = _fill(np.argsort(-m), cap)
    lo, hi, out = float(low @ m), float(top @ m), []
    for t in np.linspace(lo, hi - 1e-6, points):
        a = (t - lo) / (hi - lo) if hi > lo else 0
        try:
            w = _qp(C, (1 - a) * low + a * top, [_eq(np.ones(n), 1), {"type": "ineq", "fun": lambda w, t=t: m @ w - t, "jac": lambda w: m}], [(0, cap)] * n)
        except ValueError:
            continue
        out.append({"return": float(m @ w), "volatility": float(np.sqrt(w @ C @ w))})
    return out


def risk_parity(S: pd.DataFrame) -> dict[str, float]:
    """Equal contributions to variance: the minimum of x'Sx/2 - sum(log x)/n, by Newton's method."""
    C, n = S.to_numpy() / np.diag(S).mean(), len(S)
    x = 1 / np.sqrt(np.diag(C)) / np.sqrt(n)
    f = lambda v: v @ C @ v / 2 - np.log(v).sum() / n  # noqa: E731
    for _ in range(200):
        g = C @ x - 1 / (n * x)
        if np.abs(g * x).max() < 1e-12:
            w = x / x.sum()
            return dict(zip(S.columns, w.tolist(), strict=True))
        d, a = np.linalg.solve(C + np.diag(1 / (n * x**2)), -g), 1.0
        while a > 1e-10 and ((x + a * d <= 0).any() or f(x + a * d) > f(x) + 1e-4 * a * (g @ d) + 1e-15):
            a /= 2
        x = x + a * d
    raise ValueError("risk parity did not converge")


def min_cvar(rets: pd.DataFrame, cap: float, alpha: float = 0.05) -> dict[str, float]:
    """Rockafellar-Uryasev linear programme over the historical days."""
    R = rets.to_numpy()
    T, n = R.shape
    o = linprog(np.r_[np.zeros(n), 1, np.full(T, 1 / (alpha * T))], A_ub=np.hstack([-R, -np.ones((T, 1)), -np.eye(T)]), b_ub=np.zeros(T),
                A_eq=[np.r_[np.ones(n), np.zeros(T + 1)]], b_eq=[1], bounds=[(0, cap)] * n + [(None, None)] + [(0, None)] * T, method="highs")
    if not o.success:
        raise ValueError(o.message)
    return dict(zip(rets.columns, np.maximum(o.x[:n], 0).tolist(), strict=True))


def hierarchical_risk_parity(rets: pd.DataFrame) -> dict[str, float]:
    C, rho = rets.cov().to_numpy(), rets.corr().to_numpy()
    dist = np.sqrt(np.clip((1 - rho) / 2, 0, 1))
    np.fill_diagonal(dist, 0)
    order = hc.leaves_list(hc.linkage(squareform(dist, checks=False), "ward", optimal_ordering=True))
    w, todo = np.ones(len(C)), [list(order)]

    def var(ix: list[int]) -> float:
        c = C[np.ix_(ix, ix)]
        v = 1 / np.diag(c)
        v /= v.sum()
        return float(v @ c @ v)
    while todo:
        c = todo.pop()
        if len(c) < 2:
            continue
        a, b = c[:len(c) // 2], c[len(c) // 2:]
        va, vb = var(a), var(b)
        w[a] *= vb / (va + vb)
        w[b] *= va / (va + vb)
        todo += [a, b]
    return dict(zip(rets.columns, (w / w.sum()).tolist(), strict=True))


def metrics(r: pd.Series, bench: pd.Series, rf: float, periods: int = 252) -> dict:
    """Same definitions as QuantStats."""
    f = lambda x: float(x) if np.isfinite(x) else None  # noqa: E731
    year = np.sqrt(periods)
    ex = r - ((1 + rf) ** (1 / periods) - 1)
    down = np.sqrt((ex[ex < 0] ** 2).sum() / len(ex))
    eq = (1 + r).cumprod()
    peak = np.maximum(eq.cummax(), 1.0)
    dd = float((eq / peak - 1).min())
    cagr = float((1 + r).prod() ** (periods / len(r)) - 1)
    beta = float(np.cov(r, bench)[0, 1] / np.var(bench, ddof=1))
    act = r - bench
    return {"cagr": f(cagr), "volatility": f(r.std() * year), "sharpe": f(ex.mean() / ex.std() * year), "sortino": f(ex.mean() / down * year), "max_drawdown": f(dd),
            "calmar": f(cagr / abs(dd)) if dd else None, "beta": f(beta), "alpha": f((r.mean() - beta * bench.mean()) * periods), "information_ratio": f(act.mean() / act.std() * year),
            "tracking_error": f(act.std() * year), "win_rate": f((r > 0).mean())}
