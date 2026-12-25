# -*- coding: utf-8 -*-
"""Read-side queries for the 1970+ Bangumi catalog."""
from __future__ import annotations

import json
from typing import Any

from db import kv_get
from catalog import crawl as crawl_mod


def _item(row) -> dict[str, Any]:
    try:
        tags = json.loads(row["tags"] or "[]")
    except Exception:
        tags = []
    try:
        meta_tags = json.loads(row["meta_tags"] or "[]")
    except Exception:
        meta_tags = []
    return {
        "id": row["id"],
        "subject_type": row["subject_type"],
        "platform": row["platform"],
        "category": row["category"],
        "region": row["region"],
        "name": row["name"],
        "name_cn": row["name_cn"],
        "summary": row["summary"],
        "date": row["date"],
        "year": row["year"],
        "cover_url": row["cover_url"],
        "score": row["score"],
        "rank": row["rank"],
        "eps": row["eps"],
        "tags": tags,
        "meta_tags": meta_tags,
        "status": row["status"],
    }


def _resource(row) -> dict[str, Any]:
    try:
        links = json.loads(row["links"] or "[]")
    except Exception:
        links = []
    return {
        "id": row["id"], "work_id": row["work_id"],
        "work_title": row["work_title"], "work_title_zh": row["work_title_zh"],
        "source_id": row["source_id"], "source_name": row["source_name"],
        "raw_title": row["raw_title"], "title": row["title"], "season": row["season"],
        "episode": row["episode"], "group_name": row["group_name"], "quality": row["quality"],
        "lang": row["lang"], "size": row["size"], "links": links,
        "page_url": row["page_url"], "published_at": row["published_at"],
    }


def query_catalog(conn, qs: dict[str, Any]) -> dict[str, Any]:
    try:
        limit = max(1, min(60, int(qs.get("limit") or 30)))
    except Exception:
        limit = 30
    try:
        offset = max(0, int(qs.get("offset") or 0))
    except Exception:
        offset = 0
    where = ["1=1"]
    params: list[Any] = []
    q = (qs.get("q") or "").strip()
    if q:
        like = f"%{q}%"
        where.append("(name LIKE ? OR name_cn LIKE ? OR tags LIKE ? OR meta_tags LIKE ?)")
        params += [like, like, like, like]
    category = (qs.get("category") or "").strip()
    if category:
        where.append("category=?")
        params.append(category)
    region = (qs.get("region") or "").strip()
    if region:
        where.append("region=?")
        params.append(region)
    status = (qs.get("status") or "").strip()
    if status:
        where.append("status=?")
        params.append(status)
    try:
        yf = int(qs.get("year_from") or 0)
    except Exception:
        yf = 0
    try:
        yt = int(qs.get("year_to") or 0)
    except Exception:
        yt = 0
    if yf:
        where.append("year >= ?")
        params.append(yf)
    if yt:
        where.append("year <= ?")
        params.append(yt)
    where_sql = " AND ".join(where)
    sort = (qs.get("sort") or "rank").strip()
    if sort == "score":
        order = "(score IS NULL), score DESC, (rank IS NULL), rank ASC"
    elif sort == "date":
        order = "(date=''), date DESC, (score IS NULL), score DESC"
    elif sort == "year":
        order = "(year IS NULL), year DESC, (score IS NULL), score DESC"
    else:
        order = "(rank IS NULL), rank = 0, rank ASC, (score IS NULL), score DESC"
    total = conn.execute("SELECT COUNT(*) FROM catalog WHERE " + where_sql, params).fetchone()[0]
    rows = conn.execute(
        "SELECT * FROM catalog WHERE " + where_sql + " ORDER BY " + order + " LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    cats = conn.execute("SELECT category, COUNT(*) n FROM catalog GROUP BY category ORDER BY n DESC").fetchall()
    regs = conn.execute("SELECT region, COUNT(*) n FROM catalog GROUP BY region ORDER BY n DESC").fetchall()
    stats = conn.execute("SELECT COUNT(*) n, MIN(year) y0, MAX(year) y1 FROM catalog").fetchone()
    return {
        "ok": True,
        "items": [_item(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "facets": {
            "categories": [{"name": r["category"], "count": r["n"]} for r in cats],
            "regions": [{"name": r["region"], "count": r["n"]} for r in regs],
            "year_min": stats["y0"], "year_max": stats["y1"], "catalog_total": stats["n"],
        },
    }


def get_catalog_item(conn, cid_raw: str) -> dict[str, Any]:
    try:
        cid = int(str(cid_raw).strip())
    except Exception:
        return {"ok": False, "error": "bad id"}
    row = conn.execute("SELECT * FROM catalog WHERE id=?", (cid,)).fetchone()
    if not row:
        return {"ok": False, "error": "not found"}
    item = _item(row)
    terms = []
    for t in (row["name_cn"], row["name"]):
        t = str(t or "").strip()
        if len(t) >= 2 and t not in terms:
            terms.append(t)
    clauses = ["w.bgm_id = ?"]
    params: list[Any] = [cid]
    for t in terms[:2]:
        like = f"%{t}%"
        clauses.append("(r.raw_title LIKE ? OR r.title LIKE ? OR w.title LIKE ? OR w.alt_titles LIKE ?)")
        params += [like, like, like, like]
    res_rows = conn.execute(
        "SELECT r.*, w.title AS work_title, w.title_zh AS work_title_zh FROM resources r "
        "JOIN works w ON w.id=r.work_id WHERE r.hidden=0 AND (" + " OR ".join(clauses) + ") "
        "ORDER BY r.published_at DESC LIMIT 40",
        params,
    ).fetchall()
    return {"ok": True, "item": item, "resources": [_resource(r) for r in res_rows], "matched": len(res_rows)}


def airing_catalog(conn, qs: dict[str, Any]) -> dict[str, Any]:
    try:
        limit = max(1, min(200, int(qs.get("limit") or 60)))
    except Exception:
        limit = 60
    where = ["c.status IN ('连载中','上映中','即将开播','即将上映')"]
    params: list[Any] = []
    category = (qs.get("category") or "").strip()
    if category:
        where.append("c.category=?")
        params.append(category)
    region = (qs.get("region") or "").strip()
    if region:
        where.append("c.region=?")
        params.append(region)
    where_sql = " AND ".join(where)
    rows = conn.execute(
        "SELECT c.*, (SELECT COUNT(*) FROM resources r JOIN works w ON w.id=r.work_id "
        "WHERE w.bgm_id=c.id AND r.hidden=0) AS res_count "
        "FROM catalog c WHERE " + where_sql +
        " ORDER BY (c.date=''), c.date DESC, (c.score IS NULL), c.score DESC LIMIT ?",
        params + [limit],
    ).fetchall()
    items = []
    for r in rows:
        it = _item(r)
        it["res_count"] = r["res_count"]
        items.append(it)
    cats = conn.execute(
        "SELECT category, COUNT(*) n FROM catalog WHERE status IN ('连载中','上映中','即将开播','即将上映') GROUP BY category ORDER BY n DESC"
    ).fetchall()
    return {
        "ok": True, "items": items,
        "total": conn.execute("SELECT COUNT(*) FROM catalog WHERE " + where_sql.replace("c.", ""), params).fetchone()[0] if category or region else conn.execute("SELECT COUNT(*) FROM catalog WHERE status IN ('连载中','上映中','即将开播','即将上映')").fetchone()[0],
        "facets": {"categories": [{"name": r["category"], "count": r["n"]} for r in cats]},
    }


def catalog_stats(conn) -> dict[str, Any]:
    prog = kv_get(conn, crawl_mod.PROGRESS_KEY, {}) or {}
    row = conn.execute("SELECT COUNT(*) n, MIN(year) y0, MAX(year) y1, MAX(updated_at) upd FROM catalog").fetchone()
    cats = conn.execute("SELECT category, COUNT(*) n FROM catalog GROUP BY category ORDER BY n DESC").fetchall()
    regs = conn.execute("SELECT region, COUNT(*) n FROM catalog GROUP BY region ORDER BY n DESC").fetchall()
    return {
        "ok": True,
        "total": row["n"], "year_min": row["y0"], "year_max": row["y1"], "updated_at": row["upd"],
        "categories": [{"name": r["category"], "count": r["n"]} for r in cats],
        "regions": [{"name": r["region"], "count": r["n"]} for r in regs],
        "crawl": crawl_mod.progress_summary(prog),
    }
