import json

import pytest
from fastapi.testclient import TestClient

from terminal.api import create_app

from .conftest import BONDS, PW, bhavcopy, workbook


@pytest.fixture
def app(settings):
    a = create_app(settings)
    for n, r in (("ann", "analyst"), ("tom", "trainer"), ("ada", "admin")):
        a.state.services.auth.create_user(n, PW, r)
    return a


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


def login(c, name):
    c.cookies.clear()
    r = c.post("/api/login", json={"username": name, "password": PW})
    assert r.status_code == 200
    return r


def test_everything_needs_a_login(app, client):
    skip = {"/api/health", "/api/login", "/api/logout", "/api/{path:path}"}
    n = 0
    for r in app.routes:
        if getattr(r, "path", "").startswith("/api") and r.path not in skip:
            url = r.path.replace("{symbol}", "TCS.NS").replace("{model_id}", "1").replace("{engine}", "technical").replace("{kind}", "bonds")
            for m in r.methods - {"HEAD"}:
                assert client.request(m, url).status_code == 401, (m, url)
                n += 1
    assert n > 25


def test_cookie_flags_and_logout(client):
    h = login(client, "ann").headers["set-cookie"]
    assert "HttpOnly" in h and "samesite=strict" in h.lower()
    assert client.get("/api/me").json()["role"] == "analyst"
    tok = client.cookies.get("bb_session")
    client.post("/api/logout")
    client.cookies.set("bb_session", tok)
    assert client.get("/api/me").status_code == 401


def test_lockout(client):
    for _ in range(5):
        assert client.post("/api/login", json={"username": "ann", "password": "wrong"}).status_code == 401
    r = client.post("/api/login", json={"username": "ANN", "password": PW})
    assert r.status_code == 401 and "Too many" in r.json()["error"]["message"]


def test_roles(client):
    login(client, "ann")
    f = {"file": ("a.xlsx", workbook({"A": [["WACC", 0.12]]}))}
    assert client.post("/api/training/uploads", files=f).status_code == 403
    assert client.post("/api/reference/bonds", files=f).status_code == 403
    assert client.get("/api/audit").status_code == 403
    login(client, "tom")
    assert client.post("/api/training/uploads", files=f).status_code == 200
    assert client.post("/api/training/models/1/decision", json={"approve": True}).status_code == 403


def test_cross_site_requests_are_refused(client):
    login(client, "ann")
    assert client.put("/api/positions", json=[], headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.put("/api/positions", json=[], headers={"Origin": "http://testserver"}).status_code == 200
    with pytest.raises(Exception):  # noqa: B017
        with client.websocket_connect("/ws", headers={"Origin": "https://evil.example"}) as w:
            w.receive_text()


def test_websocket_streams(client):
    login(client, "ann")
    with client.websocket_connect("/ws") as w:
        w.send_text("garbage")
        w.send_text(json.dumps({"symbols": ["RELIANCE.NS"], "news": "RELIANCE.NS"}))
        got = []
        while not any(m["type"] == "quote" for m in got) and len(got) < 50:
            got.append(json.loads(w.receive_text()))
        w.close()
        while w.receive()["type"] != "websocket.close":  # the server must finish tidying up before the client cancels it
            pass
    x = next(m for m in got if m["type"] == "quote")["quote"]
    assert x["symbol"] == "RELIANCE.NS" and x["price"] > 0 and x["simulated"] is True and x["state"]
    assert any(m["type"] == "error" for m in got)


def test_websocket_needs_login(client):
    with pytest.raises(Exception):  # noqa: B017
        with client.websocket_connect("/ws") as w:
            w.receive_text()


def test_engine_endpoints_return_strict_json(client):
    login(client, "ann")
    for u in ("news/TCS.NS", "sentiment/TCS.NS", "fundamentals/TCS.NS", "technicals/TCS.NS?bars=126", "volatility/TCS.NS", "instrument/TCS.NS", "history/TCS.NS?period=1y", "search?q=tcs", "status", "scorecard"):
        r = client.get(f"/api/{u}")
        assert r.status_code == 200, (u, r.text[:300])
        assert "NaN" not in r.text and "Infinity" not in r.text
    r = client.post("/api/recommend/TCS.NS", json={"capital": 1e7})
    assert r.status_code == 200 and r.json()["action"] in ("LONG", "SHORT", "NO TRADE")
    assert client.get("/api/technicals/TCS.NS/chart.png").content[:4] == b"\x89PNG"
    h = client.get("/api/portfolio/report?symbols=TCS.NS,ITC.NS&weights=0.5,0.5")
    assert h.status_code == 200 and "sandbox" in h.headers["content-security-policy"]


def test_bad_input(client):
    login(client, "ann")
    assert client.get("/api/instrument/<script>").status_code == 422
    assert client.get("/api/instrument/NOSUCH.NS").status_code == 503
    assert client.post("/api/recommend/TCS.NS", json={"capital": -5}).status_code == 422
    assert client.post("/api/recommend/TCS.NS", content='{"capital": 1e999}', headers={"Content-Type": "application/json"}).status_code == 422
    assert client.post("/api/portfolio", json={"symbols": ["A"], "capital": 1}).status_code == 422
    r = client.post("/api/login", json={"username": "x", "password": ["sekret-value"]})
    assert r.status_code == 422 and "sekret" not in r.text
    assert client.get("/api/nothing").status_code == 404


def test_reference_upload_reaches_search(client):
    login(client, "tom")
    good = BONDS.replace(b"INE002A08534", b"INE002A01018")
    assert client.post("/api/reference/bonds", files={"file": ("b.csv", good)}).json() == {"bonds": 1}
    assert client.post("/api/reference/bhavcopy", files={"file": ("f.csv", bhavcopy())}).status_code == 200
    s = client.get("/api/search?q=reliance").json()["groups"][0]
    assert {x["asset_class"] for x in s["securities"]} == {"equity", "future", "option", "bond"} and s["gaps"] == []
    for x in s["securities"]:
        assert client.get(f"/api/instrument/{x['symbol']}").status_code == 200, x


def test_positions_are_private(client):
    login(client, "ann")
    client.put("/api/positions", json=[{"symbol": "tcs.ns", "quantity": 10, "avg_price": 100}])
    assert client.get("/api/positions").json()[0]["symbol"] == "TCS.NS"
    login(client, "tom")
    assert client.get("/api/positions").json() == []


def test_audit_log_cannot_be_changed(app):
    import sqlite3
    db = app.state.services.db
    for q in ("DELETE FROM audit_log", "UPDATE audit_log SET user='x'"):
        with pytest.raises(sqlite3.IntegrityError):
            db.run(q)
