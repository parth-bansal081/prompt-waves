from datetime import date
from typing import Optional, List, Dict, Any

from app.db import search_chunks_fts


def search(query: str, company: Optional[str] = None, as_of: Optional[date] = None,
           k: int = 8, min_trust: int = 1, demo: bool = False) -> List[Dict[str, Any]]:
    """
    Search for chunks matching the query.
    
    Args:
        query: Search query string
        company: Optional company filter
        as_of: Optional date filter
        k: Number of results to return
        min_trust: Minimum trust level
        demo: If True, include fixture documents in results
    """
    # Handle string as_of
    as_of_str = None
    if as_of:
        if isinstance(as_of, str):
            as_of_str = as_of
        else:
            as_of_str = as_of.isoformat()
    
    from app.db import search_chunks_fts
    return search_chunks_fts(query, company, as_of_str, k, min_trust, demo)