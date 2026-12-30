import { useCallback, useEffect, useRef, useState } from "react";
import { holdings, mode } from "./mode";

// Payloads are assembled by several Python engines; panels read them defensively and show "–" for null.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Any = any;

export class ApiError extends Error {
  constructor(message: string, public status: number, public detail?: Any) { super(message); }
}

type Init = RequestInit & { json?: unknown };
/** Hosted: holdings live in this browser and travel with the requests that need them. */
function local(path: string, init?: Init): [string, Init | undefined] {
  if (path === "/positions") {
    if (init?.method === "PUT") localStorage.setItem("holdings", JSON.stringify((init.json as Any[]).filter((p) => p.quantity)));
    return ["/positions/value", { signal: init?.signal, method: "POST", json: init?.method === "PUT" ? init.json : holdings() }];
  }
  return path === "/portfolio" || path.startsWith("/recommend/") ? [path, { ...init, json: { ...(init?.json as object), positions: holdings() } }] : [path, init];
}

export async function api(path: string, init?: Init): Promise<Any> {
  if (mode.hosted) [path, init] = local(path, init);
  const { json, ...rest } = init ?? {};
  let r: Response;
  try {
    r = await fetch("/api" + path, { ...rest, ...(json !== undefined && { method: rest.method ?? "POST", body: JSON.stringify(json), headers: { "Content-Type": "application/json" } }) });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError("The terminal server cannot be reached", 0);
  }
  const b = await r.json().catch(() => null);
  if (!r.ok) {
    if (r.status === 401 && path !== "/login" && path !== "/me") window.dispatchEvent(new Event("signed-out"));
    throw new ApiError(b?.error?.message ?? (r.status === 504 ? "This took longer than the host allows. Try again in a moment" : Array.isArray(b?.detail) ? `${b.detail[0].loc?.at(-1)}: ${b.detail[0].msg}` : "The request failed"), r.status, b?.error?.detail);
  }
  return b;
}

export const enc = encodeURIComponent;

/** Compact hosting answers with this month's news first. This shows that, then swaps in the answer that includes older news. */
export function useWithHistory(path: string, deps: unknown[] = []) {
  const q = useApi(path, deps), more = useApi(q.data?.history_pending ? `${path}?history=true` : null);
  return { ...q, data: more.data ?? q.data, waiting: !!q.data?.history_pending && more.loading };
}

export function useApi(path: string | null, deps: unknown[] = []) {
  const [s, set] = useState<{ data: Any; error: ApiError | null; loading: boolean; path: string | null }>({ data: null, error: null, loading: !!path, path });
  const ctl = useRef<AbortController | null>(null);
  const load = useCallback(() => {
    ctl.current?.abort();
    if (!path) return;
    const c = (ctl.current = new AbortController());
    // Data for another security must never stay on screen under the new one's name.
    set((o) => ({ data: o.path === path ? o.data : null, error: null, loading: true, path }));
    api(path, { signal: c.signal }).then(
      (data) => !c.signal.aborted && set({ data, error: null, loading: false, path }),
      (error) => !c.signal.aborted && set((o) => ({ data: o.path === path ? o.data : null, error, loading: false, path })),
    );
  }, [path]);
  useEffect(() => { load(); return () => ctl.current?.abort(); }, [load, ...deps]); // eslint-disable-line
  const fresh = s.path === path;
  return { data: fresh ? s.data : null, error: fresh ? s.error : null, loading: fresh ? s.loading : !!path, reload: load };
}
