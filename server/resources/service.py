# -*- coding: utf-8 -*-
"""Ingest service for the resource channel: fetch adapters -> normalize -> DB."""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from common import ROOT, iso, parse_date, sha1, utcnow
from db import connect, kv_set

from resources import adapters, normalize, works

_LOCK = threading.Lock()


def load_config() -> dict[str, Any]:
    path = ROOT / "config" / "resource_sources.json"
    with open(path, encoding="utf-8-sig") as fh:
        return json.load(fh)


_LOCK_PATH = ROOT / "data" / "resources_refresh.lock"


def schedule_minutes() -> int:
    try:
        return max(0, int(load_config().get("schedule_minutes") or 0))
    except Exception:
        return 0


def _file_lock_acquire() -> bool:
    """Cross-process lock so scheduler and CLI refresh never overlap."""
    try:
        if _LOCK_PATH.exists():
            age = time.time() - _LOCK_PATH.stat().st_mtime
            if age > 1800:
                try:
                    _LOCK_PATH.unlink()
                except OSError:
                    pass
            else:
                return False
        fd = os.open(str(_LOCK_PATH), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, str(os.getpid()).encode("ascii", "ignore"))
        finally:
            os.close(fd)
        return True
    except FileExistsError:
        return False
    except Exception:
        return True


def _file_lock_release() -> None:
    try:
        if _LOCK_PATH.exists():
            _LOCK_PATH.unlink()
    except Exception:
        pass


def sync_sources(conn, cfg: dict[str, Any] | None = None) -> None:
    cfg = cfg or load_config()
    for s in cfg.get("sources") or []:
        conn.execute(
            """INSERT INTO resource_sources (id, name, homepage, url, kind, enabled, direct, max_items, refresh_minutes)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 name=excluded.name, homepage=excluded.homepage, url=excluded.url, kind=excluded.kind,
                 enabled=excluded.enabled, direct=excluded.direct, max_items=excluded.max_items,
                 refresh_minutes=excluded.refresh_minutes""",
            (s["id"], s.get("name", s["id"]), s.get("homepage", ""), s.get("url", ""), s.get("kind", "bt"),
             1 if s.get("enabled", True) else 0, 1 if s.get("direct", True) else 0,
             int(s.get("max_items", 8)), int(s.get("refresh_minutes", 30))),
        )
    conn.commit()


def _upsert_resource(conn, item: dict[str, Any], parsed: dict[str, Any], work_id: str, now: str) -> tuple[str, bool]:
    dt = parse_date(item.get("pub_raw") or "")
    published = iso(dt) if dt else now
    links = item.get("links") or []
    rid = "r_" + sha1(f"{item.get('source_id')}|{item.get('page_url') or ''}|{item.get('raw_title')}|{parsed.get('episode')}")[:16]
    existed = conn.execute("SELECT 1 FROM resources WHERE id=?", (rid,)).fetchone() is not None
    conn.execute(
        """INSERT INTO resources (id, work_id, source_id, source_name, raw_title, title, season, episode, group_name,
                                  quality, lang, size, links, page_url, published_at, fetched_at, alive, hidden)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,0)
           ON CONFLICT(id) DO UPDATE SET
             work_id=excluded.work_id, source_name=excluded.source_name, raw_title=excluded.raw_title,
             title=excluded.title, season=excluded.season, episode=excluded.episode,
             group_name=excluded.group_name, quality=excluded.quality, lang=excluded.lang,
             size=excluded.size, links=excluded.links, page_url=excluded.page_url,
             published_at=excluded.published_at, fetched_at=excluded.fetched_at, alive=1""",
        (rid, work_id, item.get("source_id") or "", item.get("source_name") or "", item.get("raw_title") or "",
         parsed.get("title") or "", int(parsed.get("season") or 0), parsed.get("episode") or "",
         parsed.get("group_name") or "", parsed.get("quality") or "", parsed.get("lang") or "",
         item.get("size") or "", json.dumps(links, ensure_ascii=False), item.get("page_url") or "",
         published, now),
    )
    return rid, not existed


def refresh_resources(reason: str = "manual") -> dict[str, Any]:
    if not _LOCK.acquire(blocking=False):
        return {"ok": False, "busy": True}
    if not _file_lock_acquire():
        _LOCK.release()
        return {"ok": False, "busy": True}
    conn = None
    started = utcnow()
    t0 = time.time()
    try:
        cfg = load_config()
        conn = connect()
        sync_sources(conn, cfg)
        summary: dict[str, Any] = {
            "ok": True, "reason": reason, "started": iso(started),
            "sources_ok": 0, "sources_failed": 0, "new_items": 0, "sources": [],
        }
        created_works: list[tuple[str, str]] = []
        for s in [x for x in cfg.get("sources") or [] if x.get("enabled", True)]:
            sid = s["id"]
            err = ""
            items: list[dict[str, Any]] = []
            try:
                items = adapters.fetch_source(s)
            except Exception as exc:  # noqa: BLE001
                err = f"{type(exc).__name__}: {str(exc)[:200]}"
            now = iso()
            saved = 0
            new_count = 0
            fetched_ids: list[str] = []
            for it in items:
                try:
                    parsed = normalize.parse_title(it.get("raw_title") or "")
                    wid, created = works.ensure_work(conn, parsed)
                    if created:
                        created_works.append((wid, parsed["title"]))
                    rid, is_new = _upsert_resource(conn, it, parsed, wid, now)
                    fetched_ids.append(rid)
                    if is_new:
                        new_count += 1
                    saved += 1
                except Exception as exc:  # noqa: BLE001
                    err = (err + "; " if err else "") + f"item: {type(exc).__name__}: {str(exc)[:120]}"
            if items and fetched_ids:
                marks = ",".join("?" for _ in fetched_ids)
                conn.execute(f"DELETE FROM resources WHERE source_id=? AND id NOT IN ({marks})", [sid] + fetched_ids)
            total = conn.execute("SELECT COUNT(*) FROM resources WHERE source_id=?", (sid,)).fetchone()[0]
            conn.execute(
                "UPDATE resource_sources SET last_fetch_at=?, last_status=?, last_error=?, last_items=?, total_items=? WHERE id=?",
                (now, "error" if err and not items else "ok", err[:500], saved, total, sid),
            )
            conn.commit()
            summary["new_items"] += new_count
            if err and not items:
                summary["sources_failed"] += 1
            else:
                summary["sources_ok"] += 1
            summary["sources"].append({"id": sid, "name": s.get("name", sid), "items": saved,
                                       "new": new_count, "status": "error" if err and not items else "ok",
                                       "error": err[:300]})
        pruned = conn.execute("DELETE FROM works WHERE id NOT IN (SELECT DISTINCT work_id FROM resources)").rowcount
        conn.commit()
        summary["pruned_works"] = pruned
        merged = 0
        if cfg.get("bgm_enrich", True):
            pending = conn.execute("SELECT id, title FROM works WHERE bgm_id IS NULL ORDER BY created_at LIMIT 60").fetchall()
            for row in pending:
                try:
                    works.enrich_work(conn, row["id"], row["title"])
                except Exception:
                    pass
            conn.commit()
            merged = works.merge_same_bgm(conn)
            conn.commit()
        summary["merged_works"] = merged
        summary["works"] = conn.execute("SELECT COUNT(*) FROM works").fetchone()[0]
        summary["total_resources"] = conn.execute("SELECT COUNT(*) FROM resources WHERE hidden=0").fetchone()[0]
        summary["finished"] = iso()
        summary["duration_ms"] = int((time.time() - t0) * 1000)
        kv_set(conn, "resources_last_run", summary)
        try:
            log_path = ROOT / "data" / "resources_refresh.log"
            rec = {
                "ts": summary.get("finished"), "reason": reason, "sources_ok": summary["sources_ok"],
                "sources_failed": summary["sources_failed"], "new_items": summary["new_items"],
                "total_resources": summary.get("total_resources"), "works": summary.get("works"),
                "duration_ms": summary.get("duration_ms"),
                "errors": [{"id": x["id"], "error": x.get("error")} for x in summary["sources"] if x.get("error")],
            }
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass
        return summary
    finally:
        if conn is not None:
            conn.close()
        _file_lock_release()
        _LOCK.release()
