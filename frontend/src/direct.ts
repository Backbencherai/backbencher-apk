/** Live prices without a server socket: Yahoo's stream straight into the page, with our API as the check and the fallback. */
import { type Any, api, enc } from "./api";
import { TickFilter, decode, stateOf } from "./yahoo";

type Out = { quote: (q: Any) => void; status: (feed: Any, connected: boolean) => void; news: (symbol: string) => void };
const POLL_OK = 60_000, POLL_SILENT = 10_000, SILENCE = 30_000, NEWS = 120_000;

export function direct(out: Out) {
  let ws: WebSocket | null = null, syms: string[] = [], news: string | null = null, sent = new Set<string>(), on = false, delay = 1000, timer = 0, clock = 0;
  let lastTick = 0, lastPoll = 0, lastNews = Date.now(), polled = false, reconnects = 0, error: string | null = null;
  const q: Record<string, Any> = {}, filter = new TickFilter();

  const show = (x: Any) => { q[x.symbol] = x; if (syms.includes(x.symbol)) out.quote(x); };
  const up = () => ws?.readyState === WebSocket.OPEN;
  const report = () => out.status({ provider: "yahoo", stream: up() ? "connected" : "disconnected", error, seconds_since_tick: lastTick ? (Date.now() - lastTick) / 1000 : null, reconnects, rejected_ticks: filter.rejected }, up() || polled);
  const subscribe = () => {
    if (!up()) return;
    const add = syms.filter((s) => !sent.has(s)), drop = [...sent].filter((s) => !syms.includes(s));
    if (drop.length) ws!.send(JSON.stringify({ unsubscribe: drop }));
    if (add.length) ws!.send(JSON.stringify({ subscribe: add }));
    sent = new Set(syms);
  };
  const connect = () => {
    if (!on) return;
    const me = (ws = new WebSocket("wss://streamer.finance.yahoo.com/?version=2"));
    me.onopen = () => { delay = 1000; error = null; sent = new Set(); subscribe(); report(); };
    me.onmessage = (e) => {
      let t; try { t = decode(JSON.parse(e.data).message ?? ""); } catch { return; }
      if (!t || !syms.includes(t.symbol)) return;
      const old = q[t.symbol];
      if (!filter.accept(t, old && { price: old.price, time: Date.parse(old.exchange_time), prev: old.previous_close })) return;
      lastTick = Date.now();
      const open = old ? old.market_open : true, age = (Date.now() - t.time) / 1000;
      const prev = t.previous_close ?? (t.change !== undefined ? t.price - t.change : old?.previous_close);
      show({ ...old, symbol: t.symbol, price: t.price, currency: t.currency ?? old?.currency, exchange_time: new Date(t.time).toISOString(), transport: "stream", previous_close: prev, change: prev ? t.price - prev : old?.change, change_pct: prev ? (t.price / prev - 1) * 100 : old?.change_pct,
        open: t.open ?? old?.open, day_high: Math.max(t.day_high ?? old?.day_high ?? t.price, t.price), day_low: Math.min(t.day_low ?? old?.day_low ?? t.price, t.price), volume: t.volume ?? old?.volume, market_open: open, age_s: age, state: stateOf(open, age) });
    };
    me.onclose = () => { if (ws !== me || !on) return; reconnects++; error = "Yahoo closed the stream"; report(); timer = window.setTimeout(connect, delay); delay = Math.min(delay * 2, 30_000); };
  };
  const poll = async (list = syms) => {
    if (!list.length) return;
    lastPoll = Date.now();
    try {
      const got: Any[] = await api(`/quotes?symbols=${list.map(enc).join(",")}`);
      polled = true;
      for (const x of got) {
        const old = q[x.symbol];
        // The poll knows the session and the day's range. A newer streamed price still wins.
        show(old && Date.parse(old.exchange_time) > Date.parse(x.exchange_time) ? { ...x, price: old.price, change: old.change, change_pct: old.change_pct, exchange_time: old.exchange_time, transport: old.transport, state: stateOf(x.market_open, (Date.now() - Date.parse(old.exchange_time)) / 1000) } : x);
      }
    } catch { polled = false; }
    report();
  };
  const beat = () => {
    if (document.hidden) return;
    const now = Date.now();
    for (const s of syms) { const x = q[s]; if (x?.market_open) { const age = (now - Date.parse(x.exchange_time)) / 1000; show({ ...x, age_s: age, state: stateOf(true, age) }); } }
    const waiting = syms.some((s) => !q[s]), silent = !up() || (now - lastTick > SILENCE && syms.some((s) => q[s]?.market_open));
    if (now - lastPoll > (waiting || silent ? POLL_SILENT : POLL_OK)) void poll();
    if (news && now - lastNews > NEWS) { lastNews = now; out.news(news); }
    report();
  };
  return {
    start() { if (!on) { on = true; connect(); clock = window.setInterval(beat, 5000); } },
    stop() { on = false; clearTimeout(timer); clearInterval(clock); const w = ws; ws = null; w?.close(); },
    want(s: string[], n: string | null) { const fresh = s.filter((x) => !q[x]); syms = s; for (const x of s) if (q[x]) out.quote(q[x]); if (n !== news) { news = n; lastNews = Date.now(); } subscribe(); if (fresh.length) void poll(fresh); },
  };
}
