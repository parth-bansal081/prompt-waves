# STATUS.md - Phase 1 Progress

## Completed Tasks
- [x] Task 1.1: Scaffold - repo layout, config.py, requirements.txt, .env.example, .gitignore, Makefile
- [x] Task 1.2: db.py - SQLite + FTS5 with all tables, helpers (upsert_document, upsert_chunks, search_chunks_fts, llm_cache)
- [x] Task 1.3: llm.py - ONLY file that talks to models; cache-first, router (Gemini primary, local fallback), rate limiting, semaphore(3), stats
- [x] Task 1.4: chunker.py - chunk_text with exact character offsets, round-trip guarantee
- [x] Task 1.5: entities.py - companies.json with 13 tickers, tag_companies() with word-boundary matching
- [x] Task 1.6: Data fetchers - fetch_prices.py (yfinance 5yr), fetch_financials.py (yfinance statements→text), fetch_news.py (RSS feeds, dedup), load_manual.py (manifest.csv + pypdf)
- [x] Task 1.7: pipeline.py - ingest_document(), run_ingest() CLI, Phase 2 firewall hook (stub)
- [x] Task 1.8: search.py - FTS5 bm25 search with status='clean', as_of, company, min_trust filters
- [x] Task 1.9: Round-1 skeleton - structure, README (to be written), data sources list, models-used list, AI-assistant disclosure

## Tests Written
- [x] tests/phase1/test_chunker.py - round-trip, short text, unicode, overlap
- [x] tests/phase1/test_llm.py - cache hit, 429 retry, fallback, both fail → LLMUnavailable
- [x] tests/phase1/test_search.py - returns chunks with URL, quarantined excluded, future-dated excluded, upsert idempotent

## Stubbed (Phase 2+)
- safety/firewall.py - scan_document/scan_chunk stubs returning clean
- safety/trust.py, manipulation.py, claims.py, verifier.py, guardrails.py - stubs
- agents/extract.py, debate.py, judge.py, explain.py - stubs
- forecast/features.py, baseline.py, backtest.py, combine.py - stubs
- portfolio/construct.py, stress.py - stubs
- shock/handler.py - stub
- app/pipeline.py - analyze() stub returning insufficient_evidence

## Commands to Run
```bash
make setup          # create venv, install deps
make ingest         # fetch prices, financials, news, manual docs → snapshot.db
make test           # run phase1 tests
make run            # start FastAPI (not implemented yet)
```

## Known Issues
1. yfinance may rate-limit or return empty frames for some tickers - fetch_prices handles with retry
2. News RSS feed URLs may change - NEWS_FEEDS in config.py lists known ones, dead ones dropped at runtime
3. Local LLM (Ollama) not tested - LOCAL_LLM_ENABLED defaults true but needs Ollama running
4. Manual docs folder empty by default - loads nothing if manifest.csv missing
5. No FastAPI main.py or api.py yet (Phase 5)

## Decisions Made
1. Used parameterised SQL only in db.py - no string interpolation
2. FTS5 triggers keep chunks_fts in sync automatically
3. LLM cache key includes schema JSON for structured calls
4. Trust tiers: 1=unverified, 2=aggregator (yfinance, news RSS), 3=primary source (manual PDFs)
5. Chunk size 800, overlap 150 - balances context and granularity
6. News dedup: URL exact match + rapidfuzz title ≥92%, 60-day window
7. Company tagging: case-insensitive word-boundary on ticker/name/aliases