import sqlite3

from app.config import settings
from app.db import init_db, upsert_chunks, upsert_document
from app.shock.handler import _persist_feed_verdict


def test_unverified_feed_item_is_recorded_and_quarantined(tmp_path, monkeypatch):
    database_path = tmp_path / "feed.sqlite"
    monkeypatch.setattr(settings, "DB_PATH", str(database_path))
    init_db()

    doc_id = "live-feed-test"
    upsert_document({
        "doc_id": doc_id,
        "source_type": "live_feed",
        "trust": 1,
        "full_text": "Unverified feed content",
        "status": "clean",
    })
    upsert_chunks([{
        "chunk_id": "live-feed-test-chunk",
        "doc_id": doc_id,
        "start_char": 0,
        "end_char": 23,
        "text": "Unverified feed content",
        "trust": 1,
        "status": "clean",
    }])

    _persist_feed_verdict(doc_id, {
        "verdict": "unverified",
        "reasons": ["Source could not be verified"],
        "injection": False,
    })

    with sqlite3.connect(database_path) as conn:
        document_status = conn.execute(
            "SELECT status FROM documents WHERE doc_id = ?", (doc_id,)
        ).fetchone()[0]
        chunk_status = conn.execute(
            "SELECT status FROM chunks WHERE doc_id = ?", (doc_id,)
        ).fetchone()[0]
        feed_item = conn.execute(
            "SELECT verdict, reasons_json, injection FROM feed_items WHERE item_id = ?",
            (doc_id,),
        ).fetchone()

    assert document_status == "quarantined"
    assert chunk_status == "quarantined"
    assert feed_item == (
        "unverified",
        '["Source could not be verified"]',
        0,
    )
