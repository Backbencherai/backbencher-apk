import { useEffect, useRef, useState } from "react";
import { type Any, api, enc } from "./api";
import { words } from "./ui";

export function CommandBar({ onPick }: { onPick: (symbol: string, name: string, equity: string | null) => void }) {
  const [text, setText] = useState(""), [res, setRes] = useState<Any>(null), [open, setOpen] = useState(false), [at, setAt] = useState(0), [busy, setBusy] = useState(false), [err, setErr] = useState("");
  const box = useRef<HTMLInputElement>(null);
  useEffect(() => { const k = (e: KeyboardEvent) => { if ((e.key === "/" && !/INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName)) || (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey))) { e.preventDefault(); box.current?.focus(); box.current?.select(); } }; addEventListener("keydown", k); return () => removeEventListener("keydown", k); }, []);
  useEffect(() => {
    const q = text.trim();
    setErr("");
    if (!q) { setRes(null); setBusy(false); return; }
    const c = new AbortController();
    setBusy(true);
    // Local names answer at once. The wider vendor search follows and is merged in.
    const t1 = setTimeout(() => api(`/search?q=${enc(q)}`, { signal: c.signal }).then((r) => { setRes((o: Any) => (o?.query === q && o.remote ? o : r)); setAt(0); }, (e) => e.name !== "AbortError" && setErr(e.message)), 60);
    const t2 = setTimeout(() => api(`/search?q=${enc(q)}&remote=true`, { signal: c.signal }).then((r) => { setRes({ ...r, remote: true }); setBusy(false); }, (e) => { if (e.name !== "AbortError") setBusy(false); }), 350);
    return () => { clearTimeout(t1); clearTimeout(t2); c.abort(); };
  }, [text]);
  const groups = res?.groups ?? [];
  const flat = groups.flatMap((g: Any) => g.securities.map((s: Any) => ({ ...s, g })));
  const pick = (s: Any) => { const eq = s.g.securities.find((x: Any) => x.asset_class === "equity"); onPick(s.symbol, s.g.company, eq?.symbol ?? null); setOpen(false); setText(""); box.current?.blur(); };
  let i = -1;
  return <div className="cmd" onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}>
    <input ref={box} role="combobox" aria-expanded={open && !!res} aria-controls="hits" aria-activedescendant={open && flat.length ? `hit-${at}` : undefined} aria-label="Search company or ticker" placeholder="Company or ticker, e.g. Reliance (press / )" value={text} spellCheck={false} autoComplete="off"
      onFocus={() => setOpen(true)} onChange={(e) => { setText(e.target.value); setOpen(true); }}
      onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); setAt(Math.min(at + 1, flat.length - 1)); } else if (e.key === "ArrowUp") { e.preventDefault(); setAt(Math.max(at - 1, 0)); } else if (e.key === "Enter" && flat[at] && res.query === text.trim()) pick(flat[at]); else if (e.key === "Escape") { setOpen(false); box.current?.blur(); } }} />
    {open && text.trim() && (res || err) && <div className="hits" id="hits" role="listbox">
      {err && <div className="note bad">{err}</div>}
      {groups.map((g: Any) => <div key={g.symbol + g.company} role="group" aria-label={g.company}><div className="co"><b>{g.company}</b><span className="muted">{[g.industry, ...g.gaps].filter(Boolean).join(" · ")}</span></div>
        {g.securities.map((s: Any) => { const k = ++i; return <div key={s.symbol} id={`hit-${k}`} role="option" tabIndex={-1} aria-selected={k === at} ref={(el) => { if (k === at) el?.scrollIntoView({ block: "nearest" }); }} className={`hit ${k === at ? "on" : ""}`} onMouseMove={() => at !== k && setAt(k)} onMouseDown={(e) => { e.preventDefault(); pick({ ...s, g }); }}><span className="ac">{words(s.asset_class)}</span><span className="lb">{s.label}</span><span className="muted">{s.exchange}{s.as_of && `, ${s.as_of}`}</span></div>; })}</div>)}
      {!groups.length && !busy && !err && <div className="empty">No security matches “{text}”.</div>}
      {busy && <div className="foot muted">Searching other markets…</div>}{!busy && res?.warning && <div className="foot muted">Other markets could not be searched: {res.warning}</div>}
    </div>}
  </div>;
}
