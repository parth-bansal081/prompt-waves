import asyncio
import json
from datetime import date
from unittest.mock import patch

from app import api, db


def _initialize_test_db(monkeypatch, tmp_path):
    monkeypatch.setattr(db.settings, "DB_PATH", str(tmp_path / "test.sqlite"))
    db.init_db()


def test_metrics_does_not_report_placeholder_brier_scores(monkeypatch, tmp_path):
    _initialize_test_db(monkeypatch, tmp_path)

    with patch("app.forecast.baseline.get_baseline_metrics", return_value=None):
        metrics = asyncio.run(api.get_metrics())

    assert metrics.baseline_brier is None
    assert metrics.baseline_brier_base_rate is None
    assert metrics.baseline_lambda is None
    assert metrics.avg_analyze_latency_ms is None


def test_company_metadata_and_baseline_empty_state(monkeypatch, tmp_path):
    _initialize_test_db(monkeypatch, tmp_path)

    with patch("app.forecast.baseline.load_baseline", return_value=(None, None, None)), \
         patch("app.forecast.baseline.get_baseline_metrics", return_value=None):
        companies = asyncio.run(api.list_companies())
        company = asyncio.run(api.get_company("HDFCBANK.NS"))

    hdfc = next(item for item in companies if item.ticker == "HDFCBANK.NS")
    assert hdfc.name == "HDFC Bank Limited"
    assert hdfc.sector == "Financial Services / Private Sector Bank"
    assert hdfc.status == "insufficient_evidence"
    assert company["forecast"]["status"] == "insufficient_evidence"
    assert company["forecast"]["sector"] == "Financial Services / Private Sector Bank"
    assert company["forecast"]["claim_ids"] == []


def test_company_returns_verified_claim_with_source_and_quote(monkeypatch, tmp_path):
    _initialize_test_db(monkeypatch, tmp_path)
    as_of = date.today().isoformat()
    run_id = "run-evidence"
    quote = "The bank reported net profit of Rs 100 crore for the quarter."
    full_text = f"Quarterly update. {quote} Further details follow."
    quote_start = full_text.index(quote)
    db.upsert_document({
        "doc_id": "doc-evidence",
        "company": "HDFCBANK.NS",
        "source_type": "filing",
        "trust": 3,
        "source_name": "Exchange filing",
        "url": "https://example.com/filing",
        "title": "Quarterly update",
        "published_at": as_of,
        "full_text": full_text,
        "status": "clean",
    })
    db.upsert_chunks([{
        "chunk_id": "chunk-evidence",
        "doc_id": "doc-evidence",
        "start_char": 0,
        "end_char": len(full_text),
        "text": full_text,
        "trust": 3,
        "published_at": as_of,
        "company": "HDFCBANK.NS",
        "status": "clean",
    }])
    db.insert_claim({
        "claim_id": "cl_HDFCBANK.NS_1",
        "run_id": run_id,
        "company": "HDFCBANK.NS",
        "text": "The bank reported net profit of Rs 100 crore.",
        "citation": {
            "kind": "doc",
            "doc_id": "doc-evidence",
            "chunk_id": "chunk-evidence",
            "start": 0,
            "end": len(full_text),
            "match_start": quote_start,
            "match_end": quote_start + len(quote),
            "quote": quote,
        },
        "trust": 3,
        "status": "passed",
    })
    db.upsert_forecast("HDFCBANK.NS", as_of, run_id, json.dumps({
        "company": "HDFCBANK.NS",
        "as_of": as_of,
        "p_baseline": 0.49,
        "nudge": 0.02,
        "p_final": 0.51,
        "direction": "no_edge",
        "thesis": "Net profit was reported [cl_HDFCBANK.NS_1].",
        "claim_ids": ["cl_HDFCBANK.NS_1"],
        "risks": [],
        "status": "ok",
        "confidence_label": "low",
    }))
    db.upsert_portfolio_run(run_id, json.dumps({"company": "HDFCBANK.NS"}))

    with patch("app.forecast.baseline.load_baseline", return_value=(object(), None, None)), \
         patch("app.forecast.baseline.get_baseline_metrics", return_value={"test": {}}):
        company = asyncio.run(api.get_company("HDFCBANK.NS"))
        companies = asyncio.run(api.list_companies())

    evidence = company["evidence"]
    assert len(evidence) == 1
    assert evidence[0]["text"] == "The bank reported net profit of Rs 100 crore."
    assert evidence[0]["citation"]["quote"] == quote
    assert evidence[0]["source_name"] == "Exchange filing"
    assert evidence[0]["url"] == "https://example.com/filing"
    assert evidence[0]["trust"] == 3
    assert company["forecast"]["claim_ids"] == ["cl_HDFCBANK.NS_1"]
    hdfc = next(item for item in companies if item.ticker == "HDFCBANK.NS")
    assert hdfc.evidence_count == 1


def test_unresolvable_legacy_claims_are_not_counted_as_evidence(monkeypatch, tmp_path):
    _initialize_test_db(monkeypatch, tmp_path)
    as_of = date.today().isoformat()
    run_id = "run-legacy"
    db.upsert_forecast("HDFCBANK.NS", as_of, run_id, json.dumps({
        "company": "HDFCBANK.NS",
        "as_of": as_of,
        "p_baseline": 0.49,
        "nudge": 0.06,
        "p_final": 0.55,
        "direction": "likely_outperform",
        "thesis": "Unsupported legacy thesis [cl_missing].",
        "claim_ids": ["cl_missing"],
        "risks": [],
        "status": "ok",
        "confidence_label": "low",
    }))
    db.upsert_portfolio_run(run_id, json.dumps({"company": "HDFCBANK.NS"}))

    with patch("app.forecast.baseline.load_baseline", return_value=(object(), None, None)), \
         patch("app.forecast.baseline.predict_baseline", return_value=0.49), \
         patch("app.forecast.baseline.get_baseline_metrics", return_value={"test": {}}):
        company = asyncio.run(api.get_company("HDFCBANK.NS"))
        companies = asyncio.run(api.list_companies())

    assert company["evidence"] == []
    assert company["evidence_warning"]
    assert company["forecast"]["status"] == "evidence_unavailable"
    assert company["forecast"]["claim_ids"] == []
    assert company["forecast"]["p_final"] == 0.49
    assert company["forecast"]["nudge"] == 0.0
    hdfc = next(item for item in companies if item.ticker == "HDFCBANK.NS")
    assert hdfc.evidence_count == 0
    assert hdfc.status == "evidence_unavailable"
    assert hdfc.p_final == 0.49
