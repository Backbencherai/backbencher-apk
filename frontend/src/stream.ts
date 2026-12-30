import { useSyncExternalStore } from "react";
import type { Any } from "./api";
import { direct } from "./direct";
import { mode } from "./mode";

type State = { quotes: Record<string, Any>; connected: boolean; feed: Any; news: Record<string, number>; health: Record<string, Any> };
let state: State = { quotes: {}, connected: false, feed: null, news: {}, health: {} };
const subs = new Set<() => void>();
const set = (p: Partial<State>) => { state = { ...state, ...p }; subs.forEach((f) => f()); };

let ws: WebSocket | null = null, wanted = "", delay = 1000, last = 0, running = false, timer = 0;

function connect() {
  if (!running) return;
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  const me = ws;
  me.onopen = () => { delay = 1000; last = Date.now(); set({ connected: true }); if (wanted) me.send(wanted); };
  me.onmessage = (e) => {
    last = Date.now();
    const m = JSON.parse(e.data);
    if (m.type === "quote") set({ quotes: { ...state.quotes, [m.quote.symbol]: m.quote } });
    else if (m.type === "status") set({ feed: m.feed });
    else if (m.type === "news") set({ news: { ...state.news, [m.symbol]: (state.news[m.symbol] ?? 0) + (m.new || m.backfilled ? 1 : 0) }, health: { ...state.health, [m.symbol]: m.health ?? state.health[m.symbol] } });
  };
  me.onclose = (e) => {
    if (ws !== me) return;
    set({ connected: false });
    if (e.code === 4401) { window.dispatchEvent(new Event("signed-out")); return; }
    timer = window.setTimeout(connect, delay);
    delay = Math.min(delay * 2, 15000);
  };
}

const own = direct({
  quote: (q) => set({ quotes: { ...state.quotes, [q.symbol]: q } }),
  status: (feed, connected) => set({ feed, connected }),
  news: (s) => set({ news: { ...state.news, [s]: (state.news[s] ?? 0) + 1 } }),
});
export const stream = {
  start() { if (mode.hosted) return own.start(); if (!running) { running = true; connect(); } },
  stop() { if (mode.hosted) { own.stop(); set({ quotes: {}, connected: false }); return; } running = false; clearTimeout(timer); const w = ws; ws = null; w?.close(); set({ quotes: {}, connected: false }); },
  want(symbols: string[], news: string | null) {
    if (mode.hosted) return own.want(symbols, news);
    wanted = JSON.stringify({ symbols, news });
    if (ws?.readyState === WebSocket.OPEN) ws.send(wanted);
  },
};
// The server sends something at least every 15 s. Silence means the link is dead even if the socket looks open.
setInterval(() => { if (running && state.connected && Date.now() - last > 25000) ws?.close(); }, 5000);

const sub = (f: () => void) => { subs.add(f); return () => subs.delete(f); };
export const useStream = () => useSyncExternalStore(sub, () => state);
