import pytest
from datetime import date, timedelta
from app.db import init_db, upsert_document, upsert_chunks, make_doc_id, make_chunk_id
from app.ingest.search import search


@pytest.fixture(autouse=True)
def setup_db():
    init_db()
    yield


def test_search_returns_chunks_with_url():
    doc_id = make_doc_id("http://example.com/doc1", "2024-01-15")
    upsert_document({
        "doc_id": doc_id,
        "company": "RELIANCE.NS",
        "source_type": "news",
        "trust": 2,
        "source_name": "Test Source",
        "url": "http://example.com/doc1",
        "title": "Test Doc",
        "published_at": "2024-01-15",
        "fetched_at": "2024-01-15T10:00:00",
        "full_text": "Revenue growth was strong this quarter. Revenue increased by 20%.",
        "origin": "fetched",
        "declared_type": "news",
        "status": "clean",
    })
    chunks = [
        {"chunk_id": make_chunk_id(doc_id, 0), "doc_id": doc_id, "start_char": 0, "end_char": 50,
         "text": "Revenue growth was strong this quarter.", "trust": 2, "published_at": "2024-01-15", "company": "RELIANCE.NS", "status": "clean"},
        {"chunk_id": make_chunk_id(doc_id, 1), "doc_id": doc_id, "start_char": 50, "end_char": 100,
         "text": "Revenue increased by 20% this year.", "trust": 2, "published_at": "2024-01-15", "company": "RELIANCE.NS", "status": "clean"},
    ]
    upsert_chunks(chunks)

    results = search("revenue growth", "RELIANCE.NS", date.today(), k=5)
    assert len(results) >= 1
    for r in results:
        assert r["url"] == "http://example.com/doc1"
        assert r["trust"] >= 1


def test_quarantined_chunks_not_returned():
    doc_id = make_doc_id("http://example.com/doc2", "2024-01-15")
    upsert_document({
        "doc_id": doc_id,
        "company": "TCS.NS",
        "source_type": "news",
        "trust": 2,
        "source_name": "Test Source",
        "url": "http://example.com/doc2",
        "title": "Test Doc 2",
        "published_at": "2024-01-15",
        "fetched_at": "2024-01-15T10:00:00",
        "full_text": "Bad content here.",
        "origin": "fetched",
        "declared_type": "news",
        "status": "clean",
    })
    upsert_chunks([{
        "chunk_id": make_chunk_id(doc_id, 0), "doc_id": doc_id, "start_char": 0, "end_char": 20,
        "text": "Bad content here.", "trust": 2, "published_at": "2024-01-15", "company": "TCS.NS", "status": "quarantined",
    }])

    results = search("bad content", "TCS.NS", date.today(), k=5)
    assert len(results) == 0


def test_future_dated_chunks_not_returned():
    future_date = (date.today() + timedelta(days=10)).isoformat()
    doc_id = make_doc_id("http://example.com/doc3", future_date)
    upsert_document({
        "doc_id": doc_id,
        "company": "INFY.NS",
        "source_type": "news",
        "trust": 2,
        "source_name": "Test Source",
        "url": "http://example.com/doc3",
        "title": "Future Doc",
        "published_at": future_date,
        "fetched_at": future_date + "T10:00:00",
        "full_text": "Future revenue news.",
        "origin": "fetched",
        "declared_type": "news",
        "status": "clean",
    })
    upsert_chunks([{
        "chunk_id": make_chunk_id(doc_id, 0), "doc_id": doc_id, "start_char": 0, "end_char": 20,
        "text": "Future revenue news.", "trust": 2, "published_at": future_date, "company": "INFY.NS", "status": "clean",
    }])

    results = search("future revenue", "INFY.NS", date.today(), k=5)
    assert len(results) == 0


def test_upsert_idempotent():
    doc_id = make_doc_id("http://example.com/doc4", "2024-01-15")
    doc = {
        "doc_id": doc_id,
        "company": "HDFCBANK.NS",
        "source_type": "news",
        "trust": 2,
        "source_name": "Test Source",
        "url": "http://example.com/doc4",
        "title": "Test Doc 4",
        "published_at": "2024-01-15",
        "fetched_at": "2024-01-15T10:00:00",
        "full_text": "Idempotent test content.",
        "origin": "fetched",
        "declared_type": "news",
        "status": "clean",
    }
    upsert_document(doc)
    upsert_document(doc)
    upsert_chunks([{
        "chunk_id": make_chunk_id(doc_id, 0), "doc_id": doc_id, "start_char": 0, "end_char": 25,
        "text": "Idempotent test content.", "trust": 2, "published_at": "2024-01-15", "company": "HDFCBANK.NS", "status": "clean",
    }])
    upsert_chunks([{
        "chunk_id": make_chunk_id(doc_id, 0), "doc_id": doc_id, "start_char": 0, "end_char": 25,
        "text": "Idempotent test content.", "trust": 2, "published_at": "2024-01-15", "company": "HDFCBANK.NS", "status": "clean",
    }])

    from app.db import get_db_connection
    conn = get_db_connection()
    doc_count = conn.execute("SELECT COUNT(*) FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()[0]
    chunk_count = conn.execute("SELECT COUNT(*) FROM chunks WHERE chunk_id = ?", (make_chunk_id(doc_id, 0),)).fetchone()[0]
    conn.close()

    assert doc_count == 1
    assert chunk_count == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])