import logging
import re
from datetime import date
from typing import Optional
from pydantic import BaseModel

from app.schemas import Forecast, Citation, Claim

logger = logging.getLogger(__name__)

def _extract_sentences(text: str) -> list[str]:
    if not text:
        return []
    sentences = re.split(r'(?<=[.!?])\s+', text.strip())
    return [s.strip() for s in sentences if s.strip()]

def _extract_claim_ids(sentence: str) -> list[str]:
    return re.findall(r'\[(cl_[^\]]+)\]', sentence)

def _validate_thesis(thesis: str, passed_claim_ids: set[str]) -> tuple[str, list[str]]:
    sentences = _extract_sentences(thesis)
    valid_sentences = []
    dropped = []
    
    for sent in sentences:
        ids = _extract_claim_ids(sent)
        valid_ids = [cid for cid in ids if cid in passed_claim_ids]
        if valid_ids:
            new_sent = re.sub(r'\[cl_[^\]]+\]', '', sent).strip()
            new_sent = new_sent.rstrip('.') + f" [{', '.join(valid_ids)}]."
            valid_sentences.append(new_sent)
        else:
            dropped.append(sent)
    
    return " ".join(valid_sentences), dropped

def combine_forecast(
    company: str,
    as_of: str,
    p_baseline: float,
    nudge: float,
    thesis: str,
    passed_claim_ids: list[str],
    risks: list[dict],
    lambda_shrink: float,
    n_passed_claims: int,
) -> Forecast:
    p_final = float(np.clip(p_baseline + nudge, 0.15, 0.85))
    
    if p_final >= 0.55:
        direction = "likely_outperform"
    elif p_final <= 0.45:
        direction = "likely_underperform"
    else:
        direction = "no_edge"
    
    valid_claims = set(passed_claim_ids)
    clean_thesis, dropped = _validate_thesis(thesis, valid_claims)
    
    status = "ok"
    if n_passed_claims < 3:
        status = "insufficient_evidence"
        nudge = 0.0
        p_final = float(np.clip(p_baseline, 0.15, 0.85))
        if p_final >= 0.55:
            direction = "likely_outperform"
        elif p_final <= 0.45:
            direction = "likely_underperform"
        else:
            direction = "no_edge"
    
    if not clean_thesis:
        status = "insufficient_evidence"
        nudge = 0.0
        p_final = float(np.clip(p_baseline, 0.15, 0.85))
        clean_thesis = "Limited verified evidence available for a directional thesis."
    
    nudge = float(np.clip(nudge, -0.10, 0.10))
    
    if n_passed_claims >= 5 and lambda_shrink > 0.5:
        confidence = "medium"
    elif n_passed_claims >= 3:
        confidence = "low"
    else:
        confidence = "low"
    
    return Forecast(
        company=company,
        as_of=as_of,
        horizon_days=20,
        target="beat_nifty50",
        p_baseline=float(np.clip(p_baseline, 0.30, 0.70)),
        nudge=nudge,
        p_final=p_final,
        direction=direction,
        thesis=clean_thesis,
        claim_ids=passed_claim_ids,
        risks=[r.get("text", "") for r in risks if isinstance(r, dict)],
        status=status,
    )

import numpy as np