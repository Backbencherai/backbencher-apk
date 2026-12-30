import { useMemo } from "react";
import { type Any, enc, useWithHistory } from "../api";
import { useStream } from "../stream";
import { Diverge, LAYOUT, Load, Plot, Table, Tile, n, sg, tone, when, words } from "../ui";

const row = (k: string, s: Any, note?: string) => [<>{k}{note && <span className="muted"> {note}</span>}</>, <Diverge v={s.score} />, <span className={tone(s.score, 0.15)}>{sg(s.score)}</span>, s.std_error != null ? `±${n(1.96 * s.std_error)}` : "–", s.n ? `${s.stories} (${s.n})` : "0", !s.n ? "No news" : !s.reliable ? "Too few" : s.significant ? "Clear" : "Unclear"];
const HEAD = ["", "", "Score", "95% range", "Stories (articles)", "Signal"];

function Daily({ d }: { d: Any[] }) {
  const { data, layout } = useMemo(() => ({
    data: [{ type: "bar", x: d.map((r) => r.date), y: d.map((r) => r.score), marker: { color: d.map((r) => (r.score >= 0 ? "#338ced" : "#eb6263")) }, customdata: d.map((r) => r.n), hovertemplate: "%{y:+.2f} from %{customdata} articles<extra></extra>" }],
    layout: { ...LAYOUT, yaxis: { ...LAYOUT.yaxis, range: [-1.05, 1.05], zeroline: true, zerolinecolor: "#5b6472" }, margin: { l: 36, r: 8, t: 6, b: 28 } },
  }), [d]);
  return <Plot data={data} layout={layout} height={150} label="Company news tone per trading session" />;
}

export function Sentiment({ symbol }: { symbol: string }) {
  const st = useStream();
  const q = useWithHistory(`/sentiment/${enc(symbol)}`, [st.news[symbol] ?? 0]);
  return <Load q={q} what="sentiment (the first run loads the language models)">{(d) => <div className="pad">
    {q.waiting && <div className="note" role="status">This month is ready. Older news is still being read, so the mid and long term rows will fill in shortly.</div>}
    {d.degraded && <div className="note warn" role="alert">FinBERT is not running, so these scores come from the word list alone and are less reliable.</div>}
    {!d.usable && <div className="note bad" role="alert">Not used in recommendations: {d.overall.reliable ? d.feed.reason : "fewer than 5 company articles this month"}.</div>}
    <div className="tiles"><Tile label="This month" cls={tone(d.overall.score, 0.15)} sub={words(d.overall.label.toLowerCase())}>{sg(d.overall.score)}</Tile><Tile label="Last 7 days vs earlier" cls={tone(d.momentum)}>{sg(d.momentum)}</Tile>
      <Tile label="Against competitors" cls={tone(d.relative_to_competitors)}>{sg(d.relative_to_competitors)}</Tile><Tile label="Disagreement" sub="Spread of scores">{n(d.overall.dispersion)}</Tile></div>
    <h4>By age of news</h4>
    <Table head={HEAD} rows={[row("Short term", d.by_age.short, "up to 3 months"), row("Mid term", d.by_age.mid, "3 to 6 months"), row("Unassigned", d.by_age.unassigned, "6 to 12 months"), row("Long term", d.by_age.long, "over 1 year")]} />
    <h4>This month, by how long the event usually matters</h4>
    <Table head={HEAD} rows={[row("Short term", d.by_impact.short, "ratings, general"), row("Mid term", d.by_impact.mid, "results, calls, orders"), row("Long term", d.by_impact.long, "governance, legal, deals")]} />
    <h4>By topic and peer group</h4>
    <Table head={HEAD} rows={[...Object.entries(d.by_category).map(([k, v]) => row(words(k), v)), row("Competitors", d.competitors), row("Industry", d.industry)]} />
    {d.daily.length > 5 && <><h4>Tone by trading session</h4><Daily d={d.daily} /></>}
    {(d.themes.positive.length > 0 || d.themes.negative.length > 0) && <div className="two"><div><h4>Words in positive news</h4><p>{d.themes.positive.map((t: Any) => t[0]).join(", ") || "–"}</p></div><div><h4>Words in negative news</h4><p>{d.themes.negative.map((t: Any) => t[0]).join(", ") || "–"}</p></div></div>}
    <h4>Strongest articles</h4>
    <Table left={2} head={["Date", "Headline", "Score"]} rows={d.articles.filter((a: Any) => a.scope === "company").sort((a: Any, b: Any) => Math.abs(b.score) * b.confidence - Math.abs(a.score) * a.confidence).slice(0, 12).map((a: Any) => [when(a.published_at), <span className="wrap">{a.title}{a.detail.models_disagree && <span className="muted"> (models disagree)</span>}</span>, <span className={tone(a.score, 0.15)}>{sg(a.score)}</span>])} />
  </div>}</Load>;
}
