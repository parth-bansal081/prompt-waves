import logging
import numpy as np
import pandas as pd
from datetime import date, timedelta
from typing import Optional
import yfinance as yf

logger = logging.getLogger(__name__)

def _get_price_history(ticker: str, end_date: str, lookback_days: int = 60) -> pd.DataFrame:
    try:
        ticker_yf = ticker if ticker.endswith(".NS") else ticker + ".NS"
        end = date.fromisoformat(end_date)
        start = end - timedelta(days=lookback_days * 2)
        hist = yf.Ticker(ticker_yf).history(start=start.isoformat(), end=end.isoformat(), interval="1d", auto_adjust=False)
        if hist.empty:
            return pd.DataFrame()
        hist = hist[["Close", "Volume"]].dropna()
        hist.index = hist.index.tz_localize(None)
        return hist
    except Exception as e:
        logger.warning(f"Failed to fetch price history for {ticker}: {e}")
        return pd.DataFrame()

def compute_price_features(ticker: str, date_from: str, date_to: str) -> dict:
    ticker_clean = ticker.replace(".NS", "")
    end_date = date_to
    hist = _get_price_history(ticker_clean, end_date, 60)

    if hist.empty or len(hist) < 25:
        return {}

    returns = hist["Close"].pct_change().dropna()
    volumes = hist["Volume"].dropna()

    ret_20d = (hist["Close"].iloc[-1] / hist["Close"].iloc[-21] - 1) if len(hist) >= 21 else None

    nifty_hist = _get_price_history("^NSEI", end_date, 60)
    ret_20d_vs_nifty = None
    if not nifty_hist.empty and len(nifty_hist) >= 21:
        nifty_ret_20d = nifty_hist["Close"].iloc[-1] / nifty_hist["Close"].iloc[-21] - 1
        if ret_20d is not None:
            ret_20d_vs_nifty = ret_20d - nifty_ret_20d

    return {
        "ret_20d": ret_20d,
        "ret_20d_vs_nifty": ret_20d_vs_nifty,
    }

def compute_calc_claims(company: str, as_of: str) -> list:
    from app.safety.claims import RawClaim, Citation
    import uuid

    features = compute_price_features(company, as_of, as_of)
    claims = []

    if features.get("ret_20d") is not None:
        ret = features["ret_20d"]
        claims.append(RawClaim(
            claim_id=f"cl_{company}_calc_ret20_{uuid.uuid4().hex[:6]}",
            company=company,
            claim=f"20-day return of {company} was {ret:.2%}",
            citation=Citation(
                kind="calc",
                table=f"prices:{company}",
                date_from=(date.fromisoformat(as_of) - timedelta(days=20)).isoformat(),
                date_to=as_of,
                formula="20d_return",
                value=ret
            )
        ))

    if features.get("ret_20d_vs_nifty") is not None:
        diff = features["ret_20d_vs_nifty"]
        claims.append(RawClaim(
            claim_id=f"cl_{company}_calc_vsnifty_{uuid.uuid4().hex[:6]}",
            company=company,
            claim=f"20-day return of {company} was {diff:+.2%} vs Nifty",
            citation=Citation(
                kind="calc",
                table=f"prices:{company}",
                date_from=(date.fromisoformat(as_of) - timedelta(days=20)).isoformat(),
                date_to=as_of,
                formula="20d_vs_nifty",
                value=diff
            )
        ))

    return claims