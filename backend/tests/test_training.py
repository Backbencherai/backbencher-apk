import io
import zipfile
from datetime import timedelta

import numpy as np
import pytest

from terminal.engines import technicals as ta_
from terminal.engines import training as tr
from terminal.util import InsufficientData, InvalidInput, NotPermitted, utcnow

from .conftest import workbook

SY = ["RELIANCE", "TCS", "ITC", "SBIN", "INFY", "LT"]


@pytest.fixture(autouse=True)
def after_hours(monkeypatch):
    monkeypatch.setattr(tr, "session_state", lambda s: {"open": False})


def signals(sv, n=20, action=None):
    rows = [["Symbol", "Trade Date", "Action", "Entry"]]
    for k, s in enumerate(SY):
        px = sv.fund.prices(f"{s}.NS")[0]
        rows += [[s, px.index[-40 - 25 * i - k].to_pydatetime(), action or ("BUY" if (i + k) % 2 else "SELL"), 100] for i in range(n)]
    return rows


def test_extraction_reads_everything(sv):
    wb = workbook({"Trades": [["My firm"], [], ["Ticker", "Date", "Signal", "Entry Price", "Target Price"], ["Reliance Industries", "05/11/2025", "Buy", 100, 120], ["NOPE CORP", "05/11/2025", "Buy", 1, 2], ["TCS", "05/11/2099", "Sell", 1, 2]],
                   "DCF": [["WACC", 0.115], ["Terminal growth rate", 4.5], ["Tax rate", 25], ["Cost of equity risk free", 99]],
                   "Payoff": [["Type", "Strike", "Premium", "Qty", "Side"], ["Call", 100, 5, 50, "Buy"], ["Call", 110, 2, 50, "Sell"], [], ["Spot", "P&L"], [90, -150], [105, 100], [120, 350]]})
    x = tr.extract_workbook(wb, "a.xlsx", sv.training.resolve)
    assert [(s["symbol"], s["date"], s["action"]) for s in x["signals"]] == [("RELIANCE.NS", "2025-11-05", 1)]  # day first
    a = {k: v["value"] for k, v in x["assumptions"].items()}
    assert a == {"wacc": 0.115, "terminal_growth": 0.045, "tax_rate": 0.25}
    assert x["payoff_check"] == [{"sheet": "Payoff", "matches": True, "largest_difference": 0.0}]
    t = " ".join(x["issues"])
    assert "NOPE CORP" in t and "future" in t


def test_payoff_mistake_is_caught(sv):
    x = tr.extract_workbook(workbook({"P": [["Type", "Strike", "Premium", "Qty"], ["CE", 100, 5, 1], [], ["Spot", "Payoff"], [90, -5], [100, -5], [120, 20]]}), "a.xlsx", sv.training.resolve)
    assert not x["payoff_check"][0]["matches"] and x["payoff_check"][0]["largest_difference"] == 5


def test_hostile_or_useless_files(sv):
    up = sv.training.upload
    for data, name in ((b"x", "a.xls"), (b"not a zip", "a.xlsx"), (workbook({"A": [["hello", 1]]}), "a.xlsx"), (b"x", "a.png")):
        with pytest.raises(InvalidInput):
            up(data, name, "u")
    b = io.BytesIO(workbook({"A": [["WACC", 0.1]]}))
    with zipfile.ZipFile(b, "a") as z:
        z.writestr("xl/vbaProject.bin", b"x")
    with pytest.raises(InvalidInput, match="macros"):
        up(b.getvalue(), "a.xlsx", "u")
    with pytest.raises(InvalidInput, match="no saved result"):
        up(workbook({"A": [["WACC", "=0.1+0.01"], ["Terminal growth", 0.04]]}), "a.xlsx", "u")
    ok = workbook({"A": [["WACC", 0.1]]})
    up(ok, "../../etc/a.xlsx", "u")
    assert "/" not in sv.db.one("SELECT filename FROM uploads")["filename"]
    with pytest.raises(InvalidInput, match="already"):
        up(ok, "b.xlsx", "u")


def test_training_is_refused_in_market_hours(sv, monkeypatch):
    u = sv.training.upload(workbook({"A": [["WACC", 0.12]]}), "a.xlsx", "u")
    monkeypatch.setattr(tr, "session_state", lambda s: {"open": True})
    with pytest.raises(NotPermitted):
        sv.training.train("fundamental", [u["id"]], "u")


def test_assumptions_need_a_second_person_and_can_be_rolled_back(sv):
    Y = "RELIANCE.NS"
    before = sv.fundamentals(Y)["valuation"]["assumptions"]["wacc"]
    u = sv.training.upload(workbook({"A": [["WACC", 0.14], ["Terminal growth", 0.04]]}), "a.xlsx", "tina")
    m = sv.training.train("fundamental", [u["id"]], "tina")
    assert m["status"] == "challenger" and sv.fundamentals(Y)["valuation"]["assumptions"]["wacc"] == before
    with pytest.raises(NotPermitted):
        sv.training.decide(m["id"], True, "Tina")
    sv.training.decide(m["id"], True, "boss")
    v = sv.fundamentals(Y)["valuation"]["assumptions"]
    assert v["wacc"] == 0.14 and v["terminal_growth"] == 0.04
    sv.training.rollback("fundamental", "boss")
    assert sv.fundamentals(Y)["valuation"]["assumptions"]["wacc"] == before
    assert {"training.upload", "training.train", "training.approve", "training.rollback"} <= {a["action"] for a in sv.db.all("SELECT action FROM audit_log")}


def test_incoherent_assumptions_are_refused(sv):
    u = sv.training.upload(workbook({"A": [["WACC", 0.05], ["Terminal growth", 0.05]]}), "a.xlsx", "u")
    with pytest.raises(InvalidInput):
        sv.training.train("fundamental", [u["id"]], "u")


def test_technical_training_on_noise_is_not_promoted(sv):
    """Simulated prices have no predictable direction, so a sound process must keep the current model."""
    u = sv.training.upload(workbook({"T": signals(sv)}), "t.xlsx", "u")
    m = sv.training.train("technical", [u["id"]], "u")
    assert m["metrics"]["signals"] >= tr.MIN_TECH and m["status"] == "rejected"
    assert sv.weights() == ta_.DEFAULT_WEIGHTS
    with pytest.raises(InvalidInput):
        sv.training.decide(m["id"], True, "boss")


def test_technical_training_learns_a_real_pattern(sv, monkeypatch):
    """Plant a world where the reversion votes predict returns and the trend votes mislead."""
    real = ta_.votes

    def planted(px, ind):
        v = real(px, ind)
        fwd = px.AdjClose.shift(-11) / px.AdjClose.shift(-1) - 1
        noise = np.random.default_rng(len(px)).standard_normal(len(px)) * 0.5
        return v.assign(rsi_reversion=np.clip(np.sign(fwd.fillna(0)) * 0.6 + noise, -1, 1))
    monkeypatch.setattr(ta_, "votes", planted)
    u = sv.training.upload(workbook({"T": signals(sv)}), "t.xlsx", "u")
    m = sv.training.train("technical", [u["id"]], "u")
    assert m["status"] == "challenger" and m["metrics"]["gain_lower_90"] > 0
    assert max(m["params"]["weights"], key=lambda k: m["params"]["weights"][k]) == "rsi_reversion"


def test_too_few_examples(sv):
    u = sv.training.upload(workbook({"T": signals(sv, 2)}), "t.xlsx", "u")
    with pytest.raises(InsufficientData):
        sv.training.train("technical", [u["id"]], "u")


def test_fundamental_weights_learn_ratings(sv):
    """Ratings that depend only on valuation should shift weight there. Old ratings must be skipped."""
    rows = [["Symbol", "Date", "Score"]]
    today = utcnow().replace(tzinfo=None) - timedelta(days=5)
    cos = [c for c in sv.master.companies.values() if c.sector != "Financial Services"][:40]
    for c in cos:
        p = sv.fund.score(sv.fund.core(c.nse))["pillars"]
        rows.append([c.symbol, today, 0.5 * p["valuation"] + 0.5 * p["growth"]])
    rows.append(["TCS", utcnow().replace(tzinfo=None) - timedelta(days=400), 50])
    u = sv.training.upload(workbook({"R": rows}), "r.xlsx", "u")
    m = sv.training.train("fundamental", [u["id"]], "u")
    w = m["params"]["pillar_weights"]
    assert m["status"] == "challenger" and m["metrics"]["rmse_challenger"] < m["metrics"]["rmse_champion"]
    assert w["valuation"] + w["growth"] > 0.6 and sum(w.values()) == pytest.approx(1)
