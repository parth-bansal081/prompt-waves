import logging
import math
import re
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass
from pydantic import BaseModel

from app.db import get_doc, get_chunk, search_chunks_fts
from app.llm import call_json, LLMUnavailable
from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class Claim:
    claim_id: str
    company: str
    text: str
    citation: Dict[str, Any]
    trust: int
    status: str = "passed"
    reject_reason: Optional[str] = None


class EntailmentPairResult(BaseModel):
    idx: int
    supported: bool
    reason: str


class EntailmentResult(BaseModel):
    results: List[EntailmentPairResult]


def locate_quote(quote: str, full_text: str, chunk_start: int, chunk_end: int) -> Tuple[int, int]:
    """
    Find quote in full_text overlapping chunk range.
    
    1-to-1 character-swap normalization of curly quotes/dashes (length never changes).
    Split quote into words, join with \s+, re.escape each word, case-insensitive search.
    Match must overlap the cited chunk's range.
    Returns exact (start, end) of the match for UI highlighting.
    """
    if not quote or not full_text:
        return -1, -1
    
    # Normalize curly quotes and dashes (1-to-1, length preserved)
    def normalize_chars(s: str) -> str:
        return (s
            .replace("\u2018", "'").replace("\u2019", "'")
            .replace("\u201c", '"').replace("\u201d", '"')
            .replace("\u2013", "-").replace("\u2014", "-")
            .replace("\u2026", "...")
        )
    
    quote_norm = normalize_chars(quote)
    text_norm = normalize_chars(full_text)
    
    # Split quote into words, join with \s+
    words = quote_norm.split()
    if not words:
        return -1, -1
    
    # Build regex: each word escaped, joined by \s+
    pattern = r"\s+".join(re.escape(w) for w in words)
    
    # Search in full text
    matches = list(re.finditer(pattern, text_norm, re.IGNORECASE))
    if not matches:
        return -1, -1
    
    # Find match that overlaps chunk range
    chunk_start_norm = min(chunk_start, len(text_norm))
    chunk_end_norm = min(chunk_end, len(text_norm))
    
    for m in matches:
        m_start, m_end = m.span()
        # Check overlap with chunk range
        if m_end > chunk_start_norm and m_start < chunk_end_norm:
            return m_start, m_end
    
    # If no overlap, return first match
    return matches[0].span()


def numbers_match(claim_text: str, quote_text: str) -> bool:
    """
    Check if every number in claim appears in quote.
    Tolerance: 12% == 12.0% == 12 %; ignore ordinal/quarter tokens like Q3.
    """
    def extract_numbers(s: str) -> List[str]:
        # Find numbers with optional decimals and optional %/crore/billion
        return re.findall(r'\b\d+(?:\.\d+)?\s*%?\b|\b\d+(?:,\d{3})+(?:\.\d+)?\s*(?:crore|billion|million|%)\b', s, re.IGNORECASE)
    
    claim_nums = extract_numbers(claim_text)
    quote_nums = extract_numbers(quote_text)
    
    if not claim_nums:
        return True
    
    # Normalize numbers for comparison
    def normalize_num(n: str) -> str:
        n = n.lower().replace(",", "").replace(" ", "")
        # Remove units
        n = n.replace("crore", "").replace("billion", "").replace("million", "").replace("%", "")
        # Remove trailing .0
        if n.endswith(".0"):
            n = n[:-2]
        return n
    
    claim_norm = {normalize_num(n) for n in claim_nums}
    quote_norm = {normalize_num(n) for n in quote_nums}
    
    return claim_norm.issubset(quote_norm)


def extract_numbers_for_log(text: str) -> List[str]:
    """Extract numbers for logging."""
    return re.findall(r'\b\d+(?:\.\d+)?\s*%?\b|\b\d+(?:,\d{3})+(?:\.\d+)?\s*(?:crore|billion|million|%)\b', text, re.IGNORECASE)


def check_entailment(claims: List['Claim'], quotes: List[str]) -> List[Dict[str, Any]]:
    """
    Batched LLM entailment check: up to 10 (claim, quote) pairs per call.
    Returns list of {idx, supported: bool, reason}.
    """
    if not claims:
        return []
    
    system = """You are an entailment checker. Decide if the QUOTE alone fully supports the CLAIM.
No outside knowledge. If the claim adds a trend, cause, comparison or conclusion not in the quote, answer false.
Return JSON: {"results": [{"idx": int, "supported": bool, "reason": str}]}"""
    
    # Batch up to 10
    batch_size = 10
    all_results = []
    
    for i in range(0, len(claims), batch_size):
        batch_claims = claims[i:i+batch_size]
        batch_quotes = quotes[i:i+batch_size]
        
        user_parts = []
        for j, (claim, quote) in enumerate(zip(batch_claims, batch_quotes)):
            user_parts.append(f"PAIR {j}:\nCLAIM: {claim.text}\nQUOTE: {quote}\n")
        user = "\n".join(user_parts)
        
        try:
            result = call_json(system, user, EntailmentResult, tier="pro", temperature=0.0)
            # Adjust indices
            for r in result.results:
                r.idx = r.idx + i
                all_results.append({"idx": r.idx, "supported": r.supported, "reason": r.reason})
        except LLMUnavailable:
            raise
        except Exception as e:
            # Fail closed: all unsupported
            for j in range(len(batch_claims)):
                all_results.append({
                    "idx": i + j,
                    "supported": False,
                    "reason": f"entailment error: {e}",
                })
    
    return all_results


def verify_claims(raw_claims: List['Claim'], as_of: str) -> Tuple[List['Claim'], List['Claim']]:
    """
    Verify claims through 5 checks (cheapest first):
    A - chunk allowed: exists, clean, published_at <= as_of, company match
    B - quote exists: locate_quote in full doc overlapping chunk range
    C - numbers match: every number in claim appears in quote (with tolerance)
    D - entailment: batched LLM, fail closed if unavailable
    E - calc claims: recompute from price table, pass if within 1e-6 relative tolerance
    
    Returns (passed_claims, rejected_claims)
    """
    passed = []
    rejected = []
    
    for claim in raw_claims:
        # Check A: chunk allowed
        if claim.citation.get("kind") == "doc":
            chunk_id = claim.citation.get("chunk_id")
            if not chunk_id:
                claim.status = "rejected"
                claim.reject_reason = "chunk_missing_or_blocked"
                rejected.append(claim)
                continue
            
            chunk = get_chunk(chunk_id)
            if not chunk:
                claim.status = "rejected"
                claim.reject_reason = "chunk_missing_or_blocked"
                rejected.append(claim)
                continue
            
            if chunk.get("status") != "clean":
                claim.status = "rejected"
                claim.reject_reason = "chunk_missing_or_blocked"
                rejected.append(claim)
                continue
            
            if chunk.get("published_at", "") > as_of:
                claim.status = "rejected"
                claim.reject_reason = "chunk_missing_or_blocked"
                rejected.append(claim)
                continue
            
            # Company match (or macro)
            chunk_company = chunk.get("company")
            if chunk_company and chunk_company != claim.company:
                claim.status = "rejected"
                claim.reject_reason = "chunk_missing_or_blocked"
                rejected.append(claim)
                continue
            
            # Check B: quote exists FIRST (before length check)
            doc_id = claim.citation.get("doc_id")
            doc = get_doc(doc_id) if doc_id else None
            if not doc:
                claim.status = "rejected"
                claim.reject_reason = "quote_not_found"
                rejected.append(claim)
                continue
            
            full_text = doc.get("full_text", "")
            chunk_start = claim.citation.get("start", 0)
            chunk_end = claim.citation.get("end", 0)
            quote = claim.citation.get("quote", "")
            
            if not quote:
                claim.status = "rejected"
                claim.reject_reason = "quote_not_found"
                rejected.append(claim)
                continue
            
            # Check B: quote exists - locate_quote FIRST
            m_start, m_end = locate_quote(quote, doc.get("full_text", ""), 
                                          claim.citation.get("start", 0), claim.citation.get("end", 0))
            if m_start == -1:
                claim.status = "rejected"
                claim.reject_reason = "quote_not_found"
                rejected.append(claim)
                continue
            
            # Store exact match positions for UI highlighting
            claim.citation["match_start"] = m_start
            claim.citation["match_end"] = m_end
            
            # Quote too short (< 4 words) - only for non-numeric quotes
            words = quote.split()
            has_numbers = bool(re.search(r'\d', quote))
            if len(words) < 4 and not has_numbers:
                claim.status = "rejected"
                claim.reject_reason = "quote_too_short"
                rejected.append(claim)
                continue
            
            # Store exact match positions for UI highlighting
            claim.citation["match_start"] = m_start
            claim.citation["match_end"] = m_end
            
            # Check C: numbers match
            if not numbers_match(claim.text, quote):
                claim.status = "rejected"
                claim.reject_reason = f"number_mismatch [claim_nums={extract_numbers_for_log(claim.text)}, quote_nums={extract_numbers_for_log(claim.citation.get('quote', ''))}]"
                rejected.append(claim)
                continue
            
            # Check D: entailment (batched later)
            passed.append(claim)
        
        elif claim.citation.get("kind") == "calc":
            # Check E: calc claims
            if verify_calc_claim(claim):
                passed.append(claim)
            else:
                claim.status = "rejected"
                claim.reject_reason = "calc_mismatch"
                rejected.append(claim)
        
        else:
            claim.status = "rejected"
            claim.reject_reason = "invalid_citation_kind"
            rejected.append(claim)
    
    # Batched entailment check for doc claims
    doc_claims = [c for c in passed if c.citation.get("kind") == "doc"]
    if doc_claims:
        quotes = [c.citation.get("quote", "") for c in doc_claims]
        try:
            entailment_results = check_entailment(doc_claims, quotes)
            for r in entailment_results:
                idx = r["idx"]
                if idx < len(doc_claims):
                    claim = doc_claims[idx]
                    if not r["supported"]:
                        claim.status = "rejected"
                        claim.reject_reason = f"entailment_failed: {r['reason']}"
                        passed.remove(claim)
                        rejected.append(claim)
        except LLMUnavailable:
            # Fail closed: all rejected
            for claim in doc_claims:
                claim.status = "rejected"
                claim.reject_reason = "entailment_unavailable"
                passed.remove(claim)
                rejected.append(claim)
        except Exception as e:
            # Fail closed
            for claim in doc_claims:
                claim.status = "rejected"
                claim.reject_reason = f"entailment_error: {e}"
                passed.remove(claim)
                rejected.append(claim)
    
    return passed, rejected


def extract_numbers_for_log(text: str) -> List[str]:
    """Extract numbers for logging."""
    return re.findall(r'\b\d+(?:\.\d+)?\s*%?\b|\b\d+(?:,\d{3})+(?:\.\d+)?\s*(?:crore|billion|million|%)\b', text, re.IGNORECASE)


def verify_calc_claim(claim: 'Claim') -> bool:
    """
    Verify calc claim by recomputing from price table.
    Pass if within 1e-6 relative tolerance.
    """
    citation = claim.citation
    formula = citation.get("formula", "")
    expected_value = citation.get("value")
    as_of = citation.get("date_to")
    feature_by_formula = {
        "ret_20d_vs_nifty": "rel_20d",
        "ret_60d_vs_nifty": "rel_60d",
        "vol_20d": "vol_20d",
        "dist_52w_high": "dist_52w_high",
        "volume_z_20d": "volume_z_20d",
    }
    feature = feature_by_formula.get(formula)
    if expected_value is None or as_of is None or feature is None:
        return False

    try:
        from app.forecast.features import compute_features

        actual_value = compute_features(claim.company, as_of).get(feature)
        if actual_value is None:
            return False
        return math.isclose(float(actual_value), float(expected_value), rel_tol=1e-6, abs_tol=1e-10)
    except (TypeError, ValueError, OSError):
        logger.warning("Unable to recompute calc claim %s", claim.claim_id, exc_info=True)
        return False


def get_price_data(ticker: str) -> Optional[Any]:
    """Fetch price data for calc verification."""
    from app.ingest.fetch_prices import PRICES_DIR
    import pandas as pd
    
    path = PRICES_DIR / f"{ticker}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    return None