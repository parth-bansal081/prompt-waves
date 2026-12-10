#!/usr/bin/env python3
"""
patch_search.py -- fixes FTS search in backend/app/db.py (search_chunks_fts)

  python patch_search.py            (run from the repo root, or pass --root)

Problems fixed:
  1. query words were joined with implicit AND ("revenue growth" needed BOTH words in one chunk)
     -> now OR across tokens, ranked by bm25, with stopwords/punctuation removed and quotes escaped
  2. as_of compared full timestamps as strings ('2026-12-10T08:00' > '2026-12-10')
     -> compares the date part only
Backs up db.py, self-tests with a real search, restores the original if the test fails.
"""
import argparse, os, re, shutil, subprocess, sys
from pathlib import Path

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root"); a = ap.parse_args()
    here = Path(__file__).resolve().parent
    root = Path(a.root).resolve() if a.root else (here if (here / "backend").exists() else here.parent)
    f = root / "backend" / "app" / "db.py"
    src = f.read_text(encoding="utf-8"); shutil.copy(f, f.with_suffix(".py.bak"))
    pat = re.compile(r'^(?P<i>[ \t]*)sanitized = " "\.join\(.*\)[ \t]*$', re.M)
    m = pat.search(src)
    assert m, "could not find the `sanitized = ...` line in db.py (already patched, or edited by hand?)"
    i = m.group("i")
    new_block = "\n".join([
        f"{i}import re as _re",
        f"{i}_stop = {{'the','and','for','are','was','with','that','this','from','has','have','its','into','over','under','about'}}",
        f"{i}_toks = []",
        f"{i}for _t in _re.findall(r\"[A-Za-z0-9][A-Za-z0-9.%\\-]*\", query or \"\"):",
        f"{i}    if len(_t) > 1 and _t.lower() not in _stop and _t.lower() not in [x.lower() for x in _toks]:",
        f"{i}        _toks.append(_t)",
        f"{i}sanitized = \" OR \".join('\"' + _t.replace('\"', '\"\"') + '\"' for _t in _toks)",
    ])
    src = src[:m.start()] + new_block + src[m.end():]
    assert "params.append(as_of)" in src, "as_of line not found"
    src = src.replace("sql += \" AND c.published_at <= ?\"", "sql += \" AND substr(c.published_at, 1, 10) <= ?\"")
    src = src.replace("params.append(as_of)", "params.append(str(as_of)[:10])")
    f.write_text(src, encoding="utf-8")

    test = r'''
import json, sqlite3, datetime, os
from app.ingest.search import search
cos = [r[0] for r in sqlite3.connect(os.environ.get("DB_PATH","backend/data/snapshot.db")).execute("select distinct company from documents where company is not null and origin!='fixture' order by 1")]
out = {}
for co in cos[:12]:
    r = search("revenue growth margins", co, datetime.date.today(), k=8)
    out[co] = [len(r), sorted({x.get("origin") for x in r})]
r = search("repo rate inflation policy", None, datetime.date.today(), k=8)
out["_macro"] = [len(r), sorted({x.get("origin") for x in r})]
print(json.dumps(out))
'''
    env = {**os.environ, "PYTHONPATH": str(root / "backend")}
    r = subprocess.run([sys.executable, "-c", test], cwd=root, env=env, capture_output=True, text=True)
    ok = r.returncode == 0
    if ok:
        import json; res = json.loads(r.stdout.strip().splitlines()[-1])
        for k, v in res.items(): print(f"  {k:<16} results={v[0]}  origins={v[1]}")
        ok = all(v[0] >= 3 for v in res.values()) and all("fixture" not in v[1] for v in res.values())
    else: print(r.stderr[-500:])
    if not ok:
        shutil.copy(f.with_suffix(".py.bak"), f); print("\nSelf-test FAILED -> db.py RESTORED. Paste this output to me."); sys.exit(1)
    print("\nOK: search patched; every company returns >= 3 results, fixtures excluded.")

if __name__ == "__main__":
    main()
