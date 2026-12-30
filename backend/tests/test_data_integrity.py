"""Bad ticks, stale feeds, stale news, look-ahead and hostile files."""
from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from terminal import market_calendar as mc
from terminal.config import Settings
from terminal.data.provider import Quote, RawArticle, validate_ohlcv
from terminal.data.simulated import SimulatedProvider
from terminal.data.yahoo import parse_rss, parse_stream_message, parse_yf_news
from terminal.engines.news import NewsEngine, categorise, mentions
from terminal.engines.sentiment import aggregate, bucket_of
from terminal.instruments import reference as ref
from terminal.streaming import Client, Hub, TickFilter
from terminal.util import DataUnavailable, InvalidInput, TTLCache, iso, utcnow

from .conftest import BONDS, bhavcopy

T0 = datetime(2026, 12, 22, 6, 0, tzinfo=UTC)  # Tuesday 11:30 IST, NSE open


def q(px, s=0, **k):
    t = T0 + timedelta(seconds=s)
    return Quote("RELIANCE.NS", px, t, t, "x", "stream", **k)


def test_tick_filter():
    f = TickFilter()
    assert f.accept(q(100, 0, previous_close=98))
    assert f.accept(q(0, 1)) is None
    assert f.accept(q(float("nan"), 1)) is None
    assert f.accept(q(101, -5)) is None  # out of order
    assert f.accept(q(140, 2)) is None  # held
    assert f.last["RELIANCE.NS"].price == 100
    assert f.accept(q(100.5, 3)).price == 100.5  # the spike was a bad print
    assert f.accept(q(140, 4)) is None
    ok = f.accept(q(140.5, 5))  # confirmed by a second tick
    assert ok.price == 140.5 and ok.previous_close == 98
    fut = q(141, 6)
    fut.exchange_time += timedelta(minutes=5)
    assert f.accept(fut) is None


def test_quote_state_follows_exchange_time_not_receipt():
    h = Hub(SimulatedProvider(), Settings(_env_file=None))
    now = T0 + timedelta(hours=1)
    mk = lambda age: Quote("RELIANCE.NS", 1, now - timedelta(seconds=age), now, "x", "stream")
    assert [h.describe(mk(a), now)["state"] for a in (5, 600, 3000)] == ["LIVE", "DELAYED", "STALE"]
    shut = datetime(2026, 12, 22, 15, 0, tzinfo=UTC)
    close = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
    assert h.describe(Quote("RELIANCE.NS", 1, close, shut, "x", "poll"), shut)["state"] == "CLOSED"
    assert h.describe(Quote("RELIANCE.NS", 1, close - timedelta(days=1), shut, "x", "poll"), shut)["state"] == "STALE"


async def test_stream_failure_is_reported_and_polling_takes_over():
    class Dead(SimulatedProvider):
        async def stream(self, symbols, on_tick):
            raise ConnectionError("socket refused")
    h = Hub(Dead(), Settings(poll_interval_s=0.05, _env_file=None))
    c = Client()
    c.symbols = {"RELIANCE.NS"}
    h.clients.add(c)
    h.start()
    got = []
    for _ in range(40):
        got += await c.drain(0.1)
        if any(m["type"] == "quote" for m in got):
            break
    await h.stop()
    assert "socket refused" in h.stream_error and h.reconnects >= 1
    assert next(m for m in got if m["type"] == "quote")["quote"]["transport"] == "poll"


async def test_slow_client_memory_is_bounded():
    c = Client()
    for i in range(10000):
        c.quote({"symbol": "A", "price": i})
        c.event({"type": "status"})
    out = await c.drain(1)
    assert len(out) <= 101 and out[-1]["quote"]["price"] == 9999


def test_yahoo_stream_message():
    m = {"id": "RELIANCE.NS", "price": 1500.5, "time": "1798000000000", "change": 10.5, "day_volume": "123"}
    x = parse_stream_message(m, utcnow())
    assert x.previous_close == 1490 and x.volume == 123 and x.exchange_time.tzinfo
    assert parse_stream_message({"id": "A", "price": 0, "time": "1"}, utcnow()) is None
    assert parse_stream_message({"error": "bad"}, utcnow()) is None


def test_yahoo_real_protobuf_round_trip():
    import base64

    import yfinance as yf
    from yfinance.pricing_pb2 import PricingData
    p = PricingData(id="TCS.NS", price=3500.25, time=1798000000000, currency="INR", previous_close=3490)
    d = yf.AsyncWebSocket(verbose=False)._decode_message(base64.b64encode(p.SerializeToString()).decode())
    x = parse_stream_message(d, utcnow())
    assert (x.symbol, x.price, x.previous_close, x.currency) == ("TCS.NS", 3500.25, 3490, "INR")


def test_news_parsers():
    a = parse_yf_news([{"id": "1", "content": {"title": "A &amp; B", "pubDate": "2026-12-01T10:00:00Z", "summary": "<p>x</p>", "canonicalUrl": {"url": "https://e.com"}, "provider": {"displayName": "P"}}}, {"content": {"title": "no date"}}])
    assert a[0].title == "A & B" and a[0].summary == "x" and a[1].published_at is None
    r = parse_rss(b'<?xml version="1.0"?><rss><channel><item><title>Infosys wins order - Mint</title><link>https://n/1</link><pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate><source url="x">Mint</source></item></channel></rss>')
    assert r[0].title == "Infosys wins order" and r[0].publisher == "Mint" and r[0].published_at == datetime(2026, 12, 1, 10, tzinfo=UTC)


def test_ohlcv_validation():
    idx = pd.to_datetime(["2026-01-02", "2026-01-01", "2026-01-02", "2026-01-05", "2026-01-06"])
    d = pd.DataFrame({"Open": [10, 10, 10, np.nan, 10], "High": [11, 11, 11, 11, 9.0], "Low": [9, 9, 9, 9, 9.0], "Close": [10, 10, 10.5, 10, 20], "Volume": 1, "AdjClose": [10, 10, 10.5, 10, 20]}, index=idx)
    out, iss = validate_ohlcv(d, "X")
    assert len(out) == 3 and (out.High >= out.Close).all() and any("40%" in i for i in iss)


def test_partial_bar_is_excluded():
    mid = datetime(2026, 12, 22, 8, 0, tzinfo=UTC)
    assert str(mc.last_completed_session("A.NS", mid)) == "2026-12-21"
    assert str(mc.last_completed_session("A.NS", datetime(2026, 12, 22, 10, 5, tzinfo=UTC))) == "2026-12-21"  # not settled yet
    assert str(mc.last_completed_session("A.NS", datetime(2026, 12, 22, 11, 0, tzinfo=UTC))) == "2026-12-22"
    assert not mc.session_state("A.NS", datetime(2026, 12, 25, 6, 0, tzinfo=UTC))["open"]  # Christmas


def test_after_close_news_moves_to_the_next_session():
    t = pd.DatetimeIndex([datetime(2026, 12, 22, 9, 59, tzinfo=UTC), datetime(2026, 12, 22, 10, 1, tzinfo=UTC), datetime(2026, 12, 24, 12, 0, tzinfo=UTC)])
    assert [str(x.date()) for x in mc.effective_session("A.NS", t)] == ["2026-12-22", "2026-12-23", "2026-12-28"]


def test_news_gates(sv):
    now = utcnow()
    old = now - timedelta(days=31)
    f = NewsEngine.freshness
    assert f(RawArticle("x", None), now, old) == "no_timestamp"
    assert f(RawArticle("x", now + timedelta(hours=1)), now, old) == "future_timestamp"
    assert f(RawArticle("x", now - timedelta(days=40)), now, old) == "outdated"
    prof = sv.news.profile("RELIANCE.NS")
    r = sv.news._store(prof, [RawArticle("Reliance Industries profit up 10% in Q2", now), RawArticle("Reliance Industries profit up 10% in Q2 results", now), RawArticle("Reliance Industries profit up 12% in Q2", now),
                              RawArticle("Football club names new coach", now), RawArticle("BPCL wins tender for pipeline", now)], old)
    assert r["new"] == 3 and r["rejected"] == {"duplicate": 1, "irrelevant": 1}
    assert {a["scope"] for a in sv.news.articles("RELIANCE.NS", old)} == {"company", "competitor"}


def test_news_failure_is_never_shown_as_fresh(sv, monkeypatch):
    def dead(*a, **k):
        raise DataUnavailable("down")
    monkeypatch.setattr(sv.p, "news", dead)
    monkeypatch.setattr(sv.p, "web_news", dead)
    assert sv.news.feed("TCS.NS")["health"]["status"] == "FAILED"
    assert not sv.sent.analyse("TCS.NS")["usable"]
    monkeypatch.setattr(sv.p, "news", lambda *a, **k: [])
    sv.news.cache.drop()
    assert sv.news.feed("TCS.NS")["health"]["status"] == "DEGRADED"
    sv.news.health["TCS.NS"]["last_success"] -= timedelta(hours=2)
    assert sv.news.verdict("TCS.NS", None)["status"] == "STALE"


def test_alias_and_category_rules():
    assert mentions("SAIL", "SAIL posts profit") and not mentions("SAIL", "Ships sail to India")
    assert mentions("Reliance", "RELIANCE gains") and not mentions("ITC", "SWITCH")
    assert categorise("SEBI probe into fraud") == "scandal_legal" and categorise("Company wins Rs 500 crore order") == "tenders_orders" and categorise("Q3 net profit rises") == "financials"


def test_limited_is_not_bad_news(sv):
    """Regression: "Limited" is a negative Loughran-McDonald word and once made every Indian headline negative."""
    assert sv.nlp.lm_score("Reliance Industries Limited announces board meeting date") == (0.0, 0)
    assert sv.nlp.lm_score("Infosys Ltd. reports improved strong gains")[0] > 0
    assert sv.nlp.lm_score("Company accused of fraud, lawsuit filed")[0] < 0


def test_sentiment_buckets_and_errors():
    assert [bucket_of(d) for d in (1, 91, 92, 182, 200, 365, 366)] == ["short", "short", "mid", "mid", "unassigned", "unassigned", "long"]
    now = utcnow()
    mk = lambda s: {"score": s, "relevance": 1, "confidence": 1, "published_at": now.isoformat()}
    assert aggregate([], 10, now)["score"] is None
    assert not aggregate([mk(0.9)] * 3, 10, now)["reliable"]
    assert not aggregate([mk(1), mk(-1)] * 5, 10, now)["significant"]


def test_bhavcopy_import(sv):
    assert ref.import_bhavcopy(sv.db, bhavcopy())["contracts"] == 27
    g = sv.master.search("reliance")["groups"][0]
    kinds = [s["asset_class"] for s in g["securities"]]
    assert {"equity", "future", "option"} <= set(kinds) and g["gaps"] == ["No bonds loaded"]
    ch = sv.instrument(next(s["symbol"] for s in g["securities"] if s["asset_class"] == "option"))
    assert all(r["CE"]["iv"] == pytest.approx(0.25, abs=2e-3) for r in ch["rows"])
    with pytest.raises(InvalidInput, match="newer"):
        ref.import_bhavcopy(sv.db, bhavcopy(day=utcnow().date() - timedelta(days=9)))
    with pytest.raises(InvalidInput):
        ref.import_bhavcopy(sv.db, b"a,b\n1,2")


def test_bond_import_is_all_or_nothing(sv):
    good = BONDS.replace(b"INE002A08534", b"INE002A01018")
    bad = good + good.splitlines()[1].replace(b"INE002A01018", b"INE002A01019") + b"\n"
    assert ref.valid_isin("INE002A01018") and not ref.valid_isin("INE002A01019")
    with pytest.raises(InvalidInput) as e:
        ref.import_bonds(sv.db, bad, "t")
    assert e.value.detail["errors"][0]["row"] == 3 and not sv.db.one("SELECT 1 FROM bonds")
    assert ref.import_bonds(sv.db, good, "t") == {"bonds": 1}
    b = sv.instrument("BOND:INE002A01018")
    assert 7 < b["analytics"]["ytm_pct"] < 7.8 and not b["streaming"]


def test_search(sv):
    top = lambda s: sv.master.match(s)[0][1].symbol
    for s, want in {"reliance": "RELIANCE", "sbi": "SBIN", "infosys": "INFY", "relianse": "RELIANCE", "M&M": "M&M", "tcs.ns": "TCS", "zomato": "ETERNAL", "hdfc bank": "HDFCBANK"}.items():
        assert top(s) == want
    assert sv.master.search("zzqqxx")["groups"] == [] and sv.master.search("  ")["groups"] == []
    assert any(s["symbol"] == "INFY" and s["asset_class"] == "adr" for s in sv.master.search("infosys")["groups"][0]["securities"])


def test_cache_is_single_flight_and_brief_on_errors():
    from concurrent.futures import ThreadPoolExecutor
    c, n = TTLCache(error_ttl=0.05), []

    def slow():
        import time
        n.append(1); time.sleep(0.05)
        return 7
    with ThreadPoolExecutor(8) as ex:
        assert set(ex.map(lambda _: c.get("k", 5, slow), range(8))) == {7}
    assert len(n) == 1
    calls = []

    def bad():
        calls.append(1)
        raise DataUnavailable("x")
    for _ in range(3):
        with pytest.raises(DataUnavailable):
            c.get("b", 5, bad)
    assert len(calls) == 1


def test_heavy_jobs_cannot_deadlock(sv):
    """Portfolio jobs hold a permit while they run volatility jobs, which need permits too."""
    import time
    from concurrent.futures import ThreadPoolExecutor

    def inner(i):
        return sv._run(("i", i % 2), 60, lambda: time.sleep(0.05) or i)

    def outer(i):
        return sv._run(("o", i), 60, lambda: [inner(0), inner(1)])
    with ThreadPoolExecutor(12) as ex:
        fs = [ex.submit(outer if i % 2 else inner, i) for i in range(12)]
        [f.result(timeout=20) for f in fs]


def test_similar_company_names_are_not_confused():
    from terminal.engines.news import NOT_NEWS, mentions, namesakes, without
    own = ["Reliance", "RIL", "Reliance Industries"]
    rx = namesakes(own, ["Reliance Power", "Reliance Infrastructure", "Reliance Industrial Infrastructure", "Reliance Industries", "Tata Power"])
    hit = lambda t: any(mentions(a, without(rx, t)) for a in own)
    for t in ("Reliance Power Ltd. shares jump", "RELIANCE POWER hits upper circuit", "Reliance Infra wins case", "Reliance Industrial Infrastructure Q2",
              "India towards self-reliance in urea", "Growing reliance on imports", "India's Reliance on Russian Oil"):
        assert not hit(t), t
    for t in ("Reliance shares gain", "RELIANCE INDUSTRIES Q2", "Reliance Industries signs deal", "Reliance Retail opens stores", "Reliance's biogas bet",
              "Reliance and Reliance Power both fall", "Reliance power business grows"):
        assert hit(t), t
    assert NOT_NEWS.search("Reliance Share Price Today - Live NSE/BSE") and not NOT_NEWS.search("Reliance share price falls 4% after results")


def test_beta_is_measured_against_the_benchmark(sv):
    import numpy as np
    b, src = sv.fund.beta("RELIANCE.NS", {"beta": 0.147})
    assert "weekly returns" in src and 0.3 <= b <= 2.5
    m = sv.fund.beta(sv.s.benchmark + ".NS", {})  # unknown symbol still gives a finite answer
    assert np.isfinite(m[0])


def test_one_event_in_many_papers_is_one_story():
    import numpy as np

    from terminal.engines.sentiment import aggregate, stories
    now = utcnow()
    mk = lambda s, d, scope="company": {"score": s, "confidence": 1.0, "relevance": 1.0, "published_at": iso(now - timedelta(days=d)), "scope": scope}
    rows = [mk(-0.9, 1) for _ in range(30)] + [mk(0.5, 1), mk(0.5, 2), mk(0.5, 3)] + [mk(-0.9, 20)]
    vec = np.array([[1, 0, 0, 0]] * 30 + [[0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1], [1, 0, 0, 0]], float)
    k = stories(rows, vec)
    assert len(set(k[:30])) == 1 and len(set(k)) == 5  # the same words 19 days earlier are another event
    plain = aggregate(rows, None, now)["score"]
    a = aggregate([r | {"story": i} for r, i in zip(rows, k, strict=True)], None, now)
    assert a["n"] == 34 and a["stories"] == 5 and a["score"] > plain + 0.2 and a["n_effective"] < 6


def test_yesterdays_close_in_an_index_stream_is_dropped():
    """Sensex, 30 Dec 2026: Yahoo sent 81633.41, then the previous close 82181.98, then 81633.41 again."""
    f, t0 = TickFilter(), utcnow()
    tick = lambda p, i: Quote("^BSESN", p, t0 + timedelta(seconds=i), t0 + timedelta(seconds=i), "yahoo", "stream", 82181.98)
    assert f.accept(tick(81633.41, 0))
    assert f.accept(tick(82181.98, 1)) is None and f.rejected["reset_to_previous_close"] == 1
    assert f.accept(tick(81633.41, 2)).price == 81633.41
    assert f.accept(tick(82181.98, 3)) is None
    assert f.accept(tick(82181.98, 4)) is None
    assert f.accept(Quote("ITC.NS", 301, t0, t0, "yahoo", "stream", 300)) and f.accept(Quote("ITC.NS", 300, t0 + timedelta(seconds=1), t0 + timedelta(seconds=1), "yahoo", "stream", 300))  # a share can return there


def test_previous_close_is_the_session_before_and_never_an_older_one():
    from datetime import date

    from terminal.data.yahoo import previous_close
    c = pd.Series([1230.4, 1221.0, 1220.7], pd.DatetimeIndex(["2026-12-28", "2026-12-29", "2026-12-30"]))
    assert previous_close("RELIANCE.NS", c, date(2026, 12, 30)) == 1221.0
    assert previous_close("RELIANCE.NS", c.drop(c.index[1]), date(2026, 12, 30)) is None  # yesterday's bar is missing
    assert previous_close("RELIANCE.NS", c[:0], date(2026, 12, 30)) is None


def test_indian_calendar_covers_2027():
    """The library stops at 31 December 2026. Dates are from NSE circular NSE/CMTR/78111."""
    from datetime import date
    assert mc.india_holidays_known_until() >= date(2027, 12, 31)
    c = mc.IndiaCalendar(end="2027-12-31")
    days = {str(d.date()) for d in c.sessions if d.year == 2027}
    assert not days & set(mc.NSE_HOLIDAYS[2027]) and all(pd.Timestamp(d).weekday() < 5 for d in mc.NSE_HOLIDAYS[2027])
    assert len(days) == 261 - 10 and {"2027-01-01", "2027-03-23", "2027-11-01"} <= days
    old = mc.IndiaCalendar(start="2024-01-01", end="2026-12-31").sessions
    assert old.equals(mc.xc.get_calendar("XBOM", start="2024-01-01", end="2026-12-31").sessions)
    after = mc.sessions_after("RELIANCE.NS", date(2026, 12, 30), 21)
    assert len(after) == 21 and str(after[1]) == "2027-01-01" and date(2027, 1, 26) not in after
    assert mc.session_state("RELIANCE.NS", datetime(2027, 1, 4, 5, 0, tzinfo=UTC))["open"]
