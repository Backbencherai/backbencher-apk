import { useEffect, useMemo, useRef, useState } from "react";
import { type Any, enc, useApi } from "./api";
import { useStream } from "./stream";
import { n, sg, tone, when } from "./ui";

export const INDICES: [string, string][] = [["^NSEI", "Nifty 50"], ["^BSESN", "Sensex"], ["^NSEBANK", "Nifty Bank"], ["^INDIAVIX", "India VIX"], ["INR=X", "US dollar in rupees"]];
export const DEFAULT_WATCH = ["RELIANCE.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS", "TCS.NS", "SBIN.NS", "BHARTIARTL.NS", "ITC.NS", "LT.NS", "TATASTEEL.NS", "SUNPHARMA.NS", "MARUTI.NS"];
const SAY: Record<string, string> = { LIVE: "Live", DELAYED: "Delayed", CLOSED: "Closed", STALE: "Stale" };

/** Today's path against yesterday's close. */
function Spark({ path, prev, up }: { path: number[]; prev?: number; up: boolean }) {
  if (path.length < 2) return <svg className="spark" viewBox="0 0 120 36" aria-hidden />;
  const all = prev ? [...path, prev] : path, lo = Math.min(...all), hi = Math.max(...all), y = (v: number) => 34 - ((v - lo) / (hi - lo || 1)) * 32;
  const d = path.map((v, i) => `${i ? "L" : "M"}${((i / (path.length - 1)) * 120).toFixed(1)} ${y(v).toFixed(1)}`).join("");
  return <svg className={`spark ${up ? "up" : "down"}`} viewBox="0 0 120 36" preserveAspectRatio="none" aria-hidden>
    <path d={`${d}L120 36L0 36Z`} className="fill" />{prev && <path d={`M0 ${y(prev)}H120`} className="base" />}<path d={d} className="ln" /></svg>;
}

/** Lights up for a moment when the price changes. */
export function Price({ v }: { v: unknown }) {
  const old = useRef<number | null>(null), [f, set] = useState("");
  useEffect(() => {
    if (typeof v !== "number") return;
    const was = old.current; old.current = v;
    if (was === null || was === v) return;
    set(v > was ? "tick-up" : "tick-down");
    const t = setTimeout(() => set(""), 700);
    return () => clearTimeout(t);
  }, [v]);
  return <span className={`tick ${f}`}>{n(v)}</span>;
}

function Card({ s, name, base, onOpen, onRemove }: { s: string; name: string; base: Any; onOpen: () => void; onRemove?: () => void }) {
  const q = useStream().quotes[s] ?? base?.quote, path: number[] = base?.path ?? [];
  const line = useMemo(() => (q && path.length ? [...path, q.price] : path), [path, q?.price]);
  return <div className="card"><button className="open" onClick={onOpen} aria-label={`Open ${name}`}>
    <span className="nm"><b>{name}</b><span className="muted">{s.replace(/\.(NS|BO)$/, "")}</span></span>
    <Spark path={line} prev={q?.previous_close} up={(q?.change ?? 0) >= 0} />
    <span className="pr"><Price v={q?.price} /><span className={tone(q?.change)}>{q ? `${(q.change ?? 0) >= 0 ? "▲" : "▼"} ${sg(q.change_pct, 2, "%")}` : ""}</span></span>
  </button>{onRemove && <button className="x" aria-label={`Remove ${name} from the watchlist`} title="Remove" onClick={onRemove}>×</button>}</div>;
}

export function Market({ watch, setWatch, onPick }: { watch: string[]; setWatch: (w: string[]) => void; onPick: (symbol: string, name: string) => void }) {
  const first = useRef(watch).current;  // cards added later take their first price from the stream
  const q = useApi(`/market?symbols=${[...INDICES.map(([s]) => s), ...new Set([...first, ...watch])].slice(0, 40).map(enc).join(",")}`);
  const by: Record<string, Any> = Object.fromEntries((q.data ?? []).map((x: Any) => [x.symbol, x]));
  const live = useStream().quotes["^NSEI"] ?? by["^NSEI"]?.quote;
  return <div className="market">
    <div className="mh"><h2>Indian market</h2>{live && <span className="muted">{live.state === "CLOSED" ? "Closed. Prices from " : `${SAY[live.state] ?? live.state}, `}{when(live.exchange_time)}</span>}</div>
    {q.error && !q.data && <div className="note bad" role="alert">{q.error.message} <button onClick={q.reload}>Try again</button></div>}
    <div className="cards idxs">{INDICES.map(([s, l]) => <Card key={s} s={s} name={l} base={by[s]} onOpen={() => onPick(s, l)} />)}</div>
    <div className="mh"><h3>Watchlist</h3><span className="muted">Open a share and press ☆ to add it here.</span></div>
    <div className="cards">{watch.map((s) => <Card key={s} s={s} name={by[s]?.name?.replace(/ (Limited|Ltd\.?)$/i, "") ?? s} base={by[s]} onOpen={() => onPick(s, by[s]?.name ?? s)} onRemove={() => setWatch(watch.filter((x) => x !== s))} />)}</div>
    {!watch.length && <div className="empty">Your watchlist is empty. Search for a company above to begin.</div>}
  </div>;
}
