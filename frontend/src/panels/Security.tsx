import { useMemo, useState } from "react";
import { type Any, enc, useApi } from "../api";
import { LAYOUT, Load, Plot, Table, Tile, money, n, pct, sg, words } from "../ui";

const PER = [["1d", "1D"], ["5d", "5D"], ["1mo", "1M"], ["6mo", "6M"], ["1y", "1Y"], ["5y", "5Y"], ["max", "Max"]];
function Line({ h }: { h: Any }) {
  const { data, layout } = useMemo(() => ({
    data: [{ type: "scatter", mode: "lines", x: h.t, y: h.close, line: { color: "#338ced", width: 2 }, hovertemplate: "%{y:,.2f}<extra></extra>" }],
    layout: { ...LAYOUT, yaxis: { ...LAYOUT.yaxis, side: "right" }, margin: { l: 8, r: 58, t: 6, b: 28 }, xaxis: { ...LAYOUT.xaxis, ...(h.interval !== "1d" && { type: "category", nticks: 6 }) } },
  }), [h]);
  return <Plot data={data} layout={layout} height={230} label="Price history" />;
}
function History({ symbol }: { symbol: string }) {
  const [p, setP] = useState("1y");
  const q = useApi(`/history/${enc(symbol)}?period=${p}`);
  return <><div className="bar flat"><span className="seg">{PER.map(([k, l]) => <button key={k} aria-pressed={p === k} onClick={() => setP(k)}>{l}</button>)}</span></div><Load q={q} what="price history">{(h) => <Line h={h} />}</Load></>;
}

export function Security({ symbol }: { symbol: string }) {
  const q = useApi(`/instrument/${enc(symbol)}`);
  return <Load q={q} what="security">{(d) => <div className="pad">
    {d.note && <div className={`note ${d.age_days > 3 ? "warn" : ""}`}>{d.note}{d.age_days > 3 && ` It is ${d.age_days} days old.`}</div>}
    {d.warning && <div className="note warn">{d.warning}</div>}
    {d.asset_class === "bond" ? <Bond d={d} /> : d.asset_class === "option_chain" ? <Chain d={d} /> : symbol.startsWith("NFO:") ? <Contract d={d} /> : <>
      <History symbol={symbol} />
      <div className="tiles"><Tile label="Open">{n(d.quote.open)}</Tile><Tile label="Day range">{n(d.quote.day_low)} – {n(d.quote.day_high)}</Tile><Tile label="Volume">{n(d.quote.volume, 0)}</Tile><Tile label="Previous close">{n(d.quote.previous_close)}</Tile><Tile label="52-week range">{n(d.details.fiftyTwoWeekLow)} – {n(d.details.fiftyTwoWeekHigh)}</Tile><Tile label="Market value">{money(d.details.marketCap, d.details.currency)}</Tile>
        <Tile label="Average volume">{n(d.details.averageVolume, 0)}</Tile><Tile label="Beta">{n(d.details.beta)}</Tile><Tile label="Held by insiders">{pct(d.details.heldPercentInsiders)}</Tile><Tile label="Held by institutions">{pct(d.details.heldPercentInstitutions)}</Tile></div></>}
  </div>}</Load>;
}
const Bond = ({ d }: Any) => { const a = d.analytics, b = d.details; return <>
  <div className="tiles"><Tile label="Clean price">{n(b.clean_price, 4)}</Tile><Tile label="Yield to maturity" sub={`${n(a.ytm_effective_annual_pct)}% effective annual`}>{n(a.ytm_pct)}%</Tile><Tile label="Current yield">{n(a.current_yield_pct)}%</Tile><Tile label="Modified duration">{n(a.modified_duration)}</Tile><Tile label="Convexity">{n(a.convexity)}</Tile><Tile label="DV01 per 100">{n(a.dv01_per_100, 4)}</Tile><Tile label="Accrued">{n(a.accrued, 4)}</Tile><Tile label="Dirty price">{n(a.dirty_price, 4)}</Tile>
    <Tile label="Coupon" sub={`${b.coupon_freq} a year, ${b.day_count}`}>{n(b.coupon_pct)}%</Tile><Tile label="Maturity">{b.maturity}</Tile><Tile label="Rating">{b.rating ?? "–"}</Tile></div>
  <h4>Remaining payments</h4><Table head={["Date", "Amount per bond"]} rows={a.cashflows.map((c: Any) => [c.date, n(c.amount)])} /></>; };
const Contract = ({ d }: Any) => { const c = d.details, a = d.analytics ?? {}; return <div className="tiles"><Tile label="Settlement">{n(c.settle)}</Tile><Tile label="Close">{n(c.close)}</Tile><Tile label="Underlying now">{n(d.live_underlying)}</Tile><Tile label="Days to expiry">{d.days_to_expiry}</Tile><Tile label="Open interest" sub={`${sg(c.oi_change, 0)} on the day`}>{n(c.open_interest, 0)}</Tile><Tile label="Volume">{n(c.volume, 0)}</Tile><Tile label="Lot size">{c.lot_size ?? "–"}</Tile>
  {Object.entries(a).map(([k, v]) => <Tile key={k} label={words(k)}>{n(v, 4)}</Tile>)}</div>; };
const Chain = ({ d }: Any) => <><div className="tiles"><Tile label="Underlying">{n(d.spot)}</Tile><Tile label="Days to expiry">{d.days_to_expiry}</Tile><Tile label="Put/call open interest">{n(d.put_call_oi)}</Tile><Tile label="Max pain">{n(d.max_pain, 0)}</Tile><Tile label="Lot size">{d.lot_size ?? "–"}</Tile></div>
  <Table left={0} head={["Call OI", "IV", "Delta", "Model", "Close", "Strike", "Close", "Model", "Delta", "IV", "Put OI"]} rows={d.rows.map((r: Any) => { const c = r.CE ?? {}, p = r.PE ?? {}; return [n(c.open_interest, 0), pct(c.iv), n(c.delta), n(c.model_price), n(c.close), <b>{n(r.strike, 0)}</b>, n(p.close), n(p.model_price), n(p.delta), pct(p.iv), n(p.open_interest, 0)]; })} /></>;
