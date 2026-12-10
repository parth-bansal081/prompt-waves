import numpy as np
import pandas as pd
from typing import List, Dict, Any, Optional
from datetime import date

from app.config import settings, SECTOR_MAP
from app.portfolio.stress import compute_60d_vol_and_beta


class PortfolioRun:
    def __init__(
        self,
        weights: Dict[str, float],
        cash: float,
        sector_exposure: Dict[str, float],
        positions: List[Dict[str, Any]],
        rationale: Dict[str, str],
        ledger: List[Dict[str, Any]],
        notional: float = None,
    ):
        self.weights = weights
        self.cash = cash
        self.sector_exposure = sector_exposure
        self.positions = positions
        self.rationale = rationale
        self.ledger = ledger
        self.notional = notional or settings.NOTIONAL_PORTFOLIO_VALUE


def build_portfolio(
    forecasts: List[Dict[str, Any]],
    price_data: Dict[str, pd.DataFrame]
) -> PortfolioRun:
    MAX_POSITION = settings.MAX_POSITION
    MAX_SECTOR = settings.MAX_SECTOR
    MIN_CASH = settings.MIN_CASH
    NOTIONAL = settings.NOTIONAL_PORTFOLIO_VALUE
    
    eligible = [
        f for f in forecasts
        if f.get("status") == "ok" and f.get("p_final", 0) >= 0.55
    ]
    
    if not eligible:
        return PortfolioRun(
            weights={},
            cash=1.0,
            sector_exposure={},
            positions=[],
            rationale={},
            ledger=[{"note": "No eligible forecasts (p_final >= 0.55). Holding 100% cash."}],
        )
    
    ticker_vols = {}
    for f in eligible:
        ticker = f["company"]
        if ticker in price_data:
            vol, _ = compute_60d_vol_and_beta(price_data[ticker], price_data.get("^NSEI"))
            ticker_vols[ticker] = max(vol, 0.01)
        else:
            ticker_vols[ticker] = 0.20
    
    scores = {}
    for f in eligible:
        ticker = f["company"]
        p = f["p_final"]
        vol = ticker_vols[ticker]
        scores[ticker] = (p - 0.5) / vol
    
    positive_scores = {k: v for k, v in scores.items() if v > 0}
    if not positive_scores:
        return PortfolioRun(
            weights={},
            cash=1.0,
            sector_exposure={},
            positions=[],
            rationale={},
            ledger=[{"note": "All eligible forecasts have non-positive scores. Holding 100% cash."}],
        )
    
    total_score = sum(positive_scores.values())
    investable = 1.0 - MIN_CASH
    weights = {k: (v / total_score) * investable for k, v in positive_scores.items()}
    
    # Step 1: Enforce position caps iteratively with redistribution
    for iteration in range(30):
        changed = False
        for ticker in list(weights.keys()):
            if weights[ticker] > MAX_POSITION:
                excess = weights[ticker] - MAX_POSITION
                weights[ticker] = MAX_POSITION
                changed = True
                uncapped = {k: v for k, v in weights.items() if k != ticker and v < MAX_POSITION - 1e-9}
                if uncapped:
                    uncapped_total = sum(uncapped.values())
                    if uncapped_total > 0:
                        for k in uncapped:
                            weights[k] += excess * (uncapped[k] / uncapped_total)
        if not changed:
            break
    
    # Step 2: Normalize to investable amount
    total_weight = sum(weights.values())
    if total_weight > 0:
        for t in weights:
            weights[t] = weights[t] / total_weight * investable
    
    # Step 3: Enforce sector caps - scale down sectors, excess goes to cash
    # NO re-normalization after this - cash absorbs the excess
    sector_weights = {}
    for ticker, w in weights.items():
        sector = SECTOR_MAP.get(ticker, "Other")
        sector_weights[sector] = sector_weights.get(sector, 0) + w
    
    for sector, sw in list(sector_weights.items()):
        if sw > MAX_SECTOR:
            sector_tickers = [t for t in weights if SECTOR_MAP.get(t, "Other") == sector]
            sector_total = sum(weights[t] for t in sector_tickers)
            if sector_total > 0:
                scale_factor = MAX_SECTOR / sector_total
                for t in sector_tickers:
                    weights[t] *= scale_factor
    
    # Step 4: Final cash = 1 - sum(weights) - NO re-normalization to investable
    cash = 1.0 - sum(weights.values())
    
    positions = []
    rationale = {}
    for f in eligible:
        ticker = f["company"]
        if ticker in weights and weights[ticker] > 1e-6:
            w = weights[ticker]
            positions.append({
                "ticker": ticker,
                "weight": round(w, 6),
                "p_final": f["p_final"],
                "sector": SECTOR_MAP.get(ticker, "Other"),
            })
            claim_ids = f.get("claim_ids", [])
            claim_ref = f" [{', '.join(claim_ids[:3])}]" if claim_ids else ""
            rationale[ticker] = (
                f"p={f['p_final']:.2f}, vol={ticker_vols[ticker]:.2f}, "
                f"weight={w:.2%}{claim_ref}"
            )
    
    sector_exposure = {}
    for pos in positions:
        sector = pos["sector"]
        sector_exposure[sector] = sector_exposure.get(sector, 0) + pos["weight"]
    
    ledger = []
    ledger.append("PAPER TRADES — NO REAL MONEY")
    for pos in positions:
        ticker = pos["ticker"]
        weight = pos["weight"]
        if ticker in price_data and not price_data[ticker].empty:
            last_close = float(price_data[ticker]["close"].iloc[-1])
            units = int((weight * NOTIONAL) / last_close)
            if units > 0:
                ledger.append({
                    "action": "BUY",
                    "ticker": ticker,
                    "units": units,
                    "price": round(last_close, 2),
                    "notional": round(units * last_close, 2),
                    "date": date.today().isoformat(),
                })
    
    return PortfolioRun(
        weights=weights,
        cash=cash,
        sector_exposure=sector_exposure,
        positions=positions,
        rationale=rationale,
        ledger=ledger,
    )


def validate_portfolio(portfolio: PortfolioRun) -> List[str]:
    violations = []
    
    MAX_POSITION = settings.MAX_POSITION
    MAX_SECTOR = settings.MAX_SECTOR
    MIN_CASH = settings.MIN_CASH
    
    total = sum(portfolio.weights.values()) + portfolio.cash
    if abs(total - 1.0) > 1e-9:
        violations.append(f"Weights + cash = {total}, expected 1.0")
    
    for ticker, w in portfolio.weights.items():
        if w > MAX_POSITION + 1e-9:
            violations.append(f"{ticker} weight {w:.4f} > MAX_POSITION {MAX_POSITION}")
    
    for sector, sw in portfolio.sector_exposure.items():
        if sw > MAX_SECTOR + 1e-9:
            violations.append(f"{sector} exposure {sw:.4f} > MAX_SECTOR {MAX_SECTOR}")
    
    if portfolio.cash < MIN_CASH - 1e-9:
        violations.append(f"Cash {portfolio.cash:.4f} < MIN_CASH {MIN_CASH}")
    
    return violations