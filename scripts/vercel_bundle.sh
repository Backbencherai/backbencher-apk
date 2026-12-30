#!/usr/bin/env bash
# Make backbencher-terminal-vercel.zip: a folder Vercel can build as it is. Usage: scripts/vercel_bundle.sh [output.zip]
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"; out="$(realpath -m "${1:-$root/backbencher-terminal-vercel.zip}")"
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT; b="$work/bundle"; mkdir -p "$b"
(cd "$root/frontend" && npm run build >/dev/null)
cp -r "$root/deploy/vercel/." "$b/"; rm -rf "$b/.venv"
cp -r "$root/backend/terminal" "$b/terminal"; find "$b/terminal" -name __pycache__ -prune -exec rm -rf {} +
rm -f "$b/terminal/compact/libegarch.so" "$b/terminal/data/simulated.py"
gcc -O2 -shared -fPIC -o "$b/terminal/compact/libegarch.so" "$b/terminal/compact/egarch.c" -lm
cp -r "$root/frontend/dist" "$b/public"; cp -r "$root/frontend/dist" "$b/terminal/ui"
# The latest NSE company and F&O lists, so that a cold start does not wait for them
(cd "$root/backend" && .venv/bin/python - "$b/terminal/seed" <<'P'
import sys, pathlib
from datetime import timedelta
from terminal.db import Database
from terminal.instruments import reference as ref
from terminal.market_calendar import last_completed_session
from terminal.util import utcnow
seed = pathlib.Path(sys.argv[1]); db = Database(seed / "reference.sqlite")
ref.seed_equities(db); print("NSE companies:", ref.import_nse_master(db))
got = next((g for k in range(6) if (g := ref.fetch_bhavcopy(db, last_completed_session("RELIANCE.NS", utcnow() - timedelta(days=k))))), None)
if not got: raise SystemExit("No F&O file could be loaded")
print("F&O:", got); db.conn.execute("PRAGMA journal_mode=DELETE"); db.conn.execute("VACUUM")
P
)
rm -f "$out"; (cd "$b" && zip -qr -9 "$out" .); ls -lh "$out"
