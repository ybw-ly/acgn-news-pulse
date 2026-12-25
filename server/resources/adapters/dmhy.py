# -*- coding: utf-8 -*-
"""dmhy (动漫花园) RSS adapter: magnet links live inside the item description."""
from __future__ import annotations

from typing import Any

from resources import base


def fetch(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    raw = base.fetch_feed(cfg)
    rows = base.parse_rss(raw)
    limit = int(cfg.get("max_items") or 8)
    out: list[dict[str, Any]] = []
    for it in rows[:limit]:
        links: list[dict[str, str]] = []
        seen: set[str] = set()
        for m in base.extract_magnets(it["description"], 3):
            if m not in seen:
                seen.add(m)
                links.append({"type": "magnet", "label": "磁力", "url": m})
        enc = it["enclosure"]
        if enc and enc.lower().startswith("magnet:"):
            if enc not in seen:
                seen.add(enc)
                links.append({"type": "magnet", "label": "磁力", "url": enc})
        elif enc and enc not in seen:
            seen.add(enc)
            links.append({"type": "torrent", "label": "种子", "url": enc})
        if it["link"] and it["link"] not in seen:
            links.append({"type": "page", "label": "发布页", "url": it["link"]})
        out.append({
            "source_id": cfg.get("id") or "dmhy",
            "source_name": cfg.get("name") or "动漫花园",
            "raw_title": it["title"],
            "page_url": it["link"],
            "pub_raw": it["pub_raw"],
            "size": base.guess_size(it["title"], it["description"]),
            "links": links,
        })
    return out
