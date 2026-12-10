import pytest
import numpy as np
import pandas as pd
from app.portfolio.construct import build_portfolio, validate_portfolio, PortfolioRun
from app.portfolio.stress import stress, validate_stress_report
from app.config import settings


def make_price_df(returns: np.ndarray, start_price: float = 1000.0) -> pd.DataFrame:
    """Create a price DataFrame from returns."""
    prices = [start_price]
    for r in returns:
        prices.append(prices[-1] * (1 + r))
    # Use len(prices) - 1 because prices has one more element (start_price)
    dates = pd.date_range("2020-01-01", periods=len(prices) - 1, freq="B")
    return pd.DataFrame({"date": dates, "close": prices[1:]})


def make_mock_forecasts(n: int = 5) -> list:
    """Create mock forecasts with varying probabilities."""
    forecasts = []
    for i in range(n):
        forecasts.append({
            "company": f"TEST{i}.NS",
            "p_final": 0.5 + 0.1 * i,
            "status": "ok",
            "thesis": f"Test thesis {i}",
            "claim_ids": [f"cl_TEST{i}.NS_1"],
            "risks": ["Risk 1"],
        })
    return forecasts


def test_portfolio_caps_never_violated():
    """Property test: random probabilities should never violate caps."""
    np.random.seed(42)
    
    for trial in range(200):
        n = np.random.randint(3, 10)
        forecasts = []
        price_data = {}
        
        for i in range(n):
            ticker = f"TST{i}.NS"
            p = np.random.uniform(0.55, 0.9)
            forecasts.append({
                "company": ticker,
                "p_final": p,
                "status": "ok",
                "thesis": f"Test {i}",
                "claim_ids": [f"cl_{ticker}_1"],
                "risks": [],
            })
            returns = np.random.normal(0, 0.02, 500)
            price_data[ticker] = make_price_df(returns)
        
        price_data["^NSEI"] = make_price_df(np.random.normal(0, 0.015, 500))
        
        portfolio = build_portfolio(forecasts, price_data)
        violations = validate_portfolio(portfolio)
        
        if violations:
            print(f"Trial {trial} violations: {violations}")
            print(f"Weights: {portfolio.weights}")
            print(f"Sector exposure: {portfolio.sector_exposure}")
            print(f"Cash: {portfolio.cash}")
        
        assert not violations, f"Trial {trial} failed: {violations}"


def test_weights_sum_to_one():
    """Weights + cash = 1."""
    forecasts = make_mock_forecasts(5)
    price_data = {f"TEST{i}.NS": make_price_df(np.random.normal(0, 0.02, 500)) for i in range(5)}
    price_data["^NSEI"] = make_price_df(np.random.normal(0, 0.015, 500))
    
    portfolio = build_portfolio(forecasts, price_data)
    total = sum(portfolio.weights.values()) + portfolio.cash
    assert abs(total - 1.0) < 1e-9


def test_empty_forecasts_returns_cash():
    """Empty eligible forecasts -> 100% cash."""
    forecasts = [
        {"company": "TEST.NS", "p_final": 0.4, "status": "ok"},
    ]
    price_data = {"TEST.NS": make_price_df(np.random.normal(0, 0.02, 500))}
    price_data["^NSEI"] = make_price_df(np.random.normal(0, 0.015, 500))
    
    portfolio = build_portfolio(forecasts, price_data)
    assert portfolio.cash == 1.0
    assert len(portfolio.weights) == 0


def test_stress_report_fields():
    """Stress report has all required fields."""
    weights = {"TEST1.NS": 0.3, "TEST2.NS": 0.3, "TEST3.NS": 0.2}
    price_data = {}
    for ticker in weights:
        price_data[ticker] = make_price_df(np.random.normal(0, 0.02, 1000))
    price_data["^NSEI"] = make_price_df(np.random.normal(0, 0.015, 1000))
    
    report = stress(weights, price_data)
    violations = validate_stress_report(report)
    assert not violations


def test_stress_limit_action_triggers():
    """High-beta portfolio triggers scale-down."""
    weights = {"HIGHBETA.NS": 0.9}
    price_data = {"HIGHBETA.NS": make_price_df(np.random.normal(0, 0.05, 1000))}
    price_data["^NSEI"] = make_price_df(np.random.normal(0, 0.015, 1000))
    
    report = stress(weights, price_data)
    
    if abs(report.max_drawdown) > settings.MAX_DRAWDOWN_LIMIT or any(
        abs(v) > settings.MAX_DRAWDOWN_LIMIT for v in report.scenario_results.values()
    ):
        assert len(report.limit_actions) > 0
        assert sum(report.scaled_weights.values()) < sum(weights.values())
        assert report.final_cash > 0.1


def test_sector_cap_enforcement():
    """Sector cap is enforced."""
    forecasts = []
    price_data = {}
    for i in range(5):
        ticker = f"BANK{i}.NS"
        forecasts.append({
            "company": ticker,
            "p_final": 0.6 + 0.05 * i,
            "status": "ok",
            "thesis": "Bank test",
            "claim_ids": [],
            "risks": [],
        })
        price_data[ticker] = make_price_df(np.random.normal(0, 0.02, 500))
    
    price_data["^NSEI"] = make_price_df(np.random.normal(0, 0.015, 500))
    
    from app.config import SECTOR_MAP
    original = SECTOR_MAP.copy()
    for i in range(5):
        SECTOR_MAP[f"BANK{i}.NS"] = "Banking"
    
    try:
        portfolio = build_portfolio(forecasts, price_data)
        banking_exposure = portfolio.sector_exposure.get("Banking", 0)
        assert banking_exposure <= settings.MAX_SECTOR + 1e-9
    finally:
        SECTOR_MAP.clear()
        SECTOR_MAP.update(original)


def test_ledger_format():
    """Ledger has correct format with disclaimer."""
    forecasts = make_mock_forecasts(3)
    price_data = {f"TEST{i}.NS": make_price_df(np.random.normal(0.001, 0.02, 500)) for i in range(3)}
    price_data["^NSEI"] = make_price_df(np.random.normal(0, 0.015, 500))
    
    portfolio = build_portfolio(forecasts, price_data)
    
    assert len(portfolio.ledger) > 0
    assert portfolio.ledger[0] == "PAPER TRADES — NO REAL MONEY"
    
    for entry in portfolio.ledger[1:]:
        assert "action" in entry
        assert "ticker" in entry
        assert "units" in entry
        assert "price" in entry
        assert "notional" in entry
        assert "date" in entry


if __name__ == "__main__":
    pytest.main([__file__, "-v"])