import logging
import json
import pickle
from datetime import date, timedelta
from pathlib import Path
from typing import Optional
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import TimeSeriesSplit

from app.config import settings, UNIVERSE_TICKERS, TRAINING_UNIVERSE_TICKERS
from app.forecast.features import build_panel

logger = logging.getLogger(__name__)

MODEL_PATH = Path(settings.DB_PATH).parent / "baseline_model.pkl"
SCALER_PATH = Path(settings.DB_PATH).parent / "baseline_scaler.pkl"
METRICS_PATH = Path(settings.DB_PATH).parent / "baseline_metrics.json"

FEATURE_COLS = [
    "ret_5d", "ret_20d", "ret_60d", "rel_20d", "rel_60d",
    "vol_20d", "vol_60d", "dist_52w_high", "volume_z_20d", "beta_60d"
]

def _prepare_data(panel: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    df = panel.dropna(subset=FEATURE_COLS + ["y"]).copy()
    X = df[FEATURE_COLS].values
    y = df["y"].values
    return X, y

def _walk_forward_split(
    dates: np.ndarray,
    test_months: int = 6,
    val_months: int = 6,
    purge_days: int = 20,
    step_days: int = 1,
) -> tuple:
    unique_dates = np.sort(np.unique(dates))
    n = len(unique_dates)
    step_days = max(1, step_days)

    test_points = int(np.ceil(test_months * 21 / step_days))
    val_points = int(np.ceil(val_months * 21 / step_days))
    purge_points = int(np.ceil(purge_days / step_days))
    test_start_idx = n - test_points
    val_start_idx = test_start_idx - val_points
    train_end_idx = val_start_idx - purge_points
    
    if train_end_idx < 50:
        raise ValueError("Not enough data for walk-forward split")
    
    train_dates = unique_dates[:train_end_idx]
    val_dates = unique_dates[val_start_idx:test_start_idx]
    test_dates = unique_dates[test_start_idx:]
    
    return train_dates, val_dates, test_dates

def _train_model(X_train: np.ndarray, y_train: np.ndarray) -> tuple[LogisticRegression, StandardScaler]:
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_train)
    
    model = LogisticRegression(penalty="l2", C=1.0, solver="lbfgs", max_iter=1000, random_state=42, class_weight="balanced")
    model.fit(X_scaled, y_train)
    
    return model, scaler

def _evaluate(
    model: LogisticRegression,
    scaler: StandardScaler,
    X: np.ndarray,
    y: np.ndarray,
    reference_base_rate: Optional[float] = None,
    shrinkage_lambda: float = 1.0,
) -> dict:
    X_scaled = scaler.transform(X)
    p = model.predict_proba(X_scaled)[:, 1]
    p = np.clip(0.5 + shrinkage_lambda * (p - 0.5), 0.30, 0.70)

    brier = brier_score_loss(y, p)
    base_rate = float(y.mean()) if reference_base_rate is None else float(reference_base_rate)
    brier_base = brier_score_loss(y, np.full(y.shape, base_rate, dtype=float))
    brier_half = brier_score_loss(y, np.full(y.shape, 0.5, dtype=float))
    auc = roc_auc_score(y, p) if len(np.unique(y)) > 1 else 0.5
    
    bins = np.linspace(0, 1, 6)
    bin_idx = np.digitize(p, bins) - 1
    reliability = []
    for i in range(5):
        mask = bin_idx == i
        if mask.sum() > 0:
            reliability.append({
                "bin": f"{bins[i]:.2f}-{bins[i+1]:.2f}",
                "count": int(mask.sum()),
                "predicted": float(p[mask].mean()),
                "observed": float(y[mask].mean())
            })
        else:
            reliability.append({
                "bin": f"{bins[i]:.2f}-{bins[i+1]:.2f}",
                "count": 0,
                "predicted": 0.0,
                "observed": 0.0
            })
    
    return {
        "brier": brier,
        "brier_base_rate": brier_base,
        "brier_half": brier_half,
        "auc": auc,
        "base_rate": float(base_rate),
        "reliability": reliability,
    }

def _choose_lambda(probabilities: np.ndarray, outcomes: np.ndarray) -> float:
    probabilities = np.asarray(probabilities, dtype=float)
    outcomes = np.asarray(outcomes, dtype=int)
    if probabilities.ndim != 1 or outcomes.ndim != 1 or len(probabilities) != len(outcomes):
        raise ValueError("Validation probabilities and outcomes must be matching one-dimensional arrays")
    if len(outcomes) == 0:
        raise ValueError("Cannot choose shrinkage with an empty validation set")

    lambdas = [0, 0.25, 0.5, 0.75, 1.0]
    best_lambda = 0
    best_brier = float("inf")
    for lam in lambdas:
        shrunk_probabilities = np.clip(0.5 + lam * (probabilities - 0.5), 0.30, 0.70)
        shrunk_brier = brier_score_loss(outcomes, shrunk_probabilities)
        if shrunk_brier < best_brier:
            best_brier = shrunk_brier
            best_lambda = lam
    
    return best_lambda

def train_baseline(as_of: Optional[str] = None) -> dict:
    if as_of is None:
        as_of = date.today().isoformat()
    
    tickers = list(dict.fromkeys(UNIVERSE_TICKERS + TRAINING_UNIVERSE_TICKERS))
    logger.info(f"Building panel for {len(tickers)} tickers...")
    panel = build_panel(tickers, as_of, step_days=5)
    
    if panel.empty:
        raise ValueError("No panel data available")
    
    panel["date"] = pd.to_datetime(panel["date"])
    dates = panel["date"].values
    
    train_dates, val_dates, test_dates = _walk_forward_split(dates, step_days=5)
    
    train_mask = panel["date"].isin(train_dates)
    val_mask = panel["date"].isin(val_dates)
    test_mask = panel["date"].isin(test_dates)
    
    X_train, y_train = _prepare_data(panel[train_mask])
    X_val, y_val = _prepare_data(panel[val_mask])
    X_test, y_test = _prepare_data(panel[test_mask])
    
    logger.info(f"Train: {len(X_train)}, Val: {len(X_val)}, Test: {len(X_test)}")
    
    if len(X_train) < 100:
        raise ValueError("Insufficient training data")
    if len(X_val) == 0 or len(X_test) == 0:
        raise ValueError("Insufficient validation or test data")
    
    model, scaler = _train_model(X_train, y_train)
    
    if len(np.unique(y_train)) < 2:
        raise ValueError("Training data must include both outcome classes")

    train_base_rate = float(y_train.mean())
    val_probabilities = model.predict_proba(scaler.transform(X_val))[:, 1]
    lambda_shrink = _choose_lambda(val_probabilities, y_val)
    train_metrics = _evaluate(model, scaler, X_train, y_train, train_base_rate, lambda_shrink)
    val_metrics = _evaluate(model, scaler, X_val, y_val, train_base_rate, lambda_shrink)
    test_metrics = _evaluate(model, scaler, X_test, y_test, train_base_rate, lambda_shrink)
    
    metrics = {
        "train": train_metrics,
        "validation": val_metrics,
        "test": test_metrics,
        "lambda": lambda_shrink,
        "n_train": int(len(X_train)),
        "n_val": int(len(X_val)),
        "n_test": int(len(X_test)),
        "train_date_range": [str(train_dates[0]), str(train_dates[-1])],
        "val_date_range": [str(val_dates[0]), str(val_dates[-1])],
        "test_date_range": [str(test_dates[0]), str(test_dates[-1])],
        "feature_cols": FEATURE_COLS,
    }
    
    with open(METRICS_PATH, "w") as f:
        json.dump(metrics, f, indent=2)
    
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(model, f)
    with open(SCALER_PATH, "wb") as f:
        pickle.dump(scaler, f)
    
    logger.info(f"Baseline trained. Lambda={lambda_shrink}, Test Brier={test_metrics['brier']:.4f}, Test AUC={test_metrics['auc']:.4f}")
    
    return metrics

def load_baseline() -> tuple[Optional[LogisticRegression], Optional[StandardScaler], Optional[dict]]:
    if not MODEL_PATH.exists() or not SCALER_PATH.exists():
        return None, None, None
    
    with open(MODEL_PATH, "rb") as f:
        model = pickle.load(f)
    with open(SCALER_PATH, "rb") as f:
        scaler = pickle.load(f)
    
    metrics = None
    if METRICS_PATH.exists():
        with open(METRICS_PATH) as f:
            metrics = json.load(f)
    
    return model, scaler, metrics

def predict_baseline(ticker: str, as_of: str) -> float:
    from app.forecast.features import compute_features
    
    model, scaler, metrics = load_baseline()
    if model is None or scaler is None:
        return 0.5
    
    features = compute_features(ticker, as_of)
    if not features:
        return 0.5
    
    X = np.array([[features.get(c, 0) for c in FEATURE_COLS]])
    X_scaled = scaler.transform(X)
    p = model.predict_proba(X_scaled)[0, 1]
    
    lam = metrics.get("lambda", 1.0) if metrics else 1.0
    p_shrunk = 0.5 + lam * (p - 0.5)
    
    return float(np.clip(p_shrunk, 0.30, 0.70))

def get_baseline_metrics() -> Optional[dict]:
    _, _, metrics = load_baseline()
    return metrics