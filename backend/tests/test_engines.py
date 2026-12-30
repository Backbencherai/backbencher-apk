"""Engines working together, and the gates that stop them."""
import numpy as np
import pytest

from terminal.instruments import reference as ref
from terminal.util import DataUnavailable, InsufficientData, InvalidInput

from .conftest import bhavcopy

Y = "RELIANCE.NS"


@pytest.fixture
def user(sv):
    sv.auth.create_user("a", "passwordpassword", "analyst")
    return sv.db.one("SELECT id, username, role FROM users")


def test_volatility_with_news(sv):
    sv.news.refresh(Y)
    sv.news.backfill(Y)
    v = sv.volatility(Y)
    for f in v["forecasts"].values():
        assert 0.03 < f["normal"] < 1.5 and 0.03 < f["with_sentiment"] < 1.5
    assert v["sentiment_model"]["news_sessions"] > 200 and v["sentiment_link"]["status"] in ("OK", "NOT_CONVERGED")
    assert v["ml_check"]["oos"]["n"] > 200 and v["fundamental"]["status"] == "OK"
    n = sv.db.one("SELECT COUNT(*) n FROM forecasts")["n"]
    sv.vol.analyse(Y)
    assert sv.db.one("SELECT COUNT(*) n FROM forecasts")["n"] == n == 8  # never logged twice for one origin
    if v["sentiment_model"]["status"] != "SIGNIFICANT":
        assert v["preferred"] == "normal"


def test_forecasts_are_scored_later(sv):
    px = sv.fund.prices(Y, "2y")[0]
    sv.db.run("INSERT INTO forecasts(symbol,kind,origin_date,horizon,forecast,model,simulated,created_at) VALUES(?,?,?,?,?,?,1,'x')", (Y, "normal", str(px.index[-30].date()), 21, 0.25, "m"))
    assert sv.vol.resolve_forecasts() == 1
    r = np.log(px.AdjClose).diff().iloc[-29:-8]
    assert sv.db.one("SELECT realised FROM forecasts")["realised"] == pytest.approx(np.sqrt((r**2).mean() * 252))
    assert any(x["resolved"] == 1 for x in sv.vol.scorecard()["rows"])


def test_portfolio(sv):
    s = [Y, "TCS.NS", "ITC.NS", "SBIN.NS"]
    d = sv.port.analyse(s, 1e7, "with_sentiment", 0.4)
    for k in ("max_sharpe", "min_volatility", "risk_parity", "min_cvar", "hierarchical_risk_parity", "equal_weight"):
        p = d["plans"][k]
        assert "error" not in p, (k, p)
        assert sum(p["weights"].values()) == pytest.approx(1, abs=1e-3) and min(p["weights"].values()) >= -1e-9
        assert sum(p["risk_contribution"].values()) == pytest.approx(1, abs=1e-3) and 0 <= p["cash_left"] < 1e7
    P = d["plans"]
    assert P["min_volatility"]["forecast_volatility"] <= min(P[k]["forecast_volatility"] for k in ("max_sharpe", "equal_weight", "risk_parity")) + 1e-4
    assert P["max_sharpe"]["sharpe"] >= P["equal_weight"]["sharpe"] - 1e-6
    rc = list(P["risk_parity"]["risk_contribution"].values())
    assert max(rc) - min(rc) < 0.02
    assert max(P["max_sharpe"]["weights"].values()) <= 0.4 + 1e-6 and len(d["frontier"]) == 20
    # Independent check of the reported Sharpe ratio
    r = sum(sv.fund.prices(x, "3y")[0].AdjClose.pct_change() * 0.25 for x in s).dropna()
    assert P["equal_weight"]["history"]["sharpe"] == pytest.approx((r.mean() - (1.065 ** (1 / 252) - 1)) / r.std() * 252**0.5, abs=0.03)
    with pytest.raises(InvalidInput):
        sv.port.analyse(s, 1e7, "normal", 0.1)


def test_frontier_survives_one_unsolved_point(sv, monkeypatch):
    import pandas as pd
    from pypfopt import EfficientFrontier
    real, calls = EfficientFrontier.efficient_return, []

    def flaky(self, target, **k):
        calls.append(target)
        if len(calls) == 20:
            raise RuntimeError("user_limit")
        return real(self, target, **k)
    monkeypatch.setattr(EfficientFrontier, "efficient_return", flaky)
    mu = pd.Series([0.10, 0.12, 0.14], list("abc"))
    S = pd.DataFrame([[0.04, 0.01, 0.01], [0.01, 0.06, 0.01], [0.01, 0.01, 0.09]], list("abc"), list("abc"))
    assert len(sv.port._frontier(mu, S, 0.6)) == 19


def test_portfolio_volatility_uses_signs(sv):
    f = lambda h: sv.port.expected_volatility({}, h)["money_volatility_after"]
    one, both, hedge = f({Y: 1e6}), f({Y: 1e6, "TCS.NS": 1e6}), f({Y: 1e6, "TCS.NS": -1e6})
    assert one > 0 and hedge < both


def test_recommendation_respects_every_limit(sv, user, monkeypatch):
    ref.import_bhavcopy(sv.db, bhavcopy(spot=sv.technicals(Y)["close"], step=100))  # futures make a short possible
    for sign, horizon, want in ((1, "auto", "LONG"), (1, "short", "LONG"), (-1, "short", "SHORT")):
        with monkeypatch.context() as m:
            _force(sv, m, sign)
            r = sv.recommend(Y, 1e7, horizon, user)
        assert r["action"] == want, r.get("reason")
        p, st = r["position"], r["strategy"]
        d = 1 if r["action"] == "LONG" else -1
        assert (st["entry"] - st["stop"]) * d > 0 and (st["target"] - st["entry"]) * d > 0
        assert p["loss_at_stop"] <= 1e7 * 0.005 + 1 and p["weight"] <= 0.10 and all(p["quantity"] <= v for v in p["limits"].values())
        assert r["portfolio"]["expected_volatility_after"] <= 0.021
    assert sv.db.one("SELECT COUNT(*) n FROM recommendations WHERE simulated=1")["n"] == 3


def test_no_recommendation_without_prices(sv, user, monkeypatch):
    def dead(*a, **k):
        raise DataUnavailable("feed down")
    monkeypatch.setattr(sv.p, "history", dead)
    r = sv.recommend(Y, 1e7, "auto", user)
    assert r["action"] == "NO TRADE" and "feed down" in r["reason"]


def test_no_long_term_view_without_fundamentals(sv, user, monkeypatch):
    def dead(*a, **k):
        raise DataUnavailable("no statements")
    monkeypatch.setattr(sv.p, "statements", dead)
    r = sv.recommend(Y, 1e7, "long", user)
    assert r["action"] == "NO TRADE" and "%" in r["reason"]


def _force(sv, monkeypatch, sign):
    t, f = sv.technicals(Y), sv.fundamentals(Y)
    t = t | {"score": 0.9 * sign}
    f = f | {"score": f["score"] | {"score": 95 if sign > 0 else 5}, "valuation": {"status": "UNAVAILABLE"}}
    monkeypatch.setattr(sv.rec, "t", lambda s: t)
    monkeypatch.setattr(sv.rec, "f", lambda s: f)


def test_indian_shares_are_not_shorted_overnight(sv, user, monkeypatch):
    _force(sv, monkeypatch, -1)
    r = sv.recommend(Y, 1e7, "short", user)
    assert r["action"] == "NO TRADE" and "sold short overnight" in r["reason"]
    spot = sv.technicals(Y)["close"]
    ref.import_bhavcopy(sv.db, bhavcopy(spot=spot, step=100))
    r = sv.recommend(Y, 1e7, "short", user)
    assert r["action"] == "SHORT" and r["strategy"]["instrument"] == "Futures" and r["margin"]["futures_lot_size"] == 250
    o = r["option_structure"]
    assert o["name"] == "Bear put spread" and o["payoff"]["max_loss"] < 0 < o["payoff"]["max_profit"] and not o["payoff"]["unlimited_loss"]


def test_foreign_shares_are_sized_in_rupees(sv, user, monkeypatch):
    _force(sv, monkeypatch, 1)
    a = sv.recommend(Y, 1e7, "short", user)["position"]
    monkeypatch.setattr(sv.rec, "fx", lambda s: 85.0)
    b = sv.recommend(Y, 1e7, "short", user)["position"]
    assert b["loss_at_stop"] <= 1e7 * 0.005 and b["quantity"] == pytest.approx(a["quantity"] / 85, abs=1)

    def dead(s):
        raise DataUnavailable("no rate")
    monkeypatch.setattr(sv.rec, "fx", dead)
    r = sv.recommend(Y, 1e7, "short", user)
    assert r["action"] == "NO TRADE" and r["reason"] == "no rate"


def test_tiny_capital_gives_no_trade(sv, user, monkeypatch):
    _force(sv, monkeypatch, 1)
    assert sv.recommend(Y, 100, "auto", user)["action"] == "NO TRADE"
    with pytest.raises(InvalidInput):
        sv.recommend(Y, float("nan"), "auto", user)


def test_foreign_currency_statements_are_converted(sv, monkeypatch):
    base = sv.fund.core("INFY.NS")
    st = sv.p.statements("INFY.NS")
    st.currency = "USD"
    monkeypatch.setattr(sv.p, "statements", lambda s: st)
    monkeypatch.setattr(sv.fund, "fx", lambda a, b: 85.0 if (a, b) == ("USD", "INR") else 1.0)
    sv.fund.cache.drop()
    x = sv.fund.core("INFY.NS")
    assert x["ps"][0]["revenue"] == pytest.approx(85 * base["ps"][0]["revenue"]) and x["ps"][0]["shares"] == base["ps"][0]["shares"]
    assert x["rs"][0]["pe"] == pytest.approx(base["rs"][0]["pe"] / 85) and x["rs"][0]["roe"] == pytest.approx(base["rs"][0]["roe"])


def test_banks_skip_ratios_that_do_not_apply(sv, monkeypatch):
    monkeypatch.setattr(sv.p, "info", lambda s, o=sv.p.info: o(s) | {"sector": "Financial Services", "industry": "Banks - Regional"})
    b = sv.fundamentals("HDFCBANK.NS")
    assert b["is_financial"] and b["ratios"][0]["current_ratio"] is None and b["altman"] is None and b["valuation"]["status"] == "NOT_APPLICABLE"
    assert b["score"]["score"] is not None and b["score"]["pillars"]["cash_quality"] is None


def test_new_listing_is_refused_not_guessed(sv, monkeypatch):
    monkeypatch.setattr(sv.p, "history", lambda s, *a, o=sv.p.history: o(s).tail(120))
    with pytest.raises(InsufficientData):
        sv.technicals(Y)
    with pytest.raises(InsufficientData):
        sv.volatility(Y)
