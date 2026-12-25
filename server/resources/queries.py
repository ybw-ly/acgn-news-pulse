# -*- coding: utf-8 -*-
"""Read-side queries for the resource channel."""
from __future__ import annotations

import json
from typing import Any

from db import kv_get


def _item(row) -> dict[str, Any]:
    try:
        links = json.loads(row["links"] or "[]")
    except Exception:
        links = []
    return {
        "id": row["id"],
        "work_id": row["work_id"],
        "work_title": row["work_title"],
        "work_title_zh": row["work_title_zh"],
        "work_cover": row["cover_url"],
        "bgm_id": row["bgm_id"],
        "source_id": row["source_id"],
        "source_name": row["source_name"],
        "raw_title": row["raw_title"],
        "title": row["title"],
        "season": row["season"],
        "episode": row["episode"],
        "group_name": row["group_name"],
        "quality": row["quality"],
        "lang": row["lang"],
        "size": row["size"],
        "links": links,
        "page_url": row["page_url"],
        "published_at": row["published_at"],
        "fetched_at": row["fetched_at"],
        "alive": row["alive"],
    }


def query_resources(conn, qs: dict[str, Any]) -> dict[str, Any]:
    try:
        limit = max(1, min(1000, int(qs.get("limit") or 50)))
    except Exception:
        limit = 50
    try:
        offset = max(0, int(qs.get("offset") or 0))
    except Exception:
        offset = 0
    where = ["r.hidden=0"]
    params: list[Any] = []
    q = (qs.get("q") or "").strip()
    if q:
        where.append("(r.raw_title LIKE ? OR r.title LIKE ? OR w.title LIKE ? OR w.title_zh LIKE ? OR w.alt_titles LIKE ? OR r.group_name LIKE ?)")
        like = f"%{q}%"
        params += [like, like, like, like, like, like]
    source = (qs.get("source") or "").strip()
    if source:
        where.append("r.source_id=?")
        params.append(source)
    work = (qs.get("work") or "").strip()
    if work:
        where.append("r.work_id=?")
        params.append(work)
    where_sql = " AND ".join(where)
    total = conn.execute(
        "SELECT COUNT(*) FROM resources r JOIN works w ON w.id=r.work_id WHERE " + where_sql,
        params,
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT r.*, w.title AS work_title, w.title_zh AS work_title_zh, w.cover_url, w.bgm_id "
        "FROM resources r JOIN works w ON w.id=r.work_id WHERE " + where_sql +
        " ORDER BY r.published_at DESC, r.fetched_at DESC LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    src_facets = conn.execute(
        "SELECT r.source_id, COALESCE(s.name, r.source_name) AS name, COUNT(*) AS n "
        "FROM resources r LEFT JOIN resource_sources s ON s.id=r.source_id "
        "WHERE r.hidden=0 GROUP BY r.source_id ORDER BY n DESC"
    ).fetchall()
    works_count = conn.execute("SELECT COUNT(DISTINCT work_id) FROM resources WHERE hidden=0").fetchone()[0]
    return {
        "ok": True,
        "items": [_item(r) for r in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
        "facets": {
            "sources": [{"id": r["source_id"], "name": r["name"], "count": r["n"]} for r in src_facets],
            "works": works_count,
        },
    }


def get_work(conn, work_id: str) -> dict[str, Any]:
    w = conn.execute("SELECT * FROM works WHERE id=?", (work_id,)).fetchone()
    if not w:
        return {"ok": False, "error": "not found"}
    rows = conn.execute(
        "SELECT r.*, w.title AS work_title, w.title_zh AS work_title_zh, w.cover_url, w.bgm_id "
        "FROM resources r JOIN works w ON w.id=r.work_id "
        "WHERE r.work_id=? AND r.hidden=0 ORDER BY r.published_at DESC, r.fetched_at DESC",
        (work_id,),
    ).fetchall()
    try:
        alts = json.loads(w["alt_titles"] or "[]")
    except Exception:
        alts = []
    return {
        "ok": True,
        "work": {
            "id": w["id"], "title": w["title"], "title_zh": w["title_zh"], "title_orig": w["title_orig"],
            "alt_titles": alts, "bgm_id": w["bgm_id"], "cover_url": w["cover_url"],
        },
        "resources": [_item(r) for r in rows],
    }


def list_resource_sources(conn) -> dict[str, Any]:
    rows = conn.execute("SELECT * FROM resource_sources ORDER BY name").fetchall()
    out = [dict(r) for r in rows]
    summary = {
        "total": len(out),
        "enabled": sum(1 for x in out if x["enabled"]),
        "ok": sum(1 for x in out if x["last_status"] == "ok"),
        "error": sum(1 for x in out if x["last_status"] == "error"),
        "pending": sum(1 for x in out if not x["last_status"]),
    }
    return {"ok": True, "sources": out, "summary": summary, "last_run": kv_get(conn, "resources_last_run")}
