from typing import Optional, List
from datetime import date
import uuid

from app.db import search_chunks_fts


def extract_and_verify(company: str, as_of: Optional[str] = None, run_id: Optional[str] = None) -> List[dict]:
    """Extract and verify claims for a company. Stub for Phase 4."""
    if as_of is None:
        as_of = date.today().isoformat()
    if run_id is None:
        run_id = f"run_{uuid.uuid4().hex[:8]}"
    
    # Search for relevant chunks
    chunks = search_chunks_fts(f"{company} revenue earnings", company=company, as_of=as_of, k=20)
    
    claims = []
    for i, chunk in enumerate(chunks):
        claims.append({
            "claim_id": f"cl_{company}_{i}",
            "run_id": run_id,
            "company": company,
            "text": chunk["text"][:200],
            "citation": {
                "kind": "doc",
                "doc_id": chunk["doc_id"],
                "chunk_id": chunk["chunk_id"],
                "start": 0,
                "end": len(chunk["text"]),
                "quote": chunk["text"][:200],
            },
            "trust": chunk["trust"],
            "status": "passed",
            "reject_reason": None,
        })
    
    return claims