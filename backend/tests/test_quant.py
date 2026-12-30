"""Numbers checked against independent references: arch, textbook values, closed forms and simulation."""
import math
from datetime import date

import numpy as np
import pandas as pd
import pytest
from arch import arch_model

from terminal.data.simulated import SENT_DELTA, SimulatedProvider, _path
from terminal.engines import derivatives as dv
from terminal.engines import egarchx as ex
from terminal.engines import technicals as ta_
from terminal.engines.fundamentals import dcf, growth, ratios
from terminal.engines.portfolio import var_backtest, var_table
from terminal.engines.volatility import kupiec, walk_forward
from terminal.util import InsufficientData, InvalidInput


@pytest.fixture(scope="module")
def px():
    return SimulatedProvider().history("RELIANCE.NS")


@pytest.fixture(scope="module")
def r(px):
    return np.log(px.AdjClose).diff().dropna().to_numpy() * 100


@pytest.mark.parametrize("sym", ["RELIANCE.NS", "TCS.NS", "ITC.NS"])
def test_egarch_matches_arch(sym):
    r = np.log(SimulatedProvider().history(sym).AdjClose).diff().dropna().to_numpy() * 100
    f, a = ex.fit(r), arch_model(r, vol="EGARCH", p=1, o=1, q=1, dist="t", rescale=False).fit(disp="off")
    assert f.loglik == pytest.approx(a.loglikelihood, abs=0.6)
    ref = np.sqrt(a.forecast(horizon=21, method="simulation", simulations=20000).variance.values[-1].mean())
    assert np.sqrt(f.variance_path(21, n=20000).mean()) == pytest.approx(ref, rel=0.02)


def test_egarchx_recovers_planted_news_effect(px, r):
    news = _path("RELIANCE.NS", str(px.index[-1].date()))[1].reindex(px.index).to_numpy()[1:]
    f = ex.fit(r)
    g = ex.fit(r, ((news < 0) - 0.25)[:, None].astype(float), f)
    assert ex.lr_test(f, g)[1] < 0.001
    assert g.params[5] == pytest.approx(SENT_DELTA, abs=0.08)


def test_egarchx_ignores_noise(r):
    f, ps = ex.fit(r), []
    for s in range(12):
        x = np.random.default_rng(s).standard_normal((len(r), 1))
        ps.append(ex.lr_test(f, ex.fit(r, x, f))[1])
    assert sum(p < 0.05 for p in ps) <= 3  # near the nominal 5% false positive rate


def test_egarch_forecast_uses_no_future(r):
    f = ex.fit(r[:900])
    a, b = f.refilter(r, np.zeros((len(r), 0))), r.copy()
    b[950:] *= 5
    c = f.refilter(b, np.zeros((len(r), 0)))
    np.testing.assert_allclose(a.log_var[:951], c.log_var[:951])


def test_walk_forward_bands_are_calibrated(r):
    w = walk_forward(r, None)
    assert abs(w["band_2sigma_coverage"] - w["band_2sigma_expected"]) < 0.04
    assert w["model"]["qlike"] < w["trailing_21d"]["qlike"]


def test_short_history_is_refused():
    with pytest.raises(InsufficientData):
        ex.fit(np.random.default_rng(0).standard_normal(100))


def test_kupiec():
    assert kupiec(13, 252, 0.05) > 0.8
    assert kupiec(40, 252, 0.05) < 1e-6


def test_black_scholes_textbook_and_parity():
    c, p = (dv.option_price(42, 40, 182, 0.10, 0.20, k)["price"] for k in ("CE", "PE"))  # Hull: 4.76 and 0.81
    assert c == pytest.approx(4.76, abs=0.02) and p == pytest.approx(0.81, abs=0.02)
    assert c - p == pytest.approx(42 - 40 * math.exp(-0.10 * 182 / 365), abs=1e-9)


@pytest.mark.parametrize("vol", [0.08, 0.25, 0.9])
@pytest.mark.parametrize("k", [80, 100, 125])
def test_implied_vol_round_trip(vol, k):
    px_ = dv.option_price(100, k, 60, 0.065, vol, "CE")["price"]
    if px_ - max(0, 100 - k * math.exp(-0.065 * 60 / 365)) > 1e-3:
        assert dv.implied_vol(px_, 100, k, 60, 0.065, "CE") == pytest.approx(vol, abs=1e-3)


def test_implied_vol_refuses_arbitrage_price():
    assert dv.implied_vol(1.0, 100, 80, 30, 0.065, "CE") is None


def test_bond_yields():
    d = date(2026, 6, 15)
    assert dv.bond_analytics(100, 7.5, 2, date(2031, 6, 15), d)["ytm_pct"] == pytest.approx(7.5, abs=1e-6)
    b = dv.bond_analytics(95, 7.5, 2, date(2031, 6, 15), d)
    y = b["ytm_pct"] / 200
    assert sum(3.75 / (1 + y) ** i for i in range(1, 11)) + 100 / (1 + y) ** 10 == pytest.approx(95, abs=1e-6)
    up, dn = (dv.bond_analytics(p, 7.5, 2, date(2031, 6, 15), d)["ytm_pct"] for p in (95 + b["dv01_per_100"], 95 - b["dv01_per_100"]))
    assert dn - up == pytest.approx(0.02, rel=0.01)  # one DV01 is one basis point each way


def test_payoffs_are_exact():
    p = dv.payoff([{"type": "CE", "strike": 100, "premium": 5, "quantity": 50}, {"type": "CE", "strike": 110, "premium": 2, "quantity": -50}], 102)
    assert (p["max_profit"], p["max_loss"], p["breakevens"]) == (350, -150, [103])
    s = dv.payoff([{"type": "CE", "strike": 100, "premium": 5, "quantity": -1}])
    assert s["unlimited_loss"] and s["max_loss"] is None and s["max_profit"] == 5
    st = dv.payoff([{"type": t, "strike": 100, "premium": 5, "quantity": 1} for t in ("CE", "PE")])
    assert st["breakevens"] == [90, 110] and st["max_loss"] == -10 and st["unlimited_profit"]
    eq = dv.payoff([{"type": "EQ", "strike": None, "premium": 250, "quantity": 10}])
    assert eq["breakevens"] == [250] and eq["max_loss"] == -2500 and eq["unlimited_profit"]
    with pytest.raises(InvalidInput):
        dv.payoff([{"type": "CE", "strike": None, "premium": 5, "quantity": 1}])


def test_votes_have_no_lookahead(px):
    full = ta_.votes(px, ta_.indicators(px))
    cut = px.iloc[:700]
    part = ta_.votes(cut, ta_.indicators(cut))
    pd.testing.assert_frame_equal(full.iloc[:700], part, atol=1e-9)
    assert full.iloc[250:].abs().max().max() <= 1


def test_backtest_trades_after_the_signal():
    idx = pd.bdate_range("2024-01-01", periods=60)
    o = pd.Series(100.0, idx)
    o.iloc[31:] = 110.0  # the gap is between opens 30 and 31
    p = pd.DataFrame({"Open": o, "Close": o})
    s = pd.Series(0.0, idx)
    s.iloc[30:] = 1.0  # the signal appears at the close of day 30, so the gap has been missed
    assert ta_.backtest(p, s, 0)["total_return"] == pytest.approx(0)
    s.iloc[29:] = 1.0
    assert ta_.backtest(p, s, 0)["total_return"] == pytest.approx(0.10)


def test_random_walk_has_no_edge():
    ts = []
    for i in range(20):
        g = np.random.default_rng(i)
        c = pd.Series(100 * np.exp(np.cumsum(0.01 * g.standard_normal(1000))), pd.bdate_range("2020-01-01", periods=1000))
        p = pd.DataFrame({"Open": c.shift().fillna(100), "Close": c})
        p["High"], p["Low"], p["Volume"], p["AdjClose"] = p.max(axis=1) * 1.002, p.min(axis=1) * 0.998, 1e6, c
        ts.append(ta_.backtest(p, ta_.composite(ta_.votes(p, ta_.indicators(p)), ta_.DEFAULT_WEIGHTS), 0)["t_stat"])
    assert abs(np.mean(ts)) < 0.6


def test_var_methods_agree_on_normal_data():
    r = np.random.default_rng(1).normal(0, 0.01, 50000)
    v = var_table(r, 0.01 * math.sqrt(252))["95%"]
    for k in ("historical", "parametric", "cornish_fisher", "forecast"):
        assert v[k] == pytest.approx(0.01645, rel=0.03)
    assert v["expected_shortfall"] == pytest.approx(0.0206, rel=0.03)
    assert var_backtest(r[:3000])["kupiec_p"] > 0.01


def test_dcf_perpetuity_and_guard():
    assert dcf(100, 0.05, 0.10, 0.05, 10, 0, 1) == pytest.approx(100 * 1.05 / 0.05)  # Gordon growth
    with pytest.raises(InsufficientData):
        dcf(100, 0.05, 0.05, 0.05, 10, 0, 1)


def test_ratios_stay_null_when_meaningless():
    p = dict.fromkeys(["revenue", "gross", "ebitda", "ebit", "op", "interest", "pretax", "tax", "ni", "eps", "assets", "ca", "cl", "inv", "ar", "cash", "debt", "equity", "liab", "re", "shares", "lt_debt", "cfo", "capex", "div"])
    assert all(v is None for v in ratios(p, None, False, 100.0).values())
    loss = p | {"revenue": 100, "ni": -10, "equity": -5, "assets": 50}
    x = ratios(loss, None, False, 100.0)
    assert x["pe"] is None and x["roe"] is None and x["pb"] is None and x["net_margin"] == -0.1
    assert growth(10, -5) is None
