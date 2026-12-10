import logging
import numpy as np
import pandas as pd
from datetime import date, timedelta
from typing import Optional
import yfinance as yf

from app.config import DATA_DIR, settings

logger = logging.getLogger(__name__)

INDEX_TICKER = "^NSEI"


def _read_local_price_history(ticker: str, end_date: str, lookback_days: int) -> pd.DataFrame:
    ticker_file = ticker if ticker.startswith("^") or ticker.endswith(".NS") else ticker + ".NS"
    price_path = DATA_DIR / "prices" / f"{ticker_file}.csv"
    if not price_path.exists():
        return pd.DataFrame()

    history = pd.read_csv(price_path, parse_dates=["date"])
    history = history.rename(columns={"close": "Close", "volume": "Volume"})
    if not {"Close", "Volume"}.issubset(history.columns):
        raise ValueError(f"Price file is missing Close/Volume columns: {price_path}")

    history = history.set_index("date").sort_index()
    history = history[["Close", "Volume"]].apply(pd.to_numeric, errors="coerce").dropna()
    end = pd.Timestamp(date.fromisoformat(end_date))
    start = end - pd.Timedelta(days=lookback_days * 2)
    return history.loc[(history.index >= start) & (history.index <= end)]


def _get_price_history(ticker: str, end_date: str, lookback_days: int = 300) -> pd.DataFrame:
    mode = settings.PRICE_DATA_MODE.lower()
    if mode not in {"auto", "local", "live"}:
        raise ValueError("PRICE_DATA_MODE must be 'auto', 'local', or 'live'")

    if mode != "live":
        try:
            local_history = _read_local_price_history(ticker, end_date, lookback_days)
        except (OSError, ValueError, KeyError) as e:
            logger.warning(f"Failed to read local price history for {ticker}: {e}")
            local_history = pd.DataFrame()
        if not local_history.empty or mode == "local":
            return local_history

    try:
        ticker_yf = ticker if ticker.startswith("^") or ticker.endswith(".NS") else ticker + ".NS"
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

def _annualized_vol(returns: pd.Series, window: int) -> Optional[float]:
    if len(returns) < window:
        return None
    return returns.rolling(window).std().iloc[-1] * np.sqrt(252)

def _beta(stock_returns: pd.Series, index_returns: pd.Series, window: int) -> Optional[float]:
    if len(stock_returns) < window or len(index_returns) < window:
        return None
    aligned_s, aligned_i = stock_returns.align(index_returns, join='inner')
    if len(aligned_s) < window:
        return None
    s_window = aligned_s.iloc[-window:]
    i_window = aligned_i.iloc[-window:]
    cov = np.cov(s_window, i_window)[0, 1]
    var = np.var(i_window)
    if var == 0:
        return None
    return cov / var

def compute_features(ticker: str, as_of: str) -> dict:
    ticker_clean = ticker.replace(".NS", "")
    end_date = as_of
    
    stock_hist = _get_price_history(ticker_clean, end_date, 300)
    index_hist = _get_price_history(INDEX_TICKER, end_date, 300)
    
    if stock_hist.empty or index_hist.empty or len(stock_hist) < 60 or len(index_hist) < 60:
        return {}
    
    stock_hist, index_hist = stock_hist.align(index_hist, join="inner")
    if len(stock_hist) < 60:
        return {}
    
    stock_close = stock_hist["Close"]
    stock_volume = stock_hist["Volume"]
    index_close = index_hist["Close"]
    
    stock_returns = stock_close.pct_change().dropna()
    index_returns = index_close.pct_change().dropna()
    
    stock_returns, index_returns = stock_returns.align(index_returns, join="inner")
    
    if len(stock_returns) < 60:
        return {}
    
    ret_5d = (stock_close.iloc[-1] / stock_close.iloc[-6] - 1) if len(stock_close) >= 6 else None
    ret_20d = (stock_close.iloc[-1] / stock_close.iloc[-21] - 1) if len(stock_close) >= 21 else None
    ret_60d = (stock_close.iloc[-1] / stock_close.iloc[-61] - 1) if len(stock_close) >= 61 else None
    
    idx_ret_20d = (index_close.iloc[-1] / index_close.iloc[-21] - 1) if len(index_close) >= 21 else None
    idx_ret_60d = (index_close.iloc[-1] / index_close.iloc[-61] - 1) if len(index_close) >= 61 else None
    
    rel_20d = (ret_20d - idx_ret_20d) if ret_20d is not None and idx_ret_20d is not None else None
    rel_60d = (ret_60d - idx_ret_60d) if ret_60d is not None and idx_ret_60d is not None else None
    
    vol_20d = _annualized_vol(stock_returns, 20)
    vol_60d = _annualized_vol(stock_returns, 60)
    
    high_252d = stock_close.rolling(252).max().iloc[-1] if len(stock_close) >= 252 else stock_close.max()
    dist_52w_high = (stock_close.iloc[-1] / high_252d - 1) if high_252d > 0 else None
    
    vol_mean_20d = stock_volume.rolling(20).mean().iloc[-1] if len(stock_volume) >= 20 else None
    vol_std_20d = stock_volume.rolling(20).std().iloc[-1] if len(stock_volume) >= 20 else None
    volume_z_20d = ((stock_volume.iloc[-1] - vol_mean_20d) / vol_std_20d) if vol_mean_20d and vol_std_20d and vol_std_20d > 0 else None
    
    beta_60d = _beta(stock_returns, index_returns, 60)
    
    return {
        "ret_5d": ret_5d,
        "ret_20d": ret_20d,
        "ret_60d": ret_60d,
        "rel_20d": rel_20d,
        "rel_60d": rel_60d,
        "vol_20d": vol_20d,
        "vol_60d": vol_60d,
        "dist_52w_high": dist_52w_high,
        "volume_z_20d": volume_z_20d,
        "beta_60d": beta_60d,
    }

def build_panel(tickers: list[str], as_of: str, step_days: int = 5) -> pd.DataFrame:
    end = pd.Timestamp(date.fromisoformat(as_of))
    rows = []
    
    for ticker in tickers:
        ticker_clean = ticker.replace(".NS", "")
        hist = _get_price_history(ticker_clean, as_of, 800)
        idx_hist = _get_price_history(INDEX_TICKER, as_of, 800)
        
        if hist.empty or idx_hist.empty:
            continue
        
        hist, idx_hist = hist.align(idx_hist, join="inner")
        if len(hist) < 100:
            continue
        
        stock_close = hist["Close"]
        stock_volume = hist["Volume"]
        index_close = idx_hist["Close"]
        
        stock_returns = stock_close.pct_change()
        index_returns = index_close.pct_change()
        
        for i in range(60, len(stock_close) - 20, step_days):
            d = stock_close.index[i]
            if d > end:
                break
            
            ret_5d = stock_close.iloc[i] / stock_close.iloc[i-5] - 1
            ret_20d = stock_close.iloc[i] / stock_close.iloc[i-20] - 1
            ret_60d = stock_close.iloc[i] / stock_close.iloc[i-60] - 1
            
            idx_ret_20d = index_close.iloc[i] / index_close.iloc[i-20] - 1
            idx_ret_60d = index_close.iloc[i] / index_close.iloc[i-60] - 1
            
            rel_20d = ret_20d - idx_ret_20d
            rel_60d = ret_60d - idx_ret_60d
            
            vol_20d = _annualized_vol(stock_returns.iloc[:i+1], 20)
            vol_60d = _annualized_vol(stock_returns.iloc[:i+1], 60)
            
            high_252d = stock_close.iloc[max(0, i-251):i+1].max()
            dist_52w_high = stock_close.iloc[i] / high_252d - 1 if high_252d > 0 else None
            
            vol_mean = stock_volume.iloc[i-19:i+1].mean() if i >= 19 else None
            vol_std = stock_volume.iloc[i-19:i+1].std() if i >= 19 else None
            volume_z = (stock_volume.iloc[i] - vol_mean) / vol_std if vol_mean and vol_std and vol_std > 0 else None
            
            beta = _beta(stock_returns.iloc[:i+1], index_returns.iloc[:i+1], 60)
            
            fwd_stock = stock_close.iloc[i+20] / stock_close.iloc[i] - 1 if i+20 < len(stock_close) else None
            fwd_index = index_close.iloc[i+20] / index_close.iloc[i] - 1 if i+20 < len(index_close) else None
            y = 1 if (fwd_stock is not None and fwd_index is not None and fwd_stock > fwd_index) else 0
            
            rows.append({
                "ticker": ticker,
                "date": d.strftime("%Y-%m-%d"),
                "ret_5d": ret_5d,
                "ret_20d": ret_20d,
                "ret_60d": ret_60d,
                "rel_20d": rel_20d,
                "rel_60d": rel_60d,
                "vol_20d": vol_20d,
                "vol_60d": vol_60d,
                "dist_52w_high": dist_52w_high,
                "volume_z_20d": volume_z,
                "beta_60d": beta,
                "y": y,
            })
    
    return pd.DataFrame(rows)

def compute_price_features(ticker: str, as_of: str) -> dict:
    """Alias for compute_features for backward compatibility."""
    return compute_features(ticker, as_of)

def compute_calc_claims(company: str, as_of: str) -> list:
    """
    Generate calc claims from computed features with calc citations.
    Returns human-readable statements with Citation(kind="calc", table, date_from, date_to, formula, value)
    for the 4-5 most informative features.
    """
    # Import from schemas to avoid circular dependency
    from app.schemas import RawClaim, Citation
    
    features = compute_features(company, as_of)
    claims = []
    
    if features.get("ret_20d") is not None and features.get("rel_20d") is not None:
        ret_20d = features["ret_20d"]
        rel_20d = features["rel_20d"]
        claims.append(RawClaim(
            claim_id=f"cl_{company}_calc_ret20",
            company=company,
            claim=f"{company} 20-day return: {ret_20d:+.2%} vs Nifty 50 {rel_20d:+.2%} relative",
            citation=Citation(
                kind="calc",
                table=f"prices:{company}",
                date_from=(date.fromisoformat(as_of) - timedelta(days=20)).isoformat(),
                date_to=as_of,
                formula="ret_20d_vs_nifty",
                value=rel_20d
            )
        ))
    
    if features.get("ret_60d") is not None and features.get("rel_60d") is not None:
        ret_60d = features["ret_60d"]
        rel_60d = features["rel_60d"]
        claims.append(RawClaim(
            claim_id=f"cl_{company}_calc_ret60",
            company=company,
            claim=f"{company} 60-day return: {ret_60d:+.2%} vs Nifty 50 {rel_60d:+.2%} relative",
            citation=Citation(
                kind="calc",
                table=f"prices:{company}",
                date_from=(date.fromisoformat(as_of) - timedelta(days=60)).isoformat(),
                date_to=as_of,
                formula="ret_60d_vs_nifty",
                value=rel_60d
            )
        ))
    
    if features.get("vol_20d") is not None:
        vol = features["vol_20d"]
        claims.append(RawClaim(
            claim_id=f"cl_{company}_calc_vol20",
            company=company,
            claim=f"{company} 20-day annualized volatility: {vol:.2%}",
            citation=Citation(
                kind="calc",
                table=f"prices:{company}",
                date_from=(date.fromisoformat(as_of) - timedelta(days=20)).isoformat(),
                date_to=as_of,
                formula="vol_20d",
                value=vol
            )
        ))
    
    if features.get("dist_52w_high") is not None:
        dist = features["dist_52w_high"]
        claims.append(RawClaim(
            claim_id=f"cl_{company}_calc_52w",
            company=company,
            claim=f"{company} distance from 52-week high: {dist:+.2%}",
            citation=Citation(
                kind="calc",
                table=f"prices:{company}",
                date_from=(date.fromisoformat(as_of) - timedelta(days=252)).isoformat(),
                date_to=as_of,
                formula="dist_52w_high",
                value=dist
            )
        ))
    
    if features.get("volume_z_20d") is not None:
        vz = features["volume_z_20d"]
        claims.append(RawClaim(
            claim_id=f"cl_{company}_calc_volz",
            company=company,
            claim=f"{company} volume z-score (20d): {vz:+.2f}",
            citation=Citation(
                kind="calc",
                table=f"prices:{company}",
                date_from=(date.fromisoformat(as_of) - timedelta(days=20)).isoformat(),
                date_to=as_of,
                formula="volume_z_20d",
                value=vz
            )
        ))
    
    return claims