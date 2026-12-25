#!/usr/bin/env bash
# Build the UI, start a throwaway server on simulated data, and run the browser test against it.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"; work="$(mktemp -d)"
export TERMINAL_DATA_DIR="$work" TERMINAL_DATA_PROVIDER=simulated TERMINAL_ENABLE_TRANSFORMERS=false TERMINAL_COOKIE_SECURE=false TERMINAL_STATIC_DIR="$root/frontend/dist"
export E2E_PASSWORD="$(head -c 18 /dev/urandom | base64)" E2E_URL=http://127.0.0.1:8123 E2E_WORKBOOK="$work/firm.xlsx"
py="$root/backend/.venv/bin/python"
cd "$root/frontend" && npm run build >/dev/null
cd "$root/backend"
TERMINAL_NEW_PASSWORD="$E2E_PASSWORD" "$py" -m terminal.cli create-user ada --role admin
"$py" - "$work" <<'P'
import pathlib, sys
from tests.conftest import BONDS, bhavcopy, workbook
from terminal.data.simulated import SimulatedProvider
w = pathlib.Path(sys.argv[1])
(w / "fo.csv").write_bytes(bhavcopy(spot=float(SimulatedProvider().history("RELIANCE.NS").Close.iloc[-1]), step=100))
(w / "bonds.csv").write_bytes(BONDS.replace(b"INE002A08534", b"INE002A01018"))
(w / "firm.xlsx").write_bytes(workbook({"Assumptions": [["WACC", 0.12], ["Terminal growth", 0.05]], "Payoff": [["Type", "Strike", "Premium", "Qty", "Side"], ["CE", 100, 5, 50, "Buy"], ["CE", 110, 2, 50, "Sell"], [], ["Spot", "P&L"], [90, -150], [105, 100], [120, 350]]}))
P
"$py" -m terminal.cli import-bhavcopy "$work/fo.csv"; "$py" -m terminal.cli import-bonds "$work/bonds.csv"
"$py" -m terminal.cli serve --port 8123 >"$work/server.log" 2>&1 & pid=$!
trap 'kill $pid 2>/dev/null || true; wait $pid 2>/dev/null || true; rm -rf "$work"' EXIT
for _ in $(seq 60); do curl -sf "$E2E_URL/api/health" >/dev/null && break; sleep 0.5; done
cd "$root/frontend" && node e2e/terminal.mjs || { tail -40 "$work/server.log"; exit 1; }
