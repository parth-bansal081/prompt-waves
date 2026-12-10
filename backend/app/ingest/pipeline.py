import argparse
import os
from datetime import datetime
from typing import Dict, Any, List, Optional

from app.db import (
    init_db, upsert_document, upsert_chunks, make_doc_id, make_chunk_id
)
from app.ingest.chunker import chunk_text
from app.ingest.fetch_prices import fetch_all_prices
from app.ingest.fetch_financials import fetch_all_financials
from app.ingest.fetch_news import fetch_all_news
from app.ingest.load_manual import load_manual_docs
from app.ingest.entities import tag_companies
from app.safety.firewall import scan_text, scan_document


def ingest_document(doc: Dict[str, Any], scan: bool = True) -> str:
    # Use pre-generated doc_id if provided (for local files with unique paths)
    doc_id = doc.get("doc_id")
    published_at = doc.get("published_at", datetime.utcnow().strftime("%Y-%m-%d"))
    if not doc_id:
        url_or_filename = doc.get("url", doc.get("title", "unknown"))
        doc_id = make_doc_id(url_or_filename, published_at)

    full_text = doc["text"]
    companies = doc.get("companies") or tag_companies(full_text)
    company = companies[0] if companies else doc.get("company")

    document = {
        "doc_id": doc_id,
        "company": company,
        "source_type": doc["source_type"],
        "trust": doc["trust"],
        "source_name": doc.get("source_name", ""),
        "url": doc.get("url", ""),
        "title": doc.get("title", ""),
        "published_at": published_at,
        "fetched_at": datetime.utcnow().isoformat(),
        "full_text": full_text,
        "origin": doc.get("origin", "fetched"),
        "declared_type": doc.get("declared_type"),
        "status": "clean",
    }
    upsert_document(document)

    chunks_data = chunk_text(full_text)
    chunk_rows = []
    for i, chunk in enumerate(chunks_data):
        chunk_id = make_chunk_id(doc_id, i)
        chunk_rows.append({
            "chunk_id": chunk_id,
            "doc_id": doc_id,
            "start_char": chunk["start"],
            "end_char": chunk["end"],
            "text": chunk["text"],
            "trust": doc["trust"],
            "published_at": published_at,
            "company": company,
            "status": "clean",
        })

    upsert_chunks(chunk_rows)

    if scan:
        from app.db import get_db_connection
        conn = get_db_connection()
        try:
            scan_document(doc_id, conn=conn)
        finally:
            conn.close()

    return doc_id


def run_ingest():
    """Run ingestion based on INGEST_MODE environment variable."""
    init_db()
    print("Database initialized")

    ingest_mode = os.getenv("INGEST_MODE", "live").lower()

    if ingest_mode == "local":
        print("Running in LOCAL ingestion mode...")
        # Import here to avoid circular import
        from app.ingest.load_local_dataset import ingest_local_dataset
        ingest_local_dataset()
        return

    # Live mode (original behavior)
    print("Running in LIVE ingestion mode...")
    stats = {"prices": 0, "financials": 0, "news": 0, "manual": 0}

    print("Fetching prices...")
    price_results = fetch_all_prices()
    stats["prices"] = sum(1 for v in price_results.values() if v > 0)

    print("Fetching financials...")
    financial_docs = fetch_all_financials()
    for doc in financial_docs:
        ingest_document(doc, scan=True)
    stats["financials"] = len(financial_docs)

    print("Fetching news...")
    news_docs = fetch_all_news()
    for doc in news_docs:
        ingest_document(doc, scan=True)
    stats["news"] = len(news_docs)

    print("Loading manual docs...")
    manual_docs = load_manual_docs()
    for doc in manual_docs:
        ingest_document(doc, scan=True)
    stats["manual"] = len(manual_docs)

    total_docs = stats["financials"] + stats["news"] + stats["manual"]
    print("\n=== Ingestion Summary ===")
    print(f"Companies with price data: {stats['prices']}")
    print(f"Financial documents: {stats['financials']}")
    print(f"News documents: {stats['news']}")
    print(f"Manual documents: {stats['manual']}")
    print(f"Total documents: {total_docs}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="Run full ingestion")
    args = parser.parse_args()

    if args.all:
        run_ingest()
    else:
        print("Use --all to run full ingestion")


if __name__ == "__main__":
    main()