/** Yahoo's public price stream, read directly by the browser. Messages are base64 protobuf ("PricingData"). */
export type Tick = { symbol: string; price: number; time: number; change?: number; currency?: string; open?: number; day_high?: number; day_low?: number; volume?: number; previous_close?: number };
const FLOAT: Record<number, keyof Tick> = { 2: "price", 10: "day_high", 11: "day_low", 12: "change", 15: "open", 16: "previous_close" };
const INT: Record<number, keyof Tick> = { 3: "time", 9: "volume" };
const TEXT: Record<number, keyof Tick> = { 1: "symbol", 4: "currency" };

export function decode(b64: string): Tick | null {
  const b = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)), v = new DataView(b.buffer), out: Record<string, unknown> = {};
  let i = 0;
  const varint = () => { let r = 0n, s = 0n, x: number; do { if (i >= b.length) throw new Error("truncated"); x = b[i++]; r |= BigInt(x & 127) << s; s += 7n; } while (x & 128); return r; };
  try {
    while (i < b.length) {
      const key = Number(varint()), f = key >> 3, w = key & 7;
      if (w === 0) { const r = varint(); if (INT[f]) out[INT[f]] = Number((r >> 1n) ^ -(r & 1n)); }
      else if (w === 5) { const x = v.getFloat32(i, true); if (FLOAT[f] && x !== 0) out[FLOAT[f]] = Number(x.toPrecision(7)); i += 4; }
      else if (w === 1) i += 8;
      else if (w === 2) { const n = Number(varint()); if (TEXT[f]) out[TEXT[f]] = new TextDecoder().decode(b.subarray(i, i + n)); i += n; }
      else return null;
    }
  } catch { return null; }
  const t = out as Tick;
  return t.symbol && t.price > 0 && t.time > 0 ? t : null;
}

/** Same rules as the server's TickFilter: no old ticks, none from the future, and a jump above 20% needs a second tick
 *  to agree. An index falling back to exactly yesterday's close is a Yahoo fault and is dropped. */
export class TickFilter {
  held: Record<string, Tick> = {}; rejected: Record<string, number> = {};
  private no(why: string) { this.rejected[why] = (this.rejected[why] ?? 0) + 1; return false; }
  accept(t: Tick, old: { price: number; time: number; prev?: number } | undefined, now = Date.now()): boolean {
    if (t.time - now > 60_000) return this.no("future_timestamp");
    if (old) {
      if (t.time < old.time) return this.no("out_of_order");
      if (t.symbol.startsWith("^") && old.prev && Math.abs(t.price / old.prev - 1) < 1e-6 && Math.abs(old.price / old.prev - 1) > 2e-4) return this.no("reset_to_previous_close");
      if (Math.abs(t.price / old.price - 1) > 0.2) {
        const h = this.held[t.symbol];
        if (!h || h.time >= t.time || Math.abs(t.price / h.price - 1) > 0.02) { this.held[t.symbol] = t; return this.no("unconfirmed_jump"); }
      }
    }
    delete this.held[t.symbol];
    return true;
  }
}
export const stateOf = (open: boolean, age: number) => (!open ? "CLOSED" : age <= 60 ? "LIVE" : age <= 1200 ? "DELAYED" : "STALE");
