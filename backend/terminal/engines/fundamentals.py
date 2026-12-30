"""Fundamentals engine, basic mode: statements, ratios, scores, valuation and industry benchmarks.

Ratios are computed here from the reported statements, not copied from the vendor's summary fields, whose units
and definitions change. A ratio that cannot be computed, or has no meaning for the business, is null."""
from __future__ import annotations

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from .. import market_calendar as mc
from ..config import Settings
from ..data.provider import MarketDataProvider, Statements, validate_ohlcv
from ..instruments.search import SecurityMaster
from ..util import DataUnavailable, InsufficientData, TerminalError, TTLCache, clip, div, num

LINES = {"revenue": ("Total Revenue", "Operating Revenue"), "gross": ("Gross Profit",), "ebitda": ("EBITDA", "Normalized EBITDA"), "ebit": ("EBIT", "Operating Income"), "op": ("Operating Income", "EBIT"),
         "interest": ("Interest Expense", "Interest Expense Non Operating"), "pretax": ("Pretax Income",), "tax": ("Tax Provision",), "ni": ("Net Income Common Stockholders", "Net Income"), "eps": ("Diluted EPS", "Basic EPS")}
BAL = {"assets": ("Total Assets",), "ca": ("Current Assets",), "cl": ("Current Liabilities",), "inv": ("Inventory",), "ar": ("Accounts Receivable", "Receivables"), "cash": ("Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"),
       "debt": ("Total Debt",), "equity": ("Stockholders Equity", "Common Stock Equity"), "liab": ("Total Liabilities Net Minority Interest",), "re": ("Retained Earnings",), "shares": ("Ordinary Shares Number", "Share Issued"), "lt_debt": ("Long Term Debt",)}
CF = {"cfo": ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"), "capex": ("Capital Expenditure",), "div": ("Cash Dividends Paid", "Common Stock Dividend Paid")}
DEFAULT_PILLARS = {"profitability": 0.25, "growth": 0.20, "health": 0.20, "cash_quality": 0.15, "valuation": 0.20}
DEFAULT_ASSUMPTIONS = {"terminal_growth": 0.05, "forecast_years": 10, "max_growth": 0.20}


def is_financial(sector: str | None, industry: str | None) -> bool:
    return "financ" in (sector or "").lower() or bool(re.search(r"bank|insurance|credit|lending|capital markets", industry or "", re.I))


def _pick(df: pd.DataFrame, names: tuple[str, ...], n: int) -> list[float | None]:
    out: list[float | None] = [None] * n
    for name in names:
        if df is not None and name in df.index:
            row = df.loc[name]
            row = row.iloc[0] if isinstance(row, pd.DataFrame) else row
            for i, c in enumerate(df.columns[:n]):
                if out[i] is None:
                    out[i] = num(row[c])
    return out


def growth(a: float | None, b: float | None) -> float | None:
    """Undefined when the base is zero or negative."""
    return a / b - 1 if a is not None and b is not None and b > 0 else None


def extract(st: Statements, fx: float = 1.0, years: int = 4) -> list[dict]:
    """Annual periods, newest first, aligned on period end and converted to the quote currency."""
    cols = list(st.income.columns[:years] if not st.income.empty else st.balance.columns[:years])
    rows = []
    for c in cols:
        d: dict = {"period": str(pd.Timestamp(c).date())}
        for df, m in ((st.income, LINES), (st.balance, BAL), (st.cashflow, CF)):
            sub = df[[c]] if df is not None and c in df.columns else pd.DataFrame()
            for k, names in m.items():
                v = _pick(sub, names, 1)[0]
                d[k] = v * fx if v is not None and k != "shares" else v
        rows.append(d)
    return rows


def ratios(p: dict, prev: dict | None, fin: bool, mcap: float | None) -> dict:
    avg = lambda k: (p[k] + prev[k]) / 2 if prev and p[k] is not None and prev[k] is not None else p[k]  # noqa: E731
    cfo, capex = p["cfo"], p["capex"]
    fcf = cfo - abs(capex) if cfo is not None and capex is not None else None
    eq_pos = p["equity"] is not None and p["equity"] > 0
    ev = mcap + (p["debt"] or 0) - (p["cash"] or 0) if mcap and not fin else None
    tax = clip(div(p["tax"], p["pretax"]) or 0.25, 0, 0.5) if (p["pretax"] or 0) > 0 else 0.25
    ic = p["equity"] + (p["debt"] or 0) - (p["cash"] or 0) if p["equity"] is not None else None
    pos = lambda v: v if v is not None and v > 0 else None  # noqa: E731
    r = {"gross_margin": div(p["gross"], p["revenue"]), "ebitda_margin": div(p["ebitda"], p["revenue"]), "operating_margin": div(p["op"], p["revenue"]), "net_margin": div(p["ni"], p["revenue"]),
         "roe": div(p["ni"], avg("equity")) if eq_pos else None, "roa": div(p["ni"], avg("assets")), "roce": div(p["ebit"], p["assets"] - p["cl"]) if p["assets"] and p["cl"] else None,
         "roic": div((p["ebit"] or 0) * (1 - tax), ic) if p["ebit"] is not None and ic and ic > 0 else None, "asset_turnover": div(p["revenue"], avg("assets")), "equity_multiplier": div(avg("assets"), avg("equity")) if eq_pos else None,
         "current_ratio": div(p["ca"], p["cl"]), "quick_ratio": div(p["ca"] - (p["inv"] or 0), p["cl"]) if p["ca"] is not None else None, "debt_to_equity": div(p["debt"], p["equity"]) if eq_pos else None,
         "net_debt_to_ebitda": div((p["debt"] or 0) - (p["cash"] or 0), pos(p["ebitda"])) if p["debt"] is not None else None, "interest_cover": div(p["ebit"], abs(p["interest"])) if p["interest"] else None,
         "cash_conversion": div(cfo, pos(p["ni"])), "accruals": div(p["ni"] - cfo, avg("assets")) if p["ni"] is not None and cfo is not None else None, "fcf": fcf, "fcf_margin": div(fcf, p["revenue"]),
         "receivable_days": 365 * v if (v := div(avg("ar"), p["revenue"])) is not None else None, "payout": div(abs(p["div"]), pos(p["ni"])) if p["div"] is not None else None,
         "pe": div(mcap, pos(p["ni"])), "pb": div(mcap, p["equity"]) if eq_pos else None, "ps": div(mcap, p["revenue"]), "ev_ebitda": div(ev, pos(p["ebitda"])), "fcf_yield": div(fcf, mcap), "dividend_yield": div(abs(p["div"]), mcap) if p["div"] is not None else None,
         "revenue_growth": growth(p["revenue"], prev and prev["revenue"]), "profit_growth": growth(p["ni"], prev and prev["ni"])}
    if fin:  # working-capital, EV and cash-flow ratios mean nothing for a lender or insurer
        for k in ("gross_margin", "ebitda_margin", "roce", "roic", "current_ratio", "quick_ratio", "debt_to_equity", "net_debt_to_ebitda", "interest_cover", "cash_conversion", "accruals", "fcf", "fcf_margin", "receivable_days", "ev_ebitda", "fcf_yield"):
            r[k] = None
    return r


def piotroski(ps: list[dict], rs: list[dict]) -> dict | None:
    if len(ps) < 3:
        return None
    a, b, ra, rb = ps[0], ps[1], rs[0], rs[1]
    gt = lambda x, y: None if x is None or y is None else x > y  # noqa: E731
    t = {"Positive net income": gt(a["ni"], 0), "Positive operating cash flow": gt(a["cfo"], 0), "Rising return on assets": gt(ra["roa"], rb["roa"]), "Cash flow above profit": gt(a["cfo"], a["ni"]),
         "Lower leverage": gt(div(b["lt_debt"] if b["lt_debt"] is not None else b["debt"], b["assets"]), div(a["lt_debt"] if a["lt_debt"] is not None else a["debt"], a["assets"])), "Higher current ratio": gt(ra["current_ratio"], rb["current_ratio"]),
         "No dilution": None if a["shares"] is None or b["shares"] is None else a["shares"] <= b["shares"] * 1.005, "Higher gross margin": gt(ra["gross_margin"], rb["gross_margin"]), "Higher asset turnover": gt(ra["asset_turnover"], rb["asset_turnover"])}
    return {"score": sum(v is True for v in t.values()), "tested": sum(v is not None for v in t.values()), "tests": t}


def altman(p: dict) -> dict | None:
    """Z''-score for emerging markets, which suits non-manufacturers as well."""
    if any(p[k] is None for k in ("assets", "ca", "cl", "re", "ebit", "equity", "liab")) or not p["assets"] or not p["liab"]:
        return None
    z = 3.25 + 6.56 * (p["ca"] - p["cl"]) / p["assets"] + 3.26 * p["re"] / p["assets"] + 6.72 * p["ebit"] / p["assets"] + 1.05 * p["equity"] / p["liab"]
    return {"z": z, "zone": "SAFE" if z > 5.85 else "GREY" if z > 4.15 else "DISTRESS"}


def dcf(fcf0: float, g: float, wacc: float, tg: float, years: int, net_debt: float, shares: float) -> float:
    if wacc <= tg + 0.01:
        raise InsufficientData("The discount rate must exceed terminal growth by more than one point")
    v, f = 0.0, fcf0
    for t in range(1, years + 1):
        f *= 1 + g + (tg - g) * (t - 1) / max(years - 1, 1)  # growth fades to the terminal rate
        v += f / (1 + wacc) ** t
    return (v + f * (1 + tg) / (wacc - tg) / (1 + wacc) ** years - net_debt) / shares


def ramp(v: float | None, lo: float, hi: float) -> float | None:
    return None if v is None else 100 * clip((v - lo) / (hi - lo), 0, 1)


class FundamentalsEngine:
    def __init__(self, provider: MarketDataProvider, master: SecurityMaster, s: Settings, champion: Callable[[str], dict | None]):
        self.p, self.m, self.s, self.champion, self.cache = provider, master, s, champion, TTLCache()

    def info(self, symbol: str) -> dict:
        return self.cache.get(("info", symbol), 1800, lambda: self.p.info(symbol))

    def prices(self, symbol: str, period: str = "5y", completed_only: bool = True) -> tuple[pd.DataFrame, list[str]]:
        def load():
            df, iss = validate_ohlcv(self.p.history(symbol, period), symbol)
            last = pd.Timestamp(mc.last_completed_session(symbol))
            if completed_only and df.index[-1] > last:
                df = df[df.index <= last]
                iss = [*iss, "Today's bar is not final yet, so it is left out"]
            if df.empty:
                raise InsufficientData(f"No completed bars for {symbol}")
            if (last - df.index[-1]).days > 7:
                iss = [*iss, f"Latest bar is {df.index[-1].date()}, more than a week behind the exchange"]
            return df, iss
        df, iss = self.cache.get(("px", symbol, period, completed_only), 600, load)
        return df.copy(), list(iss)

    def fx(self, a: str | None, b: str | None) -> float:
        if not a or not b or a == b:
            return 1.0
        if {a, b} == {"GBP", "GBp"}:
            return 100.0 if a == "GBP" else 0.01
        return self.cache.get(("fx", a, b), 3600, lambda: self.p.quote(f"{a}{b}=X").price)

    def to_base(self, symbol: str) -> float:
        """Units of the firm's currency per unit of the security's. Raises when the rate is unknown: a size in the wrong
        currency is worse than none."""
        if symbol.upper().endswith((".NS", ".BO")) and self.s.base_currency == "INR":
            return 1.0
        cur = self.info(symbol).get("currency")
        if not cur:
            raise DataUnavailable(f"The currency of {symbol} is unknown, so it cannot be sized in {self.s.base_currency}")
        return self.fx(cur, self.s.base_currency)

    def core(self, symbol: str) -> dict:
        def load():
            info, st = self.info(symbol), self.p.statements(symbol)
            c = self.m.company(symbol)
            sector, industry = info.get("sector") or (c and c.sector), info.get("industry") or (c and c.industry)
            fin = is_financial(sector, industry)
            cur, fcur = info.get("currency"), st.currency or info.get("financialCurrency")
            rate = self.fx(fcur, cur)  # e.g. Infosys trades in INR but reports in USD
            ps = extract(st, rate)
            if not ps:
                raise DataUnavailable(f"No annual statements for {symbol}")
            mcap = num(info.get("marketCap"))
            rs = [ratios(p, ps[i + 1] if i + 1 < len(ps) else None, fin, mcap if i == 0 else None) for i, p in enumerate(ps)]
            return {"info": info, "st": st, "sector": sector, "industry": industry, "fin": fin, "currency": cur, "fcur": fcur, "fx": rate, "ps": ps, "rs": rs, "mcap": mcap}
        return self.cache.get(("core", symbol), 3600, load)

    def score(self, d: dict) -> dict:
        r, r1 = d["rs"][0], d["rs"][1] if len(d["rs"]) > 1 else {}
        fin = d["fin"]
        mean = lambda *x: float(np.mean(y)) if (y := [v for v in x if v is not None]) else None  # noqa: E731
        inv = lambda v, lo, hi: None if v is None else 100 - ramp(v, lo, hi)  # noqa: E731
        pil = {"profitability": mean(ramp(r["roe"], 0.05, 0.25), ramp(r["roa"], 0.002, 0.018) if fin else ramp(r["roic"], 0.05, 0.25), ramp(r["net_margin"], 0, 0.25)),
               "growth": mean(ramp(r["revenue_growth"], 0, 0.2), ramp(r["profit_growth"], 0, 0.25), ramp(r1.get("profit_growth"), 0, 0.25)),
               "health": inv(r["equity_multiplier"], 8, 20) if fin else mean(inv(r["debt_to_equity"], 0.2, 2), ramp(r["interest_cover"], 1.5, 10), ramp(r["current_ratio"], 0.8, 2)),
               "cash_quality": None if fin else mean(ramp(r["cash_conversion"], 0.5, 1.2), ramp(r["fcf_margin"], 0, 0.15)),
               "valuation": mean(inv(r["pb"], 0.8, 5) if fin else inv(r["ev_ebitda"], 8, 35), inv(r["pe"], 10, 50))}
        champ = self.champion("fundamental")
        w = (champ or {}).get("pillar_weights") or DEFAULT_PILLARS
        ok = {k: v for k, v in pil.items() if v is not None}
        tw = sum(w[k] for k in ok)
        cover = tw / sum(w.values())
        return {"score": sum(ok[k] * w[k] for k in ok) / tw if tw and cover >= 0.6 else None, "coverage": cover, "pillars": pil, "weights": w, "model": "trained" if champ and champ.get("pillar_weights") else "default"}

    def beta(self, symbol: str, info: dict) -> tuple[float, str]:
        """Two years of weekly returns against the benchmark, shrunk a third of the way to 1 (Blume). Vendor betas for
        Indian shares are measured against a foreign index and can be far off, so they are only used elsewhere."""
        if symbol.upper().endswith((".NS", ".BO")):
            try:
                w = pd.concat([self.prices(x, "3y")[0].AdjClose for x in (symbol, self.s.benchmark)], axis=1, join="inner").resample("W-FRI").last().pct_change().dropna().tail(104)
                if len(w) >= 52 and w.iloc[:, 1].var() > 0:
                    return clip(2 / 3 * float(w.cov().iloc[0, 1] / w.iloc[:, 1].var()) + 1 / 3, 0.3, 2.5), f"{len(w)} weekly returns against {self.s.benchmark}, adjusted"
            except DataUnavailable:
                pass
            return 1.0, "Not enough price history, so the market average is used"
        v = num(info.get("beta"))
        return (clip(v, 0.3, 2.5), "Data provider") if v else (1.0, "Not available, so the market average is used")

    def valuation(self, symbol: str, d: dict) -> dict:
        if d["fin"]:
            return {"status": "NOT_APPLICABLE", "reason": "Free cash flow valuation does not suit banks, lenders and insurers"}
        a = DEFAULT_ASSUMPTIONS | ((self.champion("fundamental") or {}).get("assumptions") or {})
        fs = [r["fcf"] for r in d["rs"][:3] if r["fcf"] is not None]
        sh = num(d["info"].get("sharesOutstanding"))
        px = num(d["info"].get("currentPrice")) or num(d["info"].get("regularMarketPrice"))
        if len(fs) < 2 or not sh or not px or np.mean(fs) <= 0:
            return {"status": "UNAVAILABLE", "reason": "Needs at least two years of free cash flow with a positive average"}
        beta, beta_from = self.beta(symbol, d["info"])
        rf, erp = a.get("risk_free", self.s.risk_free_rate), a.get("equity_risk_premium", self.s.equity_risk_premium)
        ke, debt, E = rf + beta * erp, d["ps"][0]["debt"] or 0, d["mcap"] or px * sh
        kd = clip(div(abs(d["ps"][0]["interest"] or 0), debt) or rf + 0.02, rf, 0.15) if debt else 0
        wacc = a.get("wacc") or (E * ke + debt * kd * (1 - a.get("tax_rate", self.s.tax_rate))) / (E + debt)
        rg = [r["revenue_growth"] for r in d["rs"] if r["revenue_growth"] is not None]
        g = a.get("growth") if a.get("growth") is not None else clip(float(np.median(rg)) if rg else 0.05, 0, a["max_growth"])
        nd = debt - (d["ps"][0]["cash"] or 0)
        tg, n = a["terminal_growth"], int(a["forecast_years"])
        try:
            v = dcf(float(np.mean(fs)), g, wacc, tg, n, nd, sh)
        except InsufficientData as e:
            return {"status": "UNAVAILABLE", "reason": e.message}
        grid = [[None if w <= t + 0.01 else dcf(float(np.mean(fs)), g, w, t, n, nd, sh) for t in (tg - 0.01, tg, tg + 0.01)] for w in (wacc - 0.01, wacc, wacc + 0.01)]
        # Free cash flow after heavy investment says little about a business that is still building. When the answer is
        # more than twice, or less than half, the market price, the inputs are the likelier error, so nothing acts on it.
        far = not 0.5 <= v / px <= 2
        return {"status": "UNRELIABLE" if far else "OK", "reason": "This is more than twice or less than half the market price, which usually means the cash flows do not represent the business (heavy investment, for example). Recommendations ignore it." if far else None,
                "fair_value": v, "price": px, "upside": v / px - 1, "assumptions": {"wacc": wacc, "growth": g, "terminal_growth": tg, "years": n, "beta": beta, "beta_source": beta_from, "base_fcf": float(np.mean(fs)), "net_debt": nd},
                "sensitivity": {"wacc": [wacc - 0.01, wacc, wacc + 0.01], "terminal_growth": [tg - 0.01, tg, tg + 0.01], "values": grid}}

    def benchmarks(self, symbol: str, d: dict) -> dict:
        peers = self.m.peers(symbol, d["info"])
        keys = ("pe", "pb", "ev_ebitda", "roe", "roic", "net_margin", "debt_to_equity", "revenue_growth", "profit_growth", "dividend_yield")

        def one(s):
            try:
                x = self.core(s)
                return {"symbol": s, "name": x["info"].get("shortName") or x["info"].get("longName") or s, "market_cap": x["mcap"], "currency": x["currency"], **{k: x["rs"][0][k] for k in keys}}
            except TerminalError as e:
                return {"symbol": s, "error": e.message}
        with ThreadPoolExecutor(4) as ex:
            rows = list(ex.map(one, peers))
        ok = [r for r in rows if "error" not in r]
        lower_better = {"pe", "pb", "ev_ebitda", "debt_to_equity"}
        cmp = {}
        for k in keys:
            v, me = [r[k] for r in ok if r[k] is not None], d["rs"][0][k]
            cmp[k] = {"value": me, "median": float(np.median(v)) if len(v) >= 2 else None, "n": len(v),
                      "better_than": float(np.mean([(me < x) if k in lower_better else (me > x) for x in v])) if len(v) >= 2 and me is not None else None}
        return {"peers": rows, "comparison": cmp, "usable_peers": len(ok)}

    def basic(self, symbol: str) -> dict:
        d = self.core(symbol)
        i, r = d["info"], d["rs"][0]
        q = d["st"].quarterly_income
        qs = [{"period": str(pd.Timestamp(c).date()), **{k: (v[0] * d["fx"] if (v := _pick(q[[c]], LINES[k], 1))[0] is not None else None) for k in ("revenue", "op", "ni")}} for c in q.columns[:5]] if q is not None and not q.empty else []
        age = (pd.Timestamp.now() - pd.Timestamp(d["ps"][0]["period"])).days
        warn = [f"Latest annual statement is {age} days old"] if age > 500 else []
        if d["fx"] != 1:
            warn.append(f"Statements are reported in {d['fcur']} and converted to {d['currency']} at {d['fx']:.4g}")
        return {"symbol": symbol, "name": i.get("longName") or symbol, "sector": d["sector"], "industry": d["industry"], "currency": d["currency"], "summary": i.get("longBusinessSummary"), "market_cap": d["mcap"], "is_financial": d["fin"],
                "periods": d["ps"], "ratios": d["rs"], "quarters": qs, "dupont": {k: r[k] for k in ("net_margin", "asset_turnover", "equity_multiplier", "roe")}, "piotroski": None if d["fin"] else piotroski(d["ps"], d["rs"]),
                "altman": None if d["fin"] else altman(d["ps"][0]), "score": self.score(d), "valuation": self.valuation(symbol, d), "benchmarks": self.benchmarks(symbol, d),
                "analysts": {"target_mean": num(i.get("targetMeanPrice")), "count": num(i.get("numberOfAnalystOpinions"))}, "beta_vendor": num(i.get("beta")), "warnings": warn, "simulated": self.p.simulated}

    def volatility_inputs(self, symbol: str) -> dict:
        """Business risk for the volatility engine: how unstable results are, and how leverage magnifies that."""
        try:
            d = self.core(symbol)
        except TerminalError as e:
            return {"status": "UNAVAILABLE", "reason": e.message}
        g = lambda k: [r[k] for r in d["rs"] if r[k] is not None]  # noqa: E731
        sd = lambda v: float(np.std(v, ddof=1)) if len(v) >= 3 else None  # noqa: E731
        r = d["rs"][0]
        parts = [ramp(sd(g("profit_growth")), 0.05, 0.6), ramp(sd(g("revenue_growth")), 0.03, 0.3), None if d["fin"] else ramp(r["debt_to_equity"], 0.2, 2.5)]
        ok = [p for p in parts if p is not None]
        return {"status": "OK", "profit_growth_sd": sd(g("profit_growth")), "revenue_growth_sd": sd(g("revenue_growth")), "debt_to_equity": r["debt_to_equity"], "interest_cover": r["interest_cover"],
                "business_risk_score": float(np.mean(ok)) if ok else None}
