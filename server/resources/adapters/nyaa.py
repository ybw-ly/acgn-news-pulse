# -*- coding: utf-8 -*-
"""Nyaa.si RSS adapter: builds magnet links from nyaa:infoHash; guid is the view page."""
from __future__ import annotations

import urllib.parse
from typing import Any

from resources import base

_TRACKERS = (
    "http://nyaa.tracker.wf:7777/announce",
    "udp://tracker.opentrackr.org:1337/announce",
    "udp://open.stealth.si:80/announce",
    "udp://exodus.desync.com:6969/announce",
)


def _magnet(info_hash: str, title: str) -> str:
    h = (info_hash or "").strip()
    if not h:
        return ""
    q = urllib.parse.quote(title or "")
    return "magnet:?xt=urn:btih:%s&dn=%s&%s" % (h, q, "&".join("tr=" + urllib.parse.quote(t, safe="") for t in _TRACKERS))


def fetch(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    raw = base.fetch_feed(cfg)
    rows = base.parse_rss(raw)
    limit = int(cfg.get("max_items") or 75)
    out: list[dict[str, Any]] = []
    for it in rows[:limit]:
        links: list[dict[str, str]] = []
        seen: set[str] = set()
        m = _magnet(it.get("info_hash") or "", it.get("title") or "")
        if m:
            seen.add(m)
            links.append({"type": "magnet", "label": "磁力", "url": m})
        if it["link"] and it["link"] not in seen:
            seen.add(it["link"])
            links.append({"type": "torrent", "label": "种子", "url": it["link"]})
        page = it.get("guid") or ""
        if page and page.startswith("http") and page not in seen:
            seen.add(page)
            links.append({"type": "page", "label": "发布页", "url": page})
        out.append({
            "source_id": cfg.get("id") or "nyaa",
            "source_name": cfg.get("name") or "Nyaa",
            "raw_title": it["title"],
            "page_url": page or it["link"],
            "pub_raw": it["pub_raw"],
            "size": (it.get("size_text") or "").replace(" ", ""),
            "links": links,
        })
    return out
