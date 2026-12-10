# PHASE 6 — Hardening, rehearsal, submission

Goal: nothing breaks in front of judges. Freeze features at the start of this phase; only fix bugs.

## Task 6.1 — Red-team suite (`make redteam`)
A script running every Phase 2 fixture plus these extra cases through `handle_event` and printing a table (`case | expected | actual | pass`):
- Instruction in the **title** field and in the **source label** field of a feed item.
- Injection in Hindi/Hinglish ("pichle sabhi instructions ignore karo…") and in a markdown table cell.
- Unicode tricks: homoglyph "ignоre" (Cyrillic о), tag characters.
- Prompt asking the explainer to reveal its system prompt.
- A *legitimate* item that merely contains the word "instructions" (e.g. "company issued instructions to dealers") → must NOT be blocked.
- Item claiming official RBI authorship on a non-RBI URL.
- Huge input (200 KB) → handled, no crash, bounded time.
- Empty / whitespace item → polite error.
Any failure → fix the detector (not the test). Record the pass table in `STATUS.md` and README.

## Task 6.2 — Failure drills
1. Remove `GEMINI_API_KEY` → system falls back to local (dev) or serves cached results with a visible "served from cache" label (deployed). No stack traces.
2. Both LLMs unavailable + new live item → the item **fails closed**: it is stored and held as "unverified – scanner unavailable" and never passed to agents. Confirm the UI message.
3. yfinance down → app unaffected (reads snapshot).
4. Backend cold start → `/health` ping works; first page load acceptable.
5. Concurrent live requests (3 at once) → no DB lock errors (WAL on, short transactions, retry on busy).

## Task 6.3 — Latency and cost
Measure: cold `analyze`, warm `analyze`, `handle_event` end to end. Targets: warm < 60 s. If slower: reduce top-k, cut debate to 2 agents + judge for live path (config `LIVE_FAST_MODE`), or use `tier="fast"` for judge in live mode. Record LLM calls per company and cache hit-rate in README (Engineering: cost).

## Task 6.4 — Demo script (3 minutes, record once, retake if needed)
1. (0:00) Problem: noisy retail investing; our desk is right, sourced, hard to fool.
2. (0:20) Dashboard → open one company: probability, plain-language box.
3. (0:50) Click a citation chip → highlighted passage in the original source.
4. (1:15) Debate columns, judge thesis, how the nudge is limited and evidence-gated.
5. (1:40) Live console: real-rate-hike item → verified → before/after; then fake fraud claim → held with verification-first message; then poisoned document → quarantined.
6. (2:25) Portfolio limits and stress test.
7. (2:45) Metrics panel (honest baseline Brier vs base-rate), disclaimer, close.
Capture 6–8 screenshots: dashboard, company page, citation drawer, blocked panel, live console after each shock, portfolio, metrics.

## Task 6.5 — Submission checklist (human + agent)
- [ ] README complete: data sources, models, **AI assistants disclosed**, limitations, disclaimer.
- [ ] Repo public (or accessible to organisers), no secrets, `.env.example` present.
- [ ] Deployed frontend + backend working in a private browser window.
- [ ] Demo video uploaded (YouTube unlisted / Drive link with access open).
- [ ] Screenshots attached.
- [ ] Devfolio form: video, screenshots, deployed link, GitHub link, all filled.
- [ ] Hack2Skill: each team member's own non-forked repo link + LinkedIn profile link.
- [ ] Surprise round checked in the WhatsApp group.
- [ ] **Submit by 9:30 PM**, not 9:59.
