def analyze(company: str, as_of: str = None) -> dict:
    return {
        "company": company,
        "as_of": as_of,
        "target": "beat_nifty50",
        "p_baseline": 0.5,
        "nudge": 0.0,
        "p_final": 0.5,
        "direction": "no_edge",
        "thesis": "Not implemented yet.",
        "claim_ids": [],
        "risks": [],
        "status": "insufficient_evidence",
    }