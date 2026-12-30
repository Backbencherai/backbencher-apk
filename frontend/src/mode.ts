/** Hosted means the compact version on Vercel: no accounts, no server socket, and holdings kept in this browser. */
export const mode = { hosted: false };
export const read = <T,>(k: string, d: T): T => { try { return JSON.parse(localStorage.getItem(k) ?? "") as T; } catch { return d; } };
export type Holding = { symbol: string; quantity: number; avg_price: number };
export const holdings = () => read<Holding[]>("holdings", []);
/** The last recommendation per security, so that the chart can draw its entry, stop, target and range. */
export const drawings = new Map<string, string>();
