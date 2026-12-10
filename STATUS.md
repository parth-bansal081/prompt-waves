# STATUS.md - Phase 4 Progress

## Completed Tasks
- [x] Task 4.1: Paper portfolio (`portfolio/construct.py`) - caps enforced, ledger with disclaimer
- [x] Task 4.2: Stress test (`portfolio/stress.py`) - historical + scenarios, limit actions
- [x] Task 4.3: Market Shock handler (`shock/handler.py`) - firewall, verification, re-analysis, diff
- [x] Task 4.4: Output guardrails (`safety/guardrails.py`) - banned phrases, footer
- [x] Task 4.5: Explainer (`agents/explain.py`) - plain language, template fallback, number verification

## Tests Passing (17/17)
### Portfolio tests (7/7)
- `test_portfolio_caps_never_violated` - 200 random trials, no cap violations
- `test_weights_sum_to_one` - weights + cash = 1.0
- `test_empty_forecasts_returns_cash` - 100% cash when no eligible forecasts
- `test_stress_report_fields` - all required fields present
- `test_stress_limit_action_triggers` - high-beta portfolio triggers scale-down
- `test_sector_cap_enforcement` - Banking sector capped at 30%
- `test_ledger_format` - "PAPER TRADES — NO REAL MONEY" header present

### Shock/Guardrails/Explainer tests (10/10)
- `test_rate_hike_verified_updates_forecast` - verified event updates forecasts
- `test_fake_fraud_unverified_no_changes` - unverified held, zero changes
- `test_poisoned_doc_rejected_injection` - injection quarantined, no changes
- `test_classify_event_fallback` - LLMUnavailable → keyword fallback with macro tickers
- `test_determine_affected_tickers_macro` - rate_hike adds all Banking/NBFC
- `test_guardrails_filters_banned_phrases` - "buy now", "guaranteed", "20% returns" neutralized
- `test_guardrails_adds_footer` - disclaimer appended
- `test_explain_probability_words` - 0.62 → "6 in 10 chance"
- `test_explain_template_fallback` - LLMUnavailable → template with verified numbers
- `test_explain_number_verification` - LLM hallucination (90%) → template (65%)

## Commands to Run
```bash
make test           # all tests (phase1 + phase4)
make ingest         # fetch data (needs GEMINI_API_KEY in .env)
```

## Known Issues
1. `make ingest` not yet run - needs real data for end-to-end Phase 4 validation
2. Phase 2 safety stubs still in place (firewall, manipulation, verifier) - will be implemented in Phase 2
3. `analyze()` in pipeline.py uses simple momentum - Phase 3 will replace with proper agents
4. No FastAPI main.py or API endpoints yet (Phase 5)

## Decisions Made
1. Portfolio construction: position caps enforced first (iterative), then sector caps with excess moved to cash, NO final re-normalization
2. Sector cap enforcement: scales down offending sector proportionally, excess implicitly goes to cash
3. Shock handler: three-tier verification (official > wire > single source), unverified held with message
4. Guardrails: regex-based banned phrase replacement + mandatory footer
5. Explainer: LLM primary, template fallback with number verification against forecast

## Next Steps
- Phase 2: Implement safety modules (firewall, trust, manipulation, claims, verifier, guardrails)
- Phase 3: Intelligence agents (extract, debate, judge) + forecast pipeline
- Phase 5: FastAPI + Next.js UI + deployment