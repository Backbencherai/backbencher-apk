"""EGARCH(1,1) with Student-t innovations and optional exogenous drivers of log variance.

    r_t       = mu + sigma_t z_t
    ln s2_t+1 = omega + beta ln s2_t + alpha (|z_t| - E|z|) + gamma z_t + delta' x_t

The `arch` package has no exogenous regressors in the variance equation, so the likelihood is implemented here.
With delta = 0 it is the same model as arch's EGARCH(1,1,1), and the tests check the two against each other.
x_t is known at the close of day t and only moves the variance of day t+1, so there is no look-ahead."""
from __future__ import annotations

from dataclasses import dataclass
from math import lgamma, log, pi

import numpy as np
from scipy import stats
from scipy.optimize import minimize

from ..compact import COMPACT
from ..util import InsufficientData

MIN_OBS = 500


if COMPACT:
    from ..compact.egarch import filter_ as _filter
    from ..compact.egarch import simulate as _simulate
else:
    from numba import njit

    @njit(cache=True)
    def _filter(p, r, x, lv0, eabs, lv):
        mu, om, al, ga, be = p[0], p[1], p[2], p[3], p[4]
        lv[0] = lv0
        k = x.shape[1]
        for t in range(len(r)):
            z = (r[t] - mu) * np.exp(-0.5 * lv[t])
            v = om + be * lv[t] + al * (abs(z) - eabs) + ga * z
            for j in range(k):
                v += p[5 + j] * x[t, j]
            lv[t + 1] = min(max(v, -20.0), 20.0)

    @njit(cache=True)
    def _simulate(p, lv1, xT, rho, eabs, z):
        n, h = z.shape
        mean = np.zeros(h)
        k = len(xT)
        for i in range(n):
            lv = lv1
            for s in range(h):
                mean[s] += np.exp(lv)
                v = p[1] + p[4] * lv + p[2] * (abs(z[i, s]) - eabs) + p[3] * z[i, s]
                for j in range(k):  # news intensity decays back to normal while we look ahead
                    v += p[5 + j] * xT[j] * rho[j] ** (s + 1)
                lv = min(max(v, -20.0), 20.0)
        return mean / n


def _eabs(nu: float) -> float:
    return float(np.exp(lgamma((nu + 1) / 2) - lgamma(nu / 2)) * 2 * np.sqrt(nu - 2) / (np.sqrt(pi) * (nu - 1)))


@dataclass
class Fit:
    params: np.ndarray  # mu, omega, alpha, gamma, beta, delta...
    nu: float
    loglik: float
    log_var: np.ndarray  # length n+1; the last element is the one-step-ahead forecast
    x: np.ndarray
    rho: np.ndarray
    lv0: float
    converged: bool

    @property
    def sigma(self) -> np.ndarray:
        return np.exp(self.log_var / 2)

    def refilter(self, r: np.ndarray, x: np.ndarray) -> Fit:
        """Apply fixed parameters to longer data, for out-of-sample evaluation."""
        lv = np.empty(len(r) + 1)
        _filter(self.params, r, x, self.lv0, _eabs(self.nu), lv)
        return Fit(self.params, self.nu, np.nan, lv, x, self.rho, self.lv0, self.converged)

    def variance_path(self, h: int, at: int | None = None, n: int = 4000, seed: int = 7) -> np.ndarray:
        """Expected variance for the next 1..h days, by simulation because EGARCH is not linear in variance."""
        at = len(self.log_var) - 1 if at is None else at
        half = np.random.default_rng(seed).standard_t(self.nu, (n // 2, h)) * np.sqrt((self.nu - 2) / self.nu)
        xT = self.x[at - 1] if self.x.shape[1] else np.zeros(0)
        return _simulate(self.params, self.log_var[at], xT, self.rho, _eabs(self.nu), np.vstack([half, -half]))


def fit(r_pct: np.ndarray, x: np.ndarray | None = None, start: Fit | None = None) -> Fit:
    r = np.ascontiguousarray(r_pct, dtype=float)
    n = len(r)
    if n < MIN_OBS:
        raise InsufficientData(f"EGARCH needs at least {MIN_OBS} daily returns and has {n}")
    x = np.zeros((n, 0)) if x is None else np.ascontiguousarray(x, dtype=float)
    k = x.shape[1]
    w = 0.94 ** np.arange(min(75, n))
    lv0 = log(float((w * (r[: len(w)] - r.mean()) ** 2).sum() / w.sum()))
    lv = np.empty(n + 1)

    def nll(q):
        nu = q[-1]
        _filter(q[:-1], r, x, lv0, _eabs(nu), lv)
        e2 = (r - q[0]) ** 2 * np.exp(-lv[:n])
        ll = n * (lgamma((nu + 1) / 2) - lgamma(nu / 2) - 0.5 * log(pi * (nu - 2))) - 0.5 * lv[:n].sum() - (nu + 1) / 2 * np.log1p(e2 / (nu - 2)).sum()
        return -ll / n if np.isfinite(ll) else 1e6

    lvbar = log(r.var())
    starts = [np.r_[r.mean(), lvbar * (1 - b), a, -0.05, b, np.zeros(k), 7.0] for b, a in ((0.97, 0.12), (0.9, 0.2), (0.7, 0.2))]
    if start is not None:
        old = start.params
        starts.insert(0, np.r_[old[:5], old[5:] if len(old) == 5 + k else np.zeros(k), start.nu])
    b = [(-2, 2), (-3, 3), (-1, 1.5), (-1, 1), (-0.5, 0.9995), *[(-2, 2)] * k, (2.1, 200)]
    best = None
    for s in starts:
        o = minimize(nll, s, method="L-BFGS-B", bounds=b, options={"maxiter": 400, "ftol": 1e-11, "gtol": 1e-6})
        if best is None or o.fun < best.fun:
            best = o
    if best is None or not np.isfinite(best.fun) or best.fun > 1e5:
        raise InsufficientData("The EGARCH likelihood could not be maximised")
    nll(best.x)
    active = x[np.abs(x).sum(1) > 0] if k else x
    rho = np.array([np.clip(np.corrcoef(active[:-1, j], active[1:, j])[0, 1], 0, 0.95) if len(active) > 30 and active[:, j].std() > 0 else 0.0 for j in range(k)])
    return Fit(best.x[:-1].copy(), float(best.x[-1]), float(-best.fun * n), lv.copy(), x, rho, lv0, bool(best.success))


def lr_test(base: Fit, ext: Fit) -> tuple[float, float]:
    s = max(0.0, 2 * (ext.loglik - base.loglik))
    return s, float(stats.chi2.sf(s, len(ext.params) - len(base.params)))
