"""Compact mode against the full libraries it stands in for."""
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from terminal.compact import egarch, optimise, options, trees
from terminal.config import Settings
from terminal.engines import derivatives as dv
from terminal.engines import egarchx as ex
from terminal.engines.portfolio import PortfolioEngine


@pytest.fixture(scope="module")
def rets():
    g = np.random.default_rng(3)
    mkt = stats.t.rvs(5, size=750, random_state=g) * 0.007
    beta, idio = np.array([0.6, 0.9, 1.1, 1.3, 0.8, 1.0]), np.array([0.012, 0.009, 0.014, 0.018, 0.008, 0.011])
    x = mkt[:, None] * beta + stats.t.rvs(6, size=(750, 6), random_state=g) * idio + 0.0004
    return pd.DataFrame(x, pd.bdate_range("2023-01-02", periods=750), list("ABCDEF"))


@pytest.fixture(scope="module")
def full(rets):
    e = PortfolioEngine(Settings(_env_file=None), None, None)
    S = e._cov(rets, {})
    b = pd.Series([0.6, 0.9, 1.1, 1.3, 0.8, 1.0], rets.columns)
    mu = 0.065 + b * 0.07
    return e, mu, S, e._weights(mu, S, rets, 0.35)


def test_covariance(rets, full):
    pd.testing.assert_frame_equal(optimise.covariance(rets, 252), full[2], rtol=1e-9)


@pytest.mark.parametrize("name", ["max_sharpe", "min_volatility", "risk_parity", "min_cvar", "hierarchical_risk_parity"])
def test_weights_match_the_libraries(rets, full, name):
    _, mu, S, W = full
    got = {"max_sharpe": lambda: optimise.max_sharpe(mu, S, 0.35, 0.065), "min_volatility": lambda: optimise.min_volatility(S, 0.35), "risk_parity": lambda: optimise.risk_parity(S),
           "min_cvar": lambda: optimise.min_cvar(rets, 0.35), "hierarchical_risk_parity": lambda: optimise.hierarchical_risk_parity(rets)}[name]()
    assert sum(got.values()) == pytest.approx(1, abs=1e-4)
    assert [got[c] for c in rets] == pytest.approx([W[name][c] for c in rets], abs=2e-3)


def test_frontier_matches(full):
    e, mu, S, _ = full
    a, b = optimise.frontier(mu, S, 0.35), e._frontier(mu, S, 0.35)
    assert len(a) == 20 and abs(len(a) - len(b)) <= 1
    assert [p["volatility"] for p in a[:len(b)]] == pytest.approx([p["volatility"] for p in b], abs=1e-4)


def test_nothing_is_invented_when_no_portfolio_beats_cash(full):
    _, mu, S, _ = full
    with pytest.raises(ValueError, match="risk-free"):
        optimise.max_sharpe(mu * 0, S, 0.35, 0.065)


def test_metrics_match_quantstats(rets, full):
    r, b = rets.mean(axis=1), rets["A"]
    want, got = full[0]._metrics(r, b), optimise.metrics(r, b, 0.065)
    assert {k: got[k] for k in want} == pytest.approx(want, rel=2e-3)


@pytest.mark.parametrize("kind", ["CE", "PE"])
@pytest.mark.parametrize("strike,days,vol", [(1000, 30, 0.25), (1100, 7, 0.4), (850, 180, 0.18)])
def test_options_match_quantlib(kind, strike, days, vol):
    want, got = dv.option_price(1000, strike, days, 0.065, vol, kind), options.price(1000, strike, days, 0.065, vol, kind)
    assert got == pytest.approx(want, rel=1e-6, abs=1e-9)
    assert options.implied_vol(want["price"], 1000, strike, days, 0.065, kind) == pytest.approx(vol, abs=1e-5)


def test_no_volatility_for_an_impossible_price():
    assert options.implied_vol(1500, 1000, 1000, 30, 0.065, "CE") is None
    assert dv.implied_vol(1500, 1000, 1000, 30, 0.065, "CE") is None


@pytest.mark.parametrize("compiled", [True, False])
def test_egarch_loops_match_numba(compiled, tmp_path, monkeypatch):
    if compiled:
        so = tmp_path / "libegarch.so"
        subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", so, egarch.LIB.with_name("egarch.c"), "-lm"], check=True)
        monkeypatch.setattr(egarch, "LIB", so)
        monkeypatch.setattr(egarch, "_lib", egarch._load())
        assert egarch._lib
    else:
        monkeypatch.setattr(egarch, "_lib", None)
    g = np.random.default_rng(1)
    r, x, p = g.standard_t(6, 900), g.normal(size=(900, 2)), np.array([0.03, 0.01, 0.14, -0.06, 0.97, 0.05, -0.02])
    a, b = np.empty(901), np.empty(901)
    ex._filter(p, r, x, 0.2, 0.76, a)
    egarch.filter_(p, r, x, 0.2, 0.76, b)
    np.testing.assert_allclose(a, b, rtol=1e-10)
    z = g.standard_t(6, (400, 21))
    np.testing.assert_allclose(ex._simulate(p, 0.4, x[5], np.array([0.5, 0.2]), 0.76, z), egarch.simulate(p, 0.4, x[5], np.array([0.5, 0.2]), 0.76, z), rtol=1e-10)


def test_tree_explanations_match_shap():
    import shap
    from sklearn.ensemble import GradientBoostingRegressor
    g = np.random.default_rng(2)
    X = g.normal(size=(600, 6))
    m = GradientBoostingRegressor(n_estimators=60, max_depth=2, learning_rate=0.05, subsample=0.7, random_state=0).fit(X, X[:, 0] * X[:, 1] + np.abs(X[:, 2]) + g.normal(size=600) * 0.1)
    np.testing.assert_allclose(trees.shap_values(m, X[3]), np.ravel(shap.TreeExplainer(m).shap_values(X[[3]])), atol=1e-6)


HEAVY = ("torch", "transformers", "sentence_transformers", "spacy", "numba", "QuantLib", "riskfolio", "pypfopt", "cvxpy", "quantstats", "shap", "statsmodels", "arch", "matplotlib", "mplfinance", "plotly")


def test_compact_mode_never_loads_the_large_libraries(tmp_path):
    """Run every engine in a process where importing one of them is an error."""
    code = f"""
import sys
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in {HEAVY!r}: raise ModuleNotFoundError("blocked " + name)
sys.meta_path.insert(0, Block())
from fastapi.testclient import TestClient
from terminal.api import create_app
from terminal.config import Settings
c = TestClient(create_app(Settings(data_provider="simulated", enable_transformers=False, auto_reference=False, _env_file=None)))
me = c.get("/api/me").json(); assert me["hosted"] and not me["password"], me
for p in ("technicals/RELIANCE.NS", "news/RELIANCE.NS", "sentiment/RELIANCE.NS", "fundamentals/RELIANCE.NS", "volatility/RELIANCE.NS", "instrument/RELIANCE.NS", "status", "market?symbols=RELIANCE.NS,TCS.NS", "quotes?symbols=RELIANCE.NS"):
    r = c.get("/api/" + p); assert r.status_code == 200, (p, r.text[:400])
own = [{{"symbol": "TCS.NS", "quantity": 10, "avg_price": 100}}]
r = c.post("/api/recommend/RELIANCE.NS", json={{"capital": 1e7, "positions": own}}); assert r.status_code == 200, r.text[:400]
r = c.post("/api/positions/value", json=own); assert r.json()[0]["value"] > 0, r.text
r = c.post("/api/portfolio", json={{"symbols": ["RELIANCE.NS", "TCS.NS", "ITC.NS"], "capital": 1e7, "max_weight": 0.5}}); assert r.status_code == 200, r.text[:400]
bad = [k for k, v in r.json()["plans"].items() if "error" in v]; assert not bad, bad
assert c.get("/api/training").status_code == 403 and c.get("/api/recommendations").status_code == 403
"""
    import os
    env = os.environ | {"TERMINAL_COMPACT": "1", "TERMINAL_DATA_DIR": str(tmp_path)}
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-3000:]
