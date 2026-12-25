"""Technicals engine. Indicators come from `ta`, the interactive chart from Plotly, the printable one from mplfinance."""
from __future__ import annotations

import io

import numpy as np
import pandas as pd

from ..util import InsufficientData, clip

BUY, SELL = 0.30, -0.30
# Default vote weights. The training engine can propose better ones; see training.py.
DEFAULT_WEIGHTS = {"trend_long": 1.0, "trend_medium": 1.0, "macd": 0.8, "adx_direction": 0.8, "breakout": 0.8, "volume_flow": 0.5, "rsi_reversion": 0.5, "band_reversion": 0.4}
C = {"up": "#00a888", "down": "#eb6263", "s1": "#338ced", "s2": "#e76624", "s4": "#d28e05", "s7": "#9887ef", "ink": "#efefef", "muted": "#9c9c9c", "grid": "#262a31", "bg": "#101318"}


def indicators(px: pd.DataFrame) -> pd.DataFrame:
    from ta.momentum import RSIIndicator, StochasticOscillator
    from ta.trend import MACD, ADXIndicator, EMAIndicator, SMAIndicator
    from ta.volatility import AverageTrueRange, BollingerBands, DonchianChannel
    from ta.volume import OnBalanceVolumeIndicator
    if len(px) < 210:
        raise InsufficientData(f"Technical signals need 210 daily bars and there are {len(px)}")
    c, h, lo, v = px.Close, px.High, px.Low, px.Volume
    bb, mac, adx, don, st = BollingerBands(c, 20, 2), MACD(c), ADXIndicator(h, lo, c), DonchianChannel(h, lo, c, 20), StochasticOscillator(h, lo, c)
    d = pd.DataFrame({"sma50": SMAIndicator(c, 50).sma_indicator(), "sma200": SMAIndicator(c, 200).sma_indicator(), "ema20": EMAIndicator(c, 20).ema_indicator(),
                      "rsi": RSIIndicator(c).rsi(), "macd": mac.macd(), "macd_signal": mac.macd_signal(), "macd_hist": mac.macd_diff(), "bb_high": bb.bollinger_hband(), "bb_low": bb.bollinger_lband(),
                      "atr": AverageTrueRange(h, lo, c).average_true_range(), "adx": adx.adx(), "di_plus": adx.adx_pos(), "di_minus": adx.adx_neg(), "don_high": don.donchian_channel_hband(),
                      "don_low": don.donchian_channel_lband(), "stoch_k": st.stoch(), "stoch_d": st.stoch_signal(), "obv": OnBalanceVolumeIndicator(c, v).on_balance_volume()}, index=px.index)
    # ta fills warm-up rows of ATR and ADX with zero. Zero would look like a real reading.
    d.loc[d.index[:14], "atr"] = np.nan
    d.loc[d.index[:28], ["adx", "di_plus", "di_minus"]] = np.nan
    return d


def votes(px: pd.DataFrame, ind: pd.DataFrame) -> pd.DataFrame:
    """Each column is a vote in [-1, 1] that uses only data up to and including that bar."""
    c, atr = px.Close, ind.atr.replace(0, np.nan)
    t = np.tanh
    di = (ind.di_plus - ind.di_minus) / (ind.di_plus + ind.di_minus).replace(0, np.nan)
    ob = ind.obv - ind.obv.rolling(20).mean()
    prev_hi, prev_lo = px.High.rolling(20).max().shift(), px.Low.rolling(20).min().shift()
    brk = (c > prev_hi).astype(float) - (c < prev_lo).astype(float)
    return pd.DataFrame({"trend_long": t((c - ind.sma200) / (6 * atr)), "trend_medium": t((ind.ema20 - ind.sma50) / (2 * atr)), "macd": t(ind.macd_hist / (0.3 * atr)),
                         "adx_direction": di * (ind.adx / 25).clip(0, 1), "breakout": brk.ewm(halflife=3).mean(), "volume_flow": t(ob / ind.obv.diff().abs().rolling(20).sum().replace(0, np.nan) * 4),
                         "rsi_reversion": ((50 - ind.rsi) / 20).where((ind.rsi > 70) | (ind.rsi < 30), 0).clip(-1, 1).where(ind.rsi.notna()),
                         "band_reversion": ((c < ind.bb_low).astype(float) - (c > ind.bb_high).astype(float)).where(ind.bb_low.notna())}, index=px.index)


def composite(v: pd.DataFrame, w: dict[str, float]) -> pd.Series:
    ws = pd.Series(w).reindex(v.columns).fillna(0)
    return (v * ws).sum(axis=1, skipna=False) / max(ws.abs().sum(), 1e-9)


def levels(px: pd.DataFrame, atr: float, k: int = 5, look: int = 252) -> dict:
    """Support and resistance from clustered swing points. A pivot needs k later bars to confirm it."""
    d = px.tail(look)
    pts = []
    for name, s, f in (("High", d.High, "max"), ("Low", d.Low, "min")):
        ext = getattr(s.rolling(2 * k + 1, center=True), f)()
        pts += [(float(p), i) for i, p in enumerate(s) if p == ext.iloc[i]]
        del name
    pts.sort()
    groups: list[list[tuple[float, int]]] = []
    for p in pts:
        if groups and p[0] - np.mean([q[0] for q in groups[-1]]) <= 0.75 * atr:
            groups[-1].append(p)
        else:
            groups.append([p])
    last = float(px.Close.iloc[-1])
    lv = [{"price": float(np.mean([p for p, _ in g])), "touches": len(g), "strength": float(sum(0.5 ** ((len(d) - i) / 126) for _, i in g))} for g in groups]
    lv = [x for x in lv if x["touches"] >= 2] or lv
    top = lambda xs: sorted(sorted(xs, key=lambda x: -x["strength"])[:4], key=lambda x: abs(x["price"] - last))  # noqa: E731
    p = px.iloc[-1]
    pv = (p.High + p.Low + p.Close) / 3
    return {"support": top([x for x in lv if x["price"] < last]), "resistance": top([x for x in lv if x["price"] > last]),
            "pivots": {"P": pv, "R1": 2 * pv - p.Low, "S1": 2 * pv - p.High, "R2": pv + p.High - p.Low, "S2": pv - p.High + p.Low}}


def backtest(px: pd.DataFrame, score: pd.Series, cost_bps: float) -> dict:
    """Decide at the close, trade at the next open. Long, short or flat, with costs on every change."""
    tgt = pd.Series(np.nan, index=score.index)
    tgt[score >= BUY], tgt[score <= SELL], tgt[score.abs() < 0.1] = 1.0, -1.0, 0.0
    pos = tgt.ffill().fillna(0).shift().fillna(0)
    oo = (px.Open.shift(-1) / px.Open - 1).fillna(0)
    cost = pos.diff().abs().fillna(0) * cost_bps / 2 / 1e4
    ok = score.shift().notna()
    net, bh = (pos * oo - cost)[ok], oo[ok]
    trades, cur, acc = [], 0.0, 1.0
    for p, g in zip(pos[ok], net, strict=True):
        if p != cur:
            if cur:
                trades.append(acc - 1)
            cur, acc = p, 1.0
        acc *= 1 + g
    eq = (1 + net).cumprod()
    sh = lambda s: float(s.mean() / s.std() * np.sqrt(252)) if s.std() > 0 else None  # noqa: E731
    t = np.array(trades)
    return {"trades": len(t), "hit_rate": float((t > 0).mean()) if len(t) else None, "avg_trade": float(t.mean()) if len(t) else None, "sharpe": sh(net), "buy_hold_sharpe": sh(bh),
            "total_return": float(eq.iloc[-1] - 1), "buy_hold_return": float((1 + bh).prod() - 1), "max_drawdown": float((eq / eq.cummax() - 1).min()), "cost_bps_round_trip": cost_bps,
            "t_stat": float(net.mean() / net.std() * np.sqrt(len(net))) if net.std() > 0 else None}


def analyse(px: pd.DataFrame, weights: dict[str, float], cost_bps: float) -> dict:
    ind = indicators(px)
    v = votes(px, ind)
    sc = composite(v, weights)
    if not np.isfinite(sc.iloc[-1]):
        raise InsufficientData("The latest technical score cannot be computed")
    s, last = float(sc.iloc[-1]), ind.iloc[-1]
    st = pd.Series(np.where(sc >= BUY, 1, np.where(sc <= SELL, -1, 0)), index=sc.index)
    flips = st[(st != st.shift()) & (st != 0) & sc.shift().notna()]
    W = sum(abs(x) for x in weights.values())
    return {"as_of": str(px.index[-1].date()), "close": float(px.Close.iloc[-1]), "score": clip(s, -1, 1), "signal": "BUY" if s >= BUY else "SELL" if s <= SELL else "NEUTRAL",
            "votes": [{"name": k, "vote": float(v[k].iloc[-1]), "weight": weights.get(k, 0), "contribution": float(v[k].iloc[-1] * weights.get(k, 0) / W)} for k in v],
            "indicators": last.to_dict(), "levels": levels(px, float(last.atr)), "backtest": backtest(px, sc, cost_bps),
            "recent_signals": [{"date": str(d.date()), "signal": "BUY" if x > 0 else "SELL", "close": float(px.Close[d])} for d, x in flips.tail(12).items()]}


def figure(px: pd.DataFrame, res: dict, bars: int = 252, overlays: tuple[str, ...] = ("sma50", "sma200", "bands", "levels", "signals"), strategy: dict | None = None, cone: dict | None = None) -> dict:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    full = indicators(px)
    d, ind = px.tail(bars), full.tail(bars)
    f = make_subplots(rows=4, cols=1, shared_xaxes=True, vertical_spacing=0.025, row_heights=[0.58, 0.12, 0.14, 0.16])
    f.add_trace(go.Candlestick(x=d.index, open=d.Open, high=d.High, low=d.Low, close=d.Close, name="Price", showlegend=False, increasing={"line": {"color": C["up"], "width": 1}, "fillcolor": C["up"]},
                               decreasing={"line": {"color": C["down"], "width": 1}, "fillcolor": C["down"]}), 1, 1)

    def line(y, name, color, row=1, **k):
        f.add_trace(go.Scatter(x=d.index, y=y, name=name, mode="lines", line={"color": color, "width": k.pop("width", 1.5), "dash": k.pop("dash", "solid")}, showlegend=k.pop("legend", row == 1), **k), row, 1)
    if "bands" in overlays:
        line(ind.bb_high, "Bollinger", C["muted"], width=1, dash="dot", legendgroup="bb", hoverinfo="skip")
        line(ind.bb_low, "Bollinger low", C["muted"], width=1, dash="dot", legend=False, legendgroup="bb", fill="tonexty", fillcolor="rgba(156,156,156,0.06)", hoverinfo="skip")
    for k, n, col in (("ema20", "EMA 20", C["s7"]), ("sma50", "SMA 50", C["s1"]), ("sma200", "SMA 200", C["s2"])):
        if k in overlays:
            line(ind[k], n, col)
    if "levels" in overlays:
        for kind, col in (("support", C["up"]), ("resistance", C["down"])):
            for i, z in enumerate(res["levels"][kind][:3]):
                f.add_hline(y=z["price"], line={"color": col, "width": 1, "dash": "dash"}, opacity=0.55, row=1, col=1, annotation_text=f"{kind[0].upper()}{i + 1} {z['price']:,.2f}",
                            annotation_position="top left", annotation_font={"size": 10, "color": C["muted"]}, annotation_bgcolor=C["bg"])
    if "signals" in overlays:
        for s, sym, col, off in (("BUY", "triangle-up", C["up"], 0.985), ("SELL", "triangle-down", C["down"], 1.015)):
            g = [x for x in res["recent_signals"] if x["signal"] == s and pd.Timestamp(x["date"]) >= d.index[0]]
            if g:
                ds = [pd.Timestamp(x["date"]) for x in g]
                f.add_trace(go.Scatter(x=ds, y=[(d.Low if s == "BUY" else d.High)[t] * off for t in ds], mode="markers", name=f"{s.title()} signal", marker={"symbol": sym, "size": 11, "color": col, "line": {"color": C["bg"], "width": 2}}), 1, 1)
    if cone:
        x = [d.index[-1], *pd.to_datetime(cone["dates"])]
        p = res["close"]
        f.add_trace(go.Scatter(x=x, y=[p, *cone["hi"]], mode="lines", line={"color": C["s4"], "width": 1}, showlegend=False, hoverinfo="skip"), 1, 1)
        f.add_trace(go.Scatter(x=x, y=[p, *cone["lo"]], mode="lines", line={"color": C["s4"], "width": 1}, fill="tonexty", fillcolor="rgba(210,142,5,0.14)", name="1σ forecast range"), 1, 1)
    if strategy and strategy.get("entry"):
        for k, n, col in (("entry", "Entry", C["s1"]), ("stop", "Stop", C["down"]), ("target", "Target", C["up"])):
            if strategy.get(k):
                f.add_hline(y=strategy[k], line={"color": col, "width": 2}, row=1, col=1, annotation_text=f"{n} {strategy[k]:,.2f}", annotation_position="bottom right", annotation_font={"size": 11, "color": C["ink"]}, annotation_bgcolor=C["bg"])
    f.add_trace(go.Bar(x=d.index, y=d.Volume, name="Volume", marker={"color": "#5b6472", "line": {"width": 0}}, showlegend=False), 2, 1)
    line(ind.rsi, "RSI", C["s1"], 3)
    for y in (30, 70):
        f.add_hline(y=y, line={"color": C["muted"], "width": 1, "dash": "dot"}, row=3, col=1)
    f.add_trace(go.Bar(x=d.index, y=ind.macd_hist, name="MACD histogram", marker={"color": np.where(ind.macd_hist >= 0, C["up"], C["down"]).tolist(), "line": {"width": 0}}, showlegend=False), 4, 1)
    line(ind.macd, "MACD", C["s1"], 4)
    line(ind.macd_signal, "MACD signal", C["s2"], 4)
    allb = pd.bdate_range(d.index[0], d.index[-1])
    f.update_xaxes(gridcolor=C["grid"], rangeslider_visible=False, rangebreaks=[{"bounds": ["sat", "mon"]}, {"values": [str(x.date()) for x in allb.difference(d.index)]}], showspikes=True, spikemode="across", spikethickness=1, spikecolor=C["muted"], spikedash="dot")
    f.update_yaxes(gridcolor=C["grid"], zeroline=False, side="right")
    for i, n in enumerate(("Price", "Volume", "RSI 14", "MACD"), 1):
        f.update_yaxes(title={"text": n, "font": {"size": 10}}, row=i, col=1, **({} if i == 1 else {"nticks": 4}))
    f.update_layout(paper_bgcolor=C["bg"], plot_bgcolor=C["bg"], font={"color": C["muted"], "size": 11}, margin={"l": 8, "r": 8, "t": 28, "b": 24}, hovermode="x unified", dragmode="pan", bargap=0.15,
                    legend={"orientation": "h", "y": 1.0, "yanchor": "bottom", "x": 0}, hoverlabel={"bgcolor": "#1a1e25", "font": {"color": C["ink"]}})
    import json
    return json.loads(f.to_json())


def png(px: pd.DataFrame, title: str, bars: int = 180) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import mplfinance as mpf
    d, ind = px.tail(bars), indicators(px).tail(bars)
    buf = io.BytesIO()
    mpf.plot(d, type="candle", volume=True, style="yahoo", axtitle=title, figsize=(13, 8), tight_layout=True, datetime_format="%d %b %y",
             addplot=[mpf.make_addplot(ind.sma50, color="#257de0", label="SMA 50"), mpf.make_addplot(ind.sma200, color="#f47230", label="SMA 200"), mpf.make_addplot(ind.rsi, panel=2, color="#6a4ce2", ylabel="RSI 14")],
             savefig={"fname": buf, "dpi": 150, "format": "png"})
    return buf.getvalue()
