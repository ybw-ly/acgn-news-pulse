# -*- coding: utf-8 -*-
"""Crawl Bangumi 1970+ catalog into SQLite (resumable).

  python scripts/crawl_catalog.py --status
  python scripts/crawl_catalog.py --types 2,6 --workers 5 --max-pages 200
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

from db import connect, init_db, kv_get  # noqa: E402
from catalog import crawl as crawl_mod  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--types", default="2,6")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-pages", type=int, default=0)
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    init_db()
    conn = connect()
    try:
        if a.status:
            prog = kv_get(conn, "catalog_crawl_progress", {}) or {}
            print(json.dumps({
                "summary": crawl_mod.progress_summary(prog),
                "total_rows": conn.execute("SELECT COUNT(*) FROM catalog").fetchone()[0],
            }, ensure_ascii=False))
            return 0
        types = [int(x) for x in a.types.split(",") if x.strip()]

        def cb(info: dict) -> None:
            if info.get("phase") in ("plan", "planned") or int(info.get("pages_done") or 0) % 20 == 0:
                print(json.dumps(info, ensure_ascii=False), flush=True)

        res = crawl_mod.crawl(conn, types, workers=a.workers, max_pages=a.max_pages,
                              reset=a.reset, on_progress=cb)
        print("DONE", json.dumps(res, ensure_ascii=False), flush=True)
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
