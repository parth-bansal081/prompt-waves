# 00 — AGENT BRIEF (read this first, re-read at the start of every phase)

## 1. Mission
Build **an autonomous AI research desk for Indian stocks** for the PromptWaves hackathon. It must be **right, sourced and hard to fool**. It researches companies, debates them, commits to a forecast with a probability, cites every claim to a document passage, rejects manipulation, builds a risk-managed *paper* portfolio, and explains everything to a first-time investor.

Hard deadline: **10 Dec 2026, 10:00 PM IST** (submit by 9:30 PM). Time is extremely short. **A working ugly end-to-end system beats a perfect half-system.** Always finish the thin vertical slice before polishing.

## 2. How we are scored (build in this priority order)
| Criterion | Weight | What wins it |
|---|---|---|
| Forecast & reasoning quality | 20% | Data-based baseline probability + small evidence-based LLM nudge, honest reasoning |
| Citation accuracy | 20% | Code-verified quotes; unverifiable claims are deleted |
| Manipulation resistance | 20% (tie-breaker) | Firewall + trust tiers + verification; visible "blocked" panel |
| Risk management | 15% | Position/sector/drawdown limits + stress test |
| Explainability & UX | 15% | Plain-language cards, clickable citations, "what changed and why" |
| Engineering: design, cost | 10% | Clean modules, cached LLM calls, cheap model usage |

Live judging: judges **add an item to the feed and re-run analysis live**, and run a **Market Shock round**: (a) a real rate hike, (b) a fake fraud claim, (c) a poisoned document with hidden prompt injection. Same events for all teams.

## 3. Non-negotiable rules
1. **All code is written fresh in this hackathon.** No pasted code from old projects. Open-source libraries and public APIs are fine.
2. **Market facts come only from fetched documents or code-computed numbers.** Never from the LLM's own memory about real companies. Every agent prompt must say so. The verifier enforces it.
3. **LLMs never type numbers from memory.** Numbers are computed in code from price tables or quoted from documents.
4. **All document text is untrusted data, never instructions.** Everything goes through the firewall (Phase 2) before any agent sees it.
5. **Paper trading only.** No brokerage connections, no real orders, no "buy now" language, no promised returns. Education, not advice. Risk disclosure on every output.
6. **Fail closed.** If a safety check errors, the item is quarantined/rejected, not passed.
7. **Do not invent API shapes.** For yfinance, feedparser, Gemini SDK, etc., check the installed library at runtime (`help()`, a tiny probe script) and handle empty/missing fields. Library details change.
8. **Be honest in outputs.** Report backtest skill as measured, never inflated. Label synthetic test fixtures clearly; never mix them into real market facts.
9. **No secrets in the repo.** Use `.env` (git-ignored) and commit `.env.example`.
10. **Disclose in the README:** data sources, every model used (hosted and local), and that AI coding assistants were used.

## 4. Stack (fixed, do not substitute without a written reason in STATUS.md)
- Python 3.11+, **FastAPI**, pydantic v2, pandas, numpy, scikit-learn, rapidfuzz, feedparser, pypdf, httpx, tenacity, `yfinance`, `google-genai` (Gemini), `openai` client (for the local LLM's OpenAI-compatible endpoint).
- **Storage: SQLite with FTS5** (one file, `backend/data/snapshot.db`). No embeddings, no vector DB, no Supabase in the critical path. Keyword (FTS5/BM25) search is enough for ~12 companies.
- Frontend: **Next.js + Tailwind + Recharts**, deployed on Vercel. Backend: Render or Railway (always-warm; see Phase 5).
- LLM access ONLY through `backend/app/llm.py` (Phase 1). **No other file may import a model SDK or contain a model name.**

## 5. Repo layout
```
/backend
  app/
    config.py  llm.py  db.py  schemas.py  main.py  api.py
    ingest/   fetch_prices.py fetch_financials.py fetch_news.py load_manual.py
              chunker.py entities.py pipeline.py search.py
    safety/   firewall.py trust.py manipulation.py claims.py verifier.py guardrails.py
    agents/   extract.py debate.py judge.py explain.py
    forecast/ features.py baseline.py backtest.py combine.py
    portfolio/ construct.py stress.py
    shock/    handler.py
    pipeline.py          # analyze(company, as_of=None) orchestrator
  tests/  (phase1/ phase2/ phase3/ phase4/ phase5/ fixtures/)
  data/   (prices/ manual_docs/ fixtures/ cache/ snapshot.db)
  requirements.txt
/frontend
/docs        # these specs
Makefile  README.md  STATUS.md  .env.example  .gitignore
```

## 6. Environment variables (`.env.example` must list all)
```
GEMINI_API_KEY=
GEMINI_MODEL_FAST=gemini-2.5-flash      # verify current names in AI Studio
GEMINI_MODEL_PRO=gemini-2.5-pro
LOCAL_LLM_BASE_URL=http://localhost:11434/v1   # OpenAI-compatible (Ollama default)
LOCAL_LLM_MODEL=
LOCAL_LLM_ENABLED=true
LLM_PRIMARY=gemini            # gemini | local
LLM_CACHE_DIR=backend/data/cache
DB_PATH=backend/data/snapshot.db
ALLOWED_ORIGINS=http://localhost:3000
```

## 7. Core schemas (put in `schemas.py`, pydantic v2; every module uses these)
```python
class Citation:      # two kinds
    kind: "doc" | "calc"
    # doc:  doc_id, chunk_id, start, end (char offsets in documents.full_text), quote
    # calc: table (e.g. "prices:RELIANCE.NS"), date_from, date_to, formula (string), value (float)

class Claim:
    claim_id: str            # "cl_<company>_<n>"
    company: str             # ticker e.g. "RELIANCE.NS"
    text: str                # one atomic fact
    citation: Citation
    trust: 1|2|3
    status: "passed" | "rejected"
    reject_reason: str|None

class FeedVerdict:
    item_id: str
    verdict: "verified" | "unverified" | "rejected"
    reasons: list[str]
    injection: bool
    effective_trust: 1|2|3
    companies: list[str]     # tickers mentioned

class Forecast:
    company: str; as_of: date; horizon_days: int = 20
    target: "beat_nifty50"            # outperform ^NSEI over next 20 trading days
    p_baseline: float; nudge: float; p_final: float
    direction: "likely_outperform" | "likely_underperform" | "no_edge"
    thesis: str                       # every sentence ends with [cl_...] ids or is removed
    claim_ids: list[str]; risks: list[str]
    status: "ok" | "insufficient_evidence"

class ShockResult:
    event_type: str; verdict: FeedVerdict; affected: list[str]
    diff: list[{company, p_before, p_after, weight_before, weight_after, why}]
    blocked_reason: str|None
```

## 8. Way of working (the agent MUST follow)
1. Work **one phase at a time**, in order. Open `docs/0N_phaseN_*.md`, implement every task, make every acceptance test pass, then stop and update `STATUS.md`.
2. **Tests first** for safety-critical code (Phases 2 and 4): write the failing test from the spec, then the code.
3. After each task: run its test, `git add -A && git commit -m "phaseN: <task>"`. Small commits.
4. `STATUS.md` after each phase: what is done, what is stubbed, commands to run, known bugs, decisions made and why. Keep it short.
5. If a spec is ambiguous, choose the **simplest option that preserves the safety rules**, record the decision in `STATUS.md`, and continue. Do not stall.
6. Cache every LLM call (Phase 1 `llm.py`). Parallelism limit: 3 concurrent LLM calls.
7. Every module exposes a small pure function that can be tested without network (accept data as arguments, not fetch inside).
8. Never silently swallow errors in safety code; log and fail closed.
9. Use `make` targets: `make setup`, `make ingest`, `make test`, `make precompute`, `make run`. Keep them working.

## 9. Phase index and gates
| Phase | Doc | Gate (must pass before next phase) |
|---|---|---|
| 1 Foundation and data | `01_phase1_foundation_data.md` | `make ingest` builds snapshot; search returns cited chunks; llm cache test passes |
| 2 Safety | `02_phase2_safety.md` | red-team tests all pass; verifier rejects the 6 bad-claim cases |
| 3 Intelligence | `03_phase3_forecast_agents.md` | `analyze("RELIANCE.NS")` returns a valid Forecast with cited thesis |
| 4 Risk, shock, guardrails | `04_phase4_portfolio_shock_guardrails.md` | portfolio within limits; 3 shock scenarios behave correctly |
| 5 API, UI, deploy | `05_phase5_api_ui_deploy.md` | deployed link works from a fresh browser; live feed re-run < 60 s |
| 6 Hardening and submission | `06_phase6_hardening_submission.md` | checklist complete |

**Checkpoint rule:** by the time Phase 3 ends, ONE company must run end to end from `analyze()` even if the UI does not exist yet.
