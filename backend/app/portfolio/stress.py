import numpy as np
import pandas as pd
from typing import Dict, List, Any, Optional
from dataclasses import dataclass

from app.config import settings, STRESS_SCENARIOS, MACRO_SECTOR_SENSITIVITY, SECTOR_MAP


@dataclass
class StressReport:
    historical_worst_20d: float
    max_drawdown: float
    var_95_1d: float
    hypothetical_sharpe: float
    scenario_results: Dict[str, float]
    limit_actions: List[str]
    scaled_weights: Dict[str, float]
    final_cash: float


def compute_60d_vol_and_beta(
    price_df: pd.DataFrame,
    index_df: Optional[pd.DataFrame] = None
) -> tuple[float, float]:
    """Compute 60-day annualized volatility and beta vs index."""
    if price_df is None or price_df.empty or len(price_df) < 10:
        return 0.20, 1.0
    
    close = price_df["close"].dropna()
    if len(close) < 10:
        return 0.20, 1.0
    
    returns = close.pct_change().dropna()
    recent = returns.tail(60)
    vol_annualized = recent.std() * np.sqrt(252)
    
    beta = 1.0
    if index_df is not None and not index_df.empty:
        idx_close = index_df["close"].dropna()
        if len(idx_close) >= len(returns):
            idx_returns = idx_close.pct_change().dropna()
            common_idx = recent.index.intersection(idx_returns.index)
            if len(common_idx) >= 10:
                cov = np.cov(recent.loc[common_idx], idx_returns.loc[common_idx])[0, 1]
                idx_var = np.var(idx_returns.loc[common_idx])
                if idx_var > 0:
                    beta = cov / idx_var
    
    return float(max(vol_annualized, 0.01)), float(beta)


def compute_historical_metrics(
    weights: Dict[str, float],
    price_data: Dict[str, pd.DataFrame]
) -> tuple[float, float, float, float]:
    """
    Compute historical worst 20-day return, max drawdown, 95% 1-day VaR, and Sharpe.
    Uses daily rebalancing to current weights over 3 years.
    """
    all_dates = set()
    for df in price_data.values():
        if not df.empty:
            all_dates.update(pd.to_datetime(df["date"]).dt.date)
    
    if len(all_dates) < 100:
        return 0.0, 0.0, 0.0, 0.0
    
    sorted_dates = sorted(all_dates)
    
    ticker_returns = {}
    for ticker, w in weights.items():
        if w <= 0 or ticker not in price_data:
            continue
        df = price_data[ticker].copy()
        if df.empty:
            continue
        df["date"] = pd.to_datetime(df["date"]).dt.date
        df = df.set_index("date")
        df = df["close"].pct_change().dropna()
        ticker_returns[ticker] = df
    
    if not ticker_returns:
        return 0.0, 0.0, 0.0, 0.0
    
    common_dates = sorted(set.intersection(*[set(r.index) for r in ticker_returns.values()]))
    if len(common_dates) < 50:
        return 0.0, 0.0, 0.0, 0.0
    
    portfolio_returns = pd.Series(0.0, index=common_dates)
    for ticker, w in weights.items():
        if ticker in ticker_returns:
            portfolio_returns += w * ticker_returns[ticker].reindex(common_dates).fillna(0)
    
    cum_returns = (1 + portfolio_returns).rolling(20).apply(lambda x: x.prod() - 1)
    worst_20d = float(cum_returns.min()) if not cum_returns.empty else 0.0
    
    cumulative = (1 + portfolio_returns).cumprod()
    running_max = cumulative.expanding().max()
    drawdown = (cumulative - running_max) / running_max
    max_dd = float(drawdown.min()) if not drawdown.empty else 0.0
    
    var_95 = float(portfolio_returns.quantile(0.05)) if not portfolio_returns.empty else 0.0
    
    mean_ret = portfolio_returns.mean()
    std_ret = portfolio_returns.std()
    sharpe = float(mean_ret / std_ret * np.sqrt(252)) if std_ret > 0 else 0.0
    
    return worst_20d, max_dd, var_95, sharpe


def apply_scenario(
    weights: Dict[str, float],
    price_data: Dict[str, pd.DataFrame],
    scenario_name: str,
    scenario_config: Dict[str, Any]
) -> float:
    """Apply a stress scenario and return portfolio loss."""
    if scenario_name == "market_minus_10pct":
        total_loss = 0.0
        index_df = price_data.get("^NSEI")
        for ticker, w in weights.items():
            if w <= 0 or ticker not in price_data:
                continue
            _, beta = compute_60d_vol_and_beta(price_data[ticker], index_df)
            loss = w * beta * abs(scenario_config["shock"])
            total_loss += loss
        return total_loss
    
    elif scenario_name == "sector_shock_minus_15pct":
        sector_weights = {}
        for ticker, w in weights.items():
            sector = SECTOR_MAP.get(ticker, "Other")
            sector_weights[sector] = sector_weights.get(sector, 0) + w
        
        if not sector_weights:
            return 0.0
        
        worst_sector = max(sector_weights, key=sector_weights.get)
        loss = sector_weights[worst_sector] * abs(scenario_config["shock"])
        return loss
    
    elif scenario_name == "rate_hike":
        total_loss = 0.0
        for ticker, w in weights.items():
            if w <= 0:
                continue
            sector = SECTOR_MAP.get(ticker, "Other")
            sensitivity = MACRO_SECTOR_SENSITIVITY.get("rate_hike", {}).get(sector, "neutral")
            if sensitivity == "negative":
                shock = scenario_config["bank_nbfc_shock"]
            else:
                shock = scenario_config["other_shock"]
            total_loss += w * abs(shock)
        return total_loss
    
    elif scenario_name == "volatility_spike":
        total_loss = 0.0
        for ticker, w in weights.items():
            if w <= 0:
                continue
            total_loss += w * abs(scenario_config["equity_shock"])
        return total_loss
    
    return 0.0


def stress(
    portfolio_weights: Dict[str, float],
    price_data: Dict[str, pd.DataFrame]
) -> StressReport:
    """
    Run stress test on portfolio.
    """
    worst_20d, max_dd, var_95, sharpe = compute_historical_metrics(portfolio_weights, price_data)
    
    scenario_results = {}
    for name, config in STRESS_SCENARIOS.items():
        loss = apply_scenario(portfolio_weights, price_data, name, config)
        scenario_results[name] = loss
    
    limit_actions = []
    scaled_weights = dict(portfolio_weights)
    final_cash = 1.0 - sum(portfolio_weights.values())
    
    all_losses = {
        "historical_worst_20d": abs(worst_20d),
        "max_drawdown": abs(max_dd),
        **{k: abs(v) for k, v in scenario_results.items()}
    }
    
    worst_loss = max(all_losses.values()) if all_losses else 0.0
    worst_scenario = max(all_losses, key=all_losses.get) if all_losses else "none"
    
    if worst_loss > settings.MAX_DRAWDOWN_LIMIT:
        factor = max(0.3, settings.MAX_DRAWDOWN_LIMIT / worst_loss)
        for ticker in scaled_weights:
            scaled_weights[ticker] *= factor
        final_cash = 1.0 - sum(scaled_weights.values())
        limit_actions.append(
            f"Scaled equity by {factor:.2f} because '{worst_scenario}' lost {worst_loss:.2%} "
            f"(limit {settings.MAX_DRAWDOWN_LIMIT:.2%})"
        )
    
    return StressReport(
        historical_worst_20d=worst_20d,
        max_drawdown=max_dd,
        var_95_1d=var_95,
        hypothetical_sharpe=sharpe,
        scenario_results=scenario_results,
        limit_actions=limit_actions,
        scaled_weights=scaled_weights,
        final_cash=final_cash,
    )


def validate_stress_report(report: StressReport) -> List[str]:
    """Validate stress report has all required fields."""
    violations = []
    required = [
        "historical_worst_20d", "max_drawdown", "var_95_1d",
        "hypothetical_sharpe", "scenario_results", "limit_actions",
        "scaled_weights", "final_cash"
    ]
    for field in required:
        if not hasattr(report, field):
            violations.append(f"Missing field: {field}")
    return violations