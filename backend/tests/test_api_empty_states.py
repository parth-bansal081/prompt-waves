import asyncio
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
