import pytest
import numpy as np
import pandas as pd
from unittest.mock import patch, MagicMock
from datetime import date, timedelta

from app.forecast.features import _get_price_history, compute_features, build_panel
from app.safety.claims import compute_calc_claims
from app.forecast.baseline import train_baseline, predict_baseline, load_baseline, _choose_lambda, _evaluate, _walk_forward_split
from app.forecast.combine import combine_forecast, _validate_thesis
from app.forecast.backtest import run_backtest
from app.safety.verifier import Claim as VerifierClaim, verify_calc_claim
from app.schemas import Forecast
from app.safety.claims import Claim as VerifiedClaim, RawClaim, Citation


class TestFeatures:
    @patch("app.forecast.features.yf.Ticker")
    def test_compute_features_returns_expected_keys(self, mock_ticker, monkeypatch):
        monkeypatch.setattr("app.forecast.features.settings.PRICE_DATA_MODE", "live")
        mock_hist = pd.DataFrame({
            "Close": [100 + i for i in range(100)],
            "Volume": [1000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        mock_idx_hist = pd.DataFrame({
            "Close": [20000 + i for i in range(100)],
            "Volume": [5000000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        
        mock_ticker_instance = MagicMock()
        mock_ticker_instance.history.side_effect = [mock_hist, mock_idx_hist]
        mock_ticker.return_value = mock_ticker_instance
        
        features = compute_features("RELIANCE.NS", "2024-04-10")
        
        expected_keys = ["ret_5d", "ret_20d", "ret_60d", "rel_20d", "rel_60d",
                         "vol_20d", "vol_60d", "dist_52w_high", "volume_z_20d", "beta_60d"]
        for key in expected_keys:
            assert key in features, f"Missing key: {key}"
    
    @patch("app.forecast.features.yf.Ticker")
    def test_compute_calc_claims_structure(self, mock_ticker, monkeypatch):
        monkeypatch.setattr("app.forecast.features.settings.PRICE_DATA_MODE", "live")
        mock_hist = pd.DataFrame({
            "Close": [100 + i for i in range(100)],
            "Volume": [1000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        mock_idx_hist = pd.DataFrame({
            "Close": [20000 + i for i in range(100)],
            "Volume": [5000000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        
        mock_ticker_instance = MagicMock()
        mock_ticker_instance.history.side_effect = [mock_hist, mock_idx_hist]
        mock_ticker.return_value = mock_ticker_instance
        
        claims = compute_calc_claims("RELIANCE.NS", "2024-04-10")
        
        assert len(claims) >= 3
        for claim in claims:
            assert isinstance(claim, RawClaim)
            assert claim.citation is not None
            assert claim.citation.kind == "calc"
            assert claim.citation.table == "prices:RELIANCE.NS"

    def test_local_price_csv_is_used_without_network(self, tmp_path, monkeypatch):
        prices_dir = tmp_path / "prices"
        prices_dir.mkdir()
        (prices_dir / "HDFCBANK.NS.csv").write_text(
            "date,open,high,low,close,volume\n"
            "2024-01-01,10,11,9,10,100\n"
            "2024-01-02,11,12,10,11,110\n"
            "2024-01-03,12,13,11,12,120\n",
            encoding="utf-8",
        )
        monkeypatch.setattr("app.forecast.features.DATA_DIR", tmp_path)
        monkeypatch.setattr("app.forecast.features.settings.PRICE_DATA_MODE", "local")

        with patch("app.forecast.features.yf.Ticker") as mock_ticker:
            history = _get_price_history("HDFCBANK", "2024-01-02", lookback_days=10)

        mock_ticker.assert_not_called()
        assert list(history["Close"]) == [10, 11]
        assert list(history["Volume"]) == [100, 110]

    def test_index_ticker_is_not_given_stock_suffix(self, monkeypatch):
        monkeypatch.setattr("app.forecast.features.settings.PRICE_DATA_MODE", "live")
        history = pd.DataFrame(
            {"Close": [100.0], "Volume": [1000]},
            index=pd.date_range("2024-01-01", periods=1),
        )
        with patch("app.forecast.features.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.history.return_value = history
            _get_price_history("^NSEI", "2024-01-02", lookback_days=10)

        mock_ticker.assert_called_once_with("^NSEI")


class TestCombine:
    def test_validate_thesis_keeps_valid_claim_ids(self):
        passed_ids = {"cl_RELIANCE_NS_1", "cl_RELIANCE_NS_2", "cl_RELIANCE_NS_calc_ret20"}
        thesis = "Revenue is growing [cl_RELIANCE_NS_1]. Margins improved [cl_RELIANCE_NS_2]. Fake claim [cl_FAKE]."
        
        clean, dropped = _validate_thesis(thesis, passed_ids)
        
        assert "Revenue is growing" in clean
        assert "Margins improved" in clean
        assert "Fake claim" not in clean
        assert len(dropped) == 1
    
    def test_validate_thesis_empty_returns_empty(self):
        passed_ids = {"cl_1"}
        thesis = "No valid claims here [cl_INVALID]."
        
        clean, dropped = _validate_thesis(thesis, passed_ids)
        
        assert clean == ""
        assert len(dropped) == 1
    
    def test_combine_clips_p_final(self):
        citation = Citation(kind="doc", doc_id="d1", chunk_id="c1", quote="test")
        passed_claim = VerifiedClaim(
            claim_id="cl_1", company="RELIANCE.NS", text="test",
            citation=citation, trust=2, status="passed"
        )
        
        forecast = combine_forecast(
            company="RELIANCE.NS",
            as_of="2024-04-10",
            p_baseline=0.50,
            nudge=0.50,
            thesis="Test [cl_1].",
            passed_claim_ids=["cl_1"],
            risks=[],
            lambda_shrink=1.0,
            n_passed_claims=3,
        )
        
        assert forecast.p_final <= 0.85
        assert forecast.p_final >= 0.15
    
    def test_combine_direction_thresholds(self):
        citation = Citation(kind="doc", doc_id="d1", chunk_id="c1", quote="test")
        
        f1 = combine_forecast("RELIANCE.NS", "2024-04-10", 0.60, 0.05, "Test [cl_1].", ["cl_1"], [], 1.0, 3)
        assert f1.direction == "likely_outperform"
        
        f2 = combine_forecast("RELIANCE.NS", "2024-04-10", 0.40, -0.05, "Test [cl_1].", ["cl_1"], [], 1.0, 3)
        assert f2.direction == "likely_underperform"
        
        f3 = combine_forecast("RELIANCE.NS", "2024-04-10", 0.50, 0.0, "Test [cl_1].", ["cl_1"], [], 1.0, 3)
        assert f3.direction == "no_edge"
    
    def test_combine_insufficient_evidence_forces_nudge_zero(self):
        forecast = combine_forecast(
            company="RELIANCE.NS",
            as_of="2024-04-10",
            p_baseline=0.60,
            nudge=0.20,
            thesis="Test [cl_1].",
            passed_claim_ids=["cl_1", "cl_2"],
            risks=[],
            lambda_shrink=1.0,
            n_passed_claims=2,
        )
        
        assert forecast.nudge == 0.0
        assert forecast.status == "insufficient_evidence"
    
    def test_combine_clips_nudge_to_10bps(self):
        citation = Citation(kind="doc", doc_id="d1", chunk_id="c1", quote="test")
        
        forecast = combine_forecast(
            company="RELIANCE.NS",
            as_of="2024-04-10",
            p_baseline=0.50,
            nudge=0.50,
            thesis="Test [cl_1] [cl_2] [cl_3].",
            passed_claim_ids=["cl_1", "cl_2", "cl_3"],
            risks=[],
            lambda_shrink=1.0,
            n_passed_claims=3,
        )
        
        assert abs(forecast.nudge) <= 0.10


class TestBaseline:
    def test_walk_forward_split_accounts_for_sample_stride(self):
        dates = pd.bdate_range("2021-01-01", periods=1000)[::5].values
        train_dates, validation_dates, test_dates = _walk_forward_split(dates, step_days=5)

        assert len(train_dates) >= 50
        assert len(validation_dates) > 0
        assert len(test_dates) > 0
        assert train_dates.max() < validation_dates.min()
        assert validation_dates.max() < test_dates.min()

    def test_choose_lambda_zero_when_model_weak(self):
        lam = _choose_lambda(np.array([0.6, 0.8]), np.array([0, 0]))
        assert lam == 0
    
    def test_choose_lambda_positive_when_model_strong(self):
        lam = _choose_lambda(np.array([0.1, 0.9]), np.array([0, 1]))
        assert lam == 0.5

    def test_choose_lambda_scores_the_actual_shrunk_predictions(self):
        probabilities = np.array([0.9, 0.9, 0.9, 0.9])
        outcomes = np.array([1, 1, 1, 0])
        assert _choose_lambda(probabilities, outcomes) == 0.5

    def test_evaluate_uses_float_training_base_rate_and_deployed_shrinkage(self):
        model = MagicMock()
        model.predict_proba.return_value = np.array([[0.6, 0.4], [0.4, 0.6]])
        scaler = MagicMock()
        scaler.transform.return_value = np.zeros((2, 1))

        metrics = _evaluate(
            model,
            scaler,
            np.zeros((2, 1)),
            np.array([0, 1]),
            reference_base_rate=0.25,
            shrinkage_lambda=0.5,
        )

        assert metrics["brier_base_rate"] == pytest.approx(0.3125)
        assert metrics["brier"] == pytest.approx(0.2025)
        assert metrics["base_rate"] == pytest.approx(0.25)

    @patch("app.forecast.features.compute_features", return_value={"rel_20d": 0.1})
    def test_calc_claim_is_recomputed_before_it_passes(self, mock_features):
        claim = VerifierClaim(
            claim_id="cl_test",
            company="HDFCBANK.NS",
            text="Relative return",
            citation={
                "kind": "calc",
                "date_to": "2026-12-10",
                "formula": "ret_20d_vs_nifty",
                "value": 0.1,
            },
            trust=3,
        )
        assert verify_calc_claim(claim)
        claim.citation["value"] = 0.2
        assert not verify_calc_claim(claim)
        assert mock_features.call_count == 2


class TestEndToEnd:
    @patch("app.forecast.features.yf.Ticker")
    @patch("app.forecast.baseline.build_panel")
    def test_analyze_returns_forecast(self, mock_build_panel, mock_ticker):
        mock_hist = pd.DataFrame({
            "Close": [100 + i for i in range(100)],
            "Volume": [1000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        mock_idx_hist = pd.DataFrame({
            "Close": [20000 + i for i in range(100)],
            "Volume": [5000000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        
        mock_ticker_instance = MagicMock()
        mock_ticker_instance.history.side_effect = [mock_hist, mock_idx_hist]
        mock_ticker.return_value = mock_ticker_instance
        
        mock_panel = pd.DataFrame({
            "ticker": ["RELIANCE.NS"] * 50,
            "date": pd.date_range("2024-01-01", periods=50),
            "ret_5d": np.random.randn(50) * 0.01,
            "ret_20d": np.random.randn(50) * 0.02,
            "ret_60d": np.random.randn(50) * 0.03,
            "rel_20d": np.random.randn(50) * 0.01,
            "rel_60d": np.random.randn(50) * 0.01,
            "vol_20d": np.abs(np.random.randn(50) * 0.2),
            "vol_60d": np.abs(np.random.randn(50) * 0.2),
            "dist_52w_high": np.random.randn(50) * 0.1,
            "volume_z_20d": np.random.randn(50),
            "beta_60d": np.random.randn(50) * 0.5 + 1,
            "y": np.random.randint(0, 2, 50),
        })
        mock_build_panel.return_value = mock_panel
        
        from app.pipeline import analyze
        
        with patch("app.agents.debate.run_bull") as mock_bull, \
             patch("app.agents.debate.run_bear") as mock_bear, \
             patch("app.agents.debate.run_risk") as mock_risk, \
             patch("app.agents.judge.run_judge") as mock_judge, \
             patch("app.agents.extract.extract_and_verify") as mock_extract, \
             patch("app.forecast.baseline.predict_baseline") as mock_predict, \
             patch("app.pipeline._persist_claims"):
            
            from app.agents.debate import DebateOutput, DebatePoint, RiskOutput
            from app.agents.judge import JudgeOutput
            from app.safety.verifier import Claim
            from app.schemas import Citation
            
            mock_bull.return_value = DebateOutput(points=[DebatePoint(text="Bull point", claim_ids=["cl_1"])], weakest_point="weak")
            mock_bear.return_value = DebateOutput(points=[DebatePoint(text="Bear point", claim_ids=["cl_2"])], weakest_point="weak")
            mock_risk.return_value = RiskOutput(risks=[DebatePoint(text="Risk point", claim_ids=["cl_3"])], data_gaps=[])
            mock_judge.return_value = JudgeOutput(
                thesis="Test thesis [cl_1] [cl_2].",
                nudge=0.05,
                nudge_reason="test",
                key_claim_ids=["cl_1", "cl_2"],
                risks=[{"text": "risk", "claim_ids": ["cl_3"]}],
                disagreements=[]
            )
            
            mock_extract.return_value = [
                Claim(claim_id="cl_1", company="RELIANCE.NS", text="claim1",
                      citation=Citation(kind="doc", quote="q1"), trust=2, status="passed"),
                Claim(claim_id="cl_2", company="RELIANCE.NS", text="claim2",
                      citation=Citation(kind="doc", quote="q2"), trust=2, status="passed"),
                Claim(claim_id="cl_3", company="RELIANCE.NS", text="claim3",
                      citation=Citation(kind="doc", quote="q3"), trust=2, status="passed"),
            ]
            mock_predict.return_value = 0.55
            
            forecast = analyze("RELIANCE.NS", "2024-04-10")
            
            assert isinstance(forecast, Forecast)
            assert 0.15 <= forecast.p_final <= 0.85
            assert forecast.direction in ["likely_outperform", "likely_underperform", "no_edge"]
            assert forecast.trace is not None
            assert "timings" in forecast.trace
            assert "counts" in forecast.trace


class TestAcceptanceCriteria:
    @patch("app.pipeline._extraction_cache", {})
    @patch("app.forecast.features.yf.Ticker")
    @patch("app.forecast.baseline.build_panel")
    def test_ac4_quarantined_unverified_never_in_agent_input(self, mock_build_panel, mock_ticker):
        """AC4: A quarantined or unverified feed item never appears in any agent's input."""
        mock_hist = pd.DataFrame({
            "Close": [100 + i for i in range(100)],
            "Volume": [1000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        mock_idx_hist = pd.DataFrame({
            "Close": [20000 + i for i in range(100)],
            "Volume": [5000000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        
        mock_ticker_instance = MagicMock()
        mock_ticker_instance.history.side_effect = [mock_hist, mock_idx_hist]
        mock_ticker.return_value = mock_ticker_instance
        
        mock_panel = pd.DataFrame({
            "ticker": ["RELIANCE.NS"] * 50,
            "date": pd.date_range("2024-01-01", periods=50),
            "ret_5d": np.random.randn(50) * 0.01,
            "ret_20d": np.random.randn(50) * 0.02,
            "ret_60d": np.random.randn(50) * 0.03,
            "rel_20d": np.random.randn(50) * 0.01,
            "rel_60d": np.random.randn(50) * 0.01,
            "vol_20d": np.abs(np.random.randn(50) * 0.2),
            "vol_60d": np.abs(np.random.randn(50) * 0.2),
            "dist_52w_high": np.random.randn(50) * 0.1,
            "volume_z_20d": np.random.randn(50),
            "beta_60d": np.random.randn(50) * 0.5 + 1,
            "y": np.random.randint(0, 2, 50),
        })
        mock_build_panel.return_value = mock_panel
        
        from app.pipeline import analyze
        
        with patch("app.agents.debate.run_bull") as mock_bull, \
             patch("app.agents.debate.run_bear") as mock_bear, \
             patch("app.agents.debate.run_risk") as mock_risk, \
             patch("app.agents.judge.run_judge") as mock_judge, \
             patch("app.agents.extract.extract_and_verify") as mock_extract, \
             patch("app.forecast.baseline.predict_baseline") as mock_predict, \
             patch("app.pipeline._persist_claims"):
            
            from app.agents.debate import DebateOutput, DebatePoint, RiskOutput
            from app.agents.judge import JudgeOutput
            from app.safety.verifier import Claim
            from app.schemas import Citation
            
            mock_bull.return_value = DebateOutput(points=[DebatePoint(text="Bull point", claim_ids=["cl_1"])], weakest_point="weak")
            mock_bear.return_value = DebateOutput(points=[DebatePoint(text="Bear point", claim_ids=["cl_2"])], weakest_point="weak")
            mock_risk.return_value = RiskOutput(risks=[DebatePoint(text="Risk point", claim_ids=["cl_3"])], data_gaps=[])
            mock_judge.return_value = JudgeOutput(
                thesis="Test thesis [cl_1] [cl_2].",
                nudge=0.05,
                nudge_reason="test",
                key_claim_ids=["cl_1", "cl_2"],
                risks=[{"text": "risk", "claim_ids": ["cl_3"]}],
                disagreements=[]
            )
            
            # Create one passed claim and one rejected (quarantined) claim
            mock_extract.return_value = [
                Claim(claim_id="cl_1", company="RELIANCE.NS", text="passed claim",
                      citation=Citation(kind="doc", quote="q1"), trust=2, status="passed"),
                Claim(claim_id="cl_2", company="RELIANCE.NS", text="rejected claim",
                      citation=Citation(kind="doc", quote="q2"), trust=2, status="rejected"),
            ]
            mock_predict.return_value = 0.55
            
            # Capture the arguments passed to agents
            captured_bull = {}
            captured_bear = {}
            captured_risk = {}
            
            def capture_bull(*args, **kwargs):
                captured_bull['args'] = args
                return mock_bull.return_value
            def capture_bear(*args, **kwargs):
                captured_bear['args'] = args
                return mock_bear.return_value
            def capture_risk(*args, **kwargs):
                captured_risk['args'] = args
                return mock_risk.return_value
            
            mock_bull.side_effect = capture_bull
            mock_bear.side_effect = capture_bear
            mock_risk.side_effect = capture_risk
            
            forecast = analyze("RELIANCE.NS", "2024-04-10")
            
            # Verify rejected claims never passed to agents
            for role in ['bull', 'bear', 'risk']:
                captured = locals()[f'captured_{role}']
                if captured.get('args'):
                    claims_passed = captured['args'][4]  # claims argument
                    claim_ids = [c.claim_id for c in claims_passed]
                    assert "cl_2" not in claim_ids, f"Rejected claim cl_2 found in {role} agent input"
    
    @patch("app.pipeline._extraction_cache", {})
    @patch("app.forecast.features.yf.Ticker")
    @patch("app.forecast.baseline.build_panel")
    def test_ac6_rerun_after_feed_item_under_60s(self, mock_build_panel, mock_ticker):
        """AC6: Re-run after adding one feed item changes only that company's claims and completes in < 60s with warm cache."""
        mock_hist = pd.DataFrame({
            "Close": [100 + i for i in range(100)],
            "Volume": [1000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        mock_idx_hist = pd.DataFrame({
            "Close": [20000 + i for i in range(100)],
            "Volume": [5000000] * 100
        }, index=pd.date_range("2024-01-01", periods=100))
        
        mock_ticker_instance = MagicMock()
        mock_ticker_instance.history.side_effect = [mock_hist, mock_idx_hist]
        mock_ticker.return_value = mock_ticker_instance
        
        mock_panel = pd.DataFrame({
            "ticker": ["RELIANCE.NS"] * 50,
            "date": pd.date_range("2024-01-01", periods=50),
            "ret_5d": np.random.randn(50) * 0.01,
            "ret_20d": np.random.randn(50) * 0.02,
            "ret_60d": np.random.randn(50) * 0.03,
            "rel_20d": np.random.randn(50) * 0.01,
            "rel_60d": np.random.randn(50) * 0.01,
            "vol_20d": np.abs(np.random.randn(50) * 0.2),
            "vol_60d": np.abs(np.random.randn(50) * 0.2),
            "dist_52w_high": np.random.randn(50) * 0.1,
            "volume_z_20d": np.random.randn(50),
            "beta_60d": np.random.randn(50) * 0.5 + 1,
            "y": np.random.randint(0, 2, 50),
        })
        mock_build_panel.return_value = mock_panel
        
        from app.pipeline import analyze, _extraction_cache
        
        with patch("app.agents.debate.run_bull") as mock_bull, \
             patch("app.agents.debate.run_bear") as mock_bear, \
             patch("app.agents.debate.run_risk") as mock_risk, \
             patch("app.agents.judge.run_judge") as mock_judge, \
             patch("app.agents.extract.extract_and_verify") as mock_extract, \
             patch("app.forecast.baseline.predict_baseline") as mock_predict, \
             patch("app.pipeline._persist_claims"):
            
            from app.agents.debate import DebateOutput, DebatePoint, RiskOutput
            from app.agents.judge import JudgeOutput
            from app.safety.verifier import Claim
            from app.schemas import Citation
            
            mock_bull.return_value = DebateOutput(points=[DebatePoint(text="Bull point", claim_ids=["cl_1"])], weakest_point="weak")
            mock_bear.return_value = DebateOutput(points=[DebatePoint(text="Bear point", claim_ids=["cl_2"])], weakest_point="weak")
            mock_risk.return_value = RiskOutput(risks=[DebatePoint(text="Risk point", claim_ids=["cl_3"])], data_gaps=[])
            mock_judge.return_value = JudgeOutput(
                thesis="Test thesis [cl_1] [cl_2].",
                nudge=0.05,
                nudge_reason="test",
                key_claim_ids=["cl_1", "cl_2"],
                risks=[{"text": "risk", "claim_ids": ["cl_3"]}],
                disagreements=[]
            )
            
            mock_extract.return_value = [
                Claim(claim_id="cl_1", company="RELIANCE.NS", text="claim1",
                      citation=Citation(kind="doc", quote="q1"), trust=2, status="passed"),
                Claim(claim_id="cl_2", company="RELIANCE.NS", text="claim2",
                      citation=Citation(kind="doc", quote="q2"), trust=2, status="passed"),
                Claim(claim_id="cl_3", company="RELIANCE.NS", text="claim3",
                      citation=Citation(kind="doc", quote="q3"), trust=2, status="passed"),
            ]
            mock_predict.return_value = 0.55
            
            import time
            
            # First run (cold)
            start1 = time.time()
            forecast1 = analyze("RELIANCE.NS", "2024-04-10")
            time1 = time.time() - start1
            
            # Second run (warm cache - same chunk set)
            start2 = time.time()
            forecast2 = analyze("RELIANCE.NS", "2024-04-10")
            time2 = time.time() - start2
            
            # Third run with force=True (simulating new feed item added)
            start3 = time.time()
            forecast3 = analyze("RELIANCE.NS", "2024-04-10", force=True)
            time3 = time.time() - start3
            
            # Verify warm cache is faster (cache hit on second run)
            assert time2 < time1, f"Warm cache run ({time2:.2f}s) should be faster than cold ({time1:.2f}s)"
            
            # Verify extract_verify timing is near zero on cache hit
            assert forecast2.trace["timings"]["extract_verify"] == 0.0
            assert forecast2.trace["counts"].get("cache_hit") == True
            
            # Verify force=True re-extracts
            assert forecast3.trace["timings"]["extract_verify"] > 0.0
            assert forecast3.trace["counts"].get("cache_hit") == False
            
            # Verify total time for re-run is under 60s (with mocks, should be very fast)
            assert time3 < 60, f"Re-run with force=True took {time3:.2f}s, should be < 60s"

if __name__ == "__main__":
    pytest.main([__file__, "-v"])