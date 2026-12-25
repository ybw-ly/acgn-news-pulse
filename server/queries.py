# -*- coding: utf-8 -*-
"""Read-side queries: article list with filters/facets, pulse stats, briefing."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from common import iso, iso_ago, locale_hour, parse_date, utcnow
from classify import ENTITY_KIND
from lexicon import (CATEGORIES, CATEGORY_LABELS, CATEGORY_ORDER, TAG_LABELS, ZONE_LABELS)

WINDOW_HOURS = {"6h": 6, "24h": 24, "48h": 48, "72h": 72, "7d": 168, "30d": 720}


def parse_window(value: str | None) -> str:
    v = (value or "24h").strip().lower()
    return v if v in WINDOW_HOURS else "24h"


def _esc_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def parse_bool(v) -> bool:
    return str(v or "").strip().lower() in ("1", "true", "yes", "on")


def article_dict(row) -> dict:
    def _loads(text, default):
        try:
            val = json.loads(text) if text else default
            return val if val is not None else default
        except Exception:
            return default
    return {
        "id": row["id"],
        "url": row["url"],
        "title": row["title"],
        "title_zh": row["title_zh"] or "",
        "summary": row["summary"] or "",
        "summary_zh": row["summary_zh"] or "",
        "image": row["image_url"] or "",
        "source_id": row["source_id"],
        "source_name": row["source_name"] or row["source_id"],
        "publisher": row["publisher"] or "",
        "lang": row["lang"],
        "zone": row["zone"],
        "category": row["category"],
        "category_label": CATEGORY_LABELS.get(row["category"], row["category"]),
        "tags": _loads(row["tags"], []),
        "entities": _loads(row["entities"], []),
        "author": row["author"] or "",
        "published_at": row["published_at"],
        "fetched_at": row["fetched_at"],
        "weight": row["weight"],
        "translated": row["translated"],
    }


def _where(window: str, category: str = "", tag: str = "", zone: str = "", source: str = "",
           lang: str = "", q: str = "", kind: str = "") -> tuple[str, list]:
    clauses = ["a.hidden=0", "a.published_at >= ?", "a.published_at <= ?"]
    params: list = [iso_ago(hours=WINDOW_HOURS[window]), iso(utcnow() + timedelta(hours=1))]
    if category and category in CATEGORIES:
        clauses.append("a.category = ?")
        params.append(category)
    if tag:
        clauses.append("a.tags LIKE ? ESCAPE '\\'")
        params.append(f'%"{_esc_like(tag)}"%')
    if zone:
        clauses.append("a.zone = ?")
        params.append(zone)
    if source:
        clauses.append("a.source_id = ?")
        params.append(source)
    if lang:
        clauses.append("a.lang = ?")
        params.append(lang)
    if kind == "official":
        clauses.append("s.kind = 'official'")
    elif kind == "media":
        clauses.append("s.kind IN ('media','database')")
    elif kind == "industry":
        clauses.append("s.kind = 'industry'")
    terms = [t for t in (q or "").strip().split() if t][:6]
    for term in terms:
        like = f"%{_esc_like(term)}%"
        clauses.append("(a.title LIKE ? ESCAPE '\\' OR a.title_zh LIKE ? ESCAPE '\\' OR a.summary LIKE ? ESCAPE '\\' "
                       "OR a.summary_zh LIKE ? ESCAPE '\\' OR a.entities LIKE ? ESCAPE '\\' OR a.source_name LIKE ? ESCAPE '\\')")
        params.extend([like] * 6)
    return " AND ".join(clauses), params


def query_articles(conn, params: dict) -> dict:
    window = parse_window(params.get("window"))
    category = (params.get("category") or "").strip()
    tag = (params.get("tag") or "").strip()
    zone = (params.get("zone") or "").strip()
    source = (params.get("source") or "").strip()
    lang = (params.get("lang") or "").strip()
    q = (params.get("q") or "").strip()
    kind = (params.get("kind") or "").strip()
    sort = (params.get("sort") or "latest").strip()
    try:
        limit = max(1, min(100, int(params.get("limit") or 40)))
    except Exception:
        limit = 40
    try:
        offset = max(0, int(params.get("offset") or 0))
    except Exception:
        offset = 0
    where, args = _where(window, category, tag, zone, source, lang, q, kind)
    base = f"FROM articles a LEFT JOIN sources s ON s.id=a.source_id WHERE {where}"
    total = conn.execute(f"SELECT COUNT(*) {base}", args).fetchone()[0]
    order = "a.published_at DESC, a.weight DESC"
    if sort == "hot":
        order = "a.weight DESC, a.published_at DESC"
    rows = conn.execute(
        f"SELECT a.* {base} ORDER BY {order} LIMIT ? OFFSET ?", args + [limit, offset]
    ).fetchall()

    # facets: based on window + q (+kind), so counts stay stable while toggling category/tag/zone/source
    fwhere, fargs = _where(window, q=q, kind=kind)
    fbase = f"FROM articles a LEFT JOIN sources s ON s.id=a.source_id WHERE {fwhere}"
    cat_counts = {r["category"]: r["c"] for r in conn.execute(
        f"SELECT a.category category, COUNT(*) c {fbase} GROUP BY a.category", fargs).fetchall()}
    zone_counts = {r["zone"]: r["c"] for r in conn.execute(
        f"SELECT a.zone zone, COUNT(*) c {fbase} GROUP BY a.zone", fargs).fetchall()}
    lang_counts = {r["lang"]: r["c"] for r in conn.execute(
        f"SELECT a.lang lang, COUNT(*) c {fbase} GROUP BY a.lang", fargs).fetchall()}
    src_rows = conn.execute(
        f"SELECT a.source_id id, MAX(a.source_name) name, COUNT(*) c {fbase} GROUP BY a.source_id ORDER BY c DESC LIMIT 80", fargs
    ).fetchall()
    tag_counts: Counter = Counter()
    for r in conn.execute(f"SELECT a.tags tags {fbase}", fargs).fetchall():
        try:
            for t in json.loads(r["tags"] or "[]"):
                tag_counts[t] += 1
        except Exception:
            pass
    facets = {
        "categories": [{"id": c, "label": CATEGORY_LABELS[c], "color": CATEGORIES[c]["color"], "count": cat_counts.get(c, 0)}
                       for c in CATEGORY_ORDER],
        "tags": [{"id": t, "label": TAG_LABELS.get(t, t), "count": tag_counts[t]} for t in TAG_LABELS if tag_counts.get(t)],
        "zones": [{"id": z, "label": ZONE_LABELS.get(z, z), "count": zone_counts.get(z, 0)} for z in ("jp", "en", "cn", "kr")],
        "langs": [{"id": k, "count": v} for k, v in sorted(lang_counts.items(), key=lambda kv: -kv[1])],
        "sources": [{"id": r["id"], "name": r["name"], "count": r["c"]} for r in src_rows],
        "base_total": sum(cat_counts.values()),
    }
    return {
        "ok": True, "window": window, "total": total, "limit": limit, "offset": offset,
        "items": [article_dict(r) for r in rows], "facets": facets,
    }


def _pct(cur: int, prev: int) -> float:
    if prev <= 0:
        return 100.0 if cur > 0 else 0.0
    return round((cur - prev) / prev * 100, 1)


def content_type_counts(rows) -> dict:
    return {}


def pulse_payload(conn, window: str = "24h") -> dict:
    window = parse_window(window)
    hours = WINDOW_HOURS[window]
    now = utcnow()
    cur_start = now - timedelta(hours=hours)
    prev_start = cur_start - timedelta(hours=hours)
    cur_rows = conn.execute(
        "SELECT id, published_at, category, zone, lang, source_id, source_name, tags, entities, title, title_zh, url, weight "
        "FROM articles WHERE hidden=0 AND published_at >= ? AND published_at <= ?",
        (iso(cur_start), iso(now + timedelta(hours=1))),
    ).fetchall()
    prev_rows = conn.execute(
        "SELECT category, tags, entities FROM articles WHERE hidden=0 AND published_at >= ? AND published_at < ?",
        (iso(prev_start), iso(cur_start)),
    ).fetchall()

    cats = Counter(r["category"] for r in cur_rows)
    prev_cats = Counter(r["category"] for r in prev_rows)
    zones = Counter(r["zone"] for r in cur_rows)
    langs = Counter(r["lang"] for r in cur_rows)
    sources = Counter(r["source_id"] for r in cur_rows)
    source_names = {}
    for r in cur_rows:
        source_names[r["source_id"]] = r["source_name"] or r["source_id"]

    ent_cur: Counter = Counter()
    ent_prev: Counter = Counter()
    tag_cur: Counter = Counter()
    for r in cur_rows:
        try:
            for e in set(json.loads(r["entities"] or "[]")):
                ent_cur[e] += 1
            for t in set(json.loads(r["tags"] or "[]")):
                tag_cur[t] += 1
        except Exception:
            pass
    for r in prev_rows:
        try:
            for e in set(json.loads(r["entities"] or "[]")):
                ent_prev[e] += 1
        except Exception:
            pass
    entities = []
    for name, c in ent_cur.items():
        prev = ent_prev.get(name, 0)
        entities.append({"name": name, "kind": ENTITY_KIND.get(name, "ip"), "count": c, "prev": prev,
                         "delta": c - prev, "delta_pct": _pct(c, prev)})
    entities.sort(key=lambda x: (-x["count"], -x["delta"], x["name"]))
    rising = [e for e in entities if e["delta"] > 0 and e["count"] >= 2]
    rising.sort(key=lambda x: (-x["delta"], -x["count"]))
    falling = [e for e in entities if e["delta"] < 0 and e["prev"] >= 2]
    falling.sort(key=lambda x: (x["delta"], -x["prev"]))

    # hourly buckets for the last 24h, local time UTC+8, split by category
    hours_back = 24
    bucket_start = (now + timedelta(hours=8)).replace(minute=0, second=0, microsecond=0) - timedelta(hours=hours_back - 1)
    buckets = []
    idx = {}
    for i in range(hours_back):
        t = bucket_start + timedelta(hours=i)
        key = t.strftime("%Y-%m-%dT%H")
        idx[key] = i
        buckets.append({"hour": key, "label": t.strftime("%H:00"), "total": 0, "by_cat": {}})
    recent = conn.execute(
        "SELECT published_at, category FROM articles WHERE hidden=0 AND published_at >= ? AND published_at <= ?",
        (iso(now - timedelta(hours=hours_back)), iso(now + timedelta(hours=1))),
    ).fetchall()
    for r in recent:
        key = locale_hour(r["published_at"], 8)
        if key in idx:
            b = buckets[idx[key]]
            b["total"] += 1
            b["by_cat"][r["category"]] = b["by_cat"].get(r["category"], 0) + 1

    # translation coverage (non-zh titles with zh)
    cov_rows = conn.execute(
        "SELECT lang, COUNT(*) c, SUM(CASE WHEN title_zh<>'' THEN 1 ELSE 0 END) z FROM articles "
        "WHERE hidden=0 AND published_at >= ? AND lang NOT IN ('zh','zh-Hant') GROUP BY lang",
        (iso(cur_start),),
    ).fetchall()
    non_zh = sum(r["c"] for r in cov_rows)
    zh_done = sum(r["z"] or 0 for r in cov_rows)

    src_health = conn.execute(
        "SELECT COUNT(*) total, SUM(CASE WHEN last_status IN ('ok','304') THEN 1 ELSE 0 END) ok, "
        "SUM(CASE WHEN last_status='error' THEN 1 ELSE 0 END) err FROM sources WHERE enabled=1"
    ).fetchone()

    cur_total = len(cur_rows)
    prev_total = len(prev_rows)

    top_items = sorted(cur_rows, key=lambda r: ((r["weight"] or 0), r["published_at"]), reverse=True)[:6]

    return {
        "ok": True,
        "window": window,
        "generated_at": iso(now),
        "total": cur_total,
        "prev_total": prev_total,
        "delta_pct": _pct(cur_total, prev_total),
        "today_local": "",
        "categories": [{"id": c, "label": CATEGORY_LABELS[c], "color": CATEGORIES[c]["color"],
                         "count": cats.get(c, 0), "prev": prev_cats.get(c, 0),
                         "delta_pct": _pct(cats.get(c, 0), prev_cats.get(c, 0))} for c in CATEGORY_ORDER],
        "zones": [{"id": z, "label": ZONE_LABELS.get(z, z), "count": zones.get(z, 0)} for z in ("jp", "en", "cn", "kr")],
        "langs": [{"id": k, "count": v} for k, v in langs.most_common()],
        "tags": [{"id": t, "label": TAG_LABELS.get(t, t), "count": c} for t, c in tag_cur.most_common(12)],
        "entities": entities[:24],
        "rising": rising[:10],
        "falling": falling[:6],
        "sources": [{"id": sid, "name": source_names.get(sid, sid), "count": c} for sid, c in sources.most_common(12)],
        "hourly": buckets,
        "coverage": {"non_zh": non_zh, "zh_done": zh_done, "pct": round(zh_done / non_zh * 100, 1) if non_zh else 100.0},
        "health": {"sources_total": src_health["total"] or 0, "sources_ok": src_health["ok"] or 0,
                   "sources_err": src_health["err"] or 0},
        "top_items": [{
            "id": r["id"], "title": r["title"], "title_zh": r["title_zh"] or "", "url": r["url"],
            "source_name": r["source_name"], "published_at": r["published_at"], "category": r["category"],
            "weight": r["weight"],
        } for r in top_items],
    }
