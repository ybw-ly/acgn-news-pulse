# -*- coding: utf-8 -*-
"""Radar data: AniList trending anime/manga, Bangumi weekly calendar, Steam charts."""
from __future__ import annotations

import concurrent.futures as cf
import json
import logging
import threading
import time

from common import http_fetch, iso, parse_date, settings
from db import connect, kv_get, kv_set

LOG = logging.getLogger("radar")
_radar_lock = threading.Lock()
RADAR_KEY = "radar"


def _post_json(url: str, payload: dict, timeout: float = 25) -> dict:
    _st, _h, raw, _nm = http_fetch(url, timeout=timeout, method="POST",
                                   data=json.dumps(payload).encode("utf-8"),
                                   headers={"Content-Type": "application/json", "Accept": "application/json"})
    return json.loads(raw.decode("utf-8", "replace"))


ANILIST_QUERY_ANIME = """
query($n: Int) {
  Page(page: 1, perPage: $n) {
    media(sort: TRENDING_DESC, type: ANIME) {
      id
      title { romaji english native }
      coverImage { extraLarge large color }
      bannerImage
      averageScore meanScore popularity favourites
      genres format episodes duration status season seasonYear
      startDate { year month day }
      siteUrl
    }
  }
}
"""
ANILIST_QUERY_MANGA = """
query($n: Int) {
  Page(page: 1, perPage: $n) {
    media(sort: TRENDING_DESC, type: MANGA) {
      id
      title { romaji english native }
      coverImage { extraLarge large color }
      averageScore meanScore popularity favourites
      genres format chapters volumes status
      startDate { year month day }
      siteUrl
    }
  }
}
"""


def fetch_anilist(kind: str, limit: int) -> list[dict]:
    q = ANILIST_QUERY_ANIME if kind == "anime" else ANILIST_QUERY_MANGA
    js = _post_json("https://graphql.anilist.co", {"query": q, "variables": {"n": limit}})
    media = ((js.get("data") or {}).get("Page") or {}).get("media") or []
    out = []
    for m in media:
        title = m.get("title") or {}
        cover = m.get("coverImage") or {}
        sd = m.get("startDate") or {}
        out.append({
            "id": m.get("id"),
            "title_romaji": title.get("romaji") or "",
            "title_english": title.get("english") or "",
            "title_native": title.get("native") or "",
            "cover": cover.get("extraLarge") or cover.get("large") or "",
            "banner": m.get("bannerImage") or "",
            "score": m.get("averageScore"),
            "popularity": m.get("popularity"),
            "favourites": m.get("favourites"),
            "genres": m.get("genres") or [],
            "format": m.get("format") or "",
            "episodes": m.get("episodes"),
            "chapters": m.get("chapters"),
            "volumes": m.get("volumes"),
            "status": m.get("status") or "",
            "season": m.get("season") or "",
            "year": m.get("seasonYear") or sd.get("year"),
            "start_date": "-".join(str(x) for x in (sd.get("year"), sd.get("month"), sd.get("day")) if x) if sd else "",
            "url": m.get("siteUrl") or f"https://anilist.co/{kind}/{m.get('id')}",
        })
    return out


def fetch_bangumi() -> dict:
    _st, _h, raw, _nm = http_fetch("https://api.bgm.tv/calendar", timeout=25,
                                   headers={"Accept": "application/json", "User-Agent": "DimensionPulse/1.0 (personal ACGN intel dashboard)"})
    days = json.loads(raw.decode("utf-8", "replace"))
    out = []
    for d in days:
        wd = d.get("weekday") or {}
        items = []
        for it in d.get("items") or []:
            images = it.get("images") or {}
            rating = it.get("rating") or {}
            img = images.get("large") or images.get("common") or images.get("medium") or ""
            if img.startswith("http://"):
                img = "https://" + img[len("http://"):]
            item_url = it.get("url") or f"https://bgm.tv/subject/{it.get('id')}"
            if item_url.startswith("http://"):
                item_url = "https://" + item_url[len("http://"):]
            items.append({
                "id": it.get("id"),
                "name": it.get("name_cn") or it.get("name") or "",
                "name_ja": it.get("name") or "",
                "name_cn": it.get("name_cn") or "",
                "image": img,
                "air_date": it.get("air_date") or "",
                "air_weekday": it.get("air_weekday"),
                "score": rating.get("score"),
                "total": rating.get("total"),
                "rank": it.get("rank"),
                "summary": (it.get("summary") or "")[:180],
                "url": item_url,
            })
        items.sort(key=lambda x: (-(x["total"] or 0), -(x["score"] or 0)))
        out.append({"weekday": {"id": wd.get("id"), "en": wd.get("en") or "", "cn": wd.get("cn") or "", "ja": wd.get("ja") or ""},
                    "items": items})
    out.sort(key=lambda x: x["weekday"]["id"] or 0)
    return {"days": out, "total": sum(len(x["items"]) for x in out)}


def _steam_item(it: dict) -> dict:
    appid = it.get("id")
    img = it.get("large_capsule_image") or it.get("header_image") or it.get("small_capsule_image") or ""
    return {
        "id": appid,
        "name": it.get("name") or "",
        "discounted": bool(it.get("discounted")),
        "discount_percent": it.get("discount_percent") or 0,
        "original_price": it.get("original_price"),
        "final_price": it.get("final_price"),
        "currency": it.get("currency") or "CNY",
        "image": img,
        "windows": bool(it.get("windows_available")),
        "mac": bool(it.get("mac_available")),
        "linux": bool(it.get("linux_available")),
        "url": f"https://store.steampowered.com/app/{appid}/",
    }


def fetch_steam() -> dict:
    cfg = settings().get("radar", {})
    cc = cfg.get("steam_cc", "cn")
    lang = cfg.get("steam_lang", "schinese")
    url = f"https://store.steampowered.com/api/featuredcategories?cc={cc}&l={lang}"
    _st, _h, raw, _nm = http_fetch(url, timeout=25, headers={"Accept": "application/json"})
    js = json.loads(raw.decode("utf-8", "replace"))
    out = {}
    for key in ("top_sellers", "new_releases", "coming_soon", "specials"):
        items = ((js.get(key) or {}).get("items") or [])[:12]
        out[key] = [_steam_item(it) for it in items]
    return out


def _empty_radar(error: str = "") -> dict:
    return {"updated_at": "", "errors": [error] if error else [], "anilist": {"anime": [], "manga": []},
            "bangumi": {"days": [], "total": 0}, "steam": {}}


def refresh_radar(force: bool = False) -> dict:
    cfg = settings().get("radar", {})
    if not cfg.get("enabled", True):
        return kv_get(connect(), RADAR_KEY, _empty_radar())
    conn = connect()
    try:
        cached = kv_get(conn, RADAR_KEY)
        if cached and not force:
            upd = parse_date(cached.get("updated_at"))
            age = time.time() - (upd.timestamp() if upd else 0)
            if age < int(cfg.get("interval_minutes", 180)) * 60:
                return cached
    finally:
        conn.close()
    if not _radar_lock.acquire(blocking=False):
        conn = connect()
        try:
            return kv_get(conn, RADAR_KEY, _empty_radar("refresh in progress"))
        finally:
            conn.close()
    t0 = time.time()
    limit = int(cfg.get("anilist_limit", 15))
    radar = _empty_radar()
    errors: list[str] = []
    try:
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            futs = {
                "anime": ex.submit(fetch_anilist, "anime", limit),
                "manga": ex.submit(fetch_anilist, "manga", max(8, limit - 3)),
                "bangumi": ex.submit(fetch_bangumi),
                "steam": ex.submit(fetch_steam),
            }
            for name, fut in futs.items():
                try:
                    res = fut.result()
                    if name in ("anime", "manga"):
                        radar["anilist"][name] = res
                    else:
                        radar[name] = res
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:120]}")
        radar["updated_at"] = iso()
        radar["errors"] = errors
        radar["duration_ms"] = int((time.time() - t0) * 1000)
        conn = connect()
        try:
            # keep previous sections if a partial failure happened and old data exists
            old = kv_get(conn, RADAR_KEY)
            if old and errors:
                for name in ("anime", "manga"):
                    if not radar["anilist"].get(name) and old.get("anilist", {}).get(name):
                        radar["anilist"][name] = old["anilist"][name]
                if not radar["bangumi"].get("days") and old.get("bangumi", {}).get("days"):
                    radar["bangumi"] = old["bangumi"]
                if not radar["steam"] and old.get("steam"):
                    radar["steam"] = old["steam"]
            kv_set(conn, RADAR_KEY, radar)
        finally:
            conn.close()
        LOG.info("radar refreshed: anime=%d manga=%d bgm=%d steam_keys=%d errors=%s in %dms",
                 len(radar["anilist"]["anime"]), len(radar["anilist"]["manga"]),
                 radar["bangumi"].get("total", 0), len(radar["steam"]), errors, radar["duration_ms"])
        return radar
    finally:
        _radar_lock.release()


def radar_worker(stop_event: threading.Event, log=None) -> None:
    log = log or LOG
    if not settings().get("radar", {}).get("enabled", True):
        return
    stop_event.wait(2.0)
    while not stop_event.is_set():
        try:
            res = refresh_radar(force=True)
            if res.get("errors"):
                log.warning("radar partial errors: %s", res["errors"][:2])
        except Exception as exc:  # noqa: BLE001
            log.warning("radar worker error: %s", str(exc)[:160])
        stop_event.wait(max(300, int(settings().get("radar", {}).get("interval_minutes", 180)) * 30))
