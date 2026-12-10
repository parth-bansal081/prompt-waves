import sqlite3
import json
import hashlib
import time
import random
from pathlib import Path
from typing import Optional, List, Dict, Any
from datetime import datetime, timezone
from contextlib import contextmanager

from app.config import settings


def _get_connection() -> sqlite3.Connection:
    """Create a new connection with WAL mode and busy timeout."""
    Path(settings.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.DB_PATH, timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA wal_autocheckpoint=1000")
    return conn


def _execute_with_retry(conn: sqlite3.Connection, sql: str, params: tuple = (), max_retries: int = 5):
    """Execute SQL with retry on 'database is locked' errors."""
    for attempt in range(max_retries):
        try:
            return conn.execute(sql, params)
        except sqlite3.OperationalError as e:
            if "database is locked" in str(e) and attempt < max_retries - 1:
                wait_time = (2 ** attempt) * 0.1 + random.uniform(0, 0.05)
                time.sleep(wait_time)
                continue
            raise
    return conn.execute(sql, params)


def get_db_connection() -> sqlite3.Connection:
    """Get a new database connection with WAL mode and busy timeout."""
    return _get_connection()


def verify_fts5():
    conn = get_db_connection()
    try:
        conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS _fts5_test USING fts5(x)")
        conn.execute("DROP TABLE _fts5_test")
    except sqlite3.OperationalError as e:
        raise RuntimeError("SQLite FTS5 extension not available") from e
    finally:
        conn.close()


def init_db():
    verify_fts5()
    conn = get_db_connection()
    try:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS documents (
            doc_id TEXT PRIMARY KEY,
            company TEXT,
            source_type TEXT,
            trust INTEGER,
            source_name TEXT,
            url TEXT,
            title TEXT,
            published_at TEXT,
            fetched_at TEXT,
            full_text TEXT,
            origin TEXT,
            declared_type TEXT,
            status TEXT DEFAULT 'clean'
        );

        CREATE TABLE IF NOT EXISTS chunks (
            chunk_id TEXT PRIMARY KEY,
            doc_id TEXT,
            start_char INTEGER,
            end_char INTEGER,
            text TEXT,
            trust INTEGER,
            published_at TEXT,
            company TEXT,
            status TEXT DEFAULT 'clean'
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            text,
            content=chunks,
            content_rowid=rowid
        );

        CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
            INSERT INTO chunks_fts(rowid, text) VALUES (new.rowid, new.text);
        END;

        CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
            INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
        END;

        CREATE TRIGGER IF NOT EXISTS chunks_au AFTER UPDATE ON chunks BEGIN
            INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
            INSERT INTO chunks_fts(rowid, text) VALUES (new.rowid, new.text);
        END;

        CREATE TABLE IF NOT EXISTS quarantine (
            chunk_id TEXT PRIMARY KEY,
            doc_id TEXT,
            reason TEXT,
            regex_hits TEXT,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS claims (
            claim_id TEXT PRIMARY KEY,
            run_id TEXT,
            company TEXT,
            text TEXT,
            citation_json TEXT,
            trust INTEGER,
            status TEXT,
            reject_reason TEXT
        );

        CREATE TABLE IF NOT EXISTS feed_items (
            item_id TEXT PRIMARY KEY,
            doc_id TEXT,
            verdict TEXT,
            reasons_json TEXT,
            injection INTEGER,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS forecasts (
            company TEXT,
            as_of TEXT,
            run_id TEXT,
            json TEXT,
            PRIMARY KEY (company, as_of, run_id)
        );

        CREATE TABLE IF NOT EXISTS portfolio_runs (
            run_id TEXT PRIMARY KEY,
            created_at TEXT,
            json TEXT
        );

        CREATE TABLE IF NOT EXISTS llm_cache (
            key TEXT PRIMARY KEY,
            response TEXT,
            model TEXT,
            created_at TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_chunks_doc_id ON chunks(doc_id);
        CREATE INDEX IF NOT EXISTS idx_chunks_company ON chunks(company);
        CREATE INDEX IF NOT EXISTS idx_chunks_published ON chunks(published_at);
        CREATE INDEX IF NOT EXISTS idx_documents_company ON documents(company);
        CREATE INDEX IF NOT EXISTS idx_documents_published ON documents(published_at);
        """)
        conn.commit()
    finally:
        conn.close()


@contextmanager
def transaction():
    conn = get_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def upsert_document(doc: Dict[str, Any]) -> str:
    conn = get_db_connection()
    try:
        _execute_with_retry(conn, """
            INSERT INTO documents (doc_id, company, source_type, trust, source_name, url, title,
                                   published_at, fetched_at, full_text, origin, declared_type, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(doc_id) DO UPDATE SET
                company=excluded.company,
                source_type=excluded.source_type,
                trust=excluded.trust,
                source_name=excluded.source_name,
                url=excluded.url,
                title=excluded.title,
                published_at=excluded.published_at,
                fetched_at=excluded.fetched_at,
                full_text=excluded.full_text,
                origin=excluded.origin,
                declared_type=excluded.declared_type,
                status=excluded.status
        """, (
            doc["doc_id"], doc.get("company"), doc["source_type"], doc["trust"],
            doc.get("source_name"), doc.get("url"), doc.get("title"),
            doc.get("published_at"), doc.get("fetched_at"), doc["full_text"],
            doc.get("origin"), doc.get("declared_type"), doc.get("status", "clean")
        ))
        conn.commit()
        return doc["doc_id"]
    finally:
        conn.close()


def upsert_chunks(chunks: List[Dict[str, Any]]):
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        for chunk in chunks:
            _execute_with_retry(conn, """
                INSERT INTO chunks (chunk_id, doc_id, start_char, end_char, text, trust,
                                    published_at, company, status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(chunk_id) DO UPDATE SET
                    doc_id=excluded.doc_id,
                    start_char=excluded.start_char,
                    end_char=excluded.end_char,
                    text=excluded.text,
                    trust=excluded.trust,
                    published_at=excluded.published_at,
                    company=excluded.company,
                    status=excluded.status
            """, (
                chunk["chunk_id"], chunk["doc_id"], chunk["start_char"], chunk["end_char"],
                chunk["text"], chunk["trust"], chunk.get("published_at"),
                chunk.get("company"), chunk.get("status", "clean")
            ))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_doc(doc_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM documents WHERE doc_id = ?", (doc_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_chunk(chunk_id: str) -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT * FROM chunks WHERE chunk_id = ?", (chunk_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def search_chunks_fts(query: str, company: Optional[str] = None, as_of: Optional[str] = None,
                      k: int = 8, min_trust: int = 1, demo: bool = False) -> List[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        import re as _re
        _stop = {'the','and','for','are','was','with','that','this','from','has','have','its','into','over','under','about'}
        _toks = []
        for _t in _re.findall(r"[A-Za-z0-9][A-Za-z0-9.%\-]*", query or ""):
            if len(_t) > 1 and _t.lower() not in _stop and _t.lower() not in [x.lower() for x in _toks]:
                _toks.append(_t)
        sanitized = " OR ".join('"' + _t.replace('"', '""') + '"' for _t in _toks)
        if not sanitized:
            return []

        sql = """
            SELECT c.chunk_id, c.doc_id, c.text, c.trust, c.published_at,
                   c.start_char, c.end_char,
                   d.source_name, d.url, d.origin
            FROM chunks_fts f
            JOIN chunks c ON c.rowid = f.rowid
            JOIN documents d ON d.doc_id = c.doc_id
            WHERE chunks_fts MATCH ?
              AND c.status = 'clean'
              AND d.status = 'clean'
              AND c.trust >= ?
        """
        params = [sanitized, min_trust]

        if not demo:
            sql = sql + " AND d.origin != 'fixture'"

        if company:
            sql += " AND (c.company = ? OR c.company IS NULL)"
            params = [sanitized, min_trust, company]
        else:
            params = [sanitized, min_trust]

        if as_of:
            sql += " AND substr(c.published_at, 1, 10) <= ?"
            params.append(str(as_of)[:10])

        sql += " ORDER BY bm25(chunks_fts) LIMIT ?"
        params.append(k)

        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def upsert_llm_cache(key: str, response: str, model: str):
    conn = get_db_connection()
    try:
        _execute_with_retry(conn, """
            INSERT INTO llm_cache (key, response, model, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET response=excluded.response, model=excluded.model
        """, (key, response, model, datetime.now(timezone.utc).isoformat()))
        conn.commit()
    finally:
        conn.close()


def get_llm_cache(key: str) -> Optional[str]:
    conn = get_db_connection()
    try:
        row = conn.execute("SELECT response FROM llm_cache WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None
    finally:
        conn.close()


def make_doc_id(url_or_filename: str, published_at: str) -> str:
    return hashlib.sha256(f"{url_or_filename}|{published_at}".encode()).hexdigest()[:16]


def make_chunk_id(doc_id: str, index: int) -> str:
    return f"{doc_id}#{index}"


def insert_quarantine(chunk_id: str, doc_id: str, reason: str, regex_hits: str, conn: Optional[sqlite3.Connection] = None):
    """Insert quarantine record. If conn is provided, use it; otherwise create new connection."""
    close_conn = False
    if conn is None:
        conn = get_db_connection()
        close_conn = True
    try:
        if close_conn:
            conn.execute("BEGIN IMMEDIATE")
        _execute_with_retry(conn, """
            INSERT INTO quarantine (chunk_id, doc_id, reason, regex_hits, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(chunk_id) DO UPDATE SET reason=excluded.reason, regex_hits=excluded.regex_hits
        """, (chunk_id, doc_id, reason, regex_hits, datetime.now(timezone.utc).isoformat()))
        if close_conn:
            conn.commit()
    except Exception:
        if close_conn:
            conn.rollback()
        raise
    finally:
        if close_conn:
            conn.close()


def insert_claim(claim: Dict[str, Any]):
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        _execute_with_retry(conn, """
            INSERT INTO claims (claim_id, run_id, company, text, citation_json, trust, status, reject_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(claim_id) DO UPDATE SET
                run_id=excluded.run_id, company=excluded.company, text=excluded.text,
                citation_json=excluded.citation_json, trust=excluded.trust,
                status=excluded.status, reject_reason=excluded.reject_reason
        """, (
            claim["claim_id"], claim["run_id"], claim["company"], claim["text"],
            json.dumps(claim["citation"]), claim["trust"], claim["status"],
            claim.get("reject_reason")
        ))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def insert_feed_item(item: Dict[str, Any]):
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        _execute_with_retry(conn, """
            INSERT INTO feed_items (item_id, doc_id, verdict, reasons_json, injection, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(item_id) DO UPDATE SET
                doc_id=excluded.doc_id, verdict=excluded.verdict,
                reasons_json=excluded.reasons_json, injection=excluded.injection
        """, (
            item["item_id"], item["doc_id"], item["verdict"],
            json.dumps(item["reasons"]), int(item["injection"]), item["created_at"]
        ))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def upsert_forecast(company: str, as_of: str, run_id: str, forecast_json: str):
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        _execute_with_retry(conn, """
            INSERT INTO forecasts (company, as_of, run_id, json)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(company, as_of, run_id) DO UPDATE SET json=excluded.json
        """, (company, as_of, run_id, forecast_json))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_forecast(company: str, as_of: str, run_id: str = "latest") -> Optional[Dict[str, Any]]:
    conn = get_db_connection()
    try:
        if run_id == "latest":
            row = conn.execute("""
                SELECT json FROM forecasts 
                WHERE company = ? AND as_of = ?
                ORDER BY run_id DESC LIMIT 1
            """, (company, as_of)).fetchone()
        else:
            row = conn.execute("""
                SELECT json FROM forecasts 
                WHERE company = ? AND as_of = ? AND run_id = ?
            """, (company, as_of, run_id)).fetchone()
        if row:
            return json.loads(row[0])
        return None
    finally:
        conn.close()


def upsert_portfolio_run(run_id: str, portfolio_json: str):
    conn = get_db_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        _execute_with_retry(conn, """
            INSERT INTO portfolio_runs (run_id, created_at, json)
            VALUES (?, ?, ?)
            ON CONFLICT(run_id) DO UPDATE SET json=excluded.json
        """, (run_id, datetime.now(timezone.utc).isoformat(), portfolio_json))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()