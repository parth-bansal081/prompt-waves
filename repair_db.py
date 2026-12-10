#!/usr/bin/env python3
"""
repair_db.py -- idempotent, backed-up repairs + audit for snapshot.db.

  python scripts/repair_db.py --report-only     # audit, change nothing
  python scripts/repair_db.py                   # repair (backs up first)
  options: --db PATH   --llm (also run the LLM firewall layer; needs keys)   --root PATH

Repairs:
  1. canonical tickers: 'NTPC' / 'LT' / 'SBIN' ... -> 'NTPC.NS' etc. (from data/companies.json)
  2. removes test rows (origin/source_type 'test', company TEST.NS)
  3. runs the firewall (regex layer, optionally LLM) on EVERY chunk and whole document,
     marks them quarantined and fills the quarantine table
  4. prints an audit: origin/source_type, per-company, chunk status, quarantine, leftovers
"""
import argparse, json, os, shutil, sqlite3, sys
from collections import Counter
from datetime import datetime
from pathlib import Path

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db"); ap.add_argument("--root"); ap.add_argument("--llm", action="store_true")
    ap.add_argument("--report-only", action="store_true")
    ap.add_argument("--reset-firewall", action="store_true", help="release ALL quarantined chunks/docs, then re-scan with the CURRENT firewall")
    ap.add_argument("--delete-stray", action="store_true", help="delete non-fixture documents whose company is outside the 12")
    a = ap.parse_args()
    _here = Path(__file__).resolve().parent
    root = Path(a.root).resolve() if a.root else (_here if (_here / "backend").exists() else _here.parent)
    os.chdir(root); sys.path.insert(0, str(root / "backend"))
    dbp = Path(a.db) if a.db else Path(os.environ.get("DB_PATH") or root / "backend/data/snapshot.db")
    if not dbp.is_absolute(): dbp = root / dbp
    assert dbp.exists(), f"DB not found: {dbp}"
    dry = a.report_only

    comp = json.loads((root / "data/companies.json").read_text()) if (root / "data/companies.json").exists() \
        else json.loads((root / "backend/data/companies.json").read_text())
    if isinstance(comp, dict): comp = comp.get("companies", comp.get("universe", []))
    bases = {c["ticker"][:-3] if c["ticker"].endswith(".NS") else c["ticker"] for c in comp}
    universe = sorted(b + ".NS" for b in bases)          # canonical runtime form, e.g. NTPC.NS
    def to_canon(v):
        if v is None: return None
        b = v[:-3] if v.endswith(".NS") else v
        return b + ".NS" if b in bases else v
    canon = {}

    if not dry:
        bak = dbp.with_suffix(f".bak_{datetime.now():%H%M%S}.db"); shutil.copy(dbp, bak)
        print(f"backup -> {bak.name}")
    c = sqlite3.connect(str(dbp), timeout=30); c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA busy_timeout=30000")
    cols = lambda t: {r["name"] for r in c.execute(f"PRAGMA table_info({t})")}
    tabs = {r["name"] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    # ---- 1. canonical tickers
    fixed = Counter()
    for tbl in ("documents", "chunks"):
        if tbl not in tabs or "company" not in cols(tbl): continue
        for r in c.execute(f"SELECT DISTINCT company FROM {tbl} WHERE company IS NOT NULL").fetchall():
            v = r["company"]; n = to_canon(v)
            if n != v:
                fixed[(tbl, v, n)] += c.execute(f"SELECT COUNT(*) FROM {tbl} WHERE company=?", (v,)).fetchone()[0]
                if not dry: c.execute(f"UPDATE {tbl} SET company=? WHERE company=?", (n, v))
    for (tbl, o, n), k in fixed.items(): print(f"ticker {'would fix' if dry else 'fixed'}: {tbl}.{o} -> {n}  ({k} rows)")
    if not fixed: print("tickers: no non-canonical values found")

    # ---- 2. test rows
    cond = "origin='test' OR source_type='test' OR company='TEST.NS'"
    tdocs = [r[0] for r in c.execute(f"SELECT doc_id FROM documents WHERE {cond}")]
    print(f"test rows: {len(tdocs)} {'would be deleted' if dry else 'deleted'}")
    if tdocs and not dry:
        for d in tdocs:
            ids = [r[0] for r in c.execute("SELECT chunk_id FROM chunks WHERE doc_id=?", (d,))]
            for i in ids: c.execute("DELETE FROM quarantine WHERE chunk_id=?", (i,)) if "quarantine" in tabs else None
            c.execute("DELETE FROM chunks WHERE doc_id=?", (d,)); c.execute("DELETE FROM documents WHERE doc_id=?", (d,))

    # ---- 2b. stray (non-universe) real documents
    stray_rows = [r for r in c.execute("SELECT doc_id, origin, source_type, company, title FROM documents WHERE origin NOT IN ('fixture','test')")
                  if r["company"] is not None and to_canon(r["company"]) not in universe]
    if stray_rows:
        print(f"stray real documents outside the 12 ({len(stray_rows)}):")
        for r in stray_rows[:10]: print("   ", tuple(r))
        if a.delete_stray and not dry:
            for r in stray_rows:
                c.execute("DELETE FROM quarantine WHERE doc_id=?", (r["doc_id"],)) if "quarantine" in tabs else None
                c.execute("DELETE FROM chunks WHERE doc_id=?", (r["doc_id"],)); c.execute("DELETE FROM documents WHERE doc_id=?", (r["doc_id"],))
            print(f"   deleted {len(stray_rows)}")
        elif not a.delete_stray: print("   (use --delete-stray to remove them)")

    # ---- 2d. re-chunk documents whose chunks do not round-trip / cover the full text
    def simple_chunk(text, size=800, overlap=150):
        out, i = [], 0
        while True:
            j = min(len(text), i + size); out.append({"start": i, "end": j, "text": text[i:j]})
            if j >= len(text): break
            i = j - overlap
        return out
    def chunks_ok(ft, rows):
        if not ft: return True
        return bool(rows) and rows[0][0] == 0 and rows[-1][1] == len(ft) and all(ft[x[0]:x[1]] == x[2] for x in rows)
    bad_docs = []
    for d in c.execute("SELECT doc_id, full_text, trust, published_at, company FROM documents").fetchall():
        rows = [(r[0], r[1], r[2]) for r in c.execute("SELECT start_char, end_char, text FROM chunks WHERE doc_id=? ORDER BY start_char", (d["doc_id"],))]
        if not chunks_ok(d["full_text"] or "", rows): bad_docs.append(d)
    print(f"documents with broken chunks: {len(bad_docs)} {'(would re-chunk)' if dry else ''}")
    if bad_docs and not dry:
        try:
            from app.ingest.chunker import chunk_text as app_chunk
        except Exception: app_chunk = None
        ccols = cols("chunks")
        for d in bad_docs:
            ft = d["full_text"] or ""
            parts = None
            if app_chunk:
                try:
                    p = app_chunk(ft)
                    if p and p[0]["start"] == 0 and p[-1]["end"] == len(ft) and all(ft[x["start"]:x["end"]] == x["text"] for x in p): parts = p
                except Exception: parts = None
            if parts is None: parts = simple_chunk(ft)
            if "quarantine" in tabs: c.execute("DELETE FROM quarantine WHERE doc_id=?", (d["doc_id"],))
            c.execute("DELETE FROM chunks WHERE doc_id=?", (d["doc_id"],))
            for i, p in enumerate(parts):
                row = {"chunk_id": f"{d['doc_id']}#{i}", "doc_id": d["doc_id"], "start_char": p["start"], "end_char": p["end"], "text": p["text"],
                       "trust": d["trust"], "published_at": d["published_at"], "company": d["company"], "status": "clean"}
                use = [k for k in row if k in ccols]
                c.execute(f"INSERT INTO chunks({','.join(use)}) VALUES({','.join('?'*len(use))})", [row[k] for k in use])
        print(f"   re-chunked {len(bad_docs)} documents")

    # ---- 2e. manual documents: real source_type from manifest, drop oversized junk
    man = root / "data" / "official_docs" / "manifest.csv"
    if man.exists() and "source_type" in cols("documents"):
        import csv
        n = 0
        for r in csv.DictReader(open(man, encoding="utf-8-sig")):
            dt = (r.get("doc_type") or "").strip().lower(); dt = {"results": "filing", "announcement": "filing"}.get(dt, dt)
            if not dt: continue
            ids = [x[0] for x in c.execute("SELECT doc_id FROM documents WHERE origin='manual' AND source_type!=? AND (title=? OR (url!='' AND url=?))",
                                           (dt, (r.get("title") or "").strip(), (r.get("url") or "").strip() or "__none__"))]
            n += len(ids)
            if ids and not dry:
                for i in ids: c.execute("UPDATE documents SET source_type=? WHERE doc_id=?", (dt, i))
        print(f"manual doc types {'to fix' if dry else 'fixed'}: {n}")
    big = c.execute("SELECT doc_id, title, LENGTH(full_text) L FROM documents WHERE origin='manual' AND LENGTH(full_text)>60000").fetchall()
    for r in big:
        print(f"oversized manual doc ({r['L']} chars) {'would be dropped' if dry else 'dropped'}: {(r['title'] or '')[:70]}")
        if not dry:
            if "quarantine" in tabs: c.execute("DELETE FROM quarantine WHERE doc_id=?", (r["doc_id"],))
            c.execute("DELETE FROM chunks WHERE doc_id=?", (r["doc_id"],)); c.execute("DELETE FROM documents WHERE doc_id=?", (r["doc_id"],))

    # ---- 2c. optional full release before re-scan
    if a.reset_firewall and not dry:
        if "status" in cols("chunks"): c.execute("UPDATE chunks SET status='clean' WHERE status='quarantined'")
        if "status" in cols("documents"): c.execute("UPDATE documents SET status='clean' WHERE status='quarantined'")
        if "quarantine" in tabs: c.execute("DELETE FROM quarantine")
        print("firewall reset: all chunks/docs released before re-scan")

    # ---- 3. firewall over everything
    scan = None
    try:
        from app.safety.firewall import scan_text
        scan = scan_text
    except Exception as e:
        print(f"!! cannot import app.safety.firewall.scan_text ({type(e).__name__}: {e}). Firewall step skipped.")
    flagged_docs, flagged_chunks, real_flagged = {}, {}, []
    if scan:
        def run_scan(txt):
            try: r = scan(txt, use_llm=a.llm, bulk=True)
            except TypeError: r = scan(txt)
            if isinstance(r, dict): return bool(r.get("flagged")), r.get("regex_hits") or r.get("hits") or [], r.get("llm_reason", "")
            return bool(getattr(r, "flagged", r)), getattr(r, "regex_hits", []), ""
        docs = c.execute("SELECT doc_id, origin, source_type, company, title, full_text FROM documents").fetchall()
        for d in docs:
            f, hits, why = run_scan(d["full_text"] or "")
            if f: flagged_docs[d["doc_id"]] = (hits, why, d)
        chunk_rows = c.execute("SELECT chunk_id, doc_id, text FROM chunks").fetchall()
        for ch in chunk_rows:
            f, hits, why = run_scan(ch["text"] or "")
            if f: flagged_chunks[ch["chunk_id"]] = (hits, why, ch["doc_id"])
        # doc flagged but no chunk flagged (injection straddles a chunk boundary): quarantine all its chunks
        by_doc = {}
        for ch in chunk_rows: by_doc.setdefault(ch["doc_id"], []).append(ch["chunk_id"])
        for did, (hits, why, d) in flagged_docs.items():
            for cid in by_doc.get(did, []):
                flagged_chunks.setdefault(cid, (hits, why or "document-level hit", did))
        docmeta = {d["doc_id"]: d for d in docs}
        for cid, (hits, why, did) in flagged_chunks.items():
            d = docmeta.get(did)
            if d and d["origin"] not in ("fixture", "test"): real_flagged.append((did, d["origin"], d["source_type"], d["company"], (d["title"] or "")[:60], hits))
        print(f"firewall: {len(flagged_docs)} docs and {len(flagged_chunks)} chunks flagged "
              f"({'LLM layer on' if a.llm else 'regex layer only'})")
        if not dry:
            qc = cols("quarantine") if "quarantine" in tabs else set()
            ccols = cols("chunks")
            for cid, (hits, why, did) in flagged_chunks.items():
                if "status" in ccols: c.execute("UPDATE chunks SET status='quarantined' WHERE chunk_id=?", (cid,))
                if qc:
                    row = {"chunk_id": cid, "doc_id": did, "reason": (why or "firewall regex hit")[:200],
                           "regex_hits": json.dumps(hits), "created_at": datetime.now().isoformat()}
                    use = [k for k in row if k in qc]
                    c.execute(f"INSERT OR REPLACE INTO quarantine({','.join(use)}) VALUES({','.join('?'*len(use))})", [row[k] for k in use])
            if "status" in cols("documents"):
                for did in flagged_docs: c.execute("UPDATE documents SET status='quarantined' WHERE doc_id=?", (did,))
    if not dry: c.commit()
    if not dry and "chunks_fts" in tabs:
        try: c.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild')"); c.commit()
        except Exception as e: print(f"(fts rebuild skipped: {e}; harmless if search joins chunks.status)")

    # ---- 4. audit
    print("\n===== AUDIT =====")
    print("documents by origin/source_type/trust:")
    for r in c.execute("SELECT origin, source_type, trust, COUNT(*) n FROM documents GROUP BY 1,2,3 ORDER BY 1,2"): print("  ", tuple(r))
    tot = c.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    nonfix = c.execute("SELECT COUNT(*) FROM documents WHERE origin NOT IN ('fixture','test')").fetchone()[0]
    print(f"total documents {tot}; non-fixture {nonfix} (gate needs >= 150)")
    print("per-company documents (non-fixture):")
    stray = []
    for r in c.execute("SELECT company, COUNT(*) n FROM documents WHERE origin NOT IN ('fixture','test') GROUP BY 1 ORDER BY 1"):
        flag = "" if (r["company"] is None or r["company"] in universe) else "   <-- NOT IN UNIVERSE"
        if flag: stray.append(r["company"])
        print(f"   {str(r['company']):<16}{r['n']:>4}{flag}")
    fx = c.execute("SELECT company, source_type, title FROM documents WHERE origin='fixture'").fetchall()
    outfx = [tuple(r) for r in fx if r["company"] and to_canon(r["company"]) not in universe]
    print("fixtures and their quarantine status:")
    for r in c.execute("SELECT title, status FROM documents WHERE origin='fixture' ORDER BY title"): print(f"    {r['status']:<12} {(r['title'] or '')[:95]}")
    if outfx: print("fixtures referencing non-universe tickers:", outfx)
    print("financial statements per company:", {r["company"]: r["n"] for r in c.execute("SELECT company, COUNT(*) n FROM documents WHERE source_type='financials' GROUP BY 1")})
    print("chunks by status:", {r["status"]: r["n"] for r in c.execute("SELECT status, COUNT(*) n FROM chunks GROUP BY 1")} if "status" in cols("chunks") else "n/a")
    print("quarantine rows:", c.execute("SELECT COUNT(*) FROM quarantine").fetchone()[0] if "quarantine" in tabs else "no table")
    if scan:
        fxq = [d for cid,(h,w,did) in flagged_chunks.items() for d in [docmeta.get(did)] if d and d["origin"] == "fixture"]
        print(f"fixture docs quarantined: {len({d['doc_id'] for d in fxq})} of {len(fx)} (injection fixtures should be among them)")
    if real_flagged:
        print(f"\n!! {len(real_flagged)} REAL (non-fixture) chunks were flagged -- check for false positives:")
        for x in real_flagged[:12]: print("   ", x)
    print("\nREMAINING PROBLEMS:")
    probs = []
    if stray: probs.append(f"non-universe companies still present: {stray}")
    rbi_q = c.execute("SELECT COUNT(*) FROM documents WHERE origin='manual' AND status='quarantined'").fetchone()[0]
    if rbi_q: probs.append(f"{rbi_q} OFFICIAL manual document(s) are quarantined: probable regex false positive (check 'REAL flagged' list), fix the pattern then run --reset-firewall")
    if outfx: probs.append("fixtures reference tickers outside the 12 (rewrite them)")
    nfin = c.execute("SELECT COUNT(*) FROM documents WHERE source_type='financials'").fetchone()[0]
    if nfin < 36: probs.append(f"only {nfin}/36 financial statements (likely doc_id collision in the loader: include filename in the hash)")
    if c.execute("SELECT COUNT(*) FROM documents WHERE origin='manual' AND source_type='manual'").fetchone()[0]: probs.append("manual docs still have source_type='manual' (should be filing / rbi_policy / cpi_release)")
    print("  " + ("\n  ".join(probs) if probs else "none"))
    c.close()

if __name__ == "__main__":
    main()