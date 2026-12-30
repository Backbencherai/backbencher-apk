import { useEffect, useMemo, useState } from "react";
import { type Any, ApiError, api, useApi } from "../api";
import { mode } from "../mode";
import { LAYOUT, Load, Plot, Table, Tile, money, n, pct, words } from "../ui";

const COLORS = ["#338ced", "#e76624", "#00a888"];
function Frontier({ d }: { d: Any }) {
  const { data, layout } = useMemo(() => {
    const pl = Object.entries<Any>(d.plans).filter(([, p]) => !p.error);
    return { data: [
      { type: "scatter", mode: "lines", name: "Efficient frontier", x: d.frontier.map((p: Any) => p.volatility), y: d.frontier.map((p: Any) => p.return), line: { color: COLORS[0], width: 2 }, hovertemplate: "%{y:.1%} return, %{x:.1%} volatility<extra>Frontier</extra>" },
      { type: "scatter", mode: "markers+text", name: "Portfolios", customdata: pl.map(([k]) => words(k)), x: pl.map(([, p]) => p.forecast_volatility), y: pl.map(([, p]) => p.expected_return), text: pl.map(([k]) => (k === "max_sharpe" || k === "min_volatility" ? words(k) : "")), textposition: "middle right", textfont: { color: "#efefef", size: 10 }, marker: { size: 10, color: COLORS[1], line: { color: "#101318", width: 2 } }, hovertemplate: "%{customdata}<br>%{y:.1%} return, %{x:.1%} volatility<extra></extra>" },
      { type: "scatter", mode: "markers", name: "Single securities", x: d.symbols.map((s: string) => d.assets[s].volatility), y: d.symbols.map((s: string) => d.assets[s].expected_return), text: d.symbols, marker: { size: 9, symbol: "diamond", color: COLORS[2], line: { color: "#101318", width: 2 } }, hovertemplate: "%{text}<br>%{y:.1%} return, %{x:.1%} volatility<extra></extra>" }],
      layout: { ...LAYOUT, hovermode: "closest", xaxis: { ...LAYOUT.xaxis, tickformat: ".1%", title: { text: "Forecast volatility" } }, yaxis: { ...LAYOUT.yaxis, tickformat: ".1%", title: { text: "Expected return" } }, margin: { l: 56, r: 20, t: 26, b: 42 } } };
  }, [d]);
  return <Plot data={data} layout={layout} height={330} label="Efficient frontier" />;
}

export function Portfolio({ symbol }: { symbol: string | null }) {
  const pos = useApi("/positions");
  const [rows, setRows] = useState<{ symbol: string; quantity: string; avg_price: string }[]>([]);
  const [msg, setMsg] = useState("");
  useEffect(() => { if (pos.data) setRows(pos.data.map((p: Any) => ({ symbol: p.symbol, quantity: String(p.quantity), avg_price: String(p.avg_price) }))); }, [pos.data]);
  const [syms, setSyms] = useState("RELIANCE.NS, HDFCBANK.NS, INFY.NS, ITC.NS, SUNPHARMA.NS");
  const [cap, setCap] = useState("10000000"), [basis, setBasis] = useState("preferred"), [mx, setMx] = useState("40"), [mine, setMine] = useState(false);
  const [s, set] = useState<{ d?: Any; e?: string; busy?: boolean }>({});
  const [plan, setPlan] = useState("max_sharpe");
  const save = async () => { try { await api("/positions", { method: "PUT", json: rows.filter((r) => r.symbol).map((r) => ({ symbol: r.symbol, quantity: Number(r.quantity), avg_price: Number(r.avg_price) })) }); setMsg("Saved"); pos.reload(); } catch (e) { setMsg((e as ApiError).message); } };
  const run = async () => { set({ busy: true }); try { const list = mine ? pos.data.filter((p: Any) => p.quantity > 0).map((p: Any) => p.symbol) : syms.split(/[\s,]+/).filter(Boolean); set({ d: await api("/portfolio", { json: { symbols: list, capital: Number(cap), basis, max_weight: Number(mx) / 100, use_positions: mine } }) }); } catch (e) { set({ e: (e as ApiError).message }); } };
  const d = s.d, p = d && (d.plans[plan]?.error ? null : d.plans[plan]);
  return <div className="page">
    <section><h3>Your holdings</h3>{mode.hosted && <p className="muted">Saved in this browser only. They are sent to the server when it needs to price them or measure risk, and are not stored there.</p>}<Load q={pos} what="holdings">{() => <>
      {!rows.length ? <p className="muted">None yet. Add what you own to see its value here and to size recommendations around it.</p> : <Table head={["Symbol", "Quantity", "Average price", "Price", "Value", "Gain", ""]} rows={rows.map((r, i) => { const live = pos.data.find((x: Any) => x.symbol === r.symbol); const ed = (k: string) => (e: Any) => setRows(rows.map((x, j) => (j === i ? { ...x, [k]: e.target.value } : x))); return [<input aria-label="Symbol" value={r.symbol} onChange={ed("symbol")} />, <input aria-label="Quantity" type="number" value={r.quantity} onChange={ed("quantity")} />, <input aria-label="Average price" type="number" value={r.avg_price} onChange={ed("avg_price")} />, n(live?.price), money(live?.value), money(live?.pnl), <button onClick={() => setRows(rows.filter((_, j) => j !== i))}>Remove</button>]; })} />}
      <div className="bar flat"><button onClick={() => setRows([...rows, { symbol: symbol ?? "", quantity: "", avg_price: "" }])}>Add holding</button><button className="primary" onClick={save}>Save holdings</button><span role="status">{msg}</span></div></>}</Load></section>
    <section><h3>Build a portfolio</h3>
      <form className="bar flat" onSubmit={(e) => { e.preventDefault(); run(); }}>
        <label className="grow">Securities <input value={syms} disabled={mine} onChange={(e) => setSyms(e.target.value)} style={{ width: "100%", minWidth: 260 }} /></label>
        <label><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} /> Use my holdings</label>
        <label>Capital ₹ <input type="number" min="1" value={cap} onChange={(e) => setCap(e.target.value)} style={{ width: 120 }} /></label><label>Most in one, % <input type="number" min="4" max="100" value={mx} onChange={(e) => setMx(e.target.value)} style={{ width: 60 }} /></label>
        <label>Volatility <select value={basis} onChange={(e) => setBasis(e.target.value)}><option value="preferred">Best validated</option><option value="normal">Normal</option><option value="with_sentiment">With news sentiment</option></select></label>
        <button className="primary" disabled={s.busy}>{s.busy ? "Optimising…" : "Build portfolio"}</button></form>
      {s.e && <div className="note bad" role="alert">{s.e}</div>}
      {d && <>{d.warnings.length > 0 && <div className="note warn">{d.warnings.join(". ")}</div>}
        <Table head={["Method", "Expected return", "Volatility", "Sharpe", "1-day 95% VaR", "Unseen-date Sharpe", "Worst fall"]} rows={Object.entries<Any>(d.plans).map(([k, x]) => x.error ? [words(k), <span className="muted">{x.error}</span>, "", "", "", "", ""] : [<button className="link" aria-pressed={plan === k} onClick={() => setPlan(k)}>{words(k)}</button>, pct(x.expected_return), pct(x.forecast_volatility), n(x.sharpe), pct(x.var_1d["95%"].forecast, 2), n(d.walk_forward[k]?.sharpe), pct(d.walk_forward[k]?.max_drawdown)])} />
        <p className="muted">Expected returns are CAPM equilibrium returns ({pct(d.assumptions.risk_free_rate)} risk-free, {pct(d.assumptions.equity_risk_premium)} equity premium). "Unseen-date" refits monthly on past data only and includes costs, for the three methods that show it. Prices to {d.as_of}.</p>
        {d.frontier.length > 0 && <Frontier d={d} />}
        {p && <><h3>{words(plan)}</h3>{p.above_cap.length > 0 && <div className="note warn">This method does not apply your cap: {p.above_cap.join(", ")} is above it.</div>}
          <Table head={["Security", "Weight", "Share of risk", "Shares", "Volatility used", "Beta"]} rows={d.symbols.map((x: string) => [x, pct(p.weights[x]), pct(p.risk_contribution[x]), n(p.shares[x], 0), `${pct(d.assets[x].volatility)} ${words(d.volatility_used[x].basis).toLowerCase()}`, n(d.assets[x].beta)])} />
          <h4>One-day loss that should not be exceeded</h4><Table head={["Confidence", "Forecast", "Historical", "Normal", "Cornish-Fisher", "Average loss beyond"]} rows={Object.entries<Any>(p.var_1d).map(([k, v]) => [k, ...[v.forecast, v.historical, v.parametric, v.cornish_fisher, v.expected_shortfall_forecast].map((x) => `${pct(x, 2)} (${money(x * d.capital)})`)])} />
          {p.var_backtest && <p className="muted">95% VaR was breached on {p.var_backtest.breaches} of {p.var_backtest.days} days, and {n(p.var_backtest.expected, 0)} were expected (p = {n(p.var_backtest.kupiec_p, 2)}).</p>}
          <h4>If you had held these weights (in-sample)</h4><div className="tiles">{[["Annual return", pct(p.history.cagr)], ["Sharpe", n(p.history.sharpe)], ["Sortino", n(p.history.sortino)], ["Worst fall", pct(p.history.max_drawdown)], ["Beta", n(p.history.beta)], ["Information ratio", n(p.history.information_ratio)], ["Tracking error", pct(p.history.tracking_error)]].map(([k, v]) => <Tile key={k} label={k}>{v}</Tile>)}</div>
          {!mode.hosted && <p><a className="btn" target="_blank" rel="noreferrer" href={`/api/portfolio/report?symbols=${d.symbols.map(encodeURIComponent).join(",")}&weights=${d.symbols.map((x: string) => p.weights[x]).join(",")}`}>Open full QuantStats report</a></p>}</>}
      </>}</section>
  </div>;
}
