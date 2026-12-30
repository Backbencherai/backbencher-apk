import { useState } from "react";
import { enc, useApi } from "../api";
import { useStream } from "../stream";
import { Load, Status, when, words } from "../ui";

const KIND: Record<string, "good" | "warn" | "bad"> = { FRESH: "good", DEGRADED: "warn", STALE: "bad", FAILED: "bad" };

export function News({ symbol }: { symbol: string }) {
  const st = useStream();
  const q = useApi(`/news/${enc(symbol)}`, [st.news[symbol] ?? 0]);
  const [scope, setScope] = useState("all");
  const [cat, setCat] = useState("all");
  return <Load q={q} what="news">{(d) => {
    const h = st.health[symbol] ?? d.health;
    const cats = [...new Set<string>(d.articles.map((a: any) => a.category))].sort();
    const rows = d.articles.filter((a: any) => (scope === "all" || a.scope === scope) && (cat === "all" || a.category === cat));
    const rej = Object.entries(h.rejected ?? {}).map(([k, v]) => `${v} ${words(k).toLowerCase()}`).join(", ");
    return <div className="col">
      <div className="bar">
        <Status kind={KIND[h.status]} title={h.reason}>{words(h.status.toLowerCase())}</Status>
        <span className="seg">{[["all", "All"], ["company", "Company"], ["competitor", "Competitors"], ["industry", "Industry"]].map(([k, l]) => <button key={k} aria-pressed={scope === k} onClick={() => setScope(k)}>{l} {k === "all" ? d.articles.length : d.counts[k] ?? 0}</button>)}</span>
        <select aria-label="Topic" value={cat} onChange={(e) => setCat(e.target.value)}><option value="all">All topics</option>{cats.map((c) => <option key={c} value={c}>{words(c)}</option>)}</select>
        <span className="muted end">Checked {when(h.last_success)}</span>
      </div>
      {h.status !== "FRESH" && <div className={`note ${KIND[h.status]}`} role="alert">{h.reason}. {["STALE", "FAILED"].includes(h.status) && "Do not treat this list as current."}</div>}
      <div className="list">{rows.map((a: any) => <article key={a.id}>
        <time dateTime={a.published_at}>{when(a.published_at)}</time>
        <div>{a.url ? <a href={a.url} target="_blank" rel="noreferrer noopener">{a.title}</a> : a.title}
          <div className="muted">{a.publisher || a.provider} · {words(a.category)}{a.scope === "competitor" && a.about ? ` · about ${a.about}` : a.scope === "industry" ? " · industry" : ""}</div></div>
      </article>)}{!rows.length && <div className="empty">No news passed the freshness and relevance checks in the last {d.window_days} days.</div>}</div>
      {rej && <div className="foot muted">Filtered out in the last check: {rej}</div>}
    </div>;
  }}</Load>;
}
