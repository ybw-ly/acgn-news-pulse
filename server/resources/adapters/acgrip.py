# -*- coding: utf-8 -*-
"""ACG.RIP RSS adapter: feed carries .torrent enclosure + topic page link.

The RSS endpoint returns 30 items per page; ?page=N gives older pages, so
rss_pages (default 2) lets the adapter reach the per-source item cap.
"""
from __future__ import annotations

from typing import Any

from resources import base


def _page_url(url: str, page: int) -> str:
    if page <= 1:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}page={page}"


def fetch(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    limit = int(cfg.get("max_items") or 25)
    pages = max(1, int(cfg.get("rss_pages") or 1))
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for page in range(1, pages + 1):
        sub = dict(cfg)
        sub["url"] = _page_url(str(cfg.get("url") or ""), page)
        try:
            chunk = base.parse_rss(base.fetch_feed(sub))
        except Exception:
            if page == 1:
                raise
            break
        if not chunk:
            break
        fresh = 0
        for it in chunk:
            key = it.get("link") or it.get("title") or ""
            if key and key in seen:
                continue
            if key:
                seen.add(key)
            rows.append(it)
            fresh += 1
        if not fresh:
            break
        if len(rows) >= limit:
            break
    out: list[dict[str, Any]] = []
    for it in rows[:limit]:
        links: list[dict[str, str]] = []
        seen_links: set[str] = set()
        if it["enclosure"] and not it["enclosure"].lower().startswith("magnet:"):
            seen_links.add(it["enclosure"])
            links.append({"type": "torrent", "label": "种子", "url": it["enclosure"]})
        if it["link"] and it["link"] not in seen_links:
            seen_links.add(it["link"])
            links.append({"type": "page", "label": "发布页", "url": it["link"]})
        out.append({
            "source_id": cfg.get("id") or "acgrip",
            "source_name": cfg.get("name") or "ACG.RIP",
            "raw_title": it["title"],
            "page_url": it["link"],
            "pub_raw": it["pub_raw"],
            "size": base.guess_size(it["title"], it["description"]),
            "links": links,
        })
    return out
