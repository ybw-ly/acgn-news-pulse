# -*- coding: utf-8 -*-
"""Mikan Project RSS adapter: feed carries torrent enclosure; magnet is on the episode page."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from resources import base


def fetch(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    raw = base.fetch_feed(cfg)
    rows = base.parse_rss(raw)
    limit = int(cfg.get("max_items") or 25)
    rows = rows[:limit]
    direct = bool(cfg.get("direct", True))
    resolve = bool(cfg.get("resolve_magnet", True))
    pages: dict[str, str] = {}
    if resolve:
        def _load(it: dict[str, Any]) -> tuple[str, str]:
            link = it.get("link") or ""
            return link, base.fetch_page(link, direct=direct, timeout=10) if link else ""

        workers = max(1, min(8, int(cfg.get("resolve_workers") or 6)))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for link, page in pool.map(_load, rows):
                if link:
                    pages[link] = page
        # second pass: retry pages that still have no magnet
        for it in rows:
            link = it.get("link") or ""
            if link and not base.extract_magnets(pages.get(link, ""), 1):
                page = base.fetch_page(link, direct=direct, timeout=12)
                if page:
                    pages[link] = page
    out: list[dict[str, Any]] = []
    for it in rows:
        links: list[dict[str, str]] = []
        seen: set[str] = set()
        magnet = ""
        if resolve and it["link"]:
            ms = base.extract_magnets(pages.get(it["link"], ""), 1)
            if ms:
                magnet = ms[0]
        if magnet:
            seen.add(magnet)
            links.append({"type": "magnet", "label": "磁力", "url": magnet})
        if it["enclosure"] and it["enclosure"] not in seen:
            seen.add(it["enclosure"])
            links.append({"type": "torrent", "label": "种子", "url": it["enclosure"]})
        if it["link"] and it["link"] not in seen:
            links.append({"type": "page", "label": "发布页", "url": it["link"]})
        out.append({
            "source_id": cfg.get("id") or "mikan",
            "source_name": cfg.get("name") or "Mikan Project",
            "raw_title": it["title"],
            "page_url": it["link"],
            "pub_raw": it["pub_raw"],
            "size": base.guess_size(it["description"], it["title"]),
            "links": links,
        })
    return out
