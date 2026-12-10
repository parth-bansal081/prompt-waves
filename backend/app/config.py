from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
import os
import json
from pathlib import Path


BASE_DIR = Path(__file__).parent.parent
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = PROJECT_ROOT / "data"


def load_companies_json() -> list:
    """Load companies from the single source of truth: data/companies.json"""
    path = DATA_DIR / "companies.json"
    if not path.exists():
        raise FileNotFoundError(f"Companies file not found at {path}")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_universe_tickers() -> list:
    """Get tickers from companies.json (without .NS/.BO suffixes, then add .NS)"""
    companies = load_companies_json()
    tickers = []
    for c in companies:
        ticker = c.get("ticker", "").replace(".NS", "").replace(".BO", "")
        if ticker:
            tickers.append(f"{ticker}.NS")
    return tickers


def check_single_companies_json():
    """Verify only one companies.json exists in the codebase."""
    found = list(PROJECT_ROOT.rglob("companies.json"))
    if len(found) > 1:
        raise RuntimeError(f"Multiple companies.json files found: {[str(p) for p in found]}. Only data/companies.json should exist.")


class Settings(BaseSettings):
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL_FAST: str = "gemini-2.5-flash"
    GEMINI_MODEL_PRO: str = "gemini-2.5-pro"
    LOCAL_LLM_BASE_URL: str = "http://localhost:11434/v1"
    LOCAL_LLM_MODEL: str = ""
    LOCAL_LLM_ENABLED: bool = True
    LLM_PRIMARY: str = "gemini"
    LLM_CACHE_DIR: str = str(BASE_DIR / "data" / "cache")
    DB_PATH: str = str(BASE_DIR / "data" / "snapshot.db")
    PRICE_DATA_MODE: str = "auto"
    ALLOWED_ORIGINS: str = "http://localhost:3000"
    GEMINI_RPM: int = 10

    # Phase 4: Portfolio & Risk constants
    MAX_POSITION: float = 0.10
    MAX_SECTOR: float = 0.30
    MIN_CASH: float = 0.10
    MAX_DRAWDOWN_LIMIT: float = 0.12
    NOTIONAL_PORTFOLIO_VALUE: float = 1000000.0  # ₹10,00,000

    class Config:
        env_file = str(PROJECT_ROOT / ".env")
        env_file_encoding = "utf-8"
        extra = "ignore"


settings = Settings()

# Verify single source of truth at import time
check_single_companies_json()

NEWS_FEEDS = {
    "google_news": "https://news.google.com/rss/search?q={name}+stock&hl=en-IN&gl=IN&ceid=IN:en",
    "economic_times": "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms",
    "moneycontrol": "https://www.moneycontrol.com/rss/latestnews.xml",
    "livemint": "https://www.livemint.com/rss/markets",
    "business_standard": "https://www.business-standard.com/rss/markets-106.rss",
}

UNIVERSE_TICKERS = get_universe_tickers()

TRAINING_UNIVERSE_TICKERS = [
    "ASIANPAINT.NS", "AXISBANK.NS", "BAJAJFINSV.NS", "BPCL.NS", "BRITANNIA.NS",
    "CIPLA.NS", "COALINDIA.NS", "DIVISLAB.NS", "DRREDDY.NS", "EICHERMOT.NS",
    "GRASIM.NS", "HCLTECH.NS", "HDFCLIFE.NS", "HEROMOTOCO.NS", "INDUSINDBK.NS",
    "JSWSTEEL.NS", "KOTAKBANK.NS", "M&M.NS", "NESTLEIND.NS", "NTPC.NS",
    "ONGC.NS", "POWERGRID.NS", "SBILIFE.NS", "SHREECEM.NS", "TATACONSUM.NS",
    "TATAMOTORS.NS", "TATASTEEL.NS", "TECHM.NS", "TITAN.NS", "ULTRACEMCO.NS",
    "UPL.NS", "WIPRO.NS",
]

INDEX_TICKERS = ["^NSEI", "^NSEBANK", "^INDIAVIX"]

ALL_PRICE_TICKERS = UNIVERSE_TICKERS + TRAINING_UNIVERSE_TICKERS + INDEX_TICKERS

# Phase 4: Sector mapping for shock sensitivity
SECTOR_MAP = {
    "RELIANCE.NS": "Energy/Conglomerate",
    "TCS.NS": "IT Services",
    "HDFCBANK.NS": "Banking",
    "ICICIBANK.NS": "Banking",
    "SBIN.NS": "Banking",
    "BAJFINANCE.NS": "NBFC",
    "ITC.NS": "FMCG/Conglomerate",
    "LT.NS": "Engineering/Construction",
    "SUNPHARMA.NS": "Pharmaceuticals",
    "MARUTI.NS": "Automobile",
    "BHARTIARTL.NS": "Telecom",
}

# Macro event -> affected sectors with sensitivity
MACRO_SECTOR_SENSITIVITY = {
    "rate_hike": {
        "Banking": "negative",
        "NBFC": "negative",
        "Real Estate": "negative",
        "Automobile": "negative",
    },
    "rate_cut": {
        "Banking": "positive",
        "NBFC": "positive",
        "Real Estate": "positive",
        "Automobile": "positive",
    },
    "inflation": {
        "FMCG": "negative",
        "Energy/Conglomerate": "positive",
        "Banking": "negative",
    },
    "regulatory": {
        "Banking": "negative",
        "NBFC": "negative",
        "Energy/Conglomerate": "negative",
    },
}

# Stress test scenarios
STRESS_SCENARIOS = {
    "market_minus_10pct": {"type": "market", "shock": -0.10},
    "sector_shock_minus_15pct": {"type": "sector", "shock": -0.15},
    "rate_hike": {"type": "rate_hike", "bank_nbfc_shock": -0.06, "other_shock": -0.02},
    "volatility_spike": {"type": "volatility", "vix_shock": 0.50, "equity_shock": -0.05},
}