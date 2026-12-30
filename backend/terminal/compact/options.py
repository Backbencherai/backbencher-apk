"""European Black-Scholes-Merton in closed form, in place of QuantLib. NSE options are European."""
from __future__ import annotations

from math import erf, exp, log, pi, sqrt

from scipy.optimize import brentq


def _n(x: float) -> float:
    return 0.5 * (1 + erf(x / sqrt(2)))


def price(s0: float, k: float, days: int, r: float, vol: float, kind: str, q: float = 0.0) -> dict:
    t = int(days) / 365
    sd, w = vol * sqrt(t), 1 if kind == "CE" else -1
    d1 = (log(s0 / k) + (r - q + vol * vol / 2) * t) / sd
    d2, dq, dr, pdf = d1 - sd, exp(-q * t), exp(-r * t), exp(-d1 * d1 / 2) / sqrt(2 * pi)
    return {"price": w * (s0 * dq * _n(w * d1) - k * dr * _n(w * d2)), "delta": w * dq * _n(w * d1), "gamma": dq * pdf / (s0 * sd),
            "theta_per_day": (-s0 * dq * pdf * vol / (2 * sqrt(t)) - w * r * k * dr * _n(w * d2) + w * q * s0 * dq * _n(w * d1)) / 365,
            "vega_per_pt": s0 * dq * pdf * sqrt(t) / 100}


def implied_vol(target: float, s0: float, k: float, days: int, r: float, kind: str, q: float = 0.0) -> float | None:
    def f(v: float) -> float:
        return price(s0, k, days, r, v, kind, q)["price"] - target
    if f(1e-3) * f(5.0) > 0:
        return None
    return float(brentq(f, 1e-3, 5.0, xtol=1e-8))
