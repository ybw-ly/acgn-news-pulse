# -*- coding: utf-8 -*-
"""ACGNX (share.acgnx.se) RSS adapter: description embeds magnet links."""
from __future__ import annotations

from typing import Any

from resources import base


def fetch(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    raw = base.fetch_feed(cfg)
    rows = base.parse_rss(raw)
    limit = int(cfg.get("max_items") or 50)
    out: list[dict[str, Any]] = []
    for it in rows[:limit]:
        links: list[dict[str, str]] = []
        seen: set[str] = set()
        for m in base.extract_magnets(it["description"], 3):
            if m not in seen:
                seen.add(m)
                links.append({"type": "magnet", "label": "磁力", "url": m})
        if it["enclosure"] and it["enclosure"] not in seen:
            seen.add(it["enclosure"])
            links.append({"type": "torrent", "label": "种子", "url": it["enclosure"]})
        if it["link"] and it["link"] not in seen:
            seen.add(it["link"])
            links.append({"type": "page", "label": "发布页", "url": it["link"]})
        out.append({
            "source_id": cfg.get("id") or "acgnx",
            "source_name": cfg.get("name") or "ACGNX",
            "raw_title": it["title"],
            "page_url": it["link"],
            "pub_raw": it["pub_raw"],
            "size": base.guess_size(it["title"], it["description"]),
            "links": links,
        })
    return out
