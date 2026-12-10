from datetime import date
from typing import Optional, List, Dict, Any

from app.db import search_chunks_fts


def search(query: str, company: Optional[str] = None, as_of: Optional[date] = None,
           k: int = 8, min_trust: int = 1) -> List[Dict[str, Any]]:
    # Handle string as_of
    as_of_str = None
    if as_of:
        if isinstance(as_of, str):
            as_of_str = as_of
        else:
            as_of_str = as_of.isoformat()
    return search_chunks_fts(query, company, as_of_str, k, min_trust)