import logging
import time
import hashlib
import json
import uuid
from datetime import date, datetime
from typing import Optional, Dict, Any
from concurrent.futures import ThreadPoolExecutor, as_completed

from app.schemas import Forecast
from app.db import insert_claim, upsert_forecast, upsert_portfolio_run
from app.forecast.features import compute_features
from app.forecast.baseline import predict_baseline, load_baseline
from app.forecast.combine import combine_forecast
from app.agents.extract import extract_and_verify
from app.agents.debate import run_bull, run_bear, run_risk
from app.agents.judge import run_judge
from app.safety.verifier import verify_claims
from app.safety.claims import compute_calc_claims
from app.safety.verifier import Claim

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

_extraction_cache = {}


def _persist_claims(run_id: str, claims: list[Claim]) -> None:
    for claim in claims:
        citation = claim.citation
        if not isinstance(citation, dict):
            citation = citation.model_dump(exclude_none=True)
        insert_claim({
            "claim_id": claim.claim_id,
            "run_id": run_id,
            "company": claim.company,
            "text": claim.text,
            "citation": citation,
            "trust": claim.trust,
            "status": claim.status,
            "reject_reason": claim.reject_reason,
        })


def _chunk_set_hash(company: str, as_of: str) -> str:
    from app.db import search_chunks_fts
    chunks = search_chunks_fts("", company=company, as_of=as_of, k=1000, min_trust=1)
    chunk_ids = sorted([c["chunk_id"] for c in chunks if c["status"] == "clean"])
    return hashlib.sha256("".join(chunk_ids).encode()).hexdigest()[:16]

def analyze(company: str, as_of: Optional[str] = None, *, force: bool = False) -> Forecast:
    start_time = time.time()
    trace = {
        "company": company,
        "as_of": as_of or date.today().isoformat(),
        "timings": {},
        "counts": {},
        "llm_calls": 0,
        "cache_hits": 0,
    }
    
    if as_of is None:
        as_of = date.today().isoformat()
    
    run_id = f"run_{uuid.uuid4().hex[:8]}"
    
    # Extraction caching: cache keyed by (company, chunk_set_hash)
    # This allows incremental re-runs when only new feed items are added
    chunk_hash = _chunk_set_hash(company, as_of)
    cache_key = (company, chunk_hash)
    
    if not force and cache_key in _extraction_cache:
        trace["cache_hits"] += 1
        raw_claims = _extraction_cache[cache_key]
        trace["counts"]["cache_hit"] = True
    else:
        trace["counts"]["cache_hit"] = False
    
    t0 = time.time()
    features = compute_features(company, as_of)
    raw_calc_claims = compute_calc_claims(company, as_of)
    calc_claims = [
        Claim(
            claim_id=f"cl_{company}_calc_{index}",
            company=company,
            text=claim.claim,
            citation=claim.citation.model_dump(exclude_none=True),
            trust=3,
            status="passed",
        )
        for index, claim in enumerate(raw_calc_claims)
        if claim.citation is not None
    ]
    trace["timings"]["features"] = time.time() - t0
    trace["counts"]["calc_claims"] = len(calc_claims)
    
    t0 = time.time()
    p_baseline = predict_baseline(company, as_of)
    trace["timings"]["baseline"] = time.time() - t0
    trace["counts"]["p_baseline"] = p_baseline
    
    if not force and cache_key in _extraction_cache:
        raw_claims = _extraction_cache[cache_key]
        trace["timings"]["extract_verify"] = 0.0
    else:
        t0 = time.time()
        raw_claims = extract_and_verify(company, as_of, run_id)
        trace["timings"]["extract_verify"] = time.time() - t0
        _extraction_cache[cache_key] = raw_claims
    
    passed_claims = [c for c in raw_claims if c.status == "passed"]
    rejected_claims = [c for c in raw_claims if c.status == "rejected"]
    trace["counts"]["claims_extracted"] = len(raw_claims)
    trace["counts"]["claims_passed"] = len(passed_claims)
    trace["counts"]["claims_rejected"] = len(rejected_claims)
    trace["counts"]["passed_claim_ids"] = [c.claim_id for c in passed_claims]
    
    from app.db import search_chunks_fts
    all_chunks = search_chunks_fts("", company=company, as_of=as_of, k=1000, min_trust=1)
    quarantined = sum(1 for c in all_chunks if c["status"] == "quarantined")
    trace["counts"]["quarantined_chunks"] = quarantined
    
    if len(passed_claims) < 3:
        logger.warning(f"Only {len(passed_claims)} passed claims for {company}, marking insufficient_evidence")
    
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {
            executor.submit(run_bull, company, as_of, p_baseline, passed_claims, calc_claims): "bull",
            executor.submit(run_bear, company, as_of, p_baseline, passed_claims, calc_claims): "bear",
            executor.submit(run_risk, company, as_of, p_baseline, passed_claims, calc_claims): "risk",
        }
        outputs = {}
        for future in as_completed(futures):
            role = futures[future]
            try:
                outputs[role] = future.result()
            except Exception as e:
                logger.error(f"{role} agent failed: {e}")
                outputs[role] = None
    trace["timings"]["debate"] = time.time() - t0
    trace["llm_calls"] += 3
    
    bull_output = outputs.get("bull")
    bear_output = outputs.get("bear")
    risk_output = outputs.get("risk")
    
    t0 = time.time()
    _, _, metrics = load_baseline()
    lambda_shrink = metrics.get("lambda", 0) if metrics else 0
    judge_tier = "pro" if lambda_shrink > 0 else "fast"
    judge_output = run_judge(
        company, as_of, p_baseline, passed_claims, calc_claims,
        bull_output, bear_output, risk_output,
        tier=judge_tier
    )
    trace["timings"]["judge"] = time.time() - t0
    trace["llm_calls"] += 1
    
    nudge = float(np.clip(judge_output.nudge, -0.10, 0.10))
    if len(passed_claims) < 2:
        nudge = 0.0
    
    t0 = time.time()
    forecast = combine_forecast(
        company=company,
        as_of=as_of,
        p_baseline=p_baseline,
        nudge=nudge,
        thesis=judge_output.thesis,
        passed_claim_ids=[c.claim_id for c in passed_claims],
        risks=judge_output.risks,
        lambda_shrink=lambda_shrink,
        n_passed_claims=len(passed_claims),
    )
    trace["timings"]["combine"] = time.time() - t0

    _persist_claims(run_id, raw_claims)
    
    trace["timings"]["total"] = time.time() - start_time
    trace["llm_cache_hits"] = trace.get("llm_calls", 0)
    
    forecast_json = forecast.model_dump_json()
    upsert_forecast(company, as_of, run_id, forecast_json)
    
    forecast_dict = forecast.model_dump()
    forecast_dict["as_of"] = str(forecast_dict["as_of"])
    
    portfolio_run = {
        "run_id": run_id,
        "company": company,
        "as_of": as_of,
        "forecast": forecast_dict,
        "trace": trace,
    }
    upsert_portfolio_run(run_id, json.dumps(portfolio_run, default=str))
    
    forecast.trace = trace
    return forecast

def analyze_all(as_of: Optional[str] = None, max_workers: int = 2) -> list[Forecast]:
    from app.config import UNIVERSE_TICKERS
    if as_of is None:
        as_of = date.today().isoformat()
    
    forecasts = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(analyze, ticker, as_of): ticker for ticker in UNIVERSE_TICKERS}
        for future in as_completed(futures):
            ticker = futures[future]
            try:
                f = future.result()
                forecasts.append(f)
            except Exception as e:
                logger.error(f"Analyze failed for {ticker}: {e}")
    
    return forecasts

def precompute_forecasts(as_of: Optional[str] = None) -> dict:
    if as_of is None:
        as_of = date.today().isoformat()
    
    logger.info(f"Running precompute for {as_of}...")
    forecasts = analyze_all(as_of)
    
    output_dir = Path("backend/data/outputs")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "forecasts.json"
    
    data = [f.model_dump() for f in forecasts]
    with open(output_path, "w") as f:
        json.dump(data, f, indent=2)
    
    logger.info(f"Precompute complete. {len(forecasts)} forecasts written to {output_path}")
    return {"as_of": as_of, "count": len(forecasts), "output": str(output_path)}

from pathlib import Path