import time
import yfinance as yf
import pandas as pd
from pathlib import Path
from datetime import datetime, timedelta

from app.config import ALL_PRICE_TICKERS


PRICES_DIR = Path("backend/data/prices")


def fetch_prices_for_ticker(ticker: str, years: int = 5) -> pd.DataFrame:
    end = datetime.now()
    start = end - timedelta(days=years * 365)

    for attempt in range(3):
        try:
            df = yf.download(ticker, start=start, end=end, progress=False, auto_adjust=True)
            if df is not None and not df.empty:
                df = df.reset_index()
                df.columns = [c.lower().replace(" ", "_") for c in df.columns]
                df["ticker"] = ticker
                df["fetched_at"] = datetime.utcnow().isoformat()
                return df
        except Exception as e:
            print(f"Attempt {attempt + 1} failed for {ticker}: {e}")
            if attempt < 2:
                time.sleep(2 ** attempt)

    return pd.DataFrame()


def save_prices(df: pd.DataFrame, ticker: str):
    if df.empty:
        return
    PRICES_DIR.mkdir(parents=True, exist_ok=True)
    filepath = PRICES_DIR / f"{ticker}.parquet"
    df.to_parquet(filepath, index=False)
    print(f"Saved {len(df)} rows for {ticker} to {filepath}")


def fetch_all_prices():
    PRICES_DIR.mkdir(parents=True, exist_ok=True)
    results = {}
    for ticker in ALL_PRICE_TICKERS:
        print(f"Fetching prices for {ticker}...")
        df = fetch_prices_for_ticker(ticker)
        if not df.empty:
            save_prices(df, ticker)
            results[ticker] = len(df)
        else:
            print(f"No data for {ticker}")
            results[ticker] = 0
        time.sleep(0.5)
    return results


if __name__ == "__main__":
    fetch_all_prices()