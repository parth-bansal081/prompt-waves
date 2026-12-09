import json
import re
from pathlib import Path
from typing import List, Dict, Any

from app.config import UNIVERSE_TICKERS


COMPANIES_JSON_PATH = Path("backend/data/companies.json")


DEFAULT_COMPANIES = [
    {"ticker": "RELIANCE.NS", "name": "Reliance Industries", "aliases": ["Reliance", "RIL"], "sector": "Energy/Conglomerate"},
    {"ticker": "TCS.NS", "name": "Tata Consultancy Services", "aliases": ["TCS", "Tata Consultancy"], "sector": "IT Services"},
    {"ticker": "INFY.NS", "name": "Infosys", "aliases": ["Infosys"], "sector": "IT Services"},
    {"ticker": "HDFCBANK.NS", "name": "HDFC Bank", "aliases": ["HDFC Bank", "HDFC"], "sector": "Banking"},
    {"ticker": "ICICIBANK.NS", "name": "ICICI Bank", "aliases": ["ICICI Bank", "ICICI"], "sector": "Banking"},
    {"ticker": "SBIN.NS", "name": "State Bank of India", "aliases": ["SBI", "State Bank of India"], "sector": "Banking"},
    {"ticker": "BAJFINANCE.NS", "name": "Bajaj Finance", "aliases": ["Bajaj Finance", "Bajaj Fin"], "sector": "NBFC"},
    {"ticker": "ITC.NS", "name": "ITC Limited", "aliases": ["ITC"], "sector": "FMCG/Conglomerate"},
    {"ticker": "HINDUNILVR.NS", "name": "Hindustan Unilever", "aliases": ["HUL", "Hindustan Unilever"], "sector": "FMCG"},
    {"ticker": "LT.NS", "name": "Larsen & Toubro", "aliases": ["L&T", "Larsen Toubro", "Larsen and Toubro"], "sector": "Engineering/Construction"},
    {"ticker": "SUNPHARMA.NS", "name": "Sun Pharmaceutical", "aliases": ["Sun Pharma", "Sun Pharmaceutical"], "sector": "Pharmaceuticals"},
    {"ticker": "MARUTI.NS", "name": "Maruti Suzuki", "aliases": ["Maruti", "Maruti Suzuki"], "sector": "Automobile"},
    {"ticker": "BHARTIARTL.NS", "name": "Bharti Airtel", "aliases": ["Airtel", "Bharti Airtel"], "sector": "Telecom"},
]


def ensure_companies_json():
    if not COMPANIES_JSON_PATH.exists():
        COMPANIES_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(COMPANIES_JSON_PATH, "w") as f:
            json.dump(DEFAULT_COMPANIES, f, indent=2)


def load_companies() -> List[Dict[str, Any]]:
    ensure_companies_json()
    with open(COMPANIES_JSON_PATH) as f:
        return json.load(f)


def get_company_map() -> Dict[str, Dict[str, Any]]:
    companies = load_companies()
    return {c["ticker"]: c for c in companies}


def get_all_terms() -> Dict[str, List[str]]:
    companies = load_companies()
    term_map = {}
    for c in companies:
        terms = [c["ticker"], c["name"]] + c.get("aliases", [])
        term_map[c["ticker"]] = terms
    return term_map


def tag_companies(text: str) -> List[str]:
    if not text:
        return []

    companies = load_companies()
    found = set()
    text_lower = text.lower()

    for c in companies:
        terms = [c["ticker"], c["name"]] + c.get("aliases", [])
        for term in terms:
            pattern = r"\b" + re.escape(term.lower()) + r"\b"
            if re.search(pattern, text_lower):
                found.add(c["ticker"])
                break

    return list(found)