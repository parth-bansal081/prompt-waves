from datetime import date
from typing import Optional, Any
from pydantic import BaseModel, Field


class RawClaim(BaseModel):
    claim: str
    chunk_id: Optional[str] = None
    quote: Optional[str] = None
    citation: Optional[Citation] = None


class Citation(BaseModel):
    kind: str
    doc_id: Optional[str] = None
    chunk_id: Optional[str] = None
    start: Optional[int] = None
    end: Optional[int] = None
    quote: Optional[str] = None
    table: Optional[str] = None
    date_from: Optional[str] = None
    date_to: Optional[str] = None
    formula: Optional[str] = None
    value: Optional[float] = None


class Claim(BaseModel):
    claim_id: str
    company: str
    text: str
    citation: Citation
    trust: int
    status: str
    reject_reason: Optional[str] = None


class FeedVerdict(BaseModel):
    item_id: str
    verdict: str
    reasons: list[str]
    injection: bool
    effective_trust: int
    companies: list[str]


class Forecast(BaseModel):
    company: str
    as_of: date
    horizon_days: int = 20
    target: str = "beat_nifty50"
    p_baseline: float
    nudge: float
    p_final: float
    direction: str
    thesis: str
    claim_ids: list[str]
    risks: list[str]
    status: str
    trace: Optional[dict] = None
    confidence_label: Optional[str] = None


class ShockResult(BaseModel):
    event_type: str
    verdict: FeedVerdict
    affected: list[str]
    diff: list[dict]
    blocked_reason: Optional[str] = None


class SearchResult(BaseModel):
    chunk_id: str
    doc_id: str
    text: str
    trust: int
    published_at: Optional[str]
    source_name: Optional[str] = None
    url: Optional[str] = None