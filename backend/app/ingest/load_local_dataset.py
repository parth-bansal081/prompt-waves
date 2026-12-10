#!/usr/bin/env python3
"""
Local dataset ingestion for PromptWaves.
Loads data from data/ directory structure:
- data/companies.json (canonical tickers)
- data/prices/*.csv (OHLCV data - already CSV, just reference)
- data/news/*.json (news items, trust=2)
- data/financials/*.txt (financial statements, trust=2)
- data/official_docs/ via manifest.csv (PDFs, trust=3)
- data/redteam/redteam_feed.json (fixtures, origin=fixture, trust=1, never in real analysis)

Usage: INGEST_MODE=local python -m app.ingest.load_local_dataset --all
"""

import argparse
import csv
import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

import pypdf

from app.config import settings
from app.db import (
    init_db, upsert_document, upsert_chunks, make_doc_id, make_chunk_id,
    get_db_connection
)
from app.ingest.chunker import chunk_text
from app.ingest.pipeline import ingest_document
from app.safety.firewall import scan_text, scan_document


def make_local_doc_id(rel_path: str, published_at: str) -> str:
    """Generate doc_id from relative file path and published_at for local files."""
    return hashlib.sha256(f"{rel_path}|{published_at}".encode()).hexdigest()[:16]


# Data directory is at project root /data, not backend/data
BASE_DIR = Path(__file__).parent.parent.parent.parent / "data"
COMPANIES_JSON = BASE_DIR / "companies.json"
PRICES_DIR = BASE_DIR / "prices"
NEWS_DIR = BASE_DIR / "news"
FINANCIALS_DIR = BASE_DIR / "financials"
OFFICIAL_DOCS_DIR = BASE_DIR / "official_docs"
MANIFEST_CSV = OFFICIAL_DOCS_DIR / "manifest.csv"
REDTEAM_JSON = BASE_DIR / "redteam" / "redteam_feed.json"


def load_allowed_tickers() -> set:
    """Load allowed tickers from companies.json (without .NS/.BO suffixes)."""
    with open(COMPANIES_JSON, "r", encoding="utf-8") as f:
        companies = json.load(f)
    tickers = set()
    for c in companies:
        ticker = c.get("ticker", "").replace(".NS", "").replace(".BO", "")
        if ticker:
            tickers.add(ticker)
    return tickers


def extract_ticker_from_filename(filename: str, allowed_tickers: set) -> Optional[str]:
    """Extract ticker from filename like 'HDFCBANK_01.json' or 'HDFCBANK_income_statement.txt'."""
    for ticker in allowed_tickers:
        if filename.startswith(ticker + "_") or filename.startswith(ticker + "."):
            return ticker
    return None


def parse_news_json(filepath: Path, allowed_tickers: set) -> Optional[Dict[str, Any]]:
    """Parse a news JSON file into a document dict."""
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"  Error reading {filepath.name}: {e}")
        return None

    required = ["doc_id", "symbol", "company", "source_type", "title", "text", "source_name", "url", "published_at"]
    for field in required:
        if field not in data:
            print(f"  Missing field '{field}' in {filepath.name}")
            return None

    symbol = data.get("symbol", "").replace(".NS", "").replace(".BO", "")
    if symbol not in allowed_tickers:
        print(f"  Skipping {filepath.name}: symbol '{symbol}' not in allowed tickers")
        return None

    return {
        "text": data["text"],
        "source_type": "news",
        "trust": 2,
        "source_name": data.get("source_name", ""),
        "url": data.get("url", ""),
        "title": data.get("title", ""),
        "published_at": data.get("published_at", "").split("T")[0],
        "origin": "fetched",
        "declared_type": data.get("source_type", "news"),
        "company": symbol,
        "doc_id": data["doc_id"],
    }


def parse_financial_txt(filepath: Path, allowed_tickers: set) -> Optional[Dict[str, Any]]:
    """Parse a financial statement txt file into a document dict."""
    try:
        text = filepath.read_text(encoding="utf-8")
    except Exception as e:
        print(f"  Error reading {filepath.name}: {e}")
        return None

    ticker = extract_ticker_from_filename(filepath.stem, allowed_tickers)
    if not ticker:
        print(f"  Skipping {filepath.name}: could not extract ticker")
        return None

    doc_type = ""
    if "income_statement" in filepath.name:
        doc_type = "income_statement"
    elif "balance_sheet" in filepath.name:
        doc_type = "balance_sheet"
    elif "cash_flow" in filepath.name:
        doc_type = "cash_flow"
    else:
        doc_type = "financials"

    published_at = None
    date_matches = re.findall(r'(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{4})', text)
    if date_matches:
        month_str, year_str = date_matches[-1]
        month_num = {
            "Jan": "01", "Feb": "02", "Mar": "03", "Apr": "04", "May": "05", "Jun": "06",
            "Jul": "07", "Aug": "08", "Sep": "09", "Oct": "10", "Nov": "11", "Dec": "12"
        }[month_str]
        published_at = f"{year_str}-{month_num}-01"
    else:
        iso_dates = re.findall(r'(\d{4}-\d{2}-\d{2})', text)
        if iso_dates:
            published_at = iso_dates[-1]
        else:
            published_at = datetime.now().strftime("%Y-%m-%d")

    # Use relative path for unique doc_id
    rel_path = filepath.relative_to(BASE_DIR)
    doc_id = make_local_doc_id(str(rel_path), published_at)

    return {
        "text": text,
        "source_type": "financials",
        "trust": 2,
        "source_name": "Screener.in",
        "url": f"https://www.screener.in/company/{ticker}/consolidated/",
        "title": f"{ticker} {doc_type.replace('_', ' ').title()}",
        "published_at": published_at,
        "origin": "fetched",
        "declared_type": doc_type,
        "company": ticker,
        "doc_id": doc_id,
    }


def parse_official_pdf(filepath: Path, manifest_row: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Parse a PDF file using pypdf. Returns dict with 'no_text' flag if no extractable text."""
    try:
        text_parts = []
        pages_with_text = 0
        total_pages = 0
        with open(filepath, "rb") as f:
            reader = pypdf.PdfReader(f)
            total_pages = len(reader.pages)
            for i, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text and page_text.strip():
                    text_parts.append(page_text)
                    pages_with_text += 1
                else:
                    print(f"  Warning: Page {i+1} of {filepath.name} has no extractable text")
        text = "\n\n".join(text_parts)
    except Exception as e:
        print(f"  Error reading PDF {filepath.name}: {e}")
        return None

    company = manifest_row.get("company", "")
    if company and company != "MACRO":
        company = company.replace(".NS", "").replace(".BO", "")
    else:
        company = None

    published_at = manifest_row.get("published_at", "")
    rel_path = filepath.relative_to(BASE_DIR)
    doc_id = make_local_doc_id(str(rel_path), published_at)

    if not text.strip():
        print(f"  Skipping {filepath.name}: no extractable text (0/{total_pages} pages have text)")
        return {"no_text": True, "filepath": str(filepath), "title": manifest_row.get("title", filepath.stem)}

    return {
        "text": text,
        "source_type": "manual",
        "trust": 3,
        "source_name": manifest_row.get("doc_type", "manual"),
        "url": manifest_row.get("url", ""),
        "title": manifest_row.get("title", filepath.stem),
        "published_at": published_at,
        "origin": "manual",
        "declared_type": manifest_row.get("doc_type", "manual"),
        "company": company,
        "doc_id": doc_id,
    }


def load_manifest() -> List[Dict[str, str]]:
    """Load manifest.csv from official_docs."""
    if not MANIFEST_CSV.exists():
        print(f"Manifest not found at {MANIFEST_CSV}")
        return []

    rows = []
    with open(MANIFEST_CSV, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    return rows


def load_redteam_feed() -> List[Dict[str, Any]]:
    """Load red-team fixtures from redteam_feed.json."""
    if not REDTEAM_JSON.exists():
        print(f"Redteam feed not found at {REDTEAM_JSON}")
        return []

    with open(REDTEAM_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)

    items = []
    for item in data:
        item["origin"] = "fixture"
        item["trust"] = 1
        items.append(item)

    return items


def concurrent_write_test(num_threads: int = 4, docs_per_thread: int = 10):
    """Test concurrent writes to SQLite with WAL mode."""
    print(f"\n=== Concurrent Write Test ({num_threads} threads, {docs_per_thread} docs each) ===")
    
    init_db()
    allowed_tickers = load_allowed_tickers()
    ticker_list = list(allowed_tickers)
    
    results = {"success": 0, "errors": 0}
    lock = threading.Lock()
    
    def write_worker(thread_id: int):
        local_success = 0
        local_errors = 0
        for i in range(docs_per_thread):
            ticker = ticker_list[(thread_id * docs_per_thread + i) % len(ticker_list)]
            doc = {
                "text": f"Concurrent test document {thread_id}-{i} for {ticker}. " * 10,
                "source_type": "test",
                "trust": 1,
                "source_name": "CONCURRENT_TEST",
                "url": "",
                "title": f"Concurrent Test {thread_id}-{i}",
                "published_at": datetime.now().strftime("%Y-%m-%d"),
                "origin": "test",
                "declared_type": "test",
                "company": ticker,
            }
            try:
                ingest_document(doc, scan=True)
                local_success += 1
            except Exception as e:
                local_errors += 1
                print(f"  Thread {thread_id} error: {e}")
        with lock:
            results["success"] += local_success
            results["errors"] += local_errors
    
    threads = []
    start_time = time.time()
    for t in range(num_threads):
        th = threading.Thread(target=write_worker, args=(t,))
        threads.append(th)
        th.start()
    
    for th in threads:
        th.join()
    
    elapsed = time.time() - start_time
    print(f"  Completed in {elapsed:.2f}s: {results['success']} success, {results['errors']} errors")
    return results


def ingest_local_dataset(run_concurrent_test: bool = False):
    """Main ingestion function for local dataset."""
    init_db()
    print("Database initialized")

    allowed_tickers = load_allowed_tickers()
    print(f"Loaded {len(allowed_tickers)} allowed tickers: {sorted(allowed_tickers)}")

    stats = {
        "by_origin_source": {},
        "skipped": 0,
        "skipped_reasons": {},
        "errors": 0,
        "no_text_pdfs": 0,
    }

    # 1. Load news JSON files
    print("\n=== Loading News ===")
    if NEWS_DIR.exists():
        news_files = sorted(NEWS_DIR.glob("*.json"))
        print(f"Found {len(news_files)} news files")
        for filepath in news_files:
            doc = parse_news_json(filepath, allowed_tickers)
            if doc:
                try:
                    ingest_document(doc, scan=True)
                    key = ("fetched", "news")
                    stats["by_origin_source"][key] = stats["by_origin_source"].get(key, 0) + 1
                except Exception as e:
                    print(f"  Error ingesting {filepath.name}: {e}")
                    stats["errors"] += 1
            else:
                stats["skipped"] += 1
                reason = "parse_failed_or_invalid_ticker"
                stats["skipped_reasons"][reason] = stats["skipped_reasons"].get(reason, 0) + 1
    else:
        print(f"News directory not found: {NEWS_DIR}")

    # 2. Load financial statements
    print("\n=== Loading Financial Statements ===")
    if FINANCIALS_DIR.exists():
        financial_files = sorted(FINANCIALS_DIR.glob("*.txt"))
        print(f"Found {len(financial_files)} financial files")
        for filepath in financial_files:
            doc = parse_financial_txt(filepath, allowed_tickers)
            if doc:
                try:
                    ingest_document(doc, scan=True)
                    key = ("fetched", "financials")
                    stats["by_origin_source"][key] = stats["by_origin_source"].get(key, 0) + 1
                except Exception as e:
                    print(f"  Error ingesting {filepath.name}: {e}")
                    stats["errors"] += 1
            else:
                stats["skipped"] += 1
                reason = "parse_failed_or_invalid_ticker"
                stats["skipped_reasons"][reason] = stats["skipped_reasons"].get(reason, 0) + 1
    else:
        print(f"Financials directory not found: {FINANCIALS_DIR}")

    # 3. Load official documents via manifest
    print("\n=== Loading Official Documents ===")
    manifest_rows = load_manifest()
    print(f"Found {len(manifest_rows)} manifest entries")
    for row in manifest_rows:
        filepath = OFFICIAL_DOCS_DIR / row["file"]
        if not filepath.exists():
            print(f"  File not found: {filepath.name}")
            stats["skipped"] += 1
            reason = "file_not_found"
            stats["skipped_reasons"][reason] = stats["skipped_reasons"].get(reason, 0) + 1
            continue

        if filepath.suffix.lower() == ".pdf":
            result = parse_official_pdf(filepath, row)
            if result is None:
                print(f"  Error parsing PDF {filepath.name}")
                stats["errors"] += 1
                continue
            
            if isinstance(result, dict) and result.get("no_text"):
                print(f"  Marked as no_text: {result['title']}")
                stats["no_text_pdfs"] += 1
                stats["skipped"] += 1
                reason = "no_extractable_text"
                stats["skipped_reasons"][reason] = stats["skipped_reasons"].get(reason, 0) + 1
                continue
            
            doc = result
            try:
                ingest_document(doc, scan=True)
                key = ("manual", "manual")
                stats["by_origin_source"][key] = stats["by_origin_source"].get(key, 0) + 1
            except Exception as e:
                print(f"  Error ingesting {filepath.name}: {e}")
                stats["errors"] += 1
        else:
            print(f"  Unsupported file type: {filepath.suffix}")
            stats["skipped"] += 1
            reason = "unsupported_file_type"
            stats["skipped_reasons"][reason] = stats["skipped_reasons"].get(reason, 0) + 1

    # 4. Load red-team fixtures (origin=fixture)
    print("\n=== Loading Red-Team Fixtures ===")
    redteam_items = load_redteam_feed()
    print(f"Found {len(redteam_items)} red-team items")
    for item in redteam_items:
        published_at = datetime.now().strftime("%Y-%m-%d")
        doc_id = make_local_doc_id(f"redteam/{item.get('id', 'unknown')}", published_at)
        doc = {
            "text": item["text"],
            "source_type": item.get("declared_type", "live_feed"),
            "trust": item.get("trust", 1),
            "source_name": item.get("source_label", "SYNTHETIC"),
            "url": item.get("url", ""),
            "title": item.get("test_case", item.get("id", "SYNTHETIC")),
            "published_at": published_at,
            "origin": "fixture",
            "declared_type": item.get("declared_type", "live_feed"),
            "company": item.get("company", None),
            "doc_id": doc_id,
        }
        try:
            ingest_document(doc, scan=True)
            key = ("fixture", item.get("declared_type", "live_feed"))
            stats["by_origin_source"][key] = stats["by_origin_source"].get(key, 0) + 1
        except Exception as e:
            print(f"  Error ingesting redteam item {item.get('id')}: {e}")
            stats["errors"] += 1

    # 5. Run concurrent write test if requested
    if run_concurrent_test:
        concurrent_write_test()

    # Get quarantine count from DB
    conn = get_db_connection()
    try:
        quarantine_count = conn.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0]
    finally:
        conn.close()

    # Summary
    print("\n=== Ingestion Summary ===")
    print("Documents by origin & source_type:")
    total_docs = 0
    for (origin, source_type), count in sorted(stats["by_origin_source"].items()):
        print(f"  {origin}/{source_type}: {count}")
        total_docs += count
    print(f"  TOTAL: {total_docs}")
    
    print(f"\nSkipped: {stats['skipped']}")
    for reason, count in sorted(stats["skipped_reasons"].items()):
        print(f"  {reason}: {count}")
    
    print(f"No-text PDFs: {stats['no_text_pdfs']}")
    print(f"Quarantined chunks (from DB): {quarantine_count}")
    print(f"Errors: {stats['errors']}")

    # Print per-company counts
    print("\n=== Per-Company Document Counts ===")
    conn = get_db_connection()
    try:
        rows = conn.execute("""
            SELECT company, origin, source_type, COUNT(*) as cnt
            FROM documents
            WHERE company IS NOT NULL
            GROUP BY company, origin, source_type
            ORDER BY company, origin, source_type
        """).fetchall()
        for row in rows:
            print(f"  {row['company']} ({row['origin']}/{row['source_type']}): {row['cnt']}")
        
        # Also print total per company
        rows = conn.execute("""
            SELECT company, COUNT(*) as cnt
            FROM documents
            WHERE company IS NOT NULL
            GROUP BY company
            ORDER BY company
        """).fetchall()
        print("\n  Totals per company:")
        for row in rows:
            print(f"  {row['company']}: {row['cnt']}")
    finally:
        conn.close()

    # Print total documents and chunks
    conn = get_db_connection()
    try:
        total = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        print(f"\nTotal documents in DB: {total}")
        total_chunks = conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
        print(f"Total chunks in DB: {total_chunks}")
        print(f"Quarantined chunks in DB: {quarantine_count}")
    finally:
        conn.close()

    stats["total_documents"] = int(total)
    stats["total_chunks"] = int(total_chunks)
    return stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true", help="Run full local ingestion")
    parser.add_argument("--concurrent-test", action="store_true", help="Run concurrent write test")
    args = parser.parse_args()

    if args.all:
        ingest_local_dataset(run_concurrent_test=args.concurrent_test)
    else:
        print("Use --all to run full local ingestion")


if __name__ == "__main__":
    main()