# -*- coding: utf-8 -*-
"""Crawl Bangumi v0 search/subjects (type 2 anime + type 6 real) since 1970.

API caps offset at 1000, so the crawl partitions each type by year and splits
any window whose total exceeds 1000 into halves recursively. Progress is stored
in kv key catalog_crawl_progress (schema v2) and is resumable.
"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
from typing import Any, Callable

from common import http_fetch, iso
from db import kv_get, kv_set

SEARCH_URL = "https://api.bgm.tv/v0/search/subjects"
UA = {
    "User-Agent": "DimensionPulse/1.0 (acg-pulse catalog)",
    "Content-Type": "application/json",
    "Accept": "application/json",
}
PROGRESS_KEY = "catalog_crawl_progress"
PAGE_SIZE = 20
MAX_WINDOW = 1000
YEAR_START = 1970


def _infobox_val(infobox: list, keys: tuple[str, ...]) -> str:
    for it in infobox or []:
        k = str(it.get("key") or "").strip()
        if k in keys:
            v = it.get("value")
            if isinstance(v, list):
                return " ".join(str(x) for x in v)
            return str(v or "")
    return ""


def _parse_end(infobox: list) -> str:
    for it in infobox or []:
        k = str(it.get("key") or "")
        if k in ("结束", "完结", "播放结束") or "结束" in k:
            v = str(it.get("value") or "")
            m = re.search(r"(\d{4})[年\-/](\d{1,2})[月\-/](\d{1,2})", v)
            if m:
                return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return ""


def classify_region(item: dict, platform: str, subject_type: int) -> str:
    infobox = item.get("infobox") or []
    raw = " ".join([
        _infobox_val(infobox, ("国家/地区", "制片国家/地区", "地区", "国家")),
        " ".join(str(x) for x in (item.get("meta_tags") or [])),
        " ".join(str(t.get("name") or "") for t in (item.get("tags") or [])[:12]),
        platform or "",
    ])
    rules = [
        ("中国香港", ("香港",)), ("中国台湾", ("台湾", "台灣")),
        ("中国", ("中国", "国产", "大陆", "内地", "国创", "国产剧", "国漫")),
        ("日本", ("日本", "日剧", "日影", "日漫")),
        ("韩国", ("韩国", "韩剧")), ("美国", ("美国", "美剧")), ("英国", ("英国", "英剧")),
        ("法国", ("法国",)), ("德国", ("德国",)), ("加拿大", ("加拿大",)),
        ("泰国", ("泰国",)), ("印度", ("印度",)), ("欧美", ("欧美",)),
    ]
    for name, kws in rules:
        if any(k in raw for k in kws):
            return name
    return "日本" if subject_type == 2 else "其他"


def classify_category(subject_type: int, platform: str, region: str) -> str:
    p = platform or ""
    if subject_type == 2:
        if "剧场版" in p or "电影" in p:
            return "电影"
        if p.upper() == "WEB" or "网络" in p:
            return "流媒体"
        return "动漫" if region == "日本" else "动画"
    if "电影" in p or "剧场版" in p:
        return "电影"
    if "网络" in p or "微短" in p or p.upper() == "WEB":
        return "流媒体"
    return "电视剧"


def classify_status(item: dict, end_date: str, category: str) -> str:
    today = date.today()

    def parse(s: str):
        try:
            return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
        except Exception:
            return None

    d0 = parse(item.get("date") or "")
    e0 = parse(end_date or "")
    is_movie = category == "电影"
    if d0 and d0 > today:
        return "即将上映" if is_movie else "即将开播"
    if e0 and e0 >= today:
        return "上映中" if is_movie else "连载中"
    if d0 and not e0:
        age = (today - d0).days
        if is_movie and age <= 120:
            return "上映中"
        if not is_movie and age <= 150:
            return "连载中"
    return "已完结"


def normalize_item(it: dict, now_iso: str) -> dict[str, Any] | None:
    try:
        cid = int(it.get("id"))
    except Exception:
        return None
    subject_type = int(it.get("type") or 2)
    platform = str(it.get("platform") or "").strip()
    infobox = it.get("infobox") or []
    end_date = _parse_end(infobox)
    region = classify_region(it, platform, subject_type)
    category = classify_category(subject_type, platform, region)
    status = classify_status(it, end_date, category)
    name = str(it.get("name") or "").strip()
    name_cn = str(it.get("name_cn") or "").strip()
    date_s = str(it.get("date") or "").strip()
    year = int(date_s[:4]) if re.match(r"^\d{4}", date_s) else None
    rating = it.get("rating") or {}
    try:
        score = float(rating.get("score") or 0) or None
    except Exception:
        score = None
    try:
        rank = int(rating.get("rank") or 0) or None
    except Exception:
        rank = None
    tags = [str(t.get("name")) for t in (it.get("tags") or [])[:12] if t.get("name")]
    meta_tags = [str(x) for x in (it.get("meta_tags") or [])[:12]]
    summary = re.sub(r"\s+", " ", str(it.get("summary") or "").strip())
    if len(summary) > 700:
        summary = summary[:699].rstrip() + "…"
    cover = str(it.get("image") or "").strip()
    if not cover and isinstance(it.get("images"), dict):
        cover = str(it["images"].get("large") or "")
    cover = cover.replace("http://", "https://")
    return {
        "id": cid, "subject_type": subject_type, "platform": platform[:40],
        "category": category, "region": region, "name": name[:300], "name_cn": name_cn[:300],
        "summary": summary, "date": date_s[:10], "year": year, "cover_url": cover[:500],
        "score": score, "rank": rank, "eps": int(it.get("eps") or 0) or None,
        "tags": json.dumps(tags, ensure_ascii=False),
        "meta_tags": json.dumps(meta_tags, ensure_ascii=False),
        "status": status, "infobox_end": end_date, "updated_at": now_iso, "fetched_at": now_iso,
    }


_UPSERT_SQL = """INSERT INTO catalog (id, subject_type, platform, category, region, name, name_cn, summary, date, year,
                    cover_url, score, rank, eps, tags, meta_tags, status, infobox_end, updated_at, fetched_at)
VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT(id) DO UPDATE SET
  subject_type=excluded.subject_type, platform=excluded.platform, category=excluded.category,
  region=excluded.region, name=excluded.name, name_cn=excluded.name_cn, summary=excluded.summary,
  date=excluded.date, year=excluded.year, cover_url=excluded.cover_url, score=excluded.score,
  rank=excluded.rank, eps=excluded.eps, tags=excluded.tags, meta_tags=excluded.meta_tags,
  status=excluded.status, infobox_end=excluded.infobox_end, updated_at=excluded.updated_at"""


def upsert_items(conn, items: list[dict]) -> int:
    if not items:
        return 0
    rows = [(
        x["id"], x["subject_type"], x["platform"], x["category"], x["region"], x["name"], x["name_cn"],
        x["summary"], x["date"], x["year"], x["cover_url"], x["score"], x["rank"], x["eps"],
        x["tags"], x["meta_tags"], x["status"], x["infobox_end"], x["updated_at"], x["fetched_at"],
    ) for x in items]
    conn.executemany(_UPSERT_SQL, rows)
    conn.commit()
    return len(rows)


def fetch_window(subject_type: int, frm: str, to: str, offset: int, limit: int = PAGE_SIZE, retries: int = 3) -> dict:
    body = {"filter": {"type": [subject_type], "air_date": [">=" + frm, "<" + to], "nsfw": False}, "sort": "rank"}
    data = json.dumps(body).encode("utf-8")
    url = f"{SEARCH_URL}?limit={limit}&offset={offset}"
    last = ""
    for attempt in range(retries):
        try:
            st, _h, b, _nm = http_fetch(url, use_proxy=True, timeout=30, headers=UA, max_bytes=8_000_000,
                                        method="POST", data=data)
            if st == 200:
                return json.loads(b.decode("utf-8", "replace"))
            last = f"HTTP {st}"
        except Exception as exc:  # noqa: BLE001
            last = f"{type(exc).__name__}: {str(exc)[:120]}"
        time.sleep(1.2 * (attempt + 1))
    raise RuntimeError(f"window {subject_type}/{frm}/{to}@{offset} failed: {last}")


def _window_total(subject_type: int, frm: str, to: str) -> int:
    d = fetch_window(subject_type, frm, to, 0, 1)
    return int(d.get("total") or 0)


def _split_window(subject_type: int, frm: str, to: str, depth: int = 0) -> list[dict]:
    total = _window_total(subject_type, frm, to)
    if total <= 0:
        return []
    if total <= MAX_WINDOW or depth >= 4:
        return [{"from": frm, "to": to, "total": total, "offset": 0, "done": False}]
    d0 = datetime.strptime(frm, "%Y-%m-%d").date()
    d1 = datetime.strptime(to, "%Y-%m-%d").date()
    mid = d0 + timedelta(days=max(1, (d1 - d0).days // 2))
    mid_s = mid.strftime("%Y-%m-%d")
    return _split_window(subject_type, frm, mid_s, depth + 1) + _split_window(subject_type, mid_s, to, depth + 1)


def build_segments(conn, subject_type: int, workers: int = 8) -> list[dict]:
    today = date.today()
    years = list(range(YEAR_START, today.year + 1))

    def probe(y: int) -> tuple[int, int]:
        return y, _window_total(subject_type, f"{y}-01-01", f"{y + 1}-01-01")

    with ThreadPoolExecutor(max_workers=workers) as ex:
        totals = dict(ex.map(probe, years))
    segs: list[dict] = []
    for y in years:
        t = totals.get(y, 0)
        if t <= 0:
            continue
        if t <= MAX_WINDOW:
            segs.append({"from": f"{y}-01-01", "to": f"{y + 1}-01-01", "total": t, "offset": 0, "done": False})
        else:
            d0 = date(y, 1, 1)
            d1 = date(y + 1, 1, 1)
            mid = d0 + timedelta(days=(d1 - d0).days // 2)
            segs += _split_window(subject_type, d0.strftime("%Y-%m-%d"), mid.strftime("%Y-%m-%d"), 1)
            segs += _split_window(subject_type, mid.strftime("%Y-%m-%d"), d1.strftime("%Y-%m-%d"), 1)
    return segs


def _load_progress(conn) -> dict:
    p = kv_get(conn, PROGRESS_KEY, {}) or {}
    if int(p.get("v") or 1) != 2:
        return {"v": 2, "types": {}}
    return p


def crawl(conn, types: list[int], workers: int = 8, max_pages: int = 0, reset: bool = False,
          on_progress: Callable[[dict], None] | None = None) -> dict:
    progress = _load_progress(conn)
    if reset:
        progress = {"v": 2, "types": {}}
    if on_progress:
        on_progress({"phase": "plan", "types": types})
    pages_budget = max_pages or 10 ** 9
    pages_done = 0
    out: dict[str, Any] = {}
    for stype in types:
        key = str(stype)
        tprog = progress["types"].get(key)
        if not tprog:
            segs = build_segments(conn, stype, workers=workers)
            tprog = {"segments": segs, "built": True}
            progress["types"][key] = tprog
            kv_set(conn, PROGRESS_KEY, progress)
            if on_progress:
                on_progress({"phase": "planned", "type": stype, "segments": len(segs),
                             "total": sum(s["total"] for s in segs)})
        segs = tprog["segments"]
        now = iso()
        for seg in segs:
            if seg.get("done"):
                continue
            if pages_done >= pages_budget:
                break
            while int(seg.get("offset") or 0) < int(seg.get("total") or 0):
                if pages_done >= pages_budget:
                    break
                start = int(seg["offset"])
                total = int(seg["total"])
                offs = list(range(start, min(total, start + workers * PAGE_SIZE), PAGE_SIZE))
                if not offs:
                    break
                results: dict[int, dict | None] = {}
                with ThreadPoolExecutor(max_workers=workers) as ex:
                    futs = {ex.submit(fetch_window, stype, seg["from"], seg["to"], o, PAGE_SIZE): o for o in offs}
                    for fut in as_completed(futs):
                        o = futs[fut]
                        try:
                            results[o] = fut.result()
                        except Exception:  # noqa: BLE001
                            results[o] = None
                items: list[dict] = []
                for o in sorted(results):
                    d = results[o]
                    if not d:
                        continue
                    for it in d.get("data") or []:
                        rec = normalize_item(it, now)
                        if rec:
                            items.append(rec)
                if items:
                    upsert_items(conn, items)
                new_offset = start
                for o in sorted(results):
                    if results[o] is None:
                        break
                    new_offset = min(o + PAGE_SIZE, total)
                if new_offset <= start:
                    break
                pages_done += len(offs)
                seg["offset"] = new_offset
                seg["done"] = new_offset >= total
                kv_set(conn, PROGRESS_KEY, progress)
                if on_progress:
                    on_progress({"phase": "segment", "type": stype, "from": seg["from"], "to": seg["to"],
                                 "offset": new_offset, "total": total, "items": len(items), "pages_done": pages_done})
        tprog["done"] = all(s.get("done") for s in segs)
        kv_set(conn, PROGRESS_KEY, progress)
        out[key] = {"segments": len(segs), "pages_done": pages_done,
                    "total_items": sum(int(s.get("total") or 0) for s in segs),
                    "fetched": sum(int(s.get("offset") or 0) for s in segs),
                    "done": bool(tprog.get("done"))}
    return out


def progress_summary(progress: dict) -> dict:
    out = {}
    for k, tp in (progress.get("types") or {}).items():
        segs = tp.get("segments") or []
        out[k] = {
            "segments": len(segs),
            "done_segments": sum(1 for s in segs if s.get("done")),
            "total": sum(int(s.get("total") or 0) for s in segs),
            "offset": sum(int(s.get("offset") or 0) for s in segs),
        }
    return out
