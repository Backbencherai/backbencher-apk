import { useState } from "react";
import { enc, useApi } from "../api";
import { drawings, mode } from "../mode";
import { Diverge, Load, Plot, Status, Table, Tile, n, pct, sg, tone, words } from "../ui";

const OV: [string, string][] = [["ema20", "EMA 20"], ["sma50", "SMA 50"], ["sma200", "SMA 200"], ["bands", "Bollinger"], ["levels", "Support / resistance"], ["signals", "Signals"]];

export function Technicals({ symbol, tick }: { symbol: string; tick: number }) {
  const [bars, setBars] = useState(126);
  const [ov, setOv] = useState(["sma50", "sma200", "levels", "signals"]);
  const [view, setView] = useState<"chart" | "signals">("chart");
  const q = useApi(`/technicals/${enc(symbol)}?bars=${bars}&overlays=${ov.join(",")}${drawings.has(symbol) ? `&drawing=${enc(drawings.get(symbol)!)}` : ""}`, [tick]);
  return <Load q={q} what="chart">{(d) => {
    const b = d.backtest, i = d.indicators;
    return <div className="col">
      <div className="bar">
        <Status kind={d.signal === "BUY" ? "good" : d.signal === "SELL" ? "bad" : "idle"}>{d.signal} {sg(d.score)}</Status>
        <span className="seg">{([["chart", "Chart"], ["signals", "Signals"]] as const).map(([k, l]) => <button key={k} aria-pressed={view === k} onClick={() => setView(k)}>{l}</button>)}</span>
        {view === "chart" && <><span className="seg">{[[63, "3M"], [126, "6M"], [252, "1Y"], [756, "3Y"]].map(([k, l]) => <button key={k} aria-pressed={bars === k} onClick={() => setBars(k as number)}>{l}</button>)}</span>
          <details className="menu"><summary>Overlays</summary><div>{OV.map(([k, l]) => <label key={k}><input type="checkbox" checked={ov.includes(k)} onChange={() => setOv(ov.includes(k) ? ov.filter((x) => x !== k) : [...ov, k])} />{l}</label>)}</div></details>
          {!mode.hosted && <a className="btn" href={`/api/technicals/${enc(symbol)}/chart.png`} target="_blank" rel="noreferrer">PNG</a>}</>}
        <span className="muted end">Close of {d.as_of}{d.model === "trained" && " · firm-trained weights"}</span>
      </div>
      {d.data_issues.length > 0 && <div className="note">{d.data_issues.join(". ")}</div>}
      {view === "chart" ? <div className="grow"><Plot data={d.figure.data} layout={d.figure.layout} label={`Price chart of ${symbol}`} /></div> : <div className="pad">
        <Table head={["Vote", "", "Reading", "Weight", "Adds"]} rows={d.votes.map((v: any) => [words(v.name), <Diverge v={v.vote} />, sg(v.vote), n(v.weight), <span className={tone(v.contribution)}>{sg(v.contribution, 3)}</span>])} />
        <h4>This rule on this security, after {b.cost_bps_round_trip} bps costs</h4>
        <div className="tiles"><Tile label="Return" cls={tone(b.total_return)} sub={`Buy and hold ${pct(b.buy_hold_return)}`}>{pct(b.total_return)}</Tile><Tile label="Sharpe" sub={`Buy and hold ${n(b.buy_hold_sharpe)}`}>{n(b.sharpe)}</Tile>
          <Tile label="Winning trades" sub={`${b.trades} trades`}>{pct(b.hit_rate, 0)}</Tile><Tile label="Worst fall">{pct(b.max_drawdown)}</Tile><Tile label="t-statistic" sub="Above 2 is notable">{n(b.t_stat)}</Tile></div>
        <h4>Levels</h4>
        <Table head={["Level", "Price", "Touches", "Distance"]} rows={[...d.levels.resistance.map((x: any) => ["Resistance", x]), ...d.levels.support.map((x: any) => ["Support", x])].sort((a, z) => z[1].price - a[1].price).map(([k, x]) => [k, n(x.price), x.touches, sg((x.price / d.close - 1) * 100, 1, "%")])} />
        <h4>Indicators</h4>
        <div className="tiles">{[["RSI 14", i.rsi], ["ADX", i.adx], ["ATR", i.atr], ["Stochastic %K", i.stoch_k], ["MACD", i.macd], ["SMA 200", i.sma200]].map(([k, v]) => <Tile key={k} label={k}>{n(v)}</Tile>)}</div>
      </div>}
    </div>;
  }}</Load>;
}
