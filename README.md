# Stock Sheet Exporter

A fast, Railway-hosted web application for picking stock/ETF symbols, customizing reusable watchlists and column sets, and copying spreadsheet-ready financial, estimate, ownership, and technical data straight into Excel (`Ctrl+V`) or CSV — without API keys or paid subscriptions.

**Live App:** [https://stock-sheet-exporter-production.up.railway.app](https://stock-sheet-exporter-production.up.railway.app)  
**In-App Guide & Column Dictionary:** [`/guide`](https://stock-sheet-exporter-production.up.railway.app/guide)  
**Interactive API Docs:** [`/docs`](https://stock-sheet-exporter-production.up.railway.app/docs) (Swagger UI) · [`/redoc`](https://stock-sheet-exporter-production.up.railway.app/redoc) (ReDoc)

---

## Key Features

- **102 Financial, Estimate, Ownership & Technical Columns:** Pulls everything from Dad's core 17 metrics (Price, Forward Yield, 3-Year EPS & Revenue Estimates, ROE, Institutional Ownership %, TTM & Forward PEG, Latest Quarter EPS & Revenue) up to full Valuation multiples, Income/Balance Sheet/Cash Flow statements, Dividends & Buybacks, Short Interest, Altman Z / Piotroski F scores, and TradingView technicals.
- **Editable Watchlists (Persisted in Browser):** Click any watchlist pill (`Dad's Sample`, `Starter Tech`, `Dividend Mix`, or your own) to load symbols, click **✎** to rename, edit symbols, or delete, or click **Update** whenever you modify the active chips.
- **Editable Saved Column Sets (Persisted in Browser):** Switch instantly between built-in views (*Dad's Core (17)*, *Valuation*, *Dividends & Income*, *Growth & Estimates*, *Financials & Quality*, *Ownership & Short*, *Technicals & Momentum*, *All Columns (102)*), or customize checkboxes in **Choose Columns** and save/edit your own custom column sets.
- **One-Click Copy for Excel:** Copies tab-separated values (`\t` + `\r\n`) with optional header row and selectable Revenue formatting:
  - `Rev: Raw $` — plain integer dollars (ideal for Excel math & formulas)
  - `Rev: Billions (19.04)` — numeric billions to 2 decimals
  - `Rev: Short ($19.04B)` — compact display format
- **Zero API Keys / Zero CAPTCHAs:** Aggregates four open market feeds concurrently with per-symbol TTL caching (`300s` default) and automatic ADR reporting-currency FX conversion.

---

## User Guide

1. **Pick Symbols:** Type or paste symbols separated by commas, spaces, or newlines (`$AAPL`, lowercase, and duplicates are normalized automatically), or click a **Watchlist** pill.
2. **Edit Watchlists:** Click **+ New Watchlist** to create one, or click **✎** on any watchlist pill to rename it, edit its ticker string, pull in your current chips (**Use Current Chips**), or delete it. If you add/remove chips on an active watchlist, an **Update** button appears for 1-click saving.
3. **Pick or Edit Column Sets:** Click any **Column Set** pill to switch column layouts without losing your current symbols. Expand **Choose Columns** to search across all 102 fields or toggle entire groups (**All** / **None**), then click **+ Save Column Set**, **Update**, or **✎** to save/rename/delete your custom column list.
4. **Copy to Excel or Download CSV:** Choose **Include headers** and your preferred **Rev** unit, then click **Copy for Excel** and paste (`Ctrl+V`) into Excel, or click **Download CSV**.

---

## Live Data Architecture

When `DATA_PROVIDER=live` (default), [LiveMarketDataProvider](app/providers/live_provider.py) fetches and merges four complementary sources concurrently per batch:

| Source | Endpoint Pattern | Data Provided |
| --- | --- | --- |
| **StockAnalysis** | `stockanalysis.com/{stocks,etf}/{sym}/statistics/__data.json` | Price, Day Change %, 52W Range, Volume, Market Cap, EV, Valuation Ratios (P/E, P/S, P/B, P/FCF, EV multiples, Forward PEG), Margins, Income/Balance Sheet/Cash Flow TTM, Dividends & Buybacks, Institutional/Insider Ownership, Short Interest, Analyst Targets, Altman Z & Piotroski F |
| **Yahoo Finance** | `query1.finance.yahoo.com/v10/finance/quoteSummary/{sym}` + FX chart | Consensus EPS & Revenue estimates (`0q`, `0y`, `+1y`), Latest Quarter actual/estimate/surprise %, Sector & Industry, ETF dividend yield fallback, and automatic FX rate normalization (e.g., `CNY` → `USD` on ADRs like `BIDU`) |
| **TradingView Scanner** | `POST scanner.tradingview.com/america/scan` (single batched request) | PEG (TTM), RSI (14), SMA 50 & SMA 200, 1W/1M/3M/6M/YTD/1Y performance, Beta, Composite Technical Rating, and cross-source fundamental fallbacks |
| **WallStreetZen** | `wallstreetzen.com/stocks/us/{exch}/{sym}/stock-forecast` | Year-3 (`FY+2`) consensus EPS and Revenue estimates, aligned with Yahoo Finance fiscal years and scaled cleanly for ADR accounting differences |

For offline development or tests, set `DATA_PROVIDER=mock` to use [MockDataProvider](app/providers/mock_provider.py).

---

## Supported Columns (102 Total)

The first 17 columns make up **Dad's Core (17)** (enabled by default). Expand **Choose Columns** in the UI or call `GET /api/schema` to inspect all 102 fields:

<details>
<summary><strong>Core 17 Columns (Default Visible)</strong></summary>

| Label | API Key | Format | Primary Source |
| --- | --- | --- | --- |
| Symbol | `symbol` | `text` | shared |
| Company | `company_name` | `text` | shared |
| Price | `price` | `currency` | stockanalysis |
| Yield (FWD) | `div_yield_fwd` | `percent` | stockanalysis |
| EPS Est (FY0) | `eps_fy0` | `number` | yahoo |
| EPS Est (FY+1) | `eps_fy1` | `number` | yahoo |
| EPS Est (FY+2) | `eps_fy2` | `number` | wallstreetzen |
| Rev Est (FY0) | `rev_fy0` | `large_number` | yahoo |
| Rev Est (FY+1) | `rev_fy1` | `large_number` | yahoo |
| Rev Est (FY+2) | `rev_fy2` | `large_number` | wallstreetzen |
| ROE (TTM) | `roe_ttm` | `percent` | stockanalysis |
| Inst. Ownership % | `inst_ownership_pct` | `percent` | stockanalysis |
| PEG (TTM) | `peg_ttm` | `number` | tradingview |
| PEG (FWD) | `peg_fwd` | `number` | stockanalysis |
| Latest Qtr EPS | `latest_qtr_eps` | `number` | yahoo |
| Latest Qtr Rev | `latest_qtr_rev` | `large_number` | yahoo |
| Latest Qtr | `latest_qtr_period` | `text` | yahoo |

</details>

<details>
<summary><strong>Overview, Price &amp; Range, Estimates &amp; Latest Quarter (+18)</strong></summary>

- **Overview:** `exchange`, `sector`, `industry`, `employees`
- **Price & Range:** `change_pct`, `week_52_high`, `week_52_low`, `market_cap`, `enterprise_value`, `volume`, `avg_volume`
- **Earnings & Revenue Estimates:** `eps_growth_3y`, `rev_growth_3y`, `curr_qtr_eps_est`, `curr_qtr_rev_est`, `earnings_date`
- **Latest Quarter:** `latest_qtr_eps_est`, `latest_qtr_surprise_pct`

</details>

<details>
<summary><strong>Dividends, Valuation, Profitability &amp; Financials (+43)</strong></summary>

- **Dividends & Yield:** `div_rate_annual`, `payout_ratio`, `div_growth_yoy`, `div_growth_years`, `buyback_yield`, `shareholder_yield`, `ex_div_date`
- **Valuation:** `pe_ttm`, `pe_fwd`, `ps_ttm`, `ps_fwd`, `pb_ratio`, `p_fcf`, `ev_sales`, `ev_ebitda`, `ev_ebit`, `ev_fcf`, `earnings_yield`, `fcf_yield`
- **Profitability & Margins:** `roa_ttm`, `roic_ttm`, `gross_margin`, `operating_margin`, `profit_margin`, `ebitda_margin`, `fcf_margin`
- **Financials & Balance Sheet:** `revenue_ttm`, `gross_profit_ttm`, `operating_income_ttm`, `net_income_ttm`, `ebitda_ttm`, `eps_ttm`, `total_cash`, `total_debt`, `net_cash`, `book_value_per_share`, `operating_cash_flow`, `free_cash_flow`, `fcf_per_share`, `current_ratio`, `quick_ratio`, `debt_to_equity`, `debt_to_ebitda`

</details>

<details>
<summary><strong>Ownership, Short Interest, Analyst Scores &amp; Technicals (+24)</strong></summary>

- **Ownership & Short Interest:** `insider_ownership_pct`, `shares_outstanding`, `shares_float`, `shares_change_yoy`, `short_interest`, `short_pct_float`, `short_ratio`
- **Analyst & Scores:** `analyst_consensus`, `analyst_count`, `price_target`, `price_target_upside`, `altman_z_score`, `piotroski_f_score`
- **Technicals & Momentum:** `beta`, `rsi_14`, `sma_50`, `sma_200`, `perf_1w`, `perf_1m`, `perf_3m`, `perf_6m`, `perf_ytd`, `perf_1y`, `tv_rating`

</details>

---

## Local Setup & Development

Requires Python 3.12+. Using [`uv`](https://docs.astral.sh/uv/) (or standard `venv` + `pip`):

```powershell
uv venv
uv pip install -r requirements-dev.txt

# Run unit & API tests
.venv\Scripts\pytest -v

# Start local dev server
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

Then open:
- App UI: [http://localhost:8000](http://localhost:8000)
- Running Docs & Column Dictionary: [http://localhost:8000/guide](http://localhost:8000/guide)
- Interactive OpenAPI Docs: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## Configuration (Environment Variables)

See [`.env.example`](.env.example):

| Variable | Default | Description |
| --- | --- | --- |
| `PORT` | `8000` | HTTP port (`uvicorn` / Railway `$PORT`) |
| `DATA_PROVIDER` | `live` | `live` (real multi-source data) or `mock` (offline demo mode) |
| `CACHE_TTL_SECONDS` | `300` | In-memory per-symbol cache lifetime in seconds |
| `MAX_SYMBOLS_PER_REQUEST` | `100` | Maximum unique symbols accepted per request |
| `FETCH_CONCURRENCY` | `8` | Max concurrent symbol fetches per batch |
| `HTTP_TIMEOUT_SECONDS` | `15.0` | Timeout per upstream HTTP request |

---

## REST API Reference

- `GET /api/health` — Service health, version, and active provider (`live` or `mock`).
- `GET /api/schema` — Full list of 102 `ColumnSpec` objects and 8 built-in `ColumnPreset` definitions.
- `GET /api/search?q=<query>&limit=8` — Instant ticker & company name autocomplete for the symbol picker.
- `POST /api/data` — Fetch structured rows for `symbols` / `symbols_text` and optional `columns`.
- `POST /api/export/tsv` — Excel-ready CRLF tab-separated output (`include_headers`, `revenue_unit`: `raw` \| `billions` \| `short`).
- `POST /api/export/csv` — Downloadable RFC 4180 CSV (`stock-data.csv`).

Example (PowerShell):

```powershell
Invoke-RestMethod -Method Post -Uri "https://stock-sheet-exporter-production.up.railway.app/api/export/tsv" `
  -ContentType "application/json" `
  -Body '{"symbols":["BIDU","AAPL"],"columns":["symbol","price","pe_fwd","roe_ttm","eps_fy0","eps_fy1","eps_fy2"],"revenue_unit":"billions"}'
```

---

## Deploying to Railway

This repo includes [Dockerfile](Dockerfile) and [railway.toml](railway.toml) (configured with `healthcheckPath = "/api/health"`).

### Option A: Railway CLI

```powershell
railway login
railway init
railway up
railway domain
```

### Option B: Connect GitHub Repo for Auto-Deploys

1. Push this repository to GitHub (`git remote add origin <your-repo-url> && git push -u origin main`).
2. In the Railway dashboard (or via `railway service source connect`), link the GitHub repo and `main` branch.
3. Railway automatically builds the Dockerfile and deploys on every push.

---

## Troubleshooting

- **A metric shows `—` for an ETF (e.g., `SCHD`, `VOO`):** ETFs do not have corporate consensus EPS/revenue estimates, PEG, or balance sheet ratios; quote price and dividend yield still populate.
- **Numbers look cached:** Click **Refresh** in the UI (or pass `"force_refresh": true` to `/api/data`) to bypass the 5-minute in-memory TTL cache.
- **Want offline test data without network requests:** Start with `DATA_PROVIDER=mock` in `.env` or Railway variables.
