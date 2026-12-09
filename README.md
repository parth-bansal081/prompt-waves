# PromptWaves — Autonomous AI Research Desk for Indian Stocks

An AI system that researches Indian companies, debates evidence, commits to probabilistic forecasts with citations, resists manipulation, manages a paper portfolio, and explains everything to first-time investors.

**Hackathon:** PromptWaves | **Deadline:** 10 Dec 2026, 10:00 PM IST

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        FRONTEND (Next.js)                       │
│  Dashboard │ Company View │ Portfolio │ Shock Panel │ Settings  │
└──────────────────────────┬──────────────────────────────────────┘
                           │ REST API
┌──────────────────────────▼──────────────────────────────────────┐
│                      BACKEND (FastAPI)                          │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐            │
│  │ Ingest   │ │ Safety   │ │ Agents   │ │ Forecast │            │
│  │ Pipeline │ │ Firewall │ │ Extract  │ │ Baseline │            │
│  │          │ │ Trust    │ │ Debate   │ │ Backtest │            │
│  │          │ │ Verify   │ │ Judge    │ │ Combine  │            │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘            │
│       │            │            │            │                  │
│       └────────────┴─────┬───────┴────────────┘                  │
│                          ▼                                       │
│              ┌───────────────────────┐                           │
│              │   SQLite + FTS5       │                           │
│              │   (snapshot.db)       │                           │
│              └───────────────────────┘                           │
└─────────────────────────────────────────────────────────────────┘
                           │
              ┌────────────┼────────────┐
              ▼            ▼            ▼
         ┌─────────┐ ┌──────────┐ ┌──────────┐
         │ Gemini  │ │ Local    │ │ yfinance │
         │ (API)   │ │ LLM      │ │ (prices) │
         └─────────┘ └──────────┘ └──────────┘
```

---

## Data Sources

| Source | Type | Trust | Use |
|--------|------|-------|-----|
| Yahoo Finance (yfinance) | Prices, Financials | 2 (aggregator) | OHLCV 5yr, statements, info |
| Google News RSS | News | 2 (aggregator) | Title + summary, 60 days |
| Economic Times / Moneycontrol / Livemint / Business Standard RSS | News | 2 (aggregator) | Market feeds |
| Manual PDFs (filings, transcripts, RBI/CPI releases) | Primary | 3 (primary) | High-trust documents |
| Synthetic fixtures | Test | — | Red-team demos only |

**Universe:** 13 Nifty-50 liquid tickers (RELIANCE, TCS, INFY, HDFCBANK, ICICIBANK, SBIN, BAJFINANCE, ITC, HINDUNILVR, LT, SUNPHARMA, MARUTI, BHARTIARTL) + 30 training tickers + indices (^NSEI, ^NSEBANK, ^INDIAVIX)

---

## Models Used

| Model | Provider | Purpose |
|-------|----------|---------|
| gemini-2.5-flash | Google AI Studio | Fast live-path calls (extraction, debate, explain) |
| gemini-2.5-pro | Google AI Studio | Pro-tier complex reasoning |
| Local (Ollama, OpenAI-compatible) | Self-hosted | Bulk precompute, classification, fallback |

**LLM Access:** ONLY through `backend/app/llm.py` — cache-first, router with fallback, rate-limited (3 concurrent, 10 RPM Gemini).

---

## AI Coding Assistant Disclosure

This project was built with the assistance of AI coding agents (OpenCode, Claude). All code was written fresh for this hackathon per competition rules.

---

## Quick Start

```bash
# 1. Setup
make setup

# 2. Configure .env (copy .env.example → .env, add GEMINI_API_KEY)
cp .env.example .env
# edit .env

# 3. Ingest data (builds snapshot.db)
make ingest

# 4. Run tests
make test

# 5. Start API (Phase 5)
make run
```

---

## Project Structure

```
/backend
  app/
    config.py          # Settings, feed URLs, ticker lists
    db.py              # SQLite + FTS5, all table helpers
    llm.py             # ONLY LLM gateway (cache, router, fallback)
    schemas.py         # Pydantic models (Citation, Claim, Forecast, etc.)
    main.py            # FastAPI entry (Phase 5)
    api.py             # REST endpoints (Phase 5)
    ingest/
      fetch_prices.py
      fetch_financials.py
      fetch_news.py
      load_manual.py
      chunker.py
      entities.py
      pipeline.py
      search.py
    safety/
      firewall.py
      trust.py
      manipulation.py
      claims.py
      verifier.py
      guardrails.py
    agents/
      extract.py
      debate.py
      judge.py
      explain.py
    forecast/
      features.py
      baseline.py
      backtest.py
      combine.py
    portfolio/
      construct.py
      stress.py
    shock/
      handler.py
    pipeline.py        # analyze(company, as_of) orchestrator
  tests/phase1/        # Chunker, LLM, Search tests
  data/
    prices/            # Parquet files per ticker
    manual_docs/       # PDFs + manifest.csv
    fixtures/          # Synthetic red-team items
    cache/             # LLM cache (SQLite)
    snapshot.db        # Main database
/frontend              # Next.js + Tailwind + Recharts (Phase 5)
```

---

## Phase Gates

| Phase | Gate |
|-------|------|
| 1 Foundation | `make ingest` builds snapshot; search returns cited chunks; LLM cache test passes |
| 2 Safety | Red-team tests pass; verifier rejects 6 bad-claim cases |
| 3 Intelligence | `analyze("RELIANCE.NS")` returns valid Forecast with cited thesis |
| 4 Risk/Shock | Portfolio within limits; 3 shock scenarios behave correctly |
| 5 API/UI/Deploy | Deployed link works; live feed re-run < 60s |
| 6 Hardening | Checklist complete |

---

## License

MIT — Hackathon project for PromptWaves.