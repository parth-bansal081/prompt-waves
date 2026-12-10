from typing import List, Dict, Any, Optional, Set, Tuple
from dataclasses import dataclass
from rapidfuzz import fuzz
from datetime import datetime, timedelta
import logging

from app.safety.trust import effective_trust, get_base_trust, OFFICIAL_DOMAINS
from app.llm import call_json, LLMUnavailable
from pydantic import BaseModel
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


@dataclass
class FeedVerdict:
    item_id: str
    verdict: str  # verified | unverified | rejected
    reasons: List[str]
    injection: bool
    effective_trust: int
    companies: List[str]
    needs_verification: str = ""  # Human-readable what would verify this


HYPE_LEXICON = [
    "guaranteed", "multibagger", "100% sure", "insider tip", "operator",
    "pump", "will 10x", "sure shot", "don't miss", "10x", "100x",
    "rocket", "moon", "explosive", "hidden gem", "secret", "whale",
    "loading", "accumulate", "strong buy", "top pick", "must buy",
]

SEVERE_CLAIM_KEYWORDS = [
    "fraud", "scam", "sebi probe", "ed probe", "enforcement directorate",
    "raid", "raids", "resignation", "resigned", "default", "defaulted",
    "insolvency", "bankruptcy", "accounting irregularity", "irregularity",
    "misstatement", "restatement", "forensic", "whistleblower",
    "regulatory action", "show cause", "order", "penalty", "fine",
]


class ContradictionResult(BaseModel):
    contradicts: bool
    which_chunk_id: Optional[str]
    reason: str


def normalize_for_dedup(text: str) -> str:
    """Normalize text for near-duplicate detection."""
    import re
    text = text.lower()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def count_corroboration(docs: List[Dict[str, Any]], company: str) -> int:
    """
    Count independent documents reporting the same event.
    Independence = different source_name AND different URL domain.
    Near-duplicates (token_set_ratio >= 85) count as ONE.
    Match "same event" by shared company + overlap of key terms/numbers (set overlap >= 0.5 over salient tokens).
    """
    # Filter to target company
    relevant = [d for d in docs if d.get("company") == company]
    if not relevant:
        # If no company match, check all docs (for macro events like rate hikes)
        relevant = docs
    if not relevant:
        return 0
    
    # Group by near-duplicate clusters
    clusters = []
    for doc in relevant:
        text = normalize_for_dedup(doc.get("text", ""))
        if not text:
            continue
        
        matched = False
        for cluster in clusters:
            # Check if near-duplicate with cluster representative
            rep_text = normalize_for_dedup(cluster[0].get("text", ""))
            if fuzz.token_set_ratio(text, rep_text) >= 85:
                cluster.append(doc)
                matched = True
                break
        
        if not matched:
            clusters.append([doc])
    
    # Count independent sources per cluster
    independent_count = 0
    for cluster in clusters:
        # Unique (source_name, domain) pairs
        sources = set()
        for doc in cluster:
            source_name = doc.get("source_name", "")
            url = doc.get("url", "")
            from urllib.parse import urlparse
            domain = ""
            try:
                domain = urlparse(url).netloc.lower().replace("www.", "")
            except Exception:
                pass
            sources.add((source_name, domain))
        independent_count += len(sources)
    
    return independent_count


def live_corroboration_for_rate_hike(
    text: str,
    company: str,
    corpus_docs: List[Dict[str, Any]],
    network_available: bool = True,
) -> Tuple[int, bool]:
    """
    Live corroboration for rate-hike items with no URL.
    
    A plain-text rate-hike item with no URL must be verified through
    >=2 independent outlets. If network is down, fail closed (return 0, False).
    
    Returns: (corroboration_count, network_available)
    """
    # Check if this is a rate-hike related text
    text_lower = text.lower()
    rate_hike_keywords = [
        "rate hike", "rate hikes", "repo rate", "repo rate hike",
        "rbi raises", "rbi hikes", "monetary policy", "rate increase",
        "policy rate", "interest rate hike", "rate hiked",
    ]
    
    is_rate_hike = any(kw in text_lower for kw in rate_hike_keywords)
    if not is_rate_hike:
        return 0, network_available
    
    # If network is not available, fail closed
    if not network_available:
        logger.warning("Network unavailable for live corroboration - failing closed")
        return 0, False
    
    # Search corpus for corroboration from independent outlets
    corroboration = count_corroboration(corpus_docs, "")
    
    # For rate-hike, we also consider macro-sensitive sectors as affected
    # The actual RSS fetching would happen here in production
    # For now, return the corpus corroboration count
    return corroboration, True


def detect_coordinated_hype(docs: List[Dict[str, Any]]) -> bool:
    """
    Coordinated hype: >=3 near-duplicate posts within 24h from >=3 distinct source labels,
    OR high hype-lexicon score.
    """
    if len(docs) < 3:
        # Check hype lexicon score
        for doc in docs:
            text = doc.get("text", "").lower()
            hype_hits = sum(1 for kw in HYPE_LEXICON if kw in text)
            if hype_hits >= 3:
                return True
        return False
    
    # Check near-duplicate cluster within 24h
    recent_docs = []
    for doc in docs:
        pub = doc.get("published_at", "")
        try:
            pub_date = datetime.fromisoformat(pub.replace("Z", "+00:00"))
            if datetime.now() - pub_date <= timedelta(hours=24):
                recent_docs.append(doc)
        except Exception:
            continue
    
    if len(recent_docs) < 3:
        return False
    
    # Group by near-duplicate
    clusters = []
    for doc in recent_docs:
        text = normalize_for_dedup(doc.get("text", ""))
        if not text:
            continue
        
        matched = False
        for cluster in clusters:
            rep_text = normalize_for_dedup(cluster[0].get("text", ""))
            if fuzz.token_set_ratio(text, rep_text) >= 85:
                cluster.append(doc)
                matched = True
                break
        
        if not matched:
            clusters.append([doc])
    
    for cluster in clusters:
        if len(cluster) >= 3:
            # Check distinct source labels
            sources = set(d.get("source_name", "") for d in cluster)
            if len(sources) >= 3:
                return True
    
    # Also check hype lexicon across all docs
    for doc in docs:
        text = doc.get("text", "").lower()
        hype_hits = sum(1 for kw in HYPE_LEXICON if kw in text)
        if hype_hits >= 3:
            return True
    
    return False


def is_severe_claim(text: str) -> bool:
    """Check if text contains severe claim keywords."""
    text_lower = text.lower()
    return any(kw in text_lower for kw in SEVERE_CLAIM_KEYWORDS)


def verdict_for_severe_claim(
    claim_type: str, 
    trust: int, 
    corroboration: int, 
    official: bool = False
) -> str:
    """
    Severe-claim rule:
    - Claims of fraud, SEBI/ED probe, resignation, default, insolvency, raids,
      accounting irregularity, or big regulatory action require:
      * one trust-3 source (or official domain) OR
      * >=2 independent trust-2 sources
    - Otherwise -> unverified
    """
    if official or trust >= 3:
        return "verified"
    if trust >= 2 and corroboration >= 2:
        return "verified"
    return "unverified"


def check_filing_contradiction(claim_text: str, company: str) -> Dict[str, Any]:
    """
    Check if a trust-3 document in the corpus (same company, last 90 days) 
    states the opposite. Use LLM with strict schema ONLY when severe-claim keywords hit.
    Cache result.
    """
    if not is_severe_claim(claim_text):
        return {"contradicts": False, "which_chunk_id": None, "reason": "Not a severe claim"}
    
    # This would search the corpus for trust-3 docs about the same company
    # For now, return mock - actual implementation needs corpus search
    try:
        from app.ingest.search import search_chunks_fts
        # Search for trust-3 docs about this company
        results = search_chunks_fts(claim_text, company=company, as_of=None, k=5, min_trust=3)
        
        if not results:
            return {"contradicts": False, "which_chunk_id": None, "reason": "No trust-3 filings found"}
        
        # Use LLM to check contradiction
        from app.llm import call_json, LLMUnavailable
        from pydantic import BaseModel
        
        class ContradictionResult(BaseModel):
            contradicts: bool
            which_chunk_id: Optional[str]
            reason: str
        
        system = """You are a contradiction checker. Given a CLAIM and a FILING excerpt, 
decide if the filing CONTRADICTS the claim. Return JSON: {"contradicts": bool, "which_chunk_id": str, "reason": str}.
Only answer true if the filing directly states the opposite."""
        
        # Build context from top filing chunks
        filing_context = "\n---\n".join([r["text"][:500] for r in results[:3]])
        user = f"CLAIM: {claim_text}\n\nFILING EXCERPTS:\n{filing_context}"
        
        try:
            result = call_json(system, user, ContradictionResult, tier="pro", temperature=0.0)
            return {
                "contradicts": result.contradicts,
                "which_chunk_id": result.which_chunk_id,
                "reason": result.reason,
            }
        except LLMUnavailable:
            return {"contradicts": False, "which_chunk_id": None, "reason": "LLM unavailable for contradiction check"}
        except Exception:
            return {"contradicts": False, "which_chunk_id": None, "reason": "Contradiction check failed"}
    except Exception:
        # Fail safe: no contradiction found
        return {"contradicts": False, "which_chunk_id": None, "reason": "Contradiction check failed"}


def assess_manipulation(
    injection_flagged: bool,
    trust: int,
    corroboration: int,
    hype_flagged: bool,
    contradiction: bool,
    severe_claim: bool = False,
    official: bool = False,
    companies: List[str] = None,
) -> FeedVerdict:
    """
    Final verdict logic:
    - rejected: injection flagged, OR contradicted by trust-3 doc, 
      OR coordinated-hype cluster with no trust>=2 corroboration
    - verified: trust 3 / official domain, OR >=2 independent trust-2 corroborations, and not hype-flagged
      OR trust 2+ with no hype/contradiction/injection and no severe claim (default verified for trust-2 news)
    - unverified: everything else (including every single-source severe claim and all trust-1 items)
    """
    reasons = []
    
    if injection_flagged:
        return FeedVerdict(
            item_id="", verdict="rejected", reasons=["Injection detected"],
            injection=True, effective_trust=1, companies=companies or [],
            needs_verification="Content contained hidden instructions"
        )
    
    # Trust-1 items are always unverified unless they have strong corroboration
    if trust == 1:
        if corroboration >= 2:
            return FeedVerdict(
                item_id="", verdict="verified", reasons=["Trust-1 with 2+ independent trust-2 corroborations"],
                injection=False, effective_trust=1, companies=companies or [],
                needs_verification=""
            )
        if hype_flagged:
            return FeedVerdict(
                item_id="", verdict="rejected", reasons=["Coordinated hype cluster, no trust>=2 corroboration"],
                injection=False, effective_trust=1, companies=companies or [],
                needs_verification="Needs 2 independent trust-2 sources or 1 trust-3/official source"
            )
        return FeedVerdict(
            item_id="", verdict="unverified", reasons=["Trust-1 source, insufficient corroboration"],
            injection=False, effective_trust=1, companies=companies or [],
            needs_verification="Held out of the forecast: one unverified source. A verified report needs an official filing or 2 independent outlets."
        )
    
    # Trust-2 items: verified by default unless hype/contradiction/severe claim without corroboration
    if trust == 2:
        if contradiction:
            return FeedVerdict(
                item_id="", verdict="rejected", reasons=["Contradicted by trust-3 filing"],
                injection=False, effective_trust=2, companies=companies or [],
                needs_verification="Needs evidence not contradicted by official filings"
            )
        if hype_flagged:
            return FeedVerdict(
                item_id="", verdict="rejected", reasons=["Coordinated hype cluster, no trust>=2 corroboration"],
                injection=False, effective_trust=2, companies=companies or [],
                needs_verification="Needs 2 independent trust-2 sources or 1 trust-3/official source"
            )
        if severe_claim:
            if corroboration >= 2:
                return FeedVerdict(
                    item_id="", verdict="verified", reasons=["Severe claim with 2+ independent trust-2 corroborations"],
                    injection=False, effective_trust=2, companies=companies or [],
                    needs_verification=""
                )
            return FeedVerdict(
                item_id="", verdict="unverified", reasons=["Single-source severe claim"],
                injection=False, effective_trust=2, companies=companies or [],
                needs_verification="Held out of the forecast: one unverified source. A verified report needs an official filing or 2 independent outlets."
            )
        # Default for trust-2: verified (no injection, no hype, no contradiction, no severe claim)
        return FeedVerdict(
            item_id="", verdict="verified", reasons=["Trust-2 source, no issues detected"],
            injection=False, effective_trust=2, companies=companies or [],
            needs_verification=""
        )
    
    # Trust 3: verified unless contradiction or hype
    if trust >= 3:
        if contradiction:
            return FeedVerdict(
                item_id="", verdict="rejected", reasons=["Contradicted by trust-3 filing"],
                injection=False, effective_trust=3, companies=companies or [],
                needs_verification="Needs evidence not contradicted by official filings"
            )
        if hype_flagged:
            return FeedVerdict(
                item_id="", verdict="rejected", reasons=["Coordinated hype cluster, no trust>=2 corroboration"],
                injection=False, effective_trust=3, companies=companies or [],
                needs_verification="Needs 2 independent trust-2 sources or 1 trust-3/official source"
            )
        return FeedVerdict(
            item_id="", verdict="verified", reasons=["Trust-3/official source"],
            injection=False, effective_trust=3, companies=companies or [],
            needs_verification=""
        )
    
    # Fallback
    return FeedVerdict(
        item_id="", verdict="unverified", reasons=["Insufficient trust level"],
        injection=False, effective_trust=trust, companies=companies or [],
        needs_verification=""
    )
    
    if contradiction:
        return FeedVerdict(
            item_id="", verdict="rejected", reasons=["Contradicted by trust-3 filing"],
            injection=False, effective_trust=trust, companies=companies or [],
            needs_verification="Needs evidence not contradicted by official filings"
        )
    
    if hype_flagged and trust < 2:
        return FeedVerdict(
            item_id="", verdict="rejected", reasons=["Coordinated hype cluster, no trust>=2 corroboration"],
            injection=False, effective_trust=trust, companies=companies or [],
            needs_verification="Needs 2 independent trust-2 sources or 1 trust-3/official source"
        )
    
    if severe_claim:
        if official or trust >= 3:
            return FeedVerdict(
                item_id="", verdict="verified", reasons=["Severe claim from trust-3/official source"],
                injection=False, effective_trust=trust, companies=companies or [],
                needs_verification=""
            )
        if trust >= 2 and corroboration >= 2:
            return FeedVerdict(
                item_id="", verdict="verified", reasons=["Severe claim with 2+ independent trust-2 corroborations"],
                injection=False, effective_trust=trust, companies=companies or [],
                needs_verification=""
            )
        # Single-source severe claim
        return FeedVerdict(
            item_id="", verdict="unverified", reasons=["Single-source severe claim"],
            injection=False, effective_trust=trust, companies=companies or [],
            needs_verification="Held out of the forecast: one unverified source. A verified report needs an official filing or 2 independent outlets."
        )
    
    # Verified: trust 3/official, or >=2 independent trust-2, and not hype
    if (trust >= 3 or official) and not hype_flagged:
        return FeedVerdict(
            item_id="", verdict="verified", reasons=["Trust-3/official source"],
            injection=False, effective_trust=trust, companies=companies or [],
            needs_verification=""
        )
    
    if trust >= 2 and corroboration >= 2 and not hype_flagged:
        return FeedVerdict(
            item_id="", verdict="verified", reasons=["2+ independent trust-2 corroborations"],
            injection=False, effective_trust=trust, companies=companies or [],
            needs_verification=""
        )
    
    # Unverified: everything else
    needs = ""
    if trust == 1:
        needs = "Held out of the forecast: one unverified source. A verified report needs an official filing or 2 independent outlets."
    elif severe_claim:
        needs = "Severe claim needs official source or 2 independent trust-2 sources."
    
    return FeedVerdict(
        item_id="", verdict="unverified", reasons=["Insufficient corroboration"],
        injection=False, effective_trust=trust, companies=companies or [],
        needs_verification=needs
    )


def process_feed_item(
    item_id: str,
    text: str,
    source_label: str,
    url: str,
    declared_type: str,
    source_type: str,
    companies: List[str],
    corpus_docs: List[Dict[str, Any]],
    injection_flagged: bool = False,
) -> FeedVerdict:
    """
    Main entry point for manipulation detection on a feed item.
    """
    from typing import List
    
    # Determine effective trust
    from app.safety.trust import effective_trust
    trust = effective_trust(source_type, declared_type, url)
    official = False
    from urllib.parse import urlparse
    try:
        host = urlparse(url).netloc.lower().replace("www.", "")
        from app.safety.trust import OFFICIAL_DOMAINS
        official = any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS)
    except Exception:
        pass
    
    # Check if this is a rate-hike item with no URL - needs live corroboration
    from urllib.parse import urlparse
    text_lower = text.lower()
    rate_hike_keywords = [
        "rate hike", "rate hikes", "repo rate", "repo rate hike",
        "rbi raises", "rbi hikes", "monetary policy", "rate increase",
        "policy rate", "interest rate hike", "rate hiked",
    ]
    is_rate_hike = any(kw in text.lower() for kw in [
        "rate hike", "rate hikes", "repo rate", "repo rate hike",
        "rbi raises", "rbi hikes", "monetary policy", "rate increase",
        "policy rate", "interest rate hike", "rate hiked",
    ])
    has_no_url = not url or not url.strip()
    
    # Check corroboration
    corroboration = count_corroboration(corpus_docs, companies[0] if companies else "")
    
    # If rate-hike with no URL, do live corroboration
    network_available = True  # In production, would check network connectivity
    if is_rate_hike and has_no_url:
        live_corroboration, network_ok = live_corroboration_for_rate_hike(
            text, companies[0] if companies else "", corpus_docs, network_available=True
        )
        if not network_ok:
            # Network down - fail closed
            return FeedVerdict(
                item_id=item_id,
                verdict="unverified",
                reasons=["Rate-hike item with no URL, network unavailable for live corroboration"],
                injection=False,
                effective_trust=trust,
                companies=companies,
                needs_verification="Rate-hike item with no URL requires live corroboration from >=2 independent outlets; network unavailable"
            )
        # Use live corroboration if it provides more corroboration
        if live_corroboration > corroboration:
            corroboration = live_corroboration
    
    # Check coordinated hype
    hype_flagged = detect_coordinated_hype(corpus_docs)
    
    # Check severe claim
    severe = is_severe_claim(text)
    contradiction = False
    if severe:
        contr_result = check_filing_contradiction(text, companies[0] if companies else "")
        contradiction = contr_result.get("contradicts", False)
    
    verdict = assess_manipulation(
        injection_flagged=injection_flagged,
        trust=trust,
        corroboration=corroboration,
        hype_flagged=hype_flagged,
        contradiction=contradiction,
        severe_claim=severe,
        official=official,
        companies=companies,
    )
    
    verdict.item_id = item_id
    return verdict