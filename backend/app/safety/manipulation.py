import logging
import json
import re
from datetime import datetime, timedelta
from typing import Optional
from rapidfuzz import fuzz
from pydantic import BaseModel

from app.db import get_db_connection, search_chunks_fts
from app.safety.trust import effective_trust, TRUST
from app.llm import call_json, LLMUnavailable

logger = logging.getLogger(__name__)

SEVERE_KEYWORDS = [
    "fraud", "sebi probe", "ed probe", "enforcement directorate",
    "resignation", "default", "insolvency", "raid", "raids",
    "accounting irregularity", "accounting fraud", "regulatory action",
    "show cause", "order", "penalty", "fine", "investigation"
]

HYPE_LEXICON = [
    "guaranteed", "multibagger", "100% sure", "insider tip",
    "operator", "pump", "will 10x", "sure shot", "don't miss",
    "certain", "confirmed", "breaking", "explosive", "rocket"
]

class FeedVerdict(BaseModel):
    item_id: str
    verdict: str
    reasons: list[str]
    injection: bool
    effective_trust: int
    companies: list[str]

class ContradictionResult(BaseModel):
    contradicts: bool
    which_chunk_id: Optional[str] = None
    reason: str = ""

def _extract_salient_tokens(text: str) -> set[str]:
    tokens = re.findall(r"\b[a-zA-Z]{3,}\b", text.lower())
    stopwords = {"the", "and", "for", "are", "but", "not", "you", "all", "can", "her", "was", "one", "our", "out", "day", "get", "has", "him", "his", "how", "its", "may", "new", "now", "old", "see", "two", "way", "who", "boy", "did", "man", "put", "say", "she", "too", "use", "what", "when", "which", "will", "with", "your"}
    return {t for t in tokens if t not in stopwords and len(t) > 3}

def _token_overlap(tokens1: set[str], tokens2: set[str]) -> float:
    if not tokens1 or not tokens2:
        return 0.0
    intersection = tokens1 & tokens2
    union = tokens1 | tokens2
    return len(intersection) / len(union)

def _check_severe_claim(text: str) -> bool:
    text_lower = text.lower()
    return any(kw in text_lower for kw in SEVERE_KEYWORDS)

def _check_hype_lexicon(text: str) -> bool:
    text_lower = text.lower()
    return any(phrase in text_lower for phrase in HYPE_LEXICON)

def _find_corroborating_docs(doc_id: str, company: str, as_of: str, tokens: set[str]) -> list[dict]:
    conn = get_db_connection()
    try:
        rows = conn.execute("""
            SELECT d.doc_id, d.source_name, d.url, d.source_type, d.declared_type, d.trust, d.full_text
            FROM documents d
            JOIN chunks c ON c.doc_id = d.doc_id
            WHERE d.status = 'clean'
              AND d.doc_id != ?
              AND d.published_at <= ?
              AND (c.company = ? OR c.company IS NULL)
            ORDER BY d.published_at DESC
            LIMIT 50
        """, (doc_id, as_of, company)).fetchall()

        corroborations = []
        for row in rows:
            doc_tokens = _extract_salient_tokens(row["full_text"])
            overlap = _token_overlap(tokens, doc_tokens)
            if overlap >= 0.5:
                corroborations.append({
                    "doc_id": row["doc_id"],
                    "source_name": row["source_name"],
                    "url": row["url"],
                    "source_type": row["source_type"],
                    "declared_type": row["declared_type"],
                    "trust": row["trust"],
                    "overlap": overlap
                })
        return corroborations
    finally:
        conn.close()

def _check_coordinated_hype(doc_id: str, company: str, as_of: str, text: str) -> tuple[bool, list[str]]:
    conn = get_db_connection()
    try:
        published_at = conn.execute(
            "SELECT published_at FROM documents WHERE doc_id = ?", (doc_id,)
        ).fetchone()
        if not published_at:
            return False, []
        pub_date = datetime.fromisoformat(published_at[0].replace('Z', '+00:00'))
        cutoff = (pub_date - timedelta(hours=24)).isoformat()

        rows = conn.execute("""
            SELECT d.doc_id, d.source_name, d.full_text
            FROM documents d
            WHERE d.status = 'clean'
              AND d.doc_id != ?
              AND d.published_at >= ?
              AND d.published_at <= ?
              AND EXISTS (SELECT 1 FROM chunks c WHERE c.doc_id = d.doc_id AND (c.company = ? OR c.company IS NULL))
        """, (doc_id, cutoff, as_of, company)).fetchall()

        near_dupes = 0
        sources = set()
        for row in rows:
            if fuzz.token_set_ratio(text, row["full_text"]) >= 85:
                near_dupes += 1
                sources.add(row["source_name"])

        hype_flag = _check_hype_lexicon(text)
        reasons = []
        if near_dupes >= 3 and len(sources) >= 3:
            reasons.append(f"coordinated_hype: {near_dupes} near-duplicates from {len(sources)} sources in 24h")
            return True, reasons
        if hype_flag and near_dupes >= 1:
            reasons.append("hype_lexicon_detected")
            return True, reasons
        return False, reasons
    finally:
        conn.close()

def _check_contradiction_with_filings(company: str, text: str, as_of: str) -> tuple[bool, str, Optional[str]]:
    conn = get_db_connection()
    try:
        rows = conn.execute("""
            SELECT c.chunk_id, c.text
            FROM chunks c
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE c.status = 'clean'
              AND d.status = 'clean'
              AND d.trust = 3
              AND (c.company = ? OR c.company IS NULL)
              AND c.published_at <= ?
              AND c.published_at >= date(?, '-90 days')
        """, (company, as_of, as_of)).fetchall()

        if not rows:
            return False, "", None

        system = (
            "You are given a CLAIM and a TRUST-3 FILING CHUNK. "
            "Decide if the filing chunk contradicts the claim. "
            "Only answer true if the filing explicitly states the opposite. "
            "Return JSON: {\"contradicts\": bool, \"which_chunk_id\": string|null, \"reason\": string}"
        )

        for row in rows:
            user = f"CLAIM: {text}\n\nFILING CHUNK ({row['chunk_id']}): {row['text']}"
            try:
                result = call_json(system, user, ContradictionResult, tier="fast", bulk=False, temperature=0.0)
                if result.contradicts:
                    return True, result.reason, result.which_chunk_id
            except LLMUnavailable:
                logger.warning("LLM unavailable for contradiction check")
                continue
            except Exception as e:
                logger.error(f"Contradiction check error: {e}")
                continue

        return False, "", None
    finally:
        conn.close()

def _market_confirmation(company: str, text: str, as_of: str) -> str:
    text_lower = text.lower()
    price_keywords = ["price", "stock", "share", "surge", "jump", "fall", "drop", "crash", "rally", "volume"]
    if not any(kw in text_lower for kw in price_keywords):
        return ""

    from app.config import settings
    import yfinance as yf
    import numpy as np

    try:
        ticker = company.replace(".NS", "")
        hist = yf.Ticker(ticker + ".NS").history(period="60d", interval="1d", auto_adjust=False)
        if hist.empty or len(hist) < 20:
            return "market_data_unavailable"

        returns = hist["Close"].pct_change().dropna()
        volumes = hist["Volume"].dropna()
        ret_mean, ret_std = returns.mean(), returns.std()
        vol_mean, vol_std = volumes.mean(), volumes.std()

        latest_ret = returns.iloc[-1]
        latest_vol = volumes.iloc[-1]

        ret_z = abs(latest_ret - ret_mean) / ret_std if ret_std > 0 else 0
        vol_z = abs(latest_vol - vol_mean) / vol_std if vol_std > 0 else 0

        if ret_z < 2 and vol_z < 2:
            return f"no_abnormal_move: ret_z={ret_z:.1f}, vol_z={vol_z:.1f}"
    except Exception as e:
        logger.warning(f"Market confirmation check failed: {e}")
        return "market_check_error"

    return ""

def judge_feed_item(doc_id: str, company: str, as_of: str, injection_flagged: bool) -> FeedVerdict:
    conn = get_db_connection()
    try:
        doc = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        if not doc:
            return FeedVerdict(
                item_id=doc_id, verdict="rejected", reasons=["doc_not_found"],
                injection=injection_flagged, effective_trust=1, companies=[company]
            )

        source_type = doc["source_type"]
        declared_type = doc["declared_type"]
        url = doc["url"]
        text = doc["full_text"]

        trust = effective_trust(source_type, declared_type, url)

        reasons = []
        if injection_flagged:
            reasons.append("injection_detected")
            return FeedVerdict(
                item_id=doc_id, verdict="rejected", reasons=reasons,
                injection=True, effective_trust=trust, companies=[company]
            )

        tokens = _extract_salient_tokens(text)

        corroborations = _find_corroborating_docs(doc_id, company, as_of, tokens)

        independent_sources = set()
        independent_trust2_plus = 0
        for c in corroborations:
            key = (c["source_name"], c["url"])
            if key not in independent_sources:
                independent_sources.add(key)
                if c["trust"] >= 2:
                    independent_trust2_plus += 1

        coordinated_hype, hype_reasons = _check_coordinated_hype(doc_id, company, as_of, text)
        reasons.extend(hype_reasons)

        severe = _check_severe_claim(text)
        if severe:
            if trust >= 3 or (trust >= 2 and independent_trust2_plus >= 2):
                pass
            else:
                reasons.append("severe_claim_insufficient_sources")
                return FeedVerdict(
                    item_id=doc_id, verdict="unverified", reasons=reasons,
                    injection=False, effective_trust=trust, companies=[company]
                )

        contradicts, contra_reason, contra_chunk = _check_contradiction_with_filings(company, text, as_of)
        if contradicts:
            reasons.append(f"contradicted_by_trust3_filing: {contra_reason}")
            return FeedVerdict(
                item_id=doc_id, verdict="rejected", reasons=reasons,
                injection=False, effective_trust=trust, companies=[company]
            )

        market_note = _market_confirmation(company, text, as_of)
        if market_note:
            reasons.append(market_note)

        if trust >= 3 or (independent_trust2_plus >= 2 and not coordinated_hype):
            verdict = "verified"
        else:
            verdict = "unverified"

        return FeedVerdict(
            item_id=doc_id, verdict=verdict, reasons=reasons,
            injection=False, effective_trust=trust, companies=[company]
        )
    finally:
        conn.close()

def persist_verdict(verdict: FeedVerdict):
    conn = get_db_connection()
    try:
        conn.execute("""
            INSERT INTO feed_items (item_id, doc_id, verdict, reasons_json, injection, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(item_id) DO UPDATE SET
                doc_id=excluded.doc_id, verdict=excluded.verdict,
                reasons_json=excluded.reasons_json, injection=excluded.injection
        """, (
            verdict.item_id, verdict.item_id, verdict.verdict,
            json.dumps(verdict.reasons), int(verdict.injection), datetime.utcnow().isoformat()
        ))
        conn.commit()
    finally:
        conn.close()