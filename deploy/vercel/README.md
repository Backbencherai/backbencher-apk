# Backbencher Terminal for Vercel

Real market data only. Everything needed is in this folder.

## Put it online

1. Sign in to Vercel and open https://vercel.com/drop
2. Drop the zip there. Vercel recognises FastAPI and builds it. The first build takes a few minutes.
3. Open the address it gives you. The first visit after a quiet period is slow while the server starts.

Or, from this folder on your computer: `npx vercel --prod`

## Ask visitors for a password

Without this, anyone who has the address can use the terminal.
In the Vercel project: Settings, Environment Variables, add `TERMINAL_PASSWORD`, then redeploy.

Other settings use the same names as the full version, for example `TERMINAL_RISK_FREE_RATE`,
`TERMINAL_RISK_PER_TRADE` and `TERMINAL_MAX_POSITION_WEIGHT`. Review the risk limits before you rely on them.

## What differs from the full server version

- No training on firm workbooks, no user accounts, no audit log, no long-run record of forecasts, no bond sheets and no
  QuantStats report. They need permanent storage, and a Vercel function has none.
- Holdings and the watchlist stay in each person's browser.
- Prices stream from Yahoo straight to the browser. If that stops, the page asks the server every ten seconds.
- News, prices and results are fetched again whenever Vercel starts a new copy of the server.

## Before real money

Yahoo's data is unofficial, may be delayed and is not licensed for redistribution. Yahoo or the NSE may also refuse
requests from a hosting company's addresses; the terminal then says so and never fills the gap with invented numbers.
Use a licensed feed and the full server version for a trading desk.
