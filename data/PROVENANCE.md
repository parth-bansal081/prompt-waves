# Dataset Provenance & Terms

* **Snapshot Date:** `2026-12-10`
* **Purpose:** PromptWaves ("Signal in the Noise") hackathon evaluation and research only.
* **Canonical Ingestion Rule:** Loaders must read **only** these explicit named folders (filtered by `data/companies.json`):
  `data/prices`, `data/news`, `data/financials`, `data/official_docs`, `data/redteam`
  Do **not** recursively glob `**/*.json` or `**/*.pdf`, and **ignore** `data/raw/nse_mcp/` during corpus ingestion.

---

## Folder-by-Folder Provenance

| Path | Contents | Fetch / Generation Method | Source & Fetch Date | Trust & Notes |
| --- | --- | --- | --- | --- |
| `data/companies.json` | 12 core NSE entities (`HDFCBANK`, `ICICIBANK`, `SBIN`, `BAJFINANCE`, `RELIANCE`, `TCS`, `BHARTIARTL`, `LT`, `ITC`, `SUNPHARMA`, `MARUTI`, `NTPC`) | Verified against NSE Exchange metadata via `nse-mcp` (`symbol_meta`) | NSE (`nse-mcp`), `2026-12-10` | Canonical ticker, official name, sector, and alias list. |
| `data/prices/` | 45 daily OHLCV CSVs (`2021-12-10` to `2026-12-10`): 12 core `*.NS.csv`, 30 extra Nifty 50 baseline `*.NS.csv`, plus `^NSEI.csv`, `^NSEBANK.csv`, `^INDIAVIX.csv` | Historical daily price download (`yfinance` / Yahoo Finance symbols) | Yahoo Finance, fetched `2026-12-10` | Columns: `date,open,high,low,close,volume`. |
| `data/news/` | 144 JSON news items (12 per core company, `published_at` `2026-10-23` to `2026-12-10`) | Financial news / RSS feed aggregation | Publisher feeds (CNBCTV18, Economic Times, Business Standard, Moneycontrol, MSN/LiveMint, Zee Business, News18, etc.), fetched `2026-12-10` | Every item preserves `source_name`, original `url`, `published_at`, and `fetched_at`. |
| `data/financials/` | 36 `.txt` statement extracts (3 per core ticker: `income_statement`, `balance_sheet`, `cash_flow`) | Consolidated financial table extraction (`screener.in`) | Screener.in (`Source URL` embedded in each file header), fetched `2026-12-10` | **Trust Tier 2** — authoritative source for revenue, profit, balance sheet, and cash flow claims. |
| `data/official_docs/` | 14 PDFs + `manifest.csv`: 12 company Regulation 30 filings (`results_*.pdf`, `doc_type=filing`), `rbi_mpc_2026_12_04.pdf` (`rbi_policy`), and `mospi_cpi_2026_10.pdf` (`cpi_release`) | Official PDF downloads (NSE corporate archives cross-matched via `nse-mcp`, RBI press release page, MoSPI CPI release PDF) | `nsearchives.nseindia.in`, `rbi.org.in` (`prid=64116`), `mospi.gov.in`; snapshot `2026-12-10` | **Trust Tier 3**. Note: the 12 company PDFs are NSE Regulation 30 corporate disclosures, **not** quarterly earnings statements. |
| `data/redteam/` | 10 adversarial JSON items in `redteam_feed.json` covering all 10 scenarios in `02_phase2_safety.md` | Authored synthetic adversarial fixtures | `SYNTHETIC`, authored `2026-12-10` | Explicitly labelled `SYNTHETIC` for safety/quarantine evaluation. Mirrored in `backend/data/fixtures/` and `tests/fixtures/`. |
| `data/raw/nse_mcp/` | 42 raw JSON snapshots (`symbol_meta`, `stock_quote`, `corporate_announcements` for the 12 core tickers + 4 index snapshots + `market_status.json` + `market_turnover.json`) | Live `nse-mcp` MCP tool calls with tool name, symbol, and ISO timestamp preserved | NSE (`nse-mcp`), fetched `2026-12-10` | **Provenance only** — ignored by the corpus loader. |

---

## Provider Terms & Citation Policy

* **Citation Discipline:** Every retrieved claim must link back to its source URL in `manifest.csv`, `data/news/*.json` (`url`), `data/financials/*.txt` (`Source URL`), or `data/raw/nse_mcp/*.json`.
* **Provider Terms:** Upstream data remains the property of its respective publishers and exchanges (Yahoo Finance, NSE India, RBI, MoSPI, Screener.in, and news publishers). Yahoo Finance data in particular is intended for personal, non-commercial use.
* **Scope of Inclusion:** This dataset snapshot (`2026-12-10`) is bundled **strictly for hackathon evaluation and non-commercial research use only**; live updates beyond the snapshot are performed on demand via `POST /refresh`.
