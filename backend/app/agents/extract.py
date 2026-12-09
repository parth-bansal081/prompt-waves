from app.safety.claims import extract_claims, RawClaim
from app.safety.verifier import verify_claims, Claim
from app.db import search_chunks_fts
from app.forecast.features import compute_calc_claims
from typing import Optional
import uuid
from datetime import date

def extract_and_verify(company: str, as_of: Optional[str] = None, run_id: Optional[str] = None) -> list[Claim]:
    if as_of is None:
        as_of = date.today().isoformat()
    if run_id is None:
        run_id = f"run_{uuid.uuid4().hex[:8]}"

    raw_claims = extract_claims(company, as_of)
    calc_claims = compute_calc_claims(company, as_of)

    all_raw = raw_claims + calc_claims
    passed, rejected = verify_claims(all_raw, as_of, run_id)

    return passed + rejected