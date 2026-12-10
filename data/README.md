# PromptWaves ("Signal in the Noise") — Dataset Repository

Canonical dataset snapshot for the PromptWaves ("Signal in the Noise") financial intelligence and safety verification corpus.

For full folder-by-folder origins, fetch methods, fetch timestamps, and provider usage terms, see [data/PROVENANCE.md](data/PROVENANCE.md).

## Snapshot & Live Refresh

* **Static Snapshot Fetch Date:** `2026-12-10`
* This repository contains a static snapshot fetched and verified on `2026-12-10` across Yahoo Finance, financial news/RSS feeds, Screener.in, NSE India (`nse-mcp` / corporate archives), RBI, MoSPI, and authored `SYNTHETIC` red-team items.
* **Terms Note:** Yahoo Finance market data and third-party publisher/exchange sources are included **for hackathon evaluation and research purposes only**, in accordance with each provider's terms; all outputs must cite upstream source URLs.
* The Docker image seeds this snapshot during its build. `POST /refresh` reruns analysis against the ingested corpus; it does not fetch new upstream data. To fetch live data, run the explicit ingestion command (`make ingest`) before precomputing forecasts.

## Loader Contract (No Blind Recursive Globs)

To avoid duplicate ingestion or pulling raw provenance captures into the main index, the loader must read **only** these explicit named folders (filtered by `data/companies.json`):

* `data/prices`
* `data/news`
* `data/financials`
* `data/official_docs`
* `data/redteam`

**Ignore `data/raw/nse_mcp/`** during document ingestion (it is stored strictly for provenance and raw NSE citation verification). Do **not** glob `**/*.json` or `**/*.pdf` across `data/`.

## Repository Layout

```text
data/
  companies.json        # 12 core NSE companies (including banks + NBFC)
  prices/               # 45 daily OHLCV CSVs (12 core + 30 baseline + 3 indices)
  news/                 # 144 recent news JSON documents (12 per core ticker)
  financials/           # 36 financial statement .txt extracts (Trust Tier 2)
  official_docs/        # 14 PDFs + manifest.csv (Trust Tier 3)
  redteam/              # redteam_feed.json (10 SYNTHETIC safety test cases)
  raw/nse_mcp/          # 42 raw NSE MCP snapshots (provenance only; ignored by loader)
  PROVENANCE.md         # sources, fetch methods, fetch date, and terms note
```

Fixture mirrors & safety spec at repo root:
* `backend/data/fixtures/redteam_feed.json`
* `tests/fixtures/redteam_feed.json`
* `02_phase2_safety.md`

## Important Notes on Trust Tiers & Official Documents

1. **Company Filings (`doc_type=filing`, Trust Tier 3):**
   The 12 company PDFs (`results_*.pdf`) in `data/official_docs/` are **NSE Regulation 30 corporate announcements and disclosures** (investor meet notices, newspaper publications, ESOP allotment, merger order, production update, regulatory/GST penalty orders, and a press release) — **they are not quarterly earnings statements**. Revenue, profit, balance sheet, and cash flow claims must be sourced from `data/financials/` (Trust Tier 2).
2. **Macro Releases (`doc_type=rbi_policy` and `cpi_release`, Trust Tier 3):**
   * `rbi_mpc_2026_12_04.pdf` — Reserve Bank of India Monetary Policy Statement, 2026-27 (December 2–4, 2026).
   * `mospi_cpi_2026_10.pdf` — MoSPI / NSO Consumer Price Index Press Release on Base `2024=100` for October 2026 (`2026-11-12`).
3. **Corpus Document Count (Phase 1 Gate >= 150):**
   * `144` news documents + `36` financial statement documents + `14` official PDFs + `10` synthetic red-team items = **204 documents** (plus `45` price CSVs, `companies.json`, and `42` raw provenance snapshots).

## Git & Repository Size Check

* Total repository size is ~`56.2 MB`, with largest single file `data/official_docs/results_LT.pdf` at `6.80 MB` (well below GitHub's `100 MB` per-file limit).
* Do **not** commit generated database artifacts such as `snapshot.db` (which duplicate ingested corpus data); keep `*.db` / `snapshot.db` in `.gitignore`.
