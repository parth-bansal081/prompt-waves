from typing import Optional, List
from datetime import date
import uuid

from app.safety.claims import extract_claims, compute_calc_claims
from app.safety.verifier import verify_claims, Claim
from app.db import search_chunks_fts
from app.schemas import RawClaim


def extract_and_verify(company: str, as_of: Optional[str] = None, run_id: Optional[str] = None) -> List[Claim]:
    """
    Extract and verify claims for a company.
    
    Returns list of Claims (both passed and rejected with reject_reason).
    """
    if as_of is None:
        as_of = date.today().isoformat()
    if run_id is None:
        run_id = f"run_{uuid.uuid4().hex[:8]}"
    
    # Extract raw claims from chunks
    raw_claims = extract_claims(company, as_of)
    
    # Generate calc claims
    calc_claims = compute_calc_claims(company, as_of)
    raw_claims.extend(calc_claims)
    
    # Convert to Claim objects
    claim_objects = []
    for i, rc in enumerate(raw_claims):
        claim_objects.append(Claim(
            claim_id=f"cl_{company}_{i}",
            company=company,
            text=rc.claim,
            citation={
                "kind": "doc",
                "doc_id": rc.chunk_id.split("#")[0],
                "chunk_id": rc.chunk_id,
                "start": 0,
                "end": len(rc.quote),
                "quote": rc.quote,
            },
            trust=2,  # Default trust for extracted claims
            status="passed",
        ))
    
    # Verify claims
    passed, rejected = verify_claims(claim_objects, as_of)
    
    return passed + rejected


def extract_raw_claims_only(company: str, as_of: Optional[str] = None) -> List[RawClaim]:
    """Extract only raw claims without verification (for testing)."""
    if as_of is None:
        as_of = date.today().isoformat()
    return extract_claims(company, as_of)