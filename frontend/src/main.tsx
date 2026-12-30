import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/600.css";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/600.css";
import "./styles.css";
import { Component, type ReactNode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { type Any, ApiError, api } from "./api";
import { CommandBar } from "./CommandBar";
import { DEFAULT_WATCH, INDICES, Market, Price } from "./Market";
import { mode, read as load } from "./mode";
import { Fundamentals } from "./panels/Fundamentals";
import { News } from "./panels/News";
import { Payoff } from "./panels/Payoff";
import { Portfolio } from "./panels/Portfolio";
import { Recommendation } from "./panels/Recommendation";
import { Security } from "./panels/Security";
import { Sentiment } from "./panels/Sentiment";
import { System } from "./panels/System";
import { Technicals } from "./panels/Technicals";
import { Training } from "./panels/Training";
import { Volatility } from "./panels/Volatility";
import { stream, useStream } from "./stream";
import { Status, n, sg, tone, when, words } from "./ui";

class Guard extends Component<{ children: ReactNode; k: string }, { e: Error | null }> {
  state = { e: null as Error | null };
  static getDerivedStateFromError(e: Error) { return { e }; }
  componentDidUpdate(p: { k: string }) { if (p.k !== this.props.k && this.state.e) this.setState({ e: null }); }
  render() { return this.state.e ? <div className="empty" role="alert"><b>This panel failed to draw.</b><span className="muted">{this.state.e.message}</span><button onClick={() => this.setState({ e: null })}>Try again</button></div> : this.props.children; }
}

const PANELS = ["Technicals", "News", "Fundamentals", "Sentiment", "Volatility", "Recommendation", "Security"] as const;
type P = (typeof PANELS)[number];
type Sel = { symbol: string; name: string; equity: string | null };

function Quote({ sel, live, watch, setWatch }: { sel: Sel; live: string; watch: string[]; setWatch: (w: string[]) => void }) {
  const s = useStream(), q = s.quotes[live];
  const st = !s.connected ? "DISCONNECTED" : q?.state;
  const kind = { LIVE: "good", DELAYED: "warn", CLOSED: "idle", STALE: "bad", DISCONNECTED: "bad" }[st as string] as "good" | undefined;
  const starred = watch.includes(live);
  return <div className="quote" aria-live="off"><div><button className="star" aria-pressed={starred} aria-label={starred ? "Remove from watchlist" : "Add to watchlist"} title={starred ? "Remove from watchlist" : "Add to watchlist"} onClick={() => setWatch(starred ? watch.filter((x) => x !== live) : [...watch, live].slice(-30))}>{starred ? "★" : "☆"}</button><b>{sel.name}</b><span className="muted">{sel.name !== sel.symbol && sel.symbol}{live !== sel.symbol && ` · underlying ${live}`}</span></div>
    {q ? <><span className={`px ${st === "STALE" || st === "DISCONNECTED" ? "old" : ""}`}><Price v={q.price} /></span><span className={tone(q.change)}>{(q.change ?? 0) >= 0 ? "▲" : "▼"} {sg(q.change)} ({sg(q.change_pct, 2, "%")})</span>
      <Status kind={kind ?? "idle"} title={`Exchange time ${when(q.exchange_time)}, by ${q.transport}`}>{({ LIVE: "Live", DELAYED: `Delayed ${Math.round(q.age_s / 60)} min`, CLOSED: "Market closed", STALE: "Stale price", DISCONNECTED: "Disconnected" } as Any)[st]}</Status>
      <span className="muted">{when(q.exchange_time)}{q.transport === "poll" && q.market_open ? ", polled" : ""}</span>
      <span className="ohl muted">{[["Open", n(q.open)], ["High", n(q.day_high)], ["Low", n(q.day_low)], ["Volume", n(q.volume, 0)]].map(([k, v]) => <span key={k}>{k} <b>{v}</b></span>)}</span></> : <span className="muted">Waiting for a price…</span>}</div>;
}

function Workspace({ sel }: { sel: Sel }) {
  const [slots, setSlots] = useState<P[]>(() => { const s = load<P[]>("slots", []); return s.length === 4 && s.every((x) => PANELS.includes(x)) ? s : ["Technicals", "News", "Fundamentals", "Recommendation"]; });
  const [big, setBig] = useState<number | null>(null), [tick, setTick] = useState(0);
  useEffect(() => localStorage.setItem("slots", JSON.stringify(slots)), [slots]);
  const deriv = /^(BOND|CHAIN|NFO):/.test(sel.symbol);
  // A bond or contract opens its own terms in the first window; the other engines follow the company's shares.
  const [over, setOver] = useState(deriv);
  useEffect(() => setOver(deriv), [sel.symbol, deriv]);
  const view = slots.map((p, i) => (i === 0 && over ? "Security" : p)) as P[];
  const put = (i: number, p: P) => { if (i === 0) setOver(false); setSlots((s) => { const c = [...s], j = s.indexOf(p); if (j >= 0) c[j] = s[i]; c[i] = p; return c; }); };
  const body = (p: P) => {
    const sym = p === "Security" ? sel.symbol : deriv ? sel.equity : sel.symbol;
    if (!sym) return <div className="empty">This security has no listed shares to analyse.</div>;
    switch (p) {
      case "Technicals": return <Technicals symbol={sym} tick={tick} />; case "News": return <News symbol={sym} />; case "Fundamentals": return <Fundamentals symbol={sym} />; case "Sentiment": return <Sentiment symbol={sym} />;
      case "Volatility": return <Volatility symbol={sym} />; case "Recommendation": return <Recommendation symbol={sym} onDone={() => setTick((t) => t + 1)} />; case "Security": return <Security symbol={sym} />;
    }
  };
  return <main className={`grid ${big !== null ? "one" : ""}`}>{view.map((p, i) => <section key={i} className="pane" hidden={big !== null && big !== i} aria-label={p}>
    <header><nav>{PANELS.map((x) => <button key={x} aria-pressed={x === p} onClick={() => put(i, x)}>{x}</button>)}</nav><button className="icon" aria-label={big === i ? "Restore four windows" : `Enlarge ${p}`} title={big === i ? "Restore" : "Enlarge"} onClick={() => setBig(big === i ? null : i)}>{big === i ? "⤡" : "⤢"}</button></header>
    <div className="body"><Guard k={p + sel.symbol}>{body(p)}</Guard></div></section>)}</main>;
}

const Brand = () => <span className="brand"><svg viewBox="0 0 24 24" aria-hidden><rect width="24" height="24" rx="5" /><path d="M5 15.5l4.2-5 3.6 3L19 7" /></svg>Backbencher</span>;

function Login({ done }: { done: (u: Any) => void }) {
  const [e, setE] = useState(""), [busy, setB] = useState(false);
  return <form className="login" onSubmit={async (ev) => { ev.preventDefault(); const f = new FormData(ev.currentTarget); setB(true); setE(""); try { await api("/login", { json: { username: f.get("u") ?? "guest", password: f.get("p") } }); done(await api("/me")); } catch (x) { setE((x as ApiError).message); } setB(false); }}>
    <Brand /><h1>Sign in to the terminal</h1>{!mode.hosted && <label>Username<input name="u" autoComplete="username" required autoFocus /></label>}<label>Password<input name="p" type="password" autoComplete="current-password" required autoFocus={mode.hosted} /></label>{e && <div className="note bad" role="alert">{e}</div>}<button className="primary" disabled={busy}>Sign in</button></form>;
}

const VIEWS = ["Market", "Workspace", "Portfolio", "Payoff", "Training", "System"] as const;
function App() {
  const [user, setUser] = useState<Any>(undefined), [view, setView] = useState<(typeof VIEWS)[number]>(() => (load("sel", null) ? "Workspace" : "Market"));
  const [watch, setWatchState] = useState<string[]>(() => load("watch", DEFAULT_WATCH));
  const setWatch = (w: string[]) => { setWatchState(w); localStorage.setItem("watch", JSON.stringify(w)); };
  const [sel, setSel] = useState<Sel | null>(() => load<Sel | null>("sel", null));
  useEffect(() => { api("/health").then((h) => { mode.hosted = !!h.hosted; }, () => {}).then(() => api("/me")).then(setUser, () => setUser(null)); const out = () => { stream.stop(); setUser(null); }; addEventListener("signed-out", out); return () => removeEventListener("signed-out", out); }, []);
  const deriv = !!sel && /^(BOND|CHAIN|NFO):/.test(sel.symbol);
  const live = sel ? (deriv ? sel.equity : sel.symbol) : null;
  useEffect(() => { if (user) stream.start(); }, [user]);
  useEffect(() => { stream.want([...new Set([...(live ? [live] : []), "^NSEI", "^BSESN", ...(view === "Market" ? [...INDICES.map(([s]) => s), ...watch] : [])])], view === "Workspace" ? live : null); if (sel) localStorage.setItem("sel", JSON.stringify(sel)); }, [live, sel, user, view, watch]);
  const s = useStream();
  if (user === undefined) return null;
  if (!user) return <Login done={setUser} />;
  return <div className="app">
    {user.simulated && <div className="sim" role="alert">SIMULATED DATA. None of these prices, companies' results or headlines are real.</div>}
    <div className="top"><Brand /><CommandBar onPick={(symbol, name, equity) => { setSel({ symbol, name, equity }); setView("Workspace"); }} />
      <nav className="views">{VIEWS.filter((v) => !(mode.hosted && v === "Training")).map((v) => <button key={v} aria-pressed={view === v} onClick={() => setView(v)}>{v}</button>)}</nav>
      <div className="idx">{[["^NSEI", "Nifty 50"], ["^BSESN", "Sensex"]].map(([k, l]) => { const q = s.quotes[k]; return <span key={k} title={q ? words(q.state.toLowerCase()) : ""}><span className="muted">{l}</span> {n(q?.price)} <span className={tone(q?.change)}>{sg(q?.change_pct, 2, "%")}</span></span>; })}</div>
      {(!mode.hosted || user.password) && <span className="who">{!mode.hosted && user.username}<button onClick={() => api("/logout", { method: "POST" }).finally(() => { stream.stop(); setUser(null); })}>Sign out</button></span>}</div>
    {sel && live && view === "Workspace" && <Quote sel={sel} live={live} watch={watch} setWatch={setWatch} />}
    {view === "Workspace" ? (sel ? <Workspace sel={sel} /> : <div className="hello"><h2>Search for a company to begin</h2><p className="muted">Type a name or ticker above. You will see its shares, futures, options and bonds, and the four windows fill in once you choose one.</p></div>)
      : <Guard k={view}>{view === "Market" ? <Market watch={watch} setWatch={setWatch} onPick={(symbol, name) => { setSel({ symbol, name, equity: symbol }); setView("Workspace"); }} /> : view === "Portfolio" ? <Portfolio symbol={live} /> : view === "Payoff" ? <Payoff symbol={live} /> : view === "Training" ? <Training user={user} /> : <System user={user} />}</Guard>}
  </div>;
}
createRoot(document.getElementById("root")!).render(<App />);
