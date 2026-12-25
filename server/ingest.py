# -*- coding: utf-8 -*-
"""RSS/Atom ingestion pipeline with per-source health tracking."""
from __future__ import annotations

import concurrent.futures as cf
import json
import logging
import sqlite3
import threading
import time
from datetime import timedelta

from classify import classify, detect_tags, extract_entities, importance
from common import (canonical_url, http_fetch, iso, iso_ago, parse_date, parse_feed, sha1,
                    clean_text, settings, utcnow)
from db import connect, kv_get, kv_set

LOG = logging.getLogger("ingest")
_ingest_lock = threading.Lock()


def _fetch_one(src: dict, timeout: float, max_age_days: int) -> dict:
    """Network-only fetch. Returns parsed items (no DB writes)."""
    out = {"id": src["id"], "items": None, "status": None, "error": "", "not_modified": False,
           "etag": "", "last_modified": "", "fetched_at": iso()}
    t0 = time.time()
    try:
        status, headers, body, not_modified = http_fetch(
            src["url"], use_proxy=not bool(src.get("direct")), timeout=timeout,
            etag=src.get("etag") or None, last_modified=src.get("last_modified") or None,
        )
        out["status"] = status
        out["etag"] = headers.get("etag", "")[:300]
        out["last_modified"] = headers.get("last-modified", "")[:200]
        out["ms"] = int((time.time() - t0) * 1000)
        if not_modified:
            out["not_modified"] = True
            out["items"] = []
            return out
        items = parse_feed(body)
        # cap and sort newest first
        items = items[: max(1, int(src.get("max_items", 30)) * 2)]
        now = utcnow()
        cutoff = now - timedelta(days=max_age_days)
        cleaned = []
        for it in items:
            dt = parse_date(it.get("date_raw")) or now
            if dt > now + timedelta(days=2):
                dt = now
            if dt < cutoff:
                continue
            url = canonical_url(it.get("url"))
            if not url.startswith("http"):
                continue
            title = clean_text(it.get("title"), 300)
            if not title:
                continue
            cleaned.append({
                "title": title,
                "url": url,
                "summary": clean_text(it.get("summary"), 600),
                "image": it.get("image") or "",
                "author": clean_text(it.get("author"), 80),
                "categories": it.get("categories") or [],
                "published_at": iso(dt),
            })
        cleaned.sort(key=lambda x: x["published_at"], reverse=True)
        out["items"] = cleaned[: max(1, int(src.get("max_items", 30)))]
        return out
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {str(exc)[:180]}"
        out["ms"] = int((time.time() - t0) * 1000)
        return out


def _store_items(conn: sqlite3.Connection, src: dict, items: list[dict]) -> int:
    new_count = 0
    max_age_days = int(settings().get("max_age_days", 60))
    cutoff = iso_ago(days=max_age_days)
    for it in items:
        if it["published_at"] < cutoff:
            continue
        title = it["title"]
        text = f"{title} {it['summary']}"
        cat, scores = classify(text, src.get("hint", "other"))
        tags = detect_tags(text)
        entities = extract_entities(text)
        weight = importance(tags, entities, src.get("kind", "media"), cat)
        aid = sha1(it["url"])
        fp = sha1(title.lower() + "|" + it["url"].split("/")[2])
        lang = src.get("lang", "en")
        translated = 2 if lang in ("zh", "zh-Hant") else 0
        title_zh = title if lang in ("zh", "zh-Hant") else ""
        cur = conn.execute(
            """INSERT OR IGNORE INTO articles
               (id, url, title, summary, image_url, source_id, source_name, publisher, lang, zone,
                category, category_scores, tags, entities, rss_categories, author, published_at,
                fetched_at, weight, fingerprint, translated, title_zh)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (aid, it["url"], title, it["summary"], it["image"] if it["image"].startswith("https://") else "",
             src["id"], src.get("name", src["id"]), src.get("publisher", ""), lang, src.get("zone", "en"),
             cat, json.dumps(scores, ensure_ascii=False), json.dumps(tags, ensure_ascii=False),
             json.dumps(entities, ensure_ascii=False), json.dumps(it.get("categories") or [], ensure_ascii=False),
             it.get("author", ""), it["published_at"], iso(), weight, fp, translated, title_zh),
        )
        if cur.rowcount:
            new_count += 1
    return new_count


def refresh_sources(only_ids: list[str] | None = None, reason: str = "manual", force_all: bool = False) -> dict:
    """Fetch due (or specified / all enabled when force_all) sources and store results. Thread-safe."""
    if not _ingest_lock.acquire(blocking=False):
        return {"ok": False, "busy": True}
    conn = None
    try:
        t0 = time.time()
        started = iso()
        summary = {"ok": True, "reason": reason, "started": started, "sources_ok": 0, "sources_304": 0,
                   "sources_failed": 0, "new_items": 0, "items_seen": 0, "errors": []}
        conn = connect()
        cfg = settings()
        timeout = float(cfg.get("fetch_timeout", 20))
        max_age_days = int(cfg.get("max_age_days", 60))
        if only_ids:
            marks = ",".join("?" for _ in only_ids)
            rows = conn.execute(f"SELECT * FROM sources WHERE id IN ({marks})", only_ids).fetchall()
        else:
            rows = conn.execute("SELECT * FROM sources WHERE enabled=1").fetchall()
            if not force_all:
                due = []
                now = utcnow()
                for r in rows:
                    last = parse_date(r["last_fetch_at"]) if r["last_fetch_at"] else None
                    base = max(1, int(r["refresh_minutes"] or 20))
                    failures = max(0, int(r["consecutive_failures"] or 0))
                    delay = min(360, base * (2 ** min(failures, 4)))
                    interval = timedelta(minutes=max(base, delay))
                    if last is None or now - last >= interval:
                        due.append(r)
                rows = due
        sources = [dict(r) for r in rows]
        if not sources:
            # Nothing due on this scheduler tick: keep the previous non-empty run summary visible.
            # (Manual runs are force_all=True so they normally never land here.)
            summary["finished"] = iso()
            summary["duration_ms"] = int((time.time() - t0) * 1000)
            if reason == "manual":
                kv_set(conn, "ingest_last_run", summary)
            return summary
        results: list[dict] = []
        workers = max(1, min(int(cfg.get("fetch_workers", 8)), len(sources)))
        with cf.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = {ex.submit(_fetch_one, s, timeout, max_age_days): s["id"] for s in sources}
            for f in cf.as_completed(futs):
                expected = futs[f]
                try:
                    item = f.result()
                    if not isinstance(item, dict) or item.get("id") != expected:
                        raise ValueError("unexpected source response")
                    results.append(item)
                except Exception as exc:  # report the source, never the request contents
                    results.append({"id": expected, "error": type(exc).__name__, "items": None})
        src_by_id = {s["id"]: s for s in sources}
        for res in results:
            sid = res.get("id")
            src = src_by_id.get(sid)
            if not src:
                continue
            if res.get("error") or res.get("items") is None:
                summary["sources_failed"] += 1
                summary["errors"].append({"id": sid, "error": str(res.get("error") or "unknown")[:160]})
                conn.execute(
                    "UPDATE sources SET last_fetch_at=?, last_status='error', last_error=?, "
                    "consecutive_failures=consecutive_failures+1 WHERE id=?",
                    (iso(), str(res.get("error") or "unknown")[:400], sid),
                )
                continue
            if res.get("not_modified"):
                summary["sources_304"] += 1
                conn.execute(
                    "UPDATE sources SET last_fetch_at=?, last_status='304', last_error='', "
                    "consecutive_failures=0, last_items=0, last_new=0 WHERE id=?",
                    (iso(), sid),
                )
                continue
            items = res["items"]
            new_count = _store_items(conn, src, items)
            summary["sources_ok"] += 1
            summary["new_items"] += new_count
            summary["items_seen"] += len(items)
            conn.execute(
                "UPDATE sources SET last_fetch_at=?, last_status='ok', last_error='', last_items=?, "
                "last_new=?, total_items=total_items+?, consecutive_failures=0, "
                "etag=CASE WHEN ?<>'' THEN ? ELSE etag END, "
                "last_modified=CASE WHEN ?<>'' THEN ? ELSE last_modified END WHERE id=?",
                (iso(), len(items), new_count, new_count, res.get("etag", ""), res.get("etag", ""),
                 res.get("last_modified", ""), res.get("last_modified", ""), sid),
            )
            conn.commit()
        summary["finished"] = iso()
        summary["duration_ms"] = int((time.time() - t0) * 1000)
        summary["degraded"] = bool(summary["sources_failed"])
        summary["ok"] = bool(summary["sources_ok"] or summary["sources_304"])
        kv_set(conn, "ingest_last_run", summary)
        if summary["sources_ok"] or summary["sources_304"]:
            kv_set(conn, "last_ingest_at", summary["finished"])
        return summary
    except Exception as exc:  # noqa: BLE001
        LOG.exception("refresh_sources failed")
        try:
            if conn is not None:
                conn.rollback()
        except Exception:
            pass
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}", "reason": reason}
    finally:
        try:
            if conn is not None:
                conn.close()
        except Exception:
            pass
        _ingest_lock.release()


def scheduler_loop(stop_event: threading.Event, log=None) -> None:
    log = log or LOG
    cfg = settings()
    dispatch = float(cfg.get("dispatch_interval_sec", 45))
    # initial ingest after short delay (so server is responsive immediately)
    stop_event.wait(1.5)
    while not stop_event.is_set():
        try:
            res = refresh_sources(reason="scheduler")
            if res.get("busy"):
                pass
            elif res.get("sources_ok") or res.get("sources_failed") or res.get("sources_304"):
                log.info("ingest: ok=%s 304=%s failed=%s new=%s in %sms",
                         res.get("sources_ok"), res.get("sources_304"), res.get("sources_failed"),
                         res.get("new_items"), res.get("duration_ms"))
        except Exception as exc:  # noqa: BLE001
            log.warning("scheduler error: %s", str(exc)[:160])
        stop_event.wait(dispatch)


def reclassify_all(conn: sqlite3.Connection) -> int:
    """Re-run category/tag/entity/importance rules over every stored article."""
    rows = conn.execute(
        "SELECT a.id, a.title, a.summary, a.category, a.tags, a.entities, a.weight, a.source_id, "
        "COALESCE(s.hint,'other') hint, COALESCE(s.kind,'media') kind "
        "FROM articles a LEFT JOIN sources s ON s.id=a.source_id"
    ).fetchall()
    changed = 0
    for r in rows:
        src = {"hint": r["hint"], "kind": r["kind"]}
        text = f"{r['title']} {r['summary']}"
        cat, scores = classify(text, src["hint"])
        tags = detect_tags(text)
        entities = extract_entities(text)
        weight = importance(tags, entities, src["kind"], cat)
        new_vals = (cat, json.dumps(scores, ensure_ascii=False), json.dumps(tags, ensure_ascii=False),
                    json.dumps(entities, ensure_ascii=False), weight)
        old_vals = (r["category"], r["tags"], r["entities"], r["weight"])
        if (cat, tags, entities, weight) != (r["category"], json.loads(r["tags"] or "[]"),
                                             json.loads(r["entities"] or "[]"), r["weight"]):
            changed += 1
        conn.execute("UPDATE articles SET category=?, category_scores=?, tags=?, entities=?, weight=? WHERE id=?",
                     new_vals + (r["id"],))
    conn.commit()
    return changed


def prune_old(keep_days: int = 120) -> int:
    conn = connect()
    try:
        cur = conn.execute("DELETE FROM articles WHERE published_at < ?", (iso_ago(days=keep_days),))
        conn.commit()
        return cur.rowcount
    finally:
        conn.close()
