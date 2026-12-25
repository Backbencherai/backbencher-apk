import { useState } from "react";
import { type Any, enc, useApi } from "../api";
import { Load, Table, Tile, money, n, pct, sg, tone, words } from "../ui";

const P = "pct", X = "x";
const RATIOS: [string, [string, string, string][]][] = [
  ["Profitability", [["gross_margin", "Gross margin", P], ["ebitda_margin", "EBITDA margin", P], ["operating_margin", "Operating margin", P], ["net_margin", "Net margin", P], ["roe", "Return on equity", P], ["roa", "Return on assets", P], ["roce", "Return on capital employed", P], ["roic", "Return on invested capital", P]]],
  ["Growth", [["revenue_growth", "Revenue growth", P], ["profit_growth", "Profit growth", P]]],
  ["Financial health", [["current_ratio", "Current ratio", X], ["quick_ratio", "Quick ratio", X], ["debt_to_equity", "Debt to equity", X], ["net_debt_to_ebitda", "Net debt to EBITDA", X], ["interest_cover", "Interest cover", X]]],
  ["Cash and efficiency", [["cash_conversion", "Operating cash to profit", X], ["fcf_margin", "Free cash flow margin", P], ["asset_turnover", "Asset turnover", X], ["receivable_days", "Receivable days", "d"], ["payout", "Dividend payout", P]]]];
const STMT: [string, [string, string][]][] = [
  ["Profit and loss", [["revenue", "Revenue"], ["gross", "Gross profit"], ["ebitda", "EBITDA"], ["op", "Operating income"], ["interest", "Interest"], ["pretax", "Profit before tax"], ["tax", "Tax"], ["ni", "Net profit"]]],
  ["Balance sheet", [["assets", "Total assets"], ["ca", "Current assets"], ["cash", "Cash and short-term investments"], ["inv", "Inventory"], ["ar", "Receivables"], ["liab", "Total liabilities"], ["cl", "Current liabilities"], ["debt", "Total debt"], ["equity", "Shareholders' equity"], ["re", "Retained earnings"]]],
  ["Cash flow", [["cfo", "Operating cash flow"], ["capex", "Capital expenditure"], ["div", "Dividends paid"]]]];
const fm = (v: unknown, k: string) => (k === P ? pct(v) : k === "d" ? n(v, 0) : n(v));

export function Fundamentals({ symbol }: { symbol: string }) {
  const q = useApi(`/fundamentals/${enc(symbol)}`);
  const [tab, setTab] = useState("Overview");
  return <Load q={q} what="fundamentals">{(d) => {
    const r = d.ratios[0], v = d.valuation, s = d.score, yr = d.periods.map((p: Any) => p.period.slice(0, 7));
    return <div className="col"><div className="bar"><span className="seg">{["Overview", "Ratios", "Statements", "Peers", "Valuation"].map((t) => <button key={t} aria-pressed={tab === t} onClick={() => setTab(t)}>{t}</button>)}</span><span className="muted end">{d.industry}</span></div>
      {d.warnings.length > 0 && <div className="note">{d.warnings.join(". ")}</div>}
      <div className="pad">
        {tab === "Overview" && <>
          <div className="tiles"><Tile label="Score" sub={s.model === "trained" ? "Firm-trained weights" : "Default weights"}>{s.score == null ? "–" : `${n(s.score, 0)} / 100`}</Tile><Tile label="Market value">{money(d.market_cap, d.currency)}</Tile><Tile label="P/E">{n(r.pe, 1)}</Tile><Tile label="P/B">{n(r.pb, 1)}</Tile><Tile label="EV/EBITDA">{n(r.ev_ebitda, 1)}</Tile><Tile label="Return on equity">{pct(r.roe)}</Tile>
            <Tile label="Dividend yield">{pct(r.dividend_yield)}</Tile><Tile label="Analyst target" sub={d.analysts.count ? `${d.analysts.count} analysts` : undefined}>{n(d.analysts.target_mean)}</Tile></div>
          <h4>What makes up the score</h4>
          <Table head={["Pillar", "", "Score", "Weight"]} rows={Object.entries(s.pillars).map(([k, x]) => [words(k), <span className="meter" aria-hidden><i style={{ width: `${(x as number) ?? 0}%` }} /></span>, n(x, 0), pct(s.weights[k], 0)])} />
          {d.is_financial && <p className="muted">For banks, lenders and insurers, working-capital, EV and cash-flow measures are left out because they do not apply.</p>}
          <div className="tiles">{d.piotroski && <Tile label="Piotroski score" sub={`${d.piotroski.tested} of 9 tests possible`}>{d.piotroski.score} / 9</Tile>}{d.altman && <Tile label="Altman Z″ (emerging markets)" sub={words(d.altman.zone.toLowerCase()) + " zone"}>{n(d.altman.z)}</Tile>}
            <Tile label="DuPont" sub="Margin × turnover × leverage">{pct(d.dupont.net_margin)} × {n(d.dupont.asset_turnover)} × {n(d.dupont.equity_multiplier)}</Tile></div>
          {d.quarters.length > 0 && <><h4>Recent quarters</h4><Table head={["Quarter", "Revenue", "Net profit"]} rows={d.quarters.map((x: Any) => [x.period, money(x.revenue, d.currency), money(x.ni, d.currency)])} /></>}
          <p className="muted">{d.summary}</p></>}
        {tab === "Ratios" && RATIOS.map(([t, xs]) => <div key={t}><h4>{t}</h4><Table head={["", ...yr]} rows={xs.map(([k, l, f]) => [l, ...d.ratios.map((x: Any) => fm(x[k], f))])} /></div>)}
        {tab === "Statements" && STMT.map(([t, xs]) => <div key={t}><h4>{t}</h4><Table head={["", ...yr]} rows={xs.map(([k, l]) => [l, ...d.periods.map((x: Any) => money(x[k], d.currency))])} /></div>)}
        {tab === "Peers" && <><h4>Against industry peers</h4><Table head={["", "This company", "Peer median", "Better than"]} rows={RATIO_CMP.map(([k, l, f]) => { const c = d.benchmarks.comparison[k]; return [l, fm(c.value, f), fm(c.median, f), c.better_than == null ? "–" : `${pct(c.better_than, 0)} of ${c.n}`]; })} />
          <h4>Peers</h4><Table head={["Company", "Market value", "P/E", "ROE", "Net margin", "Growth"]} rows={d.benchmarks.peers.map((p: Any) => (p.error ? [p.symbol, <span className="muted">{p.error}</span>, "", "", "", ""] : [p.name, money(p.market_cap, p.currency), n(p.pe, 1), pct(p.roe), pct(p.net_margin), pct(p.revenue_growth)]))} /></>}
        {tab === "Valuation" && (v.fair_value == null ? <div className="empty">{v.reason}</div> : <>
          {v.reason && <div className="note warn">{v.reason}</div>}<div className="tiles"><Tile label="Cash flow value per share">{n(v.fair_value)}</Tile><Tile label="Price">{n(v.price)}</Tile><Tile label="Difference" cls={tone(v.upside)}>{sg(v.upside * 100, 1, "%")}</Tile></div>
          <h4>Assumptions</h4><div className="tiles"><Tile label="Discount rate">{pct(v.assumptions.wacc)}</Tile><Tile label="Starting growth">{pct(v.assumptions.growth)}</Tile><Tile label="Terminal growth">{pct(v.assumptions.terminal_growth)}</Tile><Tile label="Beta" sub={v.assumptions.beta_source}>{n(v.assumptions.beta)}</Tile><Tile label="Average free cash flow">{money(v.assumptions.base_fcf, d.currency)}</Tile></div>
          <h4>Value per share if the assumptions change</h4><Table head={["Discount rate", ...v.sensitivity.terminal_growth.map((g: number) => `Terminal ${pct(g)}`)]} rows={v.sensitivity.wacc.map((w: number, i: number) => [pct(w), ...v.sensitivity.values[i].map((x: number) => n(x, 0))])} /></>)}
      </div></div>;
  }}</Load>;
}
const RATIO_CMP: [string, string, string][] = [["pe", "P/E", X], ["pb", "P/B", X], ["ev_ebitda", "EV/EBITDA", X], ["roe", "Return on equity", P], ["roic", "Return on invested capital", P], ["net_margin", "Net margin", P], ["debt_to_equity", "Debt to equity", X], ["revenue_growth", "Revenue growth", P], ["profit_growth", "Profit growth", P], ["dividend_yield", "Dividend yield", P]];
