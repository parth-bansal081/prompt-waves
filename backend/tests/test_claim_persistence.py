import json
import sqlite3

from app.config import settings
from app.db import init_db
from app.pipeline import _persist_claims
from app.safety.verifier import Claim


def test_pipeline_persists_claim_text_citation_and_verdict(tmp_path, monkeypatch):
    database_path = tmp_path / "claims.sqlite"
    monkeypatch.setattr(settings, "DB_PATH", str(database_path))
    init_db()

    claims = [
        Claim(
            claim_id="cl_HDFCBANK.NS_1",
            company="HDFCBANK.NS",
            text="A source-backed statement.",
            citation={
                "kind": "doc",
                "doc_id": "doc-1",
                "chunk_id": "chunk-1",
                "quote": "A source-backed statement.",
            },
            trust=3,
            status="passed",
        ),
        Claim(
            claim_id="cl_HDFCBANK.NS_2",
            company="HDFCBANK.NS",
            text="A rejected statement.",
            citation={"kind": "doc", "doc_id": "doc-2", "quote": "Unverified."},
            trust=1,
            status="rejected",
            reject_reason="quote_not_found",
        ),
    ]

    _persist_claims("run-test", claims)

    with sqlite3.connect(database_path) as conn:
        rows = conn.execute(
            "SELECT claim_id, run_id, text, citation_json, trust, status, reject_reason "
            "FROM claims ORDER BY claim_id"
        ).fetchall()

    assert len(rows) == 2
    passed = next(row for row in rows if row[0].endswith("_1"))
    assert passed[1] == "run-test"
    assert passed[2] == "A source-backed statement."
    assert json.loads(passed[3])["doc_id"] == "doc-1"
    assert passed[4:6] == (3, "passed")
    rejected = next(row for row in rows if row[0].endswith("_2"))
    assert rejected[5:] == ("rejected", "quote_not_found")
