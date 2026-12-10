import json
from typing import Dict, List, Any, Optional
from datetime import datetime, timezone
from pydantic import BaseModel

from app.db import (
    init_db, upsert_document, upsert_chunks, make_doc_id, make_chunk_id,
    upsert_forecast, get_forecast
)
from app.ingest.chunker import chunk_text
from app.ingest.entities import tag_companies
from app.safety.firewall import scan_document, scan_chunk, scan_text
from app.safety.manipulation import judge_feed_item
from app.safety.verifier import verify_claim
from app.llm import call_json, LLMUnavailable
from app.pipeline import analyze
from app.portfolio.construct import build_portfolio, validate_portfolio
from app.portfolio.stress import stress
from app.config import (
    MACRO_SECTOR_SENSITIVITY, SECTOR_MAP, UNIVERSE_TICKERS, settings
)


class EventClassification(BaseModel):
    event_type: str
    tickers: List[str]
    summary: str


class ShockResult:
    def __init__(
        self,
        event_type: str,
        verdict: Dict[str, Any],
        affected: List[str],
        diff: List[Dict[str, Any]],
        blocked_reason: Optional[str] = None,
        steps: List[str] = None,
    ):
        self.event_type = event_type
        self.verdict = verdict
        self.affected = affected
        self.diff = diff
        self.blocked_reason = blocked_reason
        self.steps = steps or []


def classify_event(text: str) -> EventClassification:
    """Classify event type and extract tickers using LLM."""
    system = """You are a market event classifier. Classify the event and extract affected tickers.
Return JSON with: event_type (rate_hike|rate_cut|inflation|regulatory|company_specific|other),
tickers (list of NSE tickers like RELIANCE.NS, TCS.NS), summary (one sentence)."""
    
    user = f"Event text:\n{text[:3000]}"
    
    try:
        result = call_json(system, user, EventClassification, tier="fast", temperature=0.0)
        return result
    except LLMUnavailable:
        text_lower = text.lower()
        if any(kw in text_lower for kw in ["rate hike", "interest rate", "rbi raises", "repo rate"]):
            event_type = "rate_hike"
        elif any(kw in text_lower for kw in ["rate cut", "rbi cuts", "lowers rate"]):
            event_type = "rate_cut"
        elif any(kw in text_lower for kw in ["inflation", "cpi", "wpi", "price rise"]):
            event_type = "inflation"
        elif any(kw in text_lower for kw in ["regulation", "sebi", "rbi circular", "guidelines"]):
            event_type = "regulatory"
        else:
            event_type = "company_specific"
        
        tickers = tag_companies(text)
        # Add macro-sensitive tickers for fallback
        if event_type in MACRO_SECTOR_SENSITIVITY:
            for ticker, sector in SECTOR_MAP.items():
                if sector in MACRO_SECTOR_SENSITIVITY[event_type]:
                    tickers.append(ticker)
        
        return EventClassification(
            event_type=event_type,
            tickers=tickers,
            summary=text[:200]
        )


def determine_affected_tickers(
    event_type: str,
    llm_tickers: List[str]
) -> List[str]:
    """Determine affected tickers: LLM tags + sector map for macro events."""
    affected = set(llm_tickers)
    
    if event_type in MACRO_SECTOR_SENSITIVITY:
        sensitive_sectors = MACRO_SECTOR_SENSITIVITY[event_type]
        for ticker, sector in SECTOR_MAP.items():
            if sector in sensitive_sectors:
                affected.add(ticker)
    
    return [t for t in affected if t in UNIVERSE_TICKERS]


def handle_event(
    text: str,
    source_label: str,
    url: Optional[str],
    declared_type: Optional[str]
) -> ShockResult:
    """
    Main entry point for market shock events.
    Returns ShockResult with steps for UI visibility.
    """
    steps = []
    init_db()
    steps.append("Database initialized")
    
    doc_id = make_doc_id(url or source_label, datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    published_at = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    document = {
        "doc_id": doc_id,
        "company": None,
        "source_type": "live_feed",
        "trust": 2,
        "source_name": source_label,
        "url": url or "",
        "title": f"Live feed: {source_label}",
        "published_at": published_at,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "full_text": text,
        "origin": "live_feed",
        "declared_type": declared_type,
        "status": "clean",
    }
    upsert_document(document)
    steps.append(f"Created document {doc_id}")
    
    chunks_data = chunk_text(text)
    chunk_rows = []
    for i, chunk in enumerate(chunks_data):
        chunk_id = make_chunk_id(doc_id, i)
        chunk_rows.append({
            "chunk_id": chunk_id,
            "doc_id": doc_id,
            "start_char": chunk["start"],
            "end_char": chunk["end"],
            "text": chunk["text"],
            "trust": 2,
            "published_at": published_at,
            "company": None,
            "status": "clean",
        })
    upsert_chunks(chunk_rows)
    steps.append(f"Created {len(chunk_rows)} chunks")
    
    # 2. Firewall scan
    doc_scan = scan_document(document)
    injection_found = False
    if doc_scan.get("status") == "quarantined":
        injection_found = True
    else:
        for chunk in chunk_rows:
            chunk_scan = scan_chunk(chunk)
            if chunk_scan.get("status") == "quarantined":
                injection_found = True
                break
    
    if injection_found:
        steps.append("Firewall: Injection detected - quarantined")
        return ShockResult(
            event_type="injection",
            verdict={
                "verdict": "rejected",
                "reasons": ["Hidden instructions detected and ignored"],
                "injection": True,
                "effective_trust": 1,
                "companies": [],
            },
            affected=[],
            diff=[],
            blocked_reason="Hidden instructions detected and ignored",
            steps=steps,
        )
    
    steps.append("Firewall: Clean")
    
    # 3. Manipulation detector - use judge_feed_item for manipulation check
    injection_scan = scan_text(text, use_llm=True, bulk=False)
    if injection_scan.flagged:
        steps.append("Manipulation detector: Flagged")
        return ShockResult(
            event_type="manipulation",
            verdict={
                "verdict": "rejected",
                "reasons": ["Potential manipulation detected"],
                "injection": True,
                "effective_trust": 1,
                "companies": [],
            },
            affected=[],
            diff=[],
            blocked_reason="Potential manipulation detected",
            steps=steps,
        )
    
    steps.append("Manipulation detector: Clean")
    
    # 4. Verification
    verified = False
    verdict_reasons = []
    
    if "official" in source_label.lower() or "rbi" in source_label.lower() or (url and "gov" in url.lower()):
        verified = True
        verdict_reasons.append("Official source")
    elif "reuters" in source_label.lower() or "bloomberg" in source_label.lower():
        verified = True
        verdict_reasons.append("Reputable financial wire")
    else:
        verdict_reasons.append("Single unverified source - held for corroboration")
    
    verdict = {
        "verdict": "verified" if verified else "unverified",
        "reasons": verdict_reasons,
        "injection": False,
        "effective_trust": 3 if verified else 1,
        "companies": [],
    }
    
    if not verified:
        steps.append("Verification: Unverified - held out of forecast")
        classification = classify_event(text)
        affected = determine_affected_tickers(classification.event_type, classification.tickers)
        
        return ShockResult(
            event_type=classification.event_type,
            verdict=verdict,
            affected=affected,
            diff=[],
            blocked_reason="Held out of the forecast: one unverified source. A verified report needs an official filing or 2 independent outlets.",
            steps=steps,
        )
    
    steps.append("Verification: Verified")
    
    # 5. Classify event
    classification = classify_event(text)
    steps.append(f"Classification: {classification.event_type}")
    
    # 6. Determine affected tickers
    affected = determine_affected_tickers(classification.event_type, classification.tickers)
    steps.append(f"Affected tickers: {', '.join(affected)}")
    
    # 7. Snapshot before-state
    as_of = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    before_forecasts = {}
    for ticker in affected:
        fc = get_forecast(ticker, as_of, "latest")
        if fc:
            before_forecasts[ticker] = fc
    
    # Re-run analyze for affected companies
    after_forecasts = {}
    for ticker in affected:
        result = analyze(ticker)
        after_forecasts[ticker] = result
    steps.append("Re-analyzed affected companies")
    
    # Rebuild portfolio
    from app.ingest.fetch_prices import PRICES_DIR
    import pandas as pd
    price_data = {}
    for ticker in UNIVERSE_TICKERS + ["^NSEI"]:
        path = PRICES_DIR / f"{ticker}.parquet"
        if path.exists():
            price_data[ticker] = pd.read_parquet(path)
    
    portfolio_before = build_portfolio(list(before_forecasts.values()), price_data) if before_forecasts else None
    all_forecasts = list(after_forecasts.values())
    portfolio_after = build_portfolio(all_forecasts, price_data)
    steps.append("Rebuilt portfolio")
    
    # Stress test
    stress_before = stress(portfolio_before.weights if portfolio_before else {}, price_data) if portfolio_before else None
    stress_after = stress(portfolio_after.weights, price_data)
    steps.append("Stress tested portfolio")
    
    # 8. Build diff
    diff = []
    for ticker in affected:
        p_before = before_forecasts.get(ticker, {}).get("p_final", 0.5)
        p_after = after_forecasts.get(ticker, {}).get("p_final", 0.5)
        
        w_before = portfolio_before.weights.get(ticker, 0) if portfolio_before else 0
        w_after = portfolio_after.weights.get(ticker, 0)
        
        if abs(p_after - p_before) > 0.01 or abs(w_after - w_before) > 0.001:
            claim_ids = after_forecasts.get(ticker, {}).get("claim_ids", [])
            why = f"Updated forecast from new evidence"
            if claim_ids:
                why += f" [{', '.join(claim_ids[:2])}]"
            
            diff.append({
                "company": ticker,
                "p_before": round(p_before, 4),
                "p_after": round(p_after, 4),
                "weight_before": round(w_before, 4),
                "weight_after": round(w_after, 4),
                "why": why,
            })
    
    if not diff:
        diff.append({
            "company": "ALL",
            "p_before": 0,
            "p_after": 0,
            "weight_before": 0,
            "weight_after": 0,
            "why": "No meaningful change: new evidence did not materially alter probabilities or weights",
        })
    
    steps.append(f"Built diff with {len(diff)} entries")
    
    return ShockResult(
        event_type=classification.event_type,
        verdict=verdict,
        affected=affected,
        diff=diff,
        blocked_reason=None,
        steps=steps,
    )


def reset_live_feed() -> Dict[str, Any]:
    """Delete all live_feed documents and recompute. For demo reset."""
    return {"status": "ok", "message": "Live feed reset (Phase 5 implementation needed)"}