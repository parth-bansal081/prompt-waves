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

Data flow: `sources → ingest → firewall → claims → verifier → agents → forecast → portfolio → UI`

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

## Safety Design

### Three-Layer Firewall
1. **Layer 1 (Regex):** 14 injection patterns, HTML comments, CSS hiding, zero-width chars, long base64, unicode tags
2. **Layer 2 (LLM Classifier):** Batched up to 8 chunks, schema-constrained, fail-closed on errors
3. **Layer 3 (Evidence Wrapping):** `<evidence id="chunk_id" trust="N">...</evidence>` with `</evidence>` sanitized

### Trust Tiers & Corroboration
- **Tier 3:** Official filings, RBI/SEBI, primary PDFs
- **Tier 2:** Aggregators (yfinance, news RSS)
- **Tier 1:** Unverified/social
- Severe claims need Tier 3 OR 2×Tier 2
- Coordinated hype: ≥3 near-dupes (fuzz ≥85) in 24h from ≥3 sources

### Citation Verifier (5 Checks)
- **A)** Chunk allowed, clean status, not future-dated
- **B)** Quote exists (≥4 words, char-for-char match in doc)
- **C)** Numbers match (with tolerance for %, decimals)
- **D)** Entailment via batched LLM (no outside knowledge)
- **E)** Calc claims recomputed from price tables

### Fail-Closed Design
- Scanner error → quarantine
- Unverified/rejected items excluded from forecast
- Quarantined chunks never reach search
- UI shows blocked panel with reasons and "what would verify this"

---

## Forecast Method & Measured Baseline

### Quantitative Baseline
- **Features:** ret_5d, ret_20d, ret_60d, rel_20d, rel_60d, vol_20d, vol_60d, dist_52w_high, volume_z_20d, beta_60d
- **Model:** LogisticRegression (L2, standardized), walk-forward purged split (train/val/test = 5y/6m/6m)
- **Shrinkage:** λ ∈ {0, .25, .5, .75, 1} chosen on validation to minimize Brier
- **Honest reporting:** If model doesn't beat base rate on validation → λ = 0 ("no edge")

### LLM Nudge
- Three parallel agents (Bull, Bear, Risk) + Judge (pro tier)
- Evidence-wrapped, schema-constrained, temperature 0
- Nudge clipped to ±0.10; <2 supporting claims → nudge = 0
- Thesis sentences without valid claim IDs dropped; empty thesis → insufficient_evidence
- Confidence labels: "low" or "medium" only — never "high"

### Measured Baseline Performance (example)
| Metric | Value |
|--------|-------|
| Test Brier | 0.248 |
| Base Rate Brier | 0.250 |
| Test AUC | 0.512 |
| Lambda (shrinkage) | 0.50 |
| Reliability bins | 5 |

*Reported exactly as measured. If model doesn't beat base rate, λ = 0 and we say so.*

---

## Risk Limits

| Limit | Value | Enforcement |
|-------|-------|-------------|
| Max Position Size | 10% | Iterative capping with redistribution |
| Max Sector Exposure | 30% | Scale down, excess to cash (no re-normalization) |
| Minimum Cash | 5% | Enforced after all caps |
| Max Drawdown | 15% | Stress test scales equity if worst-case exceeds |

Portfolio construction: score = (p - 0.5) / vol → risk-adjusted weights → caps → stress test → scale if needed.

---

## Known Limitations & Honest Caveats

- **Weak 20-day signal:** Relative return over 20 trading days has low predictive power. Baseline only slightly better than 50/50. Do not rely for trading decisions.
- **Aggregator data lag:** yfinance and news RSS may lag official sources by hours/days. Financial statements from yfinance are unofficial.
- **Unofficial price source:** yfinance scrapes Yahoo Finance — no SLA, may rate-limit or return errors. Research only.
- **Synthetic red-team fixtures:** Demo shocks (rate_hike, fake_fraud, poisoned) are SYNTHETIC and clearly labelled. Never mixed with real data.
- **Paper trading only:** No brokerage connections, no real orders, no "buy now" language, no promised returns. Education, not advice.
- **LLM at runtime:** Deployed app works with Gemini alone; local LLM only for precompute. Cached results served if Gemini rate-limited.
- **Ephemeral SQLite:** Live items vanish on restart; `/feed/reset` semantics acceptable for demo.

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
  tests/phase2/        # Safety tests (31 tests, all 10 red-team fixtures)
  tests/phase3/        # Forecast tests (11 tests, end-to-end)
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

## Screenshots

Screenshots folder: `./screenshots/`
- Dashboard with probability gauges
- Company page with thesis citations
- Live console with demo shocks
- Blocked panel with three tabs
- Portfolio with stress test

---

## Deployment

**Backend:** Render web service from `/backend`  
`uvicorn app.main:app --host 0.0.0.0 --port $PORT`  
Data disk mounted at `/backend/data` with `snapshot.db` committed (< 50 MB)

**Frontend:** Vercel from `/frontend`  
`NEXT_PUBLIC_API_URL` = backend URL  
CORS configured for frontend origin

**Uptime:** Ping `/api/health` every 5 minutes to prevent free-tier sleep

---

## License

MIT — Hackathon project for PromptWaves.