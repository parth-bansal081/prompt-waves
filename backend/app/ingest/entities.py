import json
import re
from pathlib import Path
from typing import List, Dict, Any

from app.config import DATA_DIR, load_companies_json as config_load_companies_json


COMPANIES_JSON_PATH = DATA_DIR / "companies.json"


def load_companies() -> List[Dict[str, Any]]:
    return config_load_companies_json()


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