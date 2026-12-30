# backbencher-apk

A multi-window market terminal for research on Indian equities, run in a web browser. It gives analysis and suggested trades. It does not place orders.

## Before using it with real money

- **Market data.** Prices, statements and most news come from Yahoo Finance through `yfinance`. This is unofficial, can be delayed or wrong, and Yahoo's terms limit it to personal use. Get a licensed feed and add it as a `MarketDataProvider` (`backend/terminal/data/provider.py`).
- **Futures, options and bonds.** Yahoo has no Indian contracts or bonds. Futures and options come from the daily file NSE publishes, which the terminal downloads itself. Bonds come from a price sheet you load. Both are end-of-day prices. Model values are recalculated from the live share price.
- **Volatility accuracy.** Do not expect 21-day forecasts to land within two volatility points; most do not. The Volatility tab shows the measured hit rate for each share, and the System page records every forecast against the outcome.
- **Currency.** Capital and position sizes are in rupees. Foreign shares are converted at the current rate, and refused if there is no rate.
- **Margins** are estimates. Check them with your broker.
- **Assumptions and risk limits** in `backend/terminal/config.py` are starting values. Someone responsible for risk should set them.

## Run it

```bash
cp .env.example .env
```
```bash
docker compose build
```
```bash
docker compose run --rm terminal fetch-models
```
```bash
docker compose run --rm terminal create-user YOUR_NAME --role admin
```
```bash
docker compose up -d
```

Open http://localhost:8000. Over plain http on your own machine, set `TERMINAL_COOKIE_SECURE=false` in `.env` first. For anyone else, put an HTTPS reverse proxy in front. Run one copy only, because live prices are held in memory.

To try it with invented data, set `TERMINAL_DATA_PROVIDER=simulated`. A red banner stays on screen and it uses a separate database.

### Daily jobs

| When | What |
|---|---|
| After market close | Load your bond price sheet on the System page, or with `import-bonds` |
| After market close | `resolve-forecasts` compares past volatility forecasts with what happened |

The terminal checks NSE every hour for the F&O file and every week for the company list. If NSE cannot be reached, upload the files on the System page. Set `TERMINAL_AUTO_REFERENCE=false` to turn this off.

### Roles

Analysts use every engine. Trainers also upload workbooks, load reference files and train models. Administrators approve models, but not ones they trained themselves.

## Put it on Vercel

`scripts/vercel_bundle.sh` writes `backbencher-terminal-vercel.zip`, a folder Vercel can build as it is. Drop it on
https://vercel.com/drop, or unzip it and run `npx vercel --prod`. Set `TERMINAL_PASSWORD` in the project's environment
variables, or anyone with the address can use it.

It is the same engines on the same live data, in a compact mode (`TERMINAL_COMPACT`) that swaps the largest libraries for
small equivalents, tested against the originals in `backend/tests/test_compact.py`. It leaves out everything that needs
permanent storage: training on workbooks, accounts, the audit log, forecast records, bond sheets and the QuantStats report.
`deploy/vercel/uv.lock` pins its packages.

### Once a year

Add the new NSE holidays to `NSE_HOLIDAYS` in `backend/terminal/market_calendar.py` when the exchange publishes them in
December. The System page shows how far the calendar reaches.

## The engines

| Engine | What it does | Code |
|---|---|---|
| Command bar | Finds a company and lists its shares, futures, options and bonds | `instruments/` |
| News | Company, competitor and industry news for the month. Drops outdated, duplicate and irrelevant items, and shows when the feed is stale | `engines/news.py` |
| Sentiment | FinBERT with a finance word list, scored by age and by how long each kind of event matters | `engines/sentiment.py` |
| Fundamentals | Ratios, statements, peers and discounted cash flow value | `engines/fundamentals.py` |
| Portfolio | Optimisation, value at risk and tests on unseen dates | `engines/portfolio.py` |
| Technicals | Charts, levels, indicators, signals and the recommended trade | `engines/technicals.py` |
| Volatility | EGARCH with and without news. News is used only where it improves the forecast on unseen dates | `engines/volatility.py`, `engines/egarchx.py` |
| Recommendation | Direction, size, stop, target, holding period and margin, or no trade | `engines/recommendation.py` |
| Training | Learns from firm workbooks after market hours. A new model must beat the current one on unseen data and be approved by a second person | `engines/training.py` |

News scores need about 60 trading sessions of collected news before the news-based volatility forecast can be fitted. News from 6 to 12 months ago falls between the mid and long segments, so it is shown separately as unassigned.

## Develop

```bash
cd backend && uv sync && uv run pytest
```
```bash
cd frontend && npm ci && npm run dev
```
```bash
scripts/e2e.sh
```

The last one runs the whole interface in a browser on simulated data. It needs Playwright.
