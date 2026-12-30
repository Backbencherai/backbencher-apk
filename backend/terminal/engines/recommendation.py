"""Recommendation engine: turns the other engines' findings into one sized, explained decision, or into no trade.

It is decision support. It never places orders, and any failed gate produces NO TRADE with the reason."""
from __future__ import annotations

import json
import math
from collections.abc import Callable

import numpy as np

from .. import market_calendar as mc
from ..config import Settings
from ..db import Database
from ..util import InvalidInput, TerminalError, clip, iso, utcnow
from . import derivatives as dv

WEIGHTS = {"short": {"technical": 0.55, "sentiment": 0.25, "fundamental": 0.20}, "long": {"technical": 0.20, "sentiment": 0.10, "fundamental": 0.70}}
ENTRY = 0.22
FUT_EXPOSURE = 0.035


def margin(price: float, qty: int, direction: int, vol: float, horizon: str, lot: int | None) -> dict:
    """Estimates only. The broker's SPAN file is the authority."""
    n = price * qty
    out = {"cash_delivery": n if direction > 0 else None, "intraday_estimate": n * max(0.20, 3.5 * vol / math.sqrt(252) + 0.05), "note": "Estimates. Confirm with your broker's margin calculator before trading."}
    if lot:
        lots = qty // lot
        out |= {"futures_lot_size": lot, "futures_lots": lots, "futures_estimate": price * lots * lot * (max(0.10, 3.5 * vol / math.sqrt(252) * math.sqrt(2)) + FUT_EXPOSURE), "one_lot_exceeds_size": lots == 0}
    return out


def size(price: float, stop: float, vol: float, equity: float, adv: float, s: Settings, scale: float) -> dict:
    """The smallest of four independent limits wins, then confidence scales it down."""
    risk = abs(price - stop)
    caps = {"risk_per_trade": equity * s.risk_per_trade / risk, "max_position_weight": equity * s.max_position_weight / price, "volatility_budget": equity * s.target_position_vol / (vol * price), "liquidity": adv * s.max_adv_participation}
    binding = min(caps, key=lambda k: caps[k])
    q = int(caps[binding] * scale)
    return {"quantity": q, "value": q * price, "weight": q * price / equity, "loss_at_stop": q * risk, "limits": {k: int(v) for k, v in caps.items()}, "binding_limit": binding, "confidence_scale": scale}


class RecommendationEngine:
    def __init__(self, db: Database, s: Settings, fundamentals: Callable, technicals: Callable, volatility: Callable, sentiment: Callable, prices: Callable, portfolio_vol: Callable, simulated: bool, to_base: Callable[[str], float] = lambda s: 1.0):
        self.db, self.s, self.f, self.t, self.v, self.n, self.prices, self.pv, self.sim, self.fx = db, s, fundamentals, technicals, volatility, sentiment, prices, portfolio_vol, simulated, to_base

    def recommend(self, symbol: str, equity: float, horizon: str = "auto", holdings: dict[str, float] | None = None, user: str | None = None) -> dict:
        if not (math.isfinite(equity) and equity > 0) or horizon not in ("auto", "short", "long"):
            raise InvalidInput("Capital must be positive and the horizon must be auto, short or long")
        got, missing = {}, {}
        for k, fn in (("fundamental", self.f), ("technical", self.t), ("volatility", self.v), ("sentiment", self.n)):
            try:
                got[k] = fn(symbol)
            except TerminalError as e:
                missing[k] = e.message
        gates: list[dict] = []
        gate = lambda name, ok, why, hard=True: gates.append({"name": name, "passed": bool(ok), "detail": why, "blocking": hard})  # noqa: E731
        gate("Price and volatility data", "technical" in got and "volatility" in got, "; ".join(f"{k}: {v}" for k, v in missing.items()) or "Available")
        fs = (got.get("fundamental") or {}).get("score", {}).get("score")
        # A long-term view with no usable fundamentals is refused below instead of leaning on price action.
        sig: dict[str, float] = {}
        if fs is not None:
            val = got["fundamental"]["valuation"]
            up = val.get("upside") if val.get("status") == "OK" else None
            sig["fundamental"] = clip((fs - 50) / 35, -1, 1) if up is None else 0.65 * clip((fs - 50) / 35, -1, 1) + 0.35 * clip(up / 0.4, -1, 1)
        if "technical" in got:
            sig["technical"] = got["technical"]["score"]
        se = got.get("sentiment")
        if se and se["usable"]:
            sig["sentiment"] = clip(se["overall"]["score"] * 1.5, -1, 1) * (1 if se["overall"]["significant"] else 0.5)
        gate("News is fresh", se and se["feed"]["status"] in ("FRESH", "DEGRADED"), se["feed"]["reason"] if se else missing.get("sentiment", "No sentiment"), False)
        if se and se["degraded"]:
            gate("FinBERT is running", False, "Sentiment came from the word list only", False)
        scores = {}
        for h, w in WEIGHTS.items():
            av = {k: x for k, x in w.items() if k in sig}
            cov = sum(av.values())
            scores[h] = {"score": sum(sig[k] * x for k, x in av.items()) / cov if cov else 0.0, "coverage": cov}
        h = horizon if horizon != "auto" else max(("short", "long"), key=lambda k: abs(scores[k]["score"]) * scores[k]["coverage"])
        sc, cov = scores[h]["score"], scores[h]["coverage"]
        gate("Enough evidence", cov >= 0.7, f"{cov:.0%} of the {h}-term evidence is available")
        base = {"symbol": symbol, "created_at": iso(utcnow()), "horizon": h, "scores": scores, "signals": sig, "missing": missing, "simulated": self.sim}
        if any(not g["passed"] and g["blocking"] for g in gates):
            return self._save(user, base | {"action": "NO TRADE", "gates": gates, "reason": next(g["detail"] for g in gates if not g["passed"] and g["blocking"])})
        T, V = got["technical"], got["volatility"]
        fc = V["forecasts"]["21d" if h == "short" else "63d"]
        vol, px = fc[V["preferred"]], T["close"]
        bars, issues = self.prices(symbol)
        late = str(bars.index[-1].date()) < mc.last_completed_session(symbol).isoformat()
        gate("Prices are current", not late, f"Latest completed bar: {bars.index[-1].date()}")
        rate = 1.0
        try:
            rate = self.fx(symbol)
        except TerminalError as e:
            gate("Exchange rate", False, e.message)
        gate("Clean price history", not any("corporate action" in i for i in issues), "; ".join(issues) or "No issues", False)
        gate("Volatility model validated", V["validation"]["status"] == "VALIDATED", "Walk-forward checks: " + ", ".join(k.replace("_", " ") for k, ok in V["validation"]["checks"].items() if not ok) + " failed" if V["validation"]["status"] != "VALIDATED" else "Walk-forward checks passed", False)
        bt = T["backtest"]
        gate("Technical rule has an edge here", (bt["t_stat"] or 0) > 1, f"Backtest t-statistic {bt['t_stat'] or 0:.2f} after costs", False)
        d = 1 if sc >= ENTRY else -1 if sc <= -ENTRY else 0
        gate("Signal is strong enough", d != 0, f"Combined score {sc:+.2f}, and ±{ENTRY} is needed")
        agree = [k for k, x in sig.items() if x * d > 0.05]
        gate("Two engines agree", len(agree) >= 2, ("Agreeing: " if len(agree) > 1 else "Two engines must agree, and the only one in favour is ") + ", ".join(agree) if agree else "No engine supports a direction")
        contracts = self.db.all("SELECT * FROM contracts WHERE underlying=? AND kind='future' AND expiry>? ORDER BY expiry LIMIT 1", (symbol.rsplit(".", 1)[0], utcnow().date().isoformat())) if symbol.endswith((".NS", ".BO")) else []
        indian = mc.calendar_code(symbol) == "XBOM"
        if d < 0 and indian and not contracts:
            gate("Short can be held", False, "Indian cash equities cannot be sold short overnight, and no futures are loaded for this company. Existing holders may read this as reduce or exit.")
        fails = [g for g in gates if not g["passed"]]
        outlook = {"direction": "BULLISH" if d > 0 else "BEARISH" if d < 0 else "NEUTRAL", "one_sigma_range": {k: {"days": n, "low": px * math.exp(-x), "high": px * math.exp(x)} for k, n in (("5d", 5), ("21d", 21), ("63d", 63)) if (x := V["forecasts"][k][V["preferred"]] * math.sqrt(n / 252))}}
        future = mc.sessions_after(symbol, bars.index[-1].date(), 21)
        cone = {"dates": [str(x) for x in future], "hi": [px * math.exp(vol * math.sqrt(i / 252)) for i in range(1, len(future) + 1)], "lo": [px * math.exp(-vol * math.sqrt(i / 252)) for i in range(1, len(future) + 1)]}
        base |= {"gates": gates, "outlook": outlook, "cone": cone, "price": px, "volatility": {"value": vol, "basis": V["preferred"], "normal": fc["normal"], "with_sentiment": fc["with_sentiment"]}}
        if any(g["blocking"] for g in fails):
            return self._save(user, base | {"action": "NO TRADE", "reason": next(g["detail"] for g in fails if g["blocking"])})
        # Stop: a volatility stop, moved just beyond a nearby support or resistance level.
        atr, sd = T["indicators"]["atr"], vol / math.sqrt(252)
        dist = max(2 * atr, 2 * px * sd) if h == "short" else max(4 * atr, 1.65 * px * sd * math.sqrt(63))
        near = [x["price"] for x in T["levels"]["support" if d > 0 else "resistance"] if dist * 0.6 <= abs(px - x["price"]) <= dist * 1.3]
        stop = (near[0] - d * 0.25 * atr) if near else px - d * dist
        stop = max(stop, px * 0.05)
        risk = abs(px - stop)
        rr = 2.0
        target = max(px + d * rr * risk, px * 0.05)
        if h == "long" and d > 0 and (val := got["fundamental"]["valuation"]).get("status") == "OK" and val["fair_value"] > px + risk:
            target = min(target, val["fair_value"])
        rr = abs(target - px) / risk
        # Time for a random walk with this volatility to cover the distance to the target.
        need = (abs(math.log(target / px)) / sd) ** 2
        hold = {"expected_sessions": int(clip(need, 3, 40) if h == "short" else clip(need, 60, 504)), "review_every_sessions": 5 if h == "short" else 63, "basis": "Days for forecast volatility to cover the distance to the target"}
        soft = sum(1 for g in fails if not g["blocking"])
        conf = clip(0.35 + 0.65 * (abs(sc) - ENTRY) / (0.8 - ENTRY), 0.35, 1) * cov * 0.8**soft
        adv = float((bars.Volume).tail(20).median())
        z = size(px * rate, stop * rate, vol, equity, adv, self.s, conf) | {"currency": self.s.base_currency, "exchange_rate": rate}
        m = margin(px * rate, z["quantity"], d, vol, h, contracts[0]["lot_size"] if contracts else None)
        be = 1 / (1 + rr)
        out = base | {"action": "LONG" if d > 0 else "SHORT", "confidence": conf, "confidence_label": "HIGH" if conf >= 0.6 else "MEDIUM" if conf >= 0.35 else "LOW", "agreeing": agree, "strategy": {"entry": px, "stop": stop, "target": target, "reward_to_risk": rr, "breakeven_win_rate": be,
              "instrument": "Futures" if d < 0 and indian else "Cash equity"}, "holding": hold, "position": z, "margin": m,
              "invalidation": f"Close {'below' if d > 0 else 'above'} {stop:,.2f}, or the {h}-term score crossing zero"}
        if z["quantity"] < 1:
            return self._save(user, out | {"action": "NO TRADE", "reason": "The risk limits allow less than one share at this capital"})
        out["payoff"] = dv.payoff([{"type": "EQ" if d > 0 else "FUT", "strike": None, "premium": px, "quantity": d * z["quantity"]}], px)
        if contracts and contracts[0]["lot_size"]:
            out["option_structure"] = self._spread(symbol, contracts[0]["lot_size"], px, target, vol, d, hold["expected_sessions"])
        try:
            pv = self.pv(holdings or {}, {symbol: d * z["value"]})
            out["portfolio"] = {"expected_volatility_before": pv["money_volatility_before"] / equity, "expected_volatility_after": pv["money_volatility_after"] / equity, "one_day_var_95_after": 1.645 * pv["money_volatility_after"] / math.sqrt(252)}
        except TerminalError as e:
            out["portfolio"] = {"error": e.message}
        return self._save(user, out)

    def _spread(self, symbol: str, lot: int, px: float, target: float, vol: float, d: int, sessions: int) -> dict:
        """A defined-risk vertical from loaded contracts. Prices are the bhavcopy's settlement, so end of day."""
        kind = "CE" if d > 0 else "PE"
        rows = self.db.all("SELECT * FROM contracts WHERE underlying=? AND kind='option' AND option_type=? AND expiry>? AND open_interest>0 AND close>0 ORDER BY expiry, strike", (symbol.rsplit(".", 1)[0], kind, utcnow().date().isoformat()))
        need = sessions * 365 / 252
        exps = sorted({r["expiry"] for r in rows})
        dte = lambda e: (np.datetime64(e) - np.datetime64(utcnow().date())).astype(int)  # noqa: E731
        exp = next((e for e in exps if dte(e) >= need), exps[-1] if exps else None)
        ch = [r for r in rows if r["expiry"] == exp]
        if len(ch) < 2:
            return {"status": "UNAVAILABLE", "reason": "No liquid option strikes are loaded"}
        a = min(ch, key=lambda r: abs(r["strike"] - px))
        far = [r for r in ch if (r["strike"] - a["strike"]) * d > 0]
        if not far:
            return {"status": "UNAVAILABLE", "reason": "No second strike in the needed direction"}
        b = min(far, key=lambda r: abs(r["strike"] - target))
        und = a["underlying_price"] or px
        ivs = [dv.implied_vol(r["close"], und, r["strike"], max(int(dte(exp)), 1), self.s.risk_free_rate, kind) for r in (a, b)]
        legs = [{"type": kind, "strike": a["strike"], "premium": a["close"], "quantity": lot}, {"type": kind, "strike": b["strike"], "premium": b["close"], "quantity": -lot}]
        if a["close"] <= b["close"]:
            return {"status": "UNAVAILABLE", "reason": "Loaded option prices are inconsistent across strikes"}
        rich = None if ivs[0] is None else ivs[0] - vol
        return {"status": "OK", "name": f"{'Bull call' if d > 0 else 'Bear put'} spread", "expiry": exp, "price_date": a["trade_date"], "legs": legs, "implied_vols": ivs, "implied_minus_forecast_pts": rich and rich * 100, "payoff": dv.payoff(legs, px)}

    def _save(self, user: str | None, out: dict) -> dict:
        from ..util import clean
        out["disclaimer"] = "Decision support only. A person must review and place every order."
        slim = {k: v for k, v in out.items() if k not in ("payoff", "cone")}
        out["id"] = self.db.run("INSERT INTO recommendations(symbol,user,created_at,action,payload,simulated) VALUES(?,?,?,?,?,?)", (out["symbol"], user, out["created_at"], out["action"], json.dumps(clean(slim)), int(self.sim)))
        return out
