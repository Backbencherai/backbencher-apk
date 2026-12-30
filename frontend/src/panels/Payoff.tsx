import { useEffect, useMemo, useState } from "react";
import { type Any, ApiError, api } from "../api";
import { useStream } from "../stream";
import { LAYOUT, Plot, Table, Tile, money, n } from "../ui";

type Leg = { type: string; side: string; strike: string; premium: string; quantity: string };
const leg = (type: string, side: string, strike: number, premium: number): Leg => ({ type, side, strike: String(strike), premium: String(premium), quantity: "1" });
const PRESET: Record<string, (s: number, u: number) => Leg[]> = {
  "Bull call spread": (s, u) => [leg("CE", "Buy", s, 0), leg("CE", "Sell", s + 2 * u, 0)], "Bear put spread": (s, u) => [leg("PE", "Buy", s, 0), leg("PE", "Sell", s - 2 * u, 0)], "Long straddle": (s) => [leg("CE", "Buy", s, 0), leg("PE", "Buy", s, 0)],
  "Iron condor": (s, u) => [leg("PE", "Buy", s - 4 * u, 0), leg("PE", "Sell", s - 2 * u, 0), leg("CE", "Sell", s + 2 * u, 0), leg("CE", "Buy", s + 4 * u, 0)], "Covered call": (s, u) => [leg("EQ", "Buy", 0, s), leg("CE", "Sell", s + 2 * u, 0)] };

const NIFTY = "^NSEI";
export function Payoff({ symbol }: { symbol: string | null }) {
  const q = useStream().quotes[symbol ?? NIFTY];
  const [spot, setSpot] = useState(""), [vol, setVol] = useState("25"), [days, setDays] = useState("30"), [lot, setLot] = useState("1");
  const [legs, setLegs] = useState<Leg[]>([]), [r, setR] = useState<Any>(null), [err, setErr] = useState("");
  useEffect(() => { setSpot(q?.price ? String(q.price) : ""); setLegs([]); setR(null); }, [symbol, !!q]); // eslint-disable-line
  const S = Number(spot);
  const price = async (ls: Leg[]) => Promise.all(ls.map(async (g) => (g.type === "CE" || g.type === "PE" ? { ...g, premium: (await api("/option-price", { json: { spot: S, strike: Number(g.strike), days: Number(days), vol: Number(vol) / 100, kind: g.type } })).price.toFixed(2) } : g)));
  const go = (f: () => Promise<void>) => async () => { setErr(""); try { await f(); } catch (e) { setErr((e as ApiError).message); } };
  const preset = (k: string) => go(async () => { const u = Number((S * 0.02).toPrecision(1)); setLegs(await price(PRESET[k](Math.round(S / u) * u, u))); setR(null); })();
  const run = go(async () => setR(await api("/payoff", { json: { spot: S || null, legs: legs.map((g) => ({ type: g.type, strike: Number(g.strike) || null, premium: Number(g.premium), quantity: Number(g.quantity) * Number(lot) * (g.side === "Buy" ? 1 : -1) })) } })));
  const fig = useMemo(() => r && { data: [
    { type: "scatter", mode: "lines", x: r.spot, y: r.pnl.map((v: number) => Math.max(v, 0)), fill: "tozeroy", fillcolor: "rgba(0,168,136,.18)", line: { width: 0 }, hoverinfo: "skip", showlegend: false },
    { type: "scatter", mode: "lines", x: r.spot, y: r.pnl.map((v: number) => Math.min(v, 0)), fill: "tozeroy", fillcolor: "rgba(235,98,99,.18)", line: { width: 0 }, hoverinfo: "skip", showlegend: false },
    { type: "scatter", mode: "lines", x: r.spot, y: r.pnl, line: { color: "#338ced", width: 2 }, hovertemplate: "Profit or loss %{y:,.0f}<extra></extra>", showlegend: false }],
    layout: { ...LAYOUT, xaxis: { ...LAYOUT.xaxis, title: { text: "Price at expiry" } }, yaxis: { ...LAYOUT.yaxis, zeroline: true, zerolinecolor: "#9c9c9c" }, margin: { l: 70, r: 14, t: 20, b: 42 }, shapes: S ? [{ type: "line", x0: S, x1: S, yref: "paper", y0: 0, y1: 1, line: { color: "#9c9c9c", width: 1, dash: "dot" } }] : [], annotations: S ? [{ x: S, y: 1, yref: "paper", yanchor: "bottom", text: "Now", showarrow: false }] : [] } }, [r, S]);
  const ed = (i: number, k: keyof Leg) => (e: Any) => { setLegs(legs.map((g, j) => (j === i ? { ...g, [k]: e.target.value } : g))); setR(null); };
  return <div className="page"><section><h3>Payoff at expiry, {symbol ?? "Nifty 50"}</h3>
    <div className="bar flat"><label>Spot <input type="number" value={spot} onChange={(e) => setSpot(e.target.value)} style={{ width: 100 }} /></label><label>Volatility % <input type="number" value={vol} onChange={(e) => setVol(e.target.value)} style={{ width: 60 }} /></label><label>Days <input type="number" value={days} onChange={(e) => setDays(e.target.value)} style={{ width: 60 }} /></label><label>Lot size <input type="number" min="1" value={lot} onChange={(e) => setLot(e.target.value)} style={{ width: 70 }} /></label></div>
    <div className="bar flat">{Object.keys(PRESET).map((k) => <button key={k} disabled={!S} onClick={() => preset(k)}>{k}</button>)}</div>
    {!legs.length ? <p className="muted">Pick a strategy above, or add the legs yourself.</p> : <Table head={["Side", "Type", "Strike", "Price", "Lots", ""]} rows={legs.map((g, i) => [<select aria-label="Side" value={g.side} onChange={ed(i, "side")}><option>Buy</option><option>Sell</option></select>, <select aria-label="Type" value={g.type} onChange={ed(i, "type")}><option value="CE">Call</option><option value="PE">Put</option><option value="FUT">Future</option><option value="EQ">Shares</option></select>, <input aria-label="Strike" type="number" value={g.strike} disabled={g.type === "FUT" || g.type === "EQ"} onChange={ed(i, "strike")} />, <input aria-label="Price" type="number" value={g.premium} onChange={ed(i, "premium")} />, <input aria-label="Lots" type="number" min="1" value={g.quantity} onChange={ed(i, "quantity")} />, <button onClick={() => setLegs(legs.filter((_, j) => j !== i))}>Remove</button>])} />}
    <div className="bar flat"><button onClick={() => setLegs([...legs, leg("CE", "Buy", Math.round(S) || 0, 0)])}>Add leg</button><button disabled={!legs.length || !S} onClick={go(async () => setLegs(await price(legs)))}>Fill model prices</button><button className="primary" disabled={!legs.length} onClick={run}>Calculate payoff</button></div>
    <p className="muted">Model prices are European Black-Scholes values at the volatility above. Replace them with real quotes before you rely on the result.</p>
    {err && <div className="note bad" role="alert">{err}</div>}
    {r && fig && <><div className="tiles"><Tile label="Maximum profit">{r.unlimited_profit ? "Unlimited" : money(r.max_profit)}</Tile><Tile label="Maximum loss">{r.unlimited_loss ? "Unlimited" : money(r.max_loss)}</Tile><Tile label="Break-even">{r.breakevens.map((b: number) => n(b)).join(" and ") || "None"}</Tile><Tile label={r.net_premium >= 0 ? "Premium received" : "Premium paid"}>{money(Math.abs(r.net_premium))}</Tile></div><Plot data={fig.data} layout={fig.layout} height={340} label="Profit or loss at expiry" /></>}
  </section></div>;
}
