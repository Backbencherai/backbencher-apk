import { useMemo } from "react";
import { type Any, enc, useWithHistory } from "../api";
import { useStream } from "../stream";
import { Diverge, LAYOUT, Load, Plot, Status, Table, Tile, n, pct, sg, words } from "../ui";

function History({ d }: { d: Any }) {
  const { data, layout } = useMemo(() => ({
    data: [{ type: "scatter", mode: "lines", x: d.series.date, y: d.series.sigma, line: { color: "#338ced", width: 2 }, hovertemplate: "%{y:.1%}<extra></extra>" }],
    layout: { ...LAYOUT, yaxis: { ...LAYOUT.yaxis, tickformat: ".0%", rangemode: "tozero" }, margin: { l: 44, r: 8, t: 6, b: 28 } },
  }), [d]);
  return <Plot data={data} layout={layout} height={170} label="Estimated annual volatility over two years" />;
}
const CHECK: Record<string, string> = { converged: "The model fit converged", bands_calibrated: "±2σ bands contain the right share of days", beats_simple_models: "Forecasts are at least as good as simple averages" };

export function Volatility({ symbol }: { symbol: string }) {
  const st = useStream();
  const q = useWithHistory(`/volatility/${enc(symbol)}`, [st.news[symbol] ?? 0]);
  return <Load q={q} what="volatility (fitting and back-testing the models)">{(d) => {
    const v = d.validation, s = d.sentiment_model, l = d.sentiment_link, m = d.ml_check, f = d.fundamental;
    return <div className="pad">
      {q.waiting && <div className="note" role="status">The normal forecast is ready. The forecast with news follows once older headlines have been read.</div>}
      <div className="bar flat"><Status kind={v.status === "VALIDATED" ? "good" : "warn"}>{words(v.status.toLowerCase())}</Status><span className="muted">Annual volatility. Recommendations use the {d.preferred === "normal" ? "normal forecast" : "forecast with news"}.</span></div>
      {d.data_issues.length > 0 && <div className="note">{d.data_issues.join(". ")}</div>}
      <Table head={["Forecast for the next", "Normal", "With news sentiment", "News effect"]} rows={Object.values(d.forecasts).map((x: Any) => [`${x.days} trading day${x.days > 1 ? "s" : ""}`, pct(x.normal), pct(x.with_sentiment), sg(x.sentiment_effect_pts, 2, " pts")])} />
      {!q.waiting && <p className="muted">{s.status === "INSUFFICIENT_HISTORY" ? `The news forecast needs ${s.needed} sessions with company news and has ${s.news_sessions}. Older headlines are collected in the background.` : s.status === "SIGNIFICANT" ? `News adds real information here (p = ${n(s.p_value, 4)}), in the sample and on unseen dates.` : `News does not reliably improve the forecast here (p = ${n(s.p_value, 3)}${s.improves_out_of_sample ? "" : ", and no gain on unseen dates"}), so the normal forecast is preferred.`}</p>}
      <div className="tiles"><Tile label="Last 21 days">{pct(d.realised["21d"])}</Tile><Tile label="Last 63 days">{pct(d.realised["63d"])}</Tile><Tile label="Last year">{pct(d.realised["252d"])}</Tile><Tile label="Level against last year">{pct(d.percentile_1y, 0)}</Tile></div>
      <History d={d} />
      <h4>How accurate it has been ({v.horizon_days}-day forecasts on unseen dates)</h4>
      <Table head={["", "Within ±2 pts", "Average error", "Bias"]} rows={[["EGARCH", v.model], ["EGARCH with news", s.backtest?.model], ["Machine learning check", m.oos], ["Last 21 days carried forward", v.trailing_21d], ["Exponential average", v.ewma]].filter((x) => x[1]).map(([k, x]: Any) => [k, pct(x.within_2_pts, 0), `${n(x.mae_pts, 1)} pts`, sg(x.bias_pts, 1, " pts")])} />
      <p>±2σ daily bands held on <b>{pct(v.band_2sigma_coverage)}</b> of days, and {pct(v.band_2sigma_expected)} is ideal.</p>
      <ul className="checks">{Object.entries(v.checks).map(([k, ok]) => <li key={k}><Status kind={ok ? "good" : "warn"}>{CHECK[k]}{ok ? "" : ": no"}</Status></li>)}</ul>
      {!m.error && <><h4>What drives the machine learning check ({pct(m.forecast)} for 21 days)</h4><Table head={["Driver", "", "Effect on volatility"]} rows={m.drivers.slice(0, 6).map((x: Any) => [words(x.feature), <Diverge v={x.effect_pct} max={20} />, sg(x.effect_pct, 1, "%")])} /></>}
      <h4>Link between sentiment volatility and price volatility</h4>
      {l.status === "OK" || l.status === "NOT_CONVERGED" ? <><div className="tiles"><Tile label="Correlation" sub={`Rank ${n(l.spearman)}`}>{n(l.pearson)}</Tile><Tile label="Sentiment volatility leads price" sub={l.granger_p_sentiment_leads < 0.05 ? "Yes, statistically" : "No evidence"}>p = {n(l.granger_p_sentiment_leads, 3)}</Tile><Tile label="Sentiment volatility now" sub="Against its own history">{pct(l.sentiment_vol_percentile, 0)}</Tile></div>{l.status !== "OK" && <p className="muted">The sentiment EGARCH did not fully converge, so treat this as indicative.</p>}</> : <p className="muted">{l.needed ? `Needs ${l.needed} sessions with news and has ${l.sessions}.` : l.status === "FULL_VERSION_ONLY" ? "Available in the full server version." : "Could not be estimated."}</p>}
      {f.status === "OK" && <><h4>Business risk from the fundamentals engine</h4><div className="tiles"><Tile label="Business risk">{n(f.business_risk_score, 0)} / 100</Tile><Tile label="Swings in profit growth">{pct(f.profit_growth_sd)}</Tile><Tile label="Debt to equity">{n(f.debt_to_equity)}</Tile></div></>}
    </div>;
  }}</Load>;
}
