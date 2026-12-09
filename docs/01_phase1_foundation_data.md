# PHASE 1 — Foundation and data

Goal: repo scaffold, one gateway for all LLM calls, a document corpus built from real public sources (each document keeps its source URL), chunking with exact character offsets, and keyword search.

Time budget: 2 hours. A *minimal* version of Tasks 1.1, 1.3, 1.4 is what we submit to Hack2Skill Round 1 tonight (see Task 1.9).

---
## Task 1.1 — Scaffold
- Create the layout from `00_AGENT_BRIEF.md` §5, `requirements.txt`, `.env.example`, `.gitignore` (ignore `.env`, `data/cache/`, `node_modules`, `__pycache__`), `Makefile`, `STATUS.md`, a stub `README.md`.
- `config.py`: load env with pydantic-settings or python-dotenv; single `settings` object.
- `Makefile` targets: `setup` (venv + install), `ingest`, `test`, `precompute`, `run` (uvicorn).

## Task 1.2 — `db.py` (SQLite + FTS5)
Open `settings.DB_PATH`, `PRAGMA journal_mode=WAL`. Create tables if missing. Verify FTS5 is available at startup; if not, raise a clear error.

```
documents(doc_id TEXT PK, company TEXT NULL, source_type TEXT, trust INT, source_name TEXT,
          url TEXT, title TEXT, published_at TEXT, fetched_at TEXT, full_text TEXT,
          origin TEXT,      -- fetched | manual | live_feed | fixture
          declared_type TEXT NULL, status TEXT DEFAULT 'clean')   -- clean | quarantined
chunks(chunk_id TEXT PK, doc_id TEXT, start_char INT, end_char INT, text TEXT,
       trust INT, published_at TEXT, company TEXT NULL, status TEXT DEFAULT 'clean')
chunks_fts  -- FTS5 virtual table over chunks.text, kept in sync (content table or triggers)
quarantine(chunk_id TEXT PK, doc_id TEXT, reason TEXT, regex_hits TEXT, created_at TEXT)
claims(claim_id TEXT PK, run_id TEXT, company TEXT, text TEXT, citation_json TEXT, trust INT,
       status TEXT, reject_reason TEXT)
feed_items(item_id TEXT PK, doc_id TEXT, verdict TEXT, reasons_json TEXT, injection INT, created_at TEXT)
forecasts(company TEXT, as_of TEXT, run_id TEXT, json TEXT, PRIMARY KEY(company, as_of, run_id))
portfolio_runs(run_id TEXT PK, created_at TEXT, json TEXT)
llm_cache(key TEXT PK, response TEXT, model TEXT, created_at TEXT)
```
Provide helpers: `upsert_document`, `upsert_chunks`, `get_doc`, `get_chunk`, `search_chunks_fts`. Use parameterised SQL only.

## Task 1.3 — `llm.py` (the ONLY file that talks to models)
Public API:
```python
def call_json(system: str, user: str, schema: type[BaseModel], *, tier: "fast"|"pro"="fast",
              bulk: bool=False, temperature: float=0.0) -> BaseModel
def call_text(system: str, user: str, *, tier="fast", bulk=False) -> str
```
Behaviour:
1. **Cache first.** Key = sha256 of (system, user, schema JSON schema, tier, temperature). Check `llm_cache`; return a cached value if present. Cache hits cost nothing; this is how we survive free-tier limits.
2. **Router.** `bulk=True` (precompute / bulk classification) prefers the local model. `bulk=False` (live path) prefers Gemini. Order of attempts: primary → other provider → raise `LLMUnavailable`.
3. **Gemini** via `google-genai`: structured JSON output with the pydantic schema, temperature 0. Model name from `settings` by tier.
4. **Local** via `openai` client pointed at `LOCAL_LLM_BASE_URL` with JSON-only instruction; parse and validate with pydantic; on invalid JSON retry once with a "return only valid JSON" reminder.
5. **Rate limiting:** token bucket for Gemini (configurable `GEMINI_RPM`, default 10) and exponential backoff on 429/5xx (tenacity, max 4 tries). Global semaphore of 3 concurrent calls.
6. `LLMUnavailable` is handled by callers (fail closed in safety code; degrade gracefully in explain code).
7. Log provider and cache hit/miss per call to a simple counter (`llm.stats()`) used later by the metrics panel.

Tests (`tests/phase1/test_llm.py`, mock the SDKs): cache hit avoids provider call; 429 triggers retry; primary failure falls back; both failing raises `LLMUnavailable`.

## Task 1.4 — Chunker (`ingest/chunker.py`)
```python
def chunk_text(text: str, size=800, overlap=150) -> list[dict]   # {start, end, text}
```
**Golden rule:** `text[c["start"]:c["end"]] == c["text"]` always. Never strip/lowercase/clean before chunking. Prefer breaking at a whitespace near the size boundary but never alter content. Loop must terminate at the last chunk.
Tests: round-trip assertion on random and real docs; very short doc → one chunk; text with unicode and newlines.

## Task 1.5 — Companies registry (`config` or `ingest/entities.py`)
A `companies.json` in `backend/data/` with ~12 entries:
```json
{"ticker":"RELIANCE.NS","name":"Reliance Industries","aliases":["Reliance","RIL"],"sector":"Energy/Conglomerate"}
```
Initial universe (agent must verify each ticker returns price data via yfinance and drop any that do not):
RELIANCE.NS, TCS.NS, INFY.NS, HDFCBANK.NS, ICICIBANK.NS, SBIN.NS, BAJFINANCE.NS, ITC.NS, HINDUNILVR.NS, LT.NS, SUNPHARMA.NS, MARUTI.NS, BHARTIARTL.NS.
Include banks and an NBFC on purpose (rate-hike shock). Sector labels may be hand-set in the JSON.
Also a **training universe** list of ~30 additional liquid Nifty-50 tickers used ONLY for price-based baseline training (Phase 3). Benchmark index: `^NSEI`. Extra series: `^NSEBANK`, `^INDIAVIX`.
`entities.py`: `tag_companies(text) -> list[ticker]` using case-insensitive word-boundary match on name/aliases/ticker symbol.

## Task 1.6 — Data fetchers (each returns plain data; `pipeline.py` writes to DB)
**Prices** (`fetch_prices.py`): yfinance daily OHLCV, 5 years, for the universe, training universe and index series. Save one parquet/CSV per ticker in `backend/data/prices/`. Handle empty frames and rate limits (sleep and retry). Record `fetched_at`.

**Financials** (`fetch_financials.py`): from yfinance, for each universe company, whatever is available (annual and quarterly income statement, balance sheet, cash flow, `info` business summary, key ratios). **Render each statement into readable text** (one row per line: `Total Revenue | 2025-03-31 | 1,234,567,000,000`), one document per statement. These come from a data aggregator, not the company, so use `source_type="financials"` with **trust 2**. Only manually downloaded official PDFs get trust 3. Document URL = the yfinance source ("Yahoo Finance via yfinance"), `published_at` = latest period end date.
Probe at runtime which attributes exist; skip missing ones; never crash.

**News** (`fetch_news.py`): RSS via feedparser. Feeds (list in `config`, verify each URL returns entries; drop dead ones):
- Google News RSS search per company: `https://news.google.com/rss/search?q=<name>+stock&hl=en-IN&gl=IN&ceid=IN:en`
- Economic Times Markets, Moneycontrol, Livemint, Business Standard market RSS (agent finds current URLs; they change).
Use **title + summary only** (do not scrape full articles). One document per item: `source_type="news"`, trust 2, `source_name` = feed publisher, `url` = item link, `published_at` = item date. Tag companies with `tag_companies`. De-duplicate by URL and by near-duplicate title (rapidfuzz ≥ 92). Keep only the last 60 days.

**Manual documents** (`load_manual.py`): read `backend/data/manual_docs/manifest.csv` with columns `file,company,doc_type,title,url,published_at`. For `.pdf` use pypdf to extract text (skip pages with no text, log it); for `.txt/.md` read directly. `doc_type` ∈ {results, filing, press_release, rbi_policy, cpi_release, transcript}. Trust 3. `company` may be empty for macro docs. These are placed there by the human; if the folder is empty, continue.

**Fixtures** (`backend/data/fixtures/`): small synthetic red-team items (rumours, hype cluster, injected docs). Loaded ONLY by tests and the "demo red-team" button; `origin="fixture"`, always labelled "SYNTHETIC TEST ITEM" in the UI. Never mixed into real analysis unless the demo button is used.

## Task 1.7 — Pipeline (`ingest/pipeline.py`)
`ingest_document(doc: dict, scan: bool=True) -> doc_id`:
1. compute stable `doc_id` (hash of url or filename + published_at).
2. upsert into `documents` (untouched `full_text`).
3. `chunk_text` → rows with `chunk_id=f"{doc_id}#{i}"`, copy `trust`, `published_at`, `company`.
4. **Phase 2 hook:** if `scan`, call `safety.firewall.scan_document` and `scan_chunk` for each chunk and set `status` (stub in Phase 1: always `clean`; Phase 2 replaces the stub — keep the hook signature stable).
5. upsert chunks and FTS.
CLI: `python -m app.ingest.pipeline --all` fetches prices, financials, news, manual docs, builds `snapshot.db`, prints counts per `source_type` and per company.

## Task 1.8 — Search (`ingest/search.py`)
```python
def search(query: str, company: str|None, as_of: date|None, k=8, min_trust=1) -> list[dict]
```
FTS5 `bm25` ranking, filters: `status='clean'`, `published_at <= as_of`, optional company, optional minimum trust. Sanitise the query for FTS5 (strip operators, quote tokens). If `company` is set, also return macro docs (`company IS NULL` and `doc_type` in rbi_policy/cpi_release) at lower priority. Return `{chunk_id, doc_id, text, trust, published_at, source_name, url}`.
**Both** the `status='clean'` and `as_of` filters are mandatory; add a test that a quarantined chunk and a future-dated chunk are never returned.

## Task 1.9 — Round-1 skeleton (submit to Hack2Skill tonight, ≤45 min of effort)
Ensure the repo has: structure, README with architecture diagram (ASCII is fine), data sources list, models-used list, AI-assistant disclosure, and the working fetchers. Push as a **new, non-forked repo** with the same files for every team member.

---
## Acceptance tests (`make test` must pass)
1. chunk round-trip on ≥3 real ingested documents.
2. `llm` cache/retry/fallback tests (mocked).
3. `make ingest` produces ≥ 10 companies with price data and ≥ 150 documents total; prints a summary table.
4. `search("revenue growth", "TCS.NS", today)` returns ≥ 3 chunks each with a non-empty `url`.
5. Quarantined and future-dated chunks never appear in search.
6. Running `make ingest` twice does not duplicate rows (upsert).
Update `STATUS.md`, commit, stop.
