import logging
import json
from pathlib import Path
from typing import Optional
import numpy as np
import pandas as pd

from app.config import settings
from app.forecast.baseline import load_baseline, METRICS_PATH, FEATURE_COLS
from app.forecast.features import build_panel

logger = logging.getLogger(__name__)

def run_backtest(as_of: Optional[str] = None) -> dict:
    model, scaler, metrics = load_baseline()
    if model is None or scaler is None or metrics is None:
        raise ValueError("Baseline model not trained. Run train_baseline first.")
    
    if as_of is None:
        as_of = metrics["test_date_range"][1]
    
    test_dates = pd.date_range(metrics["test_date_range"][0], metrics["test_date_range"][1], freq="5B")
    
    from app.config import UNIVERSE_TICKERS, TRAINING_UNIVERSE_TICKERS
    tickers = UNIVERSE_TICKERS + TRAINING_UNIVERSE_TICKERS
    
    panel = build_panel(tickers, as_of, step_days=5)
    if panel.empty:
        return {"error": "No panel data for backtest"}
    
    panel["date"] = pd.to_datetime(panel["date"])
    test_mask = panel["date"].isin(test_dates)
    test_data = panel[test_mask].dropna(subset=FEATURE_COLS + ["y"])
    
    if test_data.empty:
        return {"error": "No test data available"}
    
    X_test = test_data[FEATURE_COLS].values
    y_test = test_data["y"].values
    
    X_scaled = scaler.transform(X_test)
    p = model.predict_proba(X_scaled)[:, 1]
    
    lam = metrics.get("lambda", 1.0)
    p_shrunk = 0.5 + lam * (p - 0.5)
    p_shrunk = np.clip(p_shrunk, 0.30, 0.70)
    
    positions = (p_shrunk >= 0.55).astype(int)
    stock_returns = test_data.apply(lambda row: row.get("ret_20d", 0), axis=1).values
    strategy_returns = positions * stock_returns
    
    equity = np.cumprod(1 + strategy_returns)
    
    equity_series = [
        {"date": str(test_data.iloc[i]["date"]), "equity": float(equity[i])}
        for i in range(len(equity))
    ]
    
    bins = np.linspace(0, 1, 6)
    bin_idx = np.digitize(p_shrunk, bins) - 1
    reliability = []
    for i in range(5):
        mask = bin_idx == i
        if mask.sum() > 0:
            reliability.append({
                "bin": f"{bins[i]:.2f}-{bins[i+1]:.2f}",
                "count": int(mask.sum()),
                "predicted": float(p_shrunk[mask].mean()),
                "observed": float(y_test[mask].mean()),
                "avg_return": float(stock_returns[mask].mean())
            })
        else:
            reliability.append({
                "bin": f"{bins[i]:.2f}-{bins[i+1]:.2f}",
                "count": 0,
                "predicted": 0.0,
                "observed": 0.0,
                "avg_return": 0.0
            })
    
    from sklearn.metrics import brier_score_loss
    brier = brier_score_loss(y_test, p_shrunk)
    base_rate = y_test.mean()
    brier_base = brier_score_loss(y_test, np.full_like(y_test, base_rate))
    
    return {
        "label": "hypothetical, quantitative baseline only, not a track record",
        "test_period": [str(test_dates[0]), str(test_dates[-1])],
        "n_predictions": int(len(p_shrunk)),
        "brier": float(brier),
        "brier_base_rate": float(brier_base),
        "hit_rate": float((y_test == (p_shrunk >= 0.5)).mean()),
        "avg_predicted": float(p_shrunk.mean()),
        "base_rate": float(base_rate),
        "total_return": float(equity[-1] - 1) if len(equity) > 0 else 0.0,
        "equity_series": equity_series,
        "reliability_table": reliability,
    }

def get_backtest_summary() -> dict:
    metrics_path = Path(settings.DB_PATH).parent / "baseline_metrics.json"
    if not metrics_path.exists():
        return {"error": "No baseline metrics found"}
    
    with open(metrics_path) as f:
        metrics = json.load(f)
    
    return {
        "label": "hypothetical, quantitative baseline only, not a track record",
        "test_brier": metrics["test"]["brier"],
        "test_auc": metrics["test"]["auc"],
        "test_base_rate": metrics["test"]["base_rate"],
        "lambda": metrics["lambda"],
        "reliability": metrics["test"]["reliability"],
    }