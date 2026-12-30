import { type ReactNode, useEffect, useRef, useState } from "react";
import type { Any, ApiError } from "./api";

const ok = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
export const n = (x: unknown, d = 2) => (ok(x) ? x.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }) : "–");
export const pct = (x: unknown, d = 1) => (ok(x) ? `${(x * 100).toFixed(d)}%` : "–");
export const sg = (x: unknown, d = 2, suf = "") => (ok(x) ? `${x > 0 ? "+" : ""}${x.toFixed(d)}${suf}` : "–");
export const money = (x: unknown, cur = "INR") => {
  if (!ok(x)) return "–";
  const a = Math.abs(x), s = x < 0 ? "-" : "";
  if (cur === "INR") return a >= 1e12 ? `${s}₹${(a / 1e12).toFixed(2)} L cr` : a >= 1e7 ? `${s}₹${n(a / 1e7, a >= 1e10 ? 0 : 2)} cr` : a >= 1e5 ? `${s}₹${(a / 1e5).toFixed(2)} L` : `${s}₹${n(a, 0)}`;
  return `${s}${cur} ${a >= 1e9 ? (a / 1e9).toFixed(2) + " bn" : a >= 1e6 ? (a / 1e6).toFixed(2) + " mn" : n(a, 0)}`;
};
export const when = (s?: string | null) => (s ? new Date(s).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) : "–");
const NAMES: Record<string, string> = { cvar: "CVaR", sharpe: "Sharpe", finbert: "FinBERT", nltk: "NLTK", spacy: "spaCy", wacc: "WACC" };
export const words = (s: string) => { const t = s.replace(/_/g, " ").replace(/[a-z]+/g, (w) => NAMES[w] ?? w); return /^spaCy/.test(t) ? t : t[0].toUpperCase() + t.slice(1); };
export const tone = (x: unknown, t = 0) => (ok(x) ? (x > t ? "up" : x < -t ? "down" : "") : "");

const ICON: Record<string, string> = { good: "●", warn: "▲", bad: "■", idle: "○" };
export function Status({ kind, children, title }: { kind: "good" | "warn" | "bad" | "idle"; children: ReactNode; title?: string }) {
  return <span className={`status ${kind}`} title={title}><i aria-hidden>{ICON[kind]}</i>{children}</span>;
}
export function Tile({ label, children, sub, cls = "" }: { label: string; children: ReactNode; sub?: ReactNode; cls?: string }) {
  return <div className="tile"><div className="tl">{label}</div><div className={`tv ${cls}`}>{children}</div>{sub != null && <div className="ts">{sub}</div>}</div>;
}
function Loading({ what }: { what: string }) {
  const [slow, set] = useState(false);
  useEffect(() => { const t = setTimeout(() => set(true), 5000); return () => clearTimeout(t); }, []);
  return <div className="empty loading" role="status"><span>Loading {what}…</span><i aria-hidden />{slow && <span>The first look at a security takes longer, because everything is fetched and calculated fresh.</span>}</div>;
}
export function Load({ q, children, what }: { q: { data: Any; error: ApiError | null; loading: boolean; reload: () => void }; children: (d: Any) => ReactNode; what: string }) {
  if (!q.data && q.loading) return <Loading what={what} />;
  if (!q.data && q.error) return <div className="empty" role="alert"><b>{q.error.message}</b><button onClick={q.reload}>Try again</button></div>;
  if (!q.data) return null;
  return <>{q.error && <div className="note bad" role="alert">Showing earlier data. Refresh failed: {q.error.message}</div>}{children(q.data)}</>;
}
export function Table({ head, rows, left = 1 }: { head: ReactNode[]; rows: ReactNode[][]; left?: number }) {
  return <div className="scroll-x"><table><thead><tr>{head.map((h, i) => <th key={i} className={i < left ? "l" : ""}>{h}</th>)}</tr></thead>
    <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className={j < left ? "l" : ""}>{c}</td>)}</tr>)}</tbody></table></div>;
}
/** Bar around a zero line, for scores from -1 to 1. */
export function Diverge({ v, max = 1 }: { v: number | null; max?: number }) {
  const w = ok(v) ? Math.min(Math.abs(v) / max, 1) * 50 : 0;
  return <span className="div" aria-hidden><i className={ok(v) && v < 0 ? "neg" : "pos"} style={{ width: `${w}%`, left: ok(v) && v < 0 ? `${50 - w}%` : "50%" }} /></span>;
}

export const LAYOUT = { paper_bgcolor: "#101318", plot_bgcolor: "#101318", font: { color: "#9c9c9c", size: 11, family: "IBM Plex Sans" }, margin: { l: 52, r: 14, t: 10, b: 36 }, hovermode: "x unified", hoverlabel: { bgcolor: "#1a1e25", font: { color: "#efefef" } }, legend: { orientation: "h", y: 1.02, yanchor: "bottom", x: 0 }, xaxis: { gridcolor: "#262a31", zeroline: false }, yaxis: { gridcolor: "#262a31", zeroline: false } };
export function Plot({ data, layout, height, label }: { data: Any[]; layout: Any; height?: number | string; label: string }) {
  const el = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let dead = false, P: Any;
    const node = el.current!;
    import("plotly.js-finance-dist-min").then((m) => {
      if (dead) return;
      P = m.default;
      // Plotly writes axis types and ranges into the layout it is given, so a shared one would leak between charts
      P.react(node, data, { ...structuredClone(layout), autosize: true }, { responsive: false, displaylogo: false, scrollZoom: true, modeBarButtonsToRemove: ["select2d", "lasso2d"] });
    });
    const ro = new ResizeObserver(() => P && !dead && node.offsetWidth && P.Plots.resize(node));
    ro.observe(node);
    return () => { dead = true; ro.disconnect(); };
  }, [data, layout]);
  useEffect(() => { const node = el.current!; return () => { import("plotly.js-finance-dist-min").then((m) => m.default.purge(node)); }; }, []);
  return <div ref={el} role="img" aria-label={label} style={{ height: height ?? "100%", width: "100%" }} />;
}
