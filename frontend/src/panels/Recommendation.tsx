import { useEffect, useState } from "react";
import { type Any, ApiError, api, enc } from "../api";
import { drawings, mode } from "../mode";
import { Diverge, Status, Table, Tile, money, n, pct, sg, words } from "../ui";

export function Recommendation({ symbol, onDone }: { symbol: string; onDone: () => void }) {
  const [cap, setCap] = useState(() => localStorage.getItem("capital") ?? "10000000");
  const [hz, setHz] = useState("auto");
  const [s, set] = useState<{ sym?: string; d?: Any; e?: string; busy?: boolean }>({});
  useEffect(() => set({}), [symbol]);
  const run = async () => {
    localStorage.setItem("capital", cap);
    set({ busy: true });
    try { const d = await api(`/recommend/${enc(symbol)}`, { json: { capital: Number(cap), horizon: hz } }); set({ d, sym: symbol });
      if (mode.hosted) { const r = (x: number[]) => x.map((v) => Math.round(v * 100) / 100), g = d.action === "NO TRADE" ? null : d.strategy; drawings.set(symbol, JSON.stringify({ entry: g?.entry, stop: g?.stop, target: g?.target, ...(d.cone && { dates: d.cone.dates, hi: r(d.cone.hi), lo: r(d.cone.lo) }) })); }
      onDone(); }
    catch (e) { set({ e: (e as ApiError).message }); }
  };
  const d = s.d?.symbol === symbol ? s.d : null;
  const fails = d?.gates.filter((g: Any) => !g.passed) ?? [];
  return <div className="pad">
    <form className="bar flat" onSubmit={(e) => { e.preventDefault(); run(); }}>
      <label>Capital ₹ <input type="number" min="1" step="any" required value={cap} onChange={(e) => setCap(e.target.value)} style={{ width: 130 }} /></label>
      <label>Horizon <select value={hz} onChange={(e) => setHz(e.target.value)}><option value="auto">Best fit</option><option value="short">Short term</option><option value="long">Long term</option></select></label>
      <button className="primary" disabled={s.busy}>{s.busy ? "Running all engines…" : "Get recommendation"}</button>
    </form>
    {s.e && <div className="note bad" role="alert">{s.e}</div>}
    {!d && !s.busy && !s.e && <div className="empty">Combines fundamentals, technicals, volatility and sentiment into one sized idea, or tells you not to trade and why.</div>}
    {d && <>
      <div className={`verdict ${d.action === "LONG" ? "up" : d.action === "SHORT" ? "down" : ""}`}><b>{d.action === "NO TRADE" ? "No trade" : words(d.action.toLowerCase())}</b><span>{d.action === "NO TRADE" ? d.reason : `${words(d.horizon)}-term, ${d.confidence_label.toLowerCase()} confidence, ${d.strategy.instrument.toLowerCase()}`}</span></div>
      {d.position && d.action !== "NO TRADE" && <>
        <div className="tiles"><Tile label="Entry">{n(d.strategy.entry)}</Tile><Tile label="Stop" sub={sg((d.strategy.stop / d.strategy.entry - 1) * 100, 1, "%")}>{n(d.strategy.stop)}</Tile><Tile label="Target" sub={sg((d.strategy.target / d.strategy.entry - 1) * 100, 1, "%")}>{n(d.strategy.target)}</Tile><Tile label="Reward to risk" sub={`Breaks even at ${pct(d.strategy.breakeven_win_rate, 0)} wins`}>{n(d.strategy.reward_to_risk, 1)}</Tile></div>
        <div className="tiles"><Tile label="Invest" sub={`${pct(d.position.weight)} of capital`}>{money(d.position.value)}</Tile><Tile label="Shares" sub={`Limited by ${words(d.position.binding_limit).toLowerCase()}`}>{n(d.position.quantity, 0)}</Tile><Tile label="Loss at stop">{money(d.position.loss_at_stop)}</Tile><Tile label="Hold for about" sub={`Review every ${d.holding.review_every_sessions}`}>{d.holding.expected_sessions} sessions</Tile></div>
        {d.position.exchange_rate !== 1 && <p className="muted">Prices are in the share's own currency. Amounts are in rupees at {n(d.position.exchange_rate)}, and exclude overseas investment limits.</p>}
        <h4>Margin (estimates)</h4>
        <div className="tiles"><Tile label="Delivery">{money(d.margin.cash_delivery)}</Tile><Tile label="Intraday">{money(d.margin.intraday_estimate)}</Tile>{d.margin.futures_lot_size && <Tile label={`Futures, lot of ${d.margin.futures_lot_size}`} sub={d.margin.one_lot_exceeds_size ? "One lot is larger than the safe size" : `${d.margin.futures_lots} lots`}>{d.margin.one_lot_exceeds_size ? "Too large" : money(d.margin.futures_estimate)}</Tile>}</div>
        <p className="muted">{d.margin.note} Exit if: {d.invalidation.toLowerCase()}.</p>
        <h4>Portfolio effect</h4>{d.portfolio.error ? <p className="muted">{d.portfolio.error}</p> : <div className="tiles"><Tile label="Expected volatility before">{pct(d.portfolio.expected_volatility_before, 2)}</Tile><Tile label="After">{pct(d.portfolio.expected_volatility_after, 2)}</Tile><Tile label="1-day 95% VaR after">{money(d.portfolio.one_day_var_95_after)}</Tile></div>}
        {d.option_structure?.status === "OK" && <><h4>Limited-risk alternative: {d.option_structure.name}, {d.option_structure.expiry}</h4><Table head={["Leg", "Strike", "Price", "Quantity"]} rows={d.option_structure.legs.map((g: Any) => [g.quantity > 0 ? "Buy" : "Sell", `${n(g.strike, 0)} ${g.type}`, n(g.premium), n(g.quantity, 0)])} /><p>Maximum loss {money(d.option_structure.payoff.max_loss)}, maximum profit {money(d.option_structure.payoff.max_profit)}. <span className="muted">End-of-day prices from {d.option_structure.price_date}.</span></p></>}
      </>}
      <h4>Evidence</h4>
      <Table head={["Engine", "", "Signal"]} rows={[...Object.entries(d.signals).map(([k, v]) => [words(k), <Diverge v={v as number} />, sg(v)]), ...Object.entries(d.missing).map(([k, v]) => [words(k), "", <span className="muted">{v as string}</span>])]} />
      {d.outlook && <><h4>Likely range (two times in three)</h4><Table head={["Trading days", "Low", "High"]} rows={Object.values(d.outlook.one_sigma_range).map((r: Any) => [r.days, n(r.low), n(r.high)])} /></>}
      <h4>Checks</h4><ul className="checks">{[...fails, ...d.gates.filter((g: Any) => g.passed)].map((g: Any) => <li key={g.name}><Status kind={g.passed ? "good" : g.blocking ? "bad" : "warn"}>{g.name}</Status> <span className="muted">{g.detail}</span></li>)}</ul>
      <p className="muted">{d.disclaimer}{!mode.hosted && ` Saved as #${d.id}.`}</p>
    </>}
  </div>;
}
