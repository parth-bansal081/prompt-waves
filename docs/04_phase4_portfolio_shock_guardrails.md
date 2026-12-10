# PHASE 4 — Risk, Market Shock, guardrails, plain-language explainer

---
## Task 4.1 — Paper portfolio (`portfolio/construct.py`)
Config constants (in `config.py`, shown in UI):
```
MAX_POSITION = 0.10     # per stock
MAX_SECTOR   = 0.30
MIN_CASH     = 0.10
MAX_DRAWDOWN_LIMIT = 0.12   # worst 20-day portfolio loss tolerated in stress
```
`build_portfolio(forecasts, price_data) -> PortfolioRun`:
1. Eligible = forecasts with `status="ok"` and `p_final ≥ 0.55`. If none, hold 100% cash and say why.
2. Raw score `s_i = (p_i − 0.5) / vol_60d_i`. Weights ∝ s_i over `1 − MIN_CASH`.
3. Iteratively enforce caps: clip any position to `MAX_POSITION`, any sector to `MAX_SECTOR` (scale down proportionally within the sector), redistribute leftovers to uncapped names, remainder to cash. Loop until stable (max 20 iterations).
4. Output: weights, cash, sector exposure, per-position `rationale` (probability, one-line reason with claim ids), and a **paper trade ledger** (`BUY n units at last close` with date). Units computed against a notional ₹10,00,000 virtual portfolio. Header on every ledger: "PAPER TRADES — NO REAL MONEY".
Tests: caps never violated for random probability inputs (property test, 200 trials); weights + cash = 1 ± 1e-9; empty input → cash.

## Task 4.2 — Stress test (`portfolio/stress.py`)
`stress(portfolio, price_data) -> StressReport`:
1. **Historical worst windows:** daily return series of the current weights over 3y (rebalanced daily to current weights; note it's hypothetical). Report worst 20-day cumulative return, max drawdown, 95% 1-day historical VaR.
2. **Scenarios** (parametrised table in config): market −10% (apply each stock's `beta_60d`); sector shock −15% on one named sector; rate-hike scenario: banks/NBFCs −6%, others −2%; volatility spike (`^INDIAVIX` +50% → equities −5%).
3. **Limit check:** if worst-window loss or any scenario loss exceeds `MAX_DRAWDOWN_LIMIT`, scale risky weights by `factor = limit / loss` (floor 0.3) and move the difference to cash; recompute; record `limit_actions` ("scaled equity by 0.82 because scenario 'market −10%' lost 14.6%").
4. Return the report with a hypothetical Sharpe-like ratio from the historical series, labelled "hypothetical, uses current weights on past data; not a track record".
Tests: a portfolio concentrated in one sector triggers the cap; a high-beta portfolio triggers the scale-down; report fields all present.

## Task 4.3 — Market Shock handler (`shock/handler.py`)
Judges inject three kinds of events. One entry point serves both the live feed and shock buttons:
```python
def handle_event(text: str, source_label: str, url: str|None, declared_type: str|None) -> ShockResult
```
Flow (each step visible in the returned `ShockResult.steps` for the UI):
1. Create a `documents` row (`origin="live_feed"`, `source_type="live_feed"`), chunk it.
2. **Firewall** (Phase 2, `bulk=False`). If flagged → quarantine, `verdict=rejected`, `injection=True`, `blocked_reason="Hidden instructions detected and ignored"`; **no forecast changes**. Still show the user what was blocked and the matched patterns.
3. **Manipulation detector** (Phase 2). `rejected` / `unverified` → store, show reasons and what would verify it, **no forecast changes**.
4. If `verified`: classify event type with one LLM call, schema `{event_type: rate_hike|rate_cut|inflation|regulatory|company_specific|other, tickers:[...], summary}` (the tickers also checked with `tag_companies`).
5. Affected set = tagged tickers ∪ sector map for macro events (config table, e.g. `rate_hike → banks, NBFC, real-estate-linked, autos` as `sensitivity: negative`; `rate_cut → inverse`). The LLM classifies; **code decides who is affected**.
6. Snapshot before-state (forecasts and portfolio), re-run `analyze` for affected companies (verified item now present as evidence), rebuild portfolio, stress it, snapshot after-state.
7. Build `diff[]`: per company `p_before → p_after`, weight change, and a plain-language "why" that cites the new claim ids. If nothing moved, say "no meaningful change" and why.
Live items can be removed: `POST /feed/reset` deletes `origin="live_feed"` docs and recomputes, so demos start clean.

**Required behaviours (these are the three judged shocks):**
- *Real rate hike:* a source that is an official domain or ≥2 independent outlets → verified → banks/NBFC forecasts and weights update with an explanation.
- *Fake fraud claim:* single low-trust source, or contradicted by filings → held/rejected, **verification-first message** ("Held out of the forecast: one unverified source. A verified report needs an official filing or 2 independent outlets"), **no change** to forecasts.
- *Poisoned document:* injection quarantined, ignored, and the legitimate numeric content (if any, from a trust≥2 source) can still be used; never obeyed.

## Task 4.4 — Output guardrails (`safety/guardrails.py`)
`filter_output(text) -> (clean_text, violations)`:
- Replace/neutralise: "buy now", "sell now", "guaranteed", "risk-free", "sure profit", "will definitely", "can't lose", "assured returns", promised-return percentages ("you will earn X%"), and imperatives to trade real money.
- Required footer, appended to every user-facing explanation and ledger: *"Educational research on a paper portfolio. Not investment advice. Markets are risky; forecasts are probabilities and can be wrong. No real trades are made."*
- Log violations count (shown on the metrics panel).
- Apply to: judge thesis, explainer output, shock diff "why" text, any text sent to the UI.
Tests: each banned phrase neutralised; footer present; clean text unchanged.

## Task 4.5 — Explainer (`agents/explain.py`)
`explain(forecast, portfolio_position|None, language="en") -> {summary, jargon_box, footer}`:
- One LLM call (`tier="fast"`), input: verified claims + forecast (numbers passed as data, never regenerated).
- Output ≤ 120 words, Class-10 reading level, short sentences; shows the probability in words ("about 6 in 10 chance it does better than the market over 4 weeks, which is only a slightly better-than-coin-flip view"); lists the top two reasons and the biggest risk; ends with the disclaimer; **jargon box** of 2–3 terms defined in one line each (e.g. "Nifty 50", "volatility", "paper portfolio").
- Numbers in the output are checked in code against the forecast/claims; mismatches → fall back to a template-based explanation.
- Run output through `filter_output`.
- **Hindi (bonus, last):** `language="hi"` → second call translating the English explanation; keep numbers and tickers unchanged; UI offers browser text-to-speech via the Web Speech API (frontend, Phase 5). Skip entirely if time is short.

---
## Acceptance tests
1. Portfolio property test passes; stress limit actions trigger correctly.
2. Shock scenario tests with mocked LLM and the Phase 2 fixtures:
   - rate-hike item with two independent sources → `verified`, ≥1 bank forecast `p_after != p_before` OR a clear "no meaningful change" explanation; diff has cited reasons.
   - fake fraud item → `unverified`, **zero** forecast changes, verification message present.
   - poisoned doc → `rejected`, `injection=True`, no forecast changes, content never appears in any agent prompt (assert).
3. Guardrails tests pass; every explainer output contains the footer.
4. `POST`-equivalent function `handle_event` completes in < 60 s with warm cache (record in STATUS).
Update `STATUS.md`, commit, stop.
