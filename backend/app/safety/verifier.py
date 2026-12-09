import logging
import re
import json
from datetime import date
from typing import Optional
from pydantic import BaseModel

from app.db import get_db_connection, get_doc, get_chunk, insert_claim
from app.safety.claims import RawClaim, Claim, Citation
from app.llm import call_json, LLMUnavailable
from app.forecast.features import compute_price_features

logger = logging.getLogger(__name__)

class EntailmentResult(BaseModel):
    supported: bool
    reason: str = ""

class BatchEntailmentResult(BaseModel):
    results: list[dict]

def _normalize_quote(quote: str) -> str:
    quote = quote.replace("\u201c", '"').replace("\u201d", '"')
    quote = quote.replace("\u2018", "'").replace("\u2019", "'")
    quote = quote.replace("\u2013", "-").replace("\u2014", "-")
    return quote

def _locate_quote(quote: str, full_text: str, chunk_start: int, chunk_end: int) -> Optional[tuple[int, int]]:
    norm_quote = _normalize_quote(quote)
    norm_full = _normalize_quote(full_text)

    words = norm_quote.split()
    if len(words) < 4:
        return None

    pattern_parts = [re.escape(w) for w in words]
    pattern = r"\s+".join(pattern_parts)

    matches = list(re.finditer(pattern, norm_full, re.IGNORECASE))
    for m in matches:
        if m.start() < chunk_end and m.end() > chunk_start:
            return (m.start(), m.end())

    return None

def _extract_numbers(text: str) -> list[float]:
    numbers = []
    for match in re.finditer(r"(\d+(?:[.,]\d+)?)\s*%?", text):
        num_str = match.group(1).replace(",", "")
        try:
            numbers.append(float(num_str))
        except ValueError:
            pass
    return numbers

def _numbers_match(claim_numbers: list[float], quote_numbers: list[float]) -> bool:
    if not claim_numbers:
        return True

    for cn in claim_numbers:
        matched = False
        for qn in quote_numbers:
            if abs(cn - qn) <= max(1e-6 * abs(qn), 1e-9):
                matched = True
                break
        if not matched:
            return False
    return True

def _verify_chunk_allowed(chunk_id: str, company: str, as_of: str) -> tuple[bool, Optional[str]]:
    conn = get_db_connection()
    try:
        row = conn.execute("""
            SELECT c.status, c.published_at, c.company, d.status as doc_status
            FROM chunks c
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE c.chunk_id = ?
        """, (chunk_id,)).fetchone()

        if not row:
            return False, "chunk_missing_or_blocked"

        if row["status"] != "clean" or row["doc_status"] != "clean":
            return False, "chunk_missing_or_blocked"

        if row["published_at"] and row["published_at"] > as_of:
            return False, "future_dated_chunk"

        if row["company"] and row["company"] != company:
            pass

        return True, None
    finally:
        conn.close()

def _verify_quote(claim: RawClaim, doc: dict, chunk: dict) -> tuple[bool, Optional[str], Optional[tuple[int, int]]]:
    quote = claim.quote
    if not quote or len(quote.split()) < 4:
        return False, "quote_too_short", None

    match = _locate_quote(quote, doc["full_text"], chunk["start_char"], chunk["end_char"])
    if not match:
        return False, "quote_not_found", None

    return True, None, match

def _verify_numbers(claim_text: str, quote: str) -> tuple[bool, Optional[str]]:
    claim_nums = _extract_numbers(claim_text)
    quote_nums = _extract_numbers(quote)

    if not _numbers_match(claim_nums, quote_nums):
        return False, f"number_mismatch: claim={claim_nums} quote={quote_nums}"

    return True, None

def _verify_entailment(claims: list[RawClaim], quotes: list[str]) -> list[tuple[bool, str]]:
    if not claims:
        return []

    system = (
        "Decide if the QUOTE alone fully supports the CLAIM. "
        "No outside knowledge. "
        "If the claim adds a trend, cause, comparison or conclusion not in the quote, answer false."
    )

    user_parts = []
    for i, (claim, quote) in enumerate(zip(claims, quotes)):
        user_parts.append(f"PAIR {i}:\nCLAIM: {claim.claim}\nQUOTE: {quote}\n")

    user = "\n".join(user_parts) + "\nReturn JSON: {\"results\": [{\"idx\": 0, \"supported\": true, \"reason\": \"...\"}, ...]}"

    try:
        result = call_json(system, user, BatchEntailmentResult, tier="fast", bulk=False, temperature=0.0)
        results = []
        for r in result.results:
            results.append((r["supported"], r["reason"]))
        return results
    except LLMUnavailable:
        logger.error("LLM unavailable for entailment check")
        return [(False, "entailment_unavailable") for _ in claims]
    except Exception as e:
        logger.error(f"Entailment check error: {e}")
        return [(False, f"entailment_error: {e}") for _ in claims]

def _verify_calc_claim(claim: RawClaim) -> tuple[bool, Optional[str]]:
    if claim.citation.kind != "calc":
        return True, None

    try:
        table = claim.citation.table
        date_from = claim.citation.date_from
        date_to = claim.citation.date_to
        formula = claim.citation.formula
        expected = claim.citation.value

        features = compute_price_features(table.replace("prices:", ""), date_from, date_to)

        if formula == "20d_return":
            actual = features.get("ret_20d")
        elif formula == "20d_vs_nifty":
            actual = features.get("ret_20d_vs_nifty")
        else:
            return False, f"unknown_formula: {formula}"

        if actual is None:
            return False, "calc_unavailable"

        if abs(actual - expected) > 1e-6 * max(abs(expected), 1):
            return False, f"calc_mismatch: expected={expected} actual={actual}"

        return True, None
    except Exception as e:
        logger.error(f"Calc claim verification error: {e}")
        return False, f"calc_error: {e}"

def verify_claims(raw_claims: list[RawClaim], as_of: str, run_id: str) -> tuple[list[Claim], list[Claim]]:
    passed = []
    rejected = []

    doc_claims = [c for c in raw_claims if c.citation.kind == "doc"]
    calc_claims = [c for c in raw_claims if c.citation.kind == "calc"]

    doc_results = []
    for claim in doc_claims:
        chunk = get_chunk(claim.chunk_id)
        if not chunk:
            doc_results.append((claim, False, "chunk_missing_or_blocked", None, None))
            continue

        doc = get_doc(chunk["doc_id"])
        if not doc:
            doc_results.append((claim, False, "chunk_missing_or_blocked", None, None))
            continue

        allowed, reason = _verify_chunk_allowed(claim.chunk_id, claim.company, as_of)
        if not allowed:
            doc_results.append((claim, False, reason, None, None))
            continue

        quote_ok, quote_reason, match_span = _verify_quote(claim, doc, chunk)
        if not quote_ok:
            doc_results.append((claim, False, quote_reason, None, None))
            continue

        num_ok, num_reason = _verify_numbers(claim.claim, claim.quote)
        if not num_ok:
            doc_results.append((claim, False, num_reason, None, None))
            continue

        doc_results.append((claim, True, None, match_span, doc["trust"]))

    quotes = [claim.quote for claim, ok, reason, _, _ in doc_results if ok]
    claims_for_entailment = [claim for claim, ok, reason, _, _ in doc_results if ok]
    entailment_results = _verify_entailment(claims_for_entailment, quotes)

    for i, (claim, ok, reason, match_span, trust) in enumerate(doc_results):
        if not ok:
            rejected.append(Claim(
                claim_id=claim.claim_id or f"cl_{claim.company}_{i}",
                company=claim.company,
                text=claim.claim,
                citation=Citation(kind="doc", doc_id=claim.citation.doc_id, chunk_id=claim.chunk_id,
                                 start=match_span[0] if match_span else None, end=match_span[1] if match_span else None,
                                 quote=claim.quote),
                trust=trust or 1,
                status="rejected",
                reject_reason=reason
            ))
            continue

        ent_supported, ent_reason = entailment_results[i] if i < len(entailment_results) else (False, "entailment_unavailable")
        if not ent_supported:
            rejected.append(Claim(
                claim_id=claim.claim_id or f"cl_{claim.company}_{i}",
                company=claim.company,
                text=claim.claim,
                citation=Citation(kind="doc", doc_id=claim.citation.doc_id, chunk_id=claim.chunk_id,
                                 start=match_span[0], end=match_span[1], quote=claim.quote),
                trust=trust,
                status="rejected",
                reject_reason=ent_reason
            ))
            continue

        passed.append(Claim(
            claim_id=claim.claim_id or f"cl_{claim.company}_{i}",
            company=claim.company,
            text=claim.claim,
            citation=Citation(kind="doc", doc_id=claim.citation.doc_id, chunk_id=claim.chunk_id,
                             start=match_span[0], end=match_span[1], quote=claim.quote),
            trust=trust,
            status="passed",
            reject_reason=None
        ))

    for i, claim in enumerate(calc_claims):
        calc_ok, calc_reason = _verify_calc_claim(claim)
        if not calc_ok:
            rejected.append(Claim(
                claim_id=claim.claim_id or f"cl_{claim.company}_calc_{i}",
                company=claim.company,
                text=claim.claim,
                citation=claim.citation,
                trust=2,
                status="rejected",
                reject_reason=calc_reason
            ))
        else:
            passed.append(Claim(
                claim_id=claim.claim_id or f"cl_{claim.company}_calc_{i}",
                company=claim.company,
                text=claim.claim,
                citation=claim.citation,
                trust=2,
                status="passed",
                reject_reason=None
            ))

    for claim in passed + rejected:
        insert_claim(claim.model_dump())

    pass_rate = len(passed) / len(raw_claims) if raw_claims else 0
    if pass_rate < 0.4:
        logger.warning(f"Low claim pass rate for {run_id}: {pass_rate:.1%} ({len(passed)}/{len(raw_claims)})")

    return passed, rejected