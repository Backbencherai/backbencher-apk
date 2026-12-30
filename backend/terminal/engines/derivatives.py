"""QuantLib bond and option analytics, and exact piecewise-linear payoff analysis."""
from __future__ import annotations

import threading
from datetime import date

import numpy as np

from ..compact import COMPACT, options
from ..util import InvalidInput

if not COMPACT:
    import QuantLib as ql

_ql_lock = threading.RLock()  # QuantLib's evaluation date is process-global
DAY_COUNTS = {"30/360": lambda: ql.Thirty360(ql.Thirty360.BondBasis), "ACT/ACT": lambda: ql.ActualActual(ql.ActualActual.ISDA), "ACT/365": lambda: ql.Actual365Fixed()}


def _d(d: date) -> ql.Date:
    return ql.Date(d.day, d.month, d.year)


def bond_analytics(clean_price: float, coupon_pct: float, freq: int, maturity: date, settle: date, day_count: str = "30/360", face: float = 100.0) -> dict:
    """Price is per 100 of face. Coupon dates roll back from maturity. Yield is compounded at the coupon frequency."""
    if maturity <= settle:
        raise InvalidInput("The bond has matured")
    if COMPACT:
        raise InvalidInput("Bond analytics need the full server version")
    with _ql_lock:
        ql.Settings.instance().evaluationDate = _d(settle)
        dc = DAY_COUNTS[day_count]()
        f = {1: ql.Annual, 2: ql.Semiannual, 4: ql.Quarterly, 12: ql.Monthly}[freq]
        start = _d(settle) - ql.Period(2, ql.Years)
        sch = ql.Schedule(start, _d(maturity), ql.Period(f), ql.NullCalendar(), ql.Unadjusted, ql.Unadjusted, ql.DateGeneration.Backward, False)
        b = ql.FixedRateBond(0, 100.0, sch, [coupon_pct / 100], dc)
        s = _d(settle)
        y = b.bondYield(ql.BondPrice(clean_price, ql.BondPrice.Clean), dc, ql.Compounded, f, s, 1e-10, 500)
        r = ql.InterestRate(y, dc, ql.Compounded, f)
        md, mac = ql.BondFunctions.duration(b, r, ql.Duration.Modified, s), ql.BondFunctions.duration(b, r, ql.Duration.Macaulay, s)
        acc = b.accruedAmount(s)
        flows = [{"date": date(c.date().year(), c.date().month(), c.date().dayOfMonth()).isoformat(), "amount": c.amount() * face / 100} for c in b.cashflows() if c.date() > s]
        return {"ytm_pct": y * 100, "ytm_effective_annual_pct": ((1 + y / freq) ** freq - 1) * 100, "current_yield_pct": coupon_pct / clean_price * 100,
                "accrued": acc, "dirty_price": clean_price + acc, "modified_duration": md, "macaulay_duration": mac,
                "convexity": ql.BondFunctions.convexity(b, r, s), "dv01_per_100": md * (clean_price + acc) * 1e-4, "cashflows": flows}


def _bsm(s0, k, days, r, q, vol, kind, american):
    today = ql.Date(1, 1, 2025)
    ql.Settings.instance().evaluationDate = today
    dc = ql.Actual365Fixed()
    exp = today + int(days)
    v = ql.SimpleQuote(vol)
    proc = ql.BlackScholesMertonProcess(ql.QuoteHandle(ql.SimpleQuote(s0)), ql.YieldTermStructureHandle(ql.FlatForward(today, q, dc)),
                                        ql.YieldTermStructureHandle(ql.FlatForward(today, r, dc)), ql.BlackVolTermStructureHandle(ql.BlackConstantVol(today, ql.NullCalendar(), ql.QuoteHandle(v), dc)))
    pay = ql.PlainVanillaPayoff(ql.Option.Call if kind == "CE" else ql.Option.Put, k)
    o = ql.VanillaOption(pay, ql.AmericanExercise(today, exp) if american else ql.EuropeanExercise(exp))
    o.setPricingEngine(ql.BinomialVanillaEngine(proc, "lr", 301) if american else ql.AnalyticEuropeanEngine(proc))
    return o, proc


def option_price(spot: float, strike: float, days: int, r: float, vol: float, kind: str, q: float = 0.0, american: bool = False) -> dict:
    """NSE options are European. Rates are continuously compounded. Vega is per vol point and theta per calendar day."""
    if min(spot, strike, days, vol) <= 0 or kind not in ("CE", "PE"):
        raise InvalidInput("Spot, strike, days and volatility must be positive, and the type must be CE or PE")
    if COMPACT and not american:
        return options.price(spot, strike, days, r, vol, kind, q)
    with _ql_lock:
        o, _ = _bsm(spot, strike, days, r, q, vol, kind, american)
        out = {"price": o.NPV(), "delta": o.delta(), "gamma": o.gamma(), "theta_per_day": o.theta() / 365}
        if american:
            up, _ = _bsm(spot, strike, days, r, q, vol + 0.005, kind, True)
            dn, _ = _bsm(spot, strike, days, r, q, vol - 0.005, kind, True)
            out["vega_per_pt"] = up.NPV() - dn.NPV()
        else:
            out["vega_per_pt"] = o.vega() / 100
        return out


def implied_vol(price: float, spot: float, strike: float, days: int, r: float, kind: str, q: float = 0.0, american: bool = False) -> float | None:
    """None when no volatility reproduces the price: stale quote, or a price outside no-arbitrage bounds."""
    if min(price or 0, spot or 0, strike or 0, days or 0) <= 0:
        return None
    if COMPACT and not american:
        v = options.implied_vol(price, spot, strike, days, r, kind, q)
        return v if v and 2e-3 < v < 4.9 else None
    with _ql_lock:
        o, proc = _bsm(spot, strike, days, r, q, 0.2, kind, american)
        try:
            v = o.impliedVolatility(price, proc, 1e-6, 200, 1e-3, 5.0)
        except RuntimeError:
            return None
        return v if 2e-3 < v < 4.9 else None


def payoff(legs: list[dict], spot: float | None = None, points: int = 121) -> dict:
    """legs: {type: CE|PE|FUT|EQ, strike, premium, quantity} where a negative quantity is short.
    `premium` is the entry price for FUT and EQ. Extremes and breakevens are solved from the kinks, not read off a grid."""
    if not legs or len(legs) > 20:
        raise InvalidInput("Give between 1 and 20 legs")
    for g in legs:
        if g["type"] not in ("CE", "PE", "FUT", "EQ") or g["quantity"] == 0 or g["premium"] < 0 or (g["type"] in ("CE", "PE") and not (g.get("strike") or 0) > 0):
            raise InvalidInput("A leg has an invalid type, strike, premium or quantity")

    def f(x):
        x = np.asarray(x, float)
        t = np.zeros_like(x)
        for g in legs:
            v = {"CE": np.maximum(x - (g.get("strike") or 0), 0), "PE": np.maximum((g.get("strike") or 0) - x, 0)}.get(g["type"], x)
            t += g["quantity"] * (v - g["premium"])
        return t
    kinks = sorted({0.0, *(float(g["strike"]) for g in legs if g["type"] in ("CE", "PE"))})
    slope = sum(g["quantity"] for g in legs if g["type"] != "PE")  # beyond the last strike
    at = f(kinks)
    be: list[float] = []
    for a, b, fa, fb in zip(kinks, kinks[1:], at, at[1:], strict=False):
        if fa == 0:
            be.append(a)
        if fa * fb < 0:
            be.append(a - fa * (b - a) / (fb - fa))
    if at[-1] == 0:
        be.append(kinks[-1])
    elif slope and -at[-1] / slope > 0:
        be.append(kinks[-1] - at[-1] / slope)
    ref = [spot] if spot else []
    ref += [float(g["strike"]) for g in legs if g.get("strike")] or [g["premium"] for g in legs]
    lo, hi = min(ref) * 0.75, max(ref) * 1.25
    grid = np.unique(np.r_[np.linspace(lo, hi, points), [k for k in kinks if lo <= k <= hi], [b for b in be if lo <= b <= hi]])
    return {"spot": grid.tolist(), "pnl": f(grid).tolist(), "breakevens": sorted({round(b, 4) for b in be if b > 0}),
            "max_profit": None if slope > 0 else float(at.max()), "max_loss": None if slope < 0 else float(at.min()),
            "unlimited_profit": slope > 0, "unlimited_loss": slope < 0, "net_premium": float(-sum(g["quantity"] * g["premium"] for g in legs if g["type"] in ("CE", "PE")))}


def payoff_at(legs: list[dict], xs: list[float]) -> list[float]:
    return [sum(g["quantity"] * ({"CE": max(x - (g.get("strike") or 0), 0), "PE": max((g.get("strike") or 0) - x, 0)}.get(g["type"], x) - g["premium"]) for g in legs) for x in xs]
