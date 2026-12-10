from typing import Optional, Dict, Any
from datetime import date

from app.portfolio.construct import build_portfolio
from app.ingest.fetch_prices import PRICES_DIR


def analyze(company: str, as_of: Optional[str] = None) -> Dict[str, Any]:
    """Analyze a company and return a forecast. Stub for Phase 4."""
    if as_of is None:
        as_of = date.today().isoformat()
    
    # Load price data
    import pandas as pd
    path = PRICES_DIR / f"{company}.parquet"
    if not path.exists():
        return {
            "company": company,
            "as_of": as_of,
            "target": "beat_nifty50",
            "p_baseline": 0.5,
            "nudge": 0.0,
            "p_final": 0.5,
            "direction": "no_edge",
            "thesis": "Insufficient price data",
            "claim_ids": [],
            "risks": ["No price data available"],
            "status": "insufficient_evidence",
        }
    
    df = pd.read_parquet(path)
    if df.empty:
        return {
            "company": company,
            "as_of": as_of,
            "target": "beat_nifty50",
            "p_baseline": 0.5,
            "nudge": 0.0,
            "p_final": 0.5,
            "direction": "no_edge",
            "thesis": "Empty price data",
            "claim_ids": [],
            "risks": ["No price data available"],
            "status": "insufficient_evidence",
        }
    
    # Simple momentum-based forecast
    returns = df["close"].pct_change().dropna()
    recent_20d = returns.tail(20).mean()
    recent_60d = returns.tail(60).mean()
    
    # Baseline: probability of positive 20d return
    if len(returns) > 20:
        positive_20d = (returns.rolling(20).sum() > 0).mean()
        p_baseline = float(positive_20d)
    else:
        p_baseline = 0.5
    
    # Nudge based on recent momentum
    nudge = 0.0
    if recent_20d > recent_60d:
        nudge = 0.05
    elif recent_20d < recent_60d:
        nudge = -0.05
    
    p_final = max(0.0, min(1.0, p_baseline + nudge))
    
    if p_final > 0.55:
        direction = "likely_outperform"
    elif p_final < 0.45:
        direction = "likely_underperform"
    else:
        direction = "no_edge"
    
    return {
        "company": company,
        "as_of": as_of,
        "target": "beat_nifty50",
        "p_baseline": round(p_baseline, 4),
        "nudge": round(nudge, 4),
        "p_final": round(p_final, 4),
        "direction": direction,
        "thesis": f"20d momentum: {recent_20d:.4f}, 60d momentum: {recent_60d:.4f}",
        "claim_ids": [],
        "risks": ["Market risk", "Model uncertainty"],
        "status": "ok" if p_final >= 0.55 else "insufficient_evidence",
    }


if __name__ == "__main__":
    print(analyze("RELIANCE.NS"))