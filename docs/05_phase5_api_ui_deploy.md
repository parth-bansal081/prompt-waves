# PHASE 5 — API, UI, deployment

Goal: a deployed, judge-friendly app. Judges must be able to **add a feed item and re-run analysis live**, trigger shocks, click any citation, and read plain-language explanations.

---
## Task 5.1 — API (`app/api.py`, `main.py`)
FastAPI, CORS from `ALLOWED_ORIGINS`, JSON everywhere, pydantic response models. All text fields pass through `filter_output` before returning.

| Route | Purpose |
|---|---|
| `GET /health` | `{ok, db_docs, last_precompute, llm_providers_available}` |
| `GET /companies` | list with latest forecast: ticker, name, sector, p_final, direction, status, confidence_label |
| `GET /company/{ticker}` | forecast, thesis, claims (passed), rejected-claim count, explanation, price series (last 1y), baseline metrics |
| `POST /analyze/{ticker}` | force re-run, returns forecast + `trace`; body `{as_of?}` |
| `GET /document/{doc_id}` | full text + metadata (`url`, `source_name`, `trust`, `published_at`) and optional `?highlight_start=&highlight_end=` window |
| `GET /blocked` | quarantined chunks, rejected/unverified feed items with reasons and "what would verify this" |
| `POST /feed` | body `{text, source_label, url?, declared_type?}` → `handle_event`; returns `ShockResult` |
| `POST /shock/demo/{kind}` | `kind` ∈ `rate_hike`, `fake_fraud`, `poisoned` → loads the synthetic fixture (clearly marked SYNTHETIC) and calls `handle_event` |
| `POST /feed/reset` | delete live items, recompute |
| `GET /portfolio` | weights, cash, sector exposure, ledger, stress report, limit actions |
| `GET /metrics` | citation pass rate, claims verified/rejected counts, items blocked by type, injections caught, baseline Brier vs base-rate Brier, LLM calls / cache hits / providers used, average analyze latency |
| `GET /disclosures` | the constants: limits, disclaimer, data sources, models used, AI assistants used |

Long runs: `POST /feed` and `POST /analyze` run synchronously with a 90 s server timeout; return partial `steps` as they finish if easy (SSE optional). Never return raw exceptions; return `{error, hint}`.
Startup: load DB and warm caches. The image build seeds the bundled snapshot without external provider calls. `POST /refresh` reruns LLM-backed analysis over the ingested corpus; it does not fetch upstream data. Run ingestion explicitly before precomputing when live source data is required.

## Task 5.2 — Frontend (Next.js app router, Tailwind, Recharts)
Style: clean, light, readable on a laptop projector; large type for probabilities; no clutter. A persistent top banner: *"Paper trading only · Education, not advice"*. A **Disclosures** footer link.

Pages and components:
1. **Dashboard `/`**: table of companies: name, sector, "chance of beating Nifty in 4 weeks" (%), direction chip (Likely outperform / No clear edge / Likely underperform), confidence label, evidence count. Click → company page. Side card: portfolio summary and a metrics strip (citations verified %, items blocked, injections caught).
2. **Company `/company/[ticker]`**: header with probability gauge; **Plain-language box** (explainer, jargon box; language toggle EN/हिं if Hindi done, speaker button for TTS); **Thesis** where each `[cl_…]` renders as a numbered citation chip; **Bull / Bear / Risk** debate columns; price chart with Nifty overlay (Recharts); **Evidence list**: each claim with trust badge (Official / Mid-tier news / Unverified) and its quote.
3. **Citation viewer** (drawer): on chip click, loads `/document/{id}`, shows source name, link, date, trust and the full passage with the quote **highlighted** at the verified offsets. "Open original source" link.
4. **Blocked panel `/blocked`**: three tabs: *Quarantined (injection)*, *Held (unverified)*, *Rejected (hype / contradicted)*; each row shows excerpt, reasons, matched patterns, and "what would verify this". Tag synthetic items visibly.
5. **Portfolio `/portfolio`**: weights bar chart, sector exposure vs cap, cash, ledger table with the PAPER TRADES header, stress report with limit actions in plain words.
6. **Live console `/live`** (judge-facing, make it obvious): a form (text, source label, optional URL, declared type dropdown); three **demo shock** buttons; step-by-step progress ("Firewall → Source check → Corroboration → Re-analysis → Portfolio") with spinner; result card: verdict, reasons, **before → after table** (probability, weight, why with citations); "Reset live feed" button.
7. **Metrics `/metrics`** and **Disclosures `/disclosures`**: render API output directly, including the baseline reliability table, shown honestly.
Frontend never calls market-data providers or LLMs; it only calls the API. `NEXT_PUBLIC_API_URL` env var.
Accessibility basics: contrast, labels, keyboard-focusable chips.

## Task 5.3 — Deployment
- **Backend:** Render or Railway web service from the repository root using `backend/Dockerfile`. The image build copies only the canonical snapshot folders, ingests their documents, and trains the baseline with the bundled price CSVs; it does not call an LLM during the build. Do not commit generated SQLite/model artifacts. Set env vars in the host dashboard, never in the repo. Free tiers sleep when idle: set up an **uptime ping to `/health` every 5 minutes**, and hit it before demos.
- **Frontend:** Vercel, root `/frontend`, `NEXT_PUBLIC_API_URL` = backend URL. Check CORS.
- **LLM at runtime:** Gemini key set on the backend. Local LLM is used only on the developer's machine for `make precompute`; the deployed app must work with Gemini alone, and with *cached results only* if Gemini is rate-limited (the UI shows "served from cache").
- SQLite in the container image provides the reproducible seed; runtime feed items and generated forecasts are ephemeral and vanish on restart (`/feed/reset` semantics). Use persistent storage only if runtime state must survive restarts.
- Add `Dockerfile` only if the host needs it.

## Task 5.4 — README (judged under Engineering)
Sections: What it does; Architecture diagram (ASCII) with data flow `sources → ingest → firewall → claims → verifier → agents → forecast → portfolio → UI`; **Data sources used** (each with URL and what was taken; manual documents listed with their source URLs); **Models used** (Gemini model names, local model name, what each is used for); **AI coding assistants used** (disclose); How to run locally; Safety design (three-layer firewall, trust tiers, source-corroboration, verifier checks A–E); Forecast method and **measured** baseline metrics; Risk limits; Known limitations and honest caveats (weak 20-day signal, aggregator data may lag, unofficial yfinance, synthetic red-team fixtures labelled); Disclaimer. Screenshots folder.

---
## Acceptance tests
1. Fresh-browser test on the deployed URLs: dashboard loads < 3 s; company page shows chips that open the highlighted passage.
2. Live console: submit a benign item → completes < 60 s with a visible before/after; `/feed/reset` restores the original state.
3. All three demo shock buttons produce the behaviours in Phase 4.
4. `/metrics` and `/disclosures` populated; banner and disclaimer visible on every page.
5. No API keys in the repo (`git grep -i "AIza"` etc. returns nothing).
Update `STATUS.md`, commit, stop.
