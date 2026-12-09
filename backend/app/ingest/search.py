from datetime import date
from typing import Optional, List, Dict, Any

from app.db import search_chunks_fts


def search(query: str, company: Optional[str] = None, as_of: Optional[date] = None,
           k: int = 8, min_trust: int = 1) -> List[Dict[str, Any]]:
    as_of_str = as_of.isoformat() if as_of else None
    return search_chunks_fts(query, company, as_of_str, k, min_trust)