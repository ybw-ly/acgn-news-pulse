# -*- coding: utf-8 -*-
"""Shared helpers for resource adapters: HTTP, RSS parsing, magnet/size extraction."""
from __future__ import annotations

import html
import re
import time
import xml.etree.ElementTree as ET
from typing import Any

from common import _local, _sanitize_xml, canonical_url, clean_text, http_fetch, safe_url

_MAGNET_RE = re.compile(r"magnet:\?[^\s\"'<>]+", re.I)
_SIZE_RE = re.compile(r"\[?\s*([\d.]+\s*(?:GiB|GB|MiB|MB|KiB|KB))\s*\]?", re.I)


def extract_magnets(text: str, limit: int = 3) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in _MAGNET_RE.findall(html.unescape(str(text or ""))):
        m = raw.rstrip(").,;")
        key = m.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(m)
        if len(out) >= limit:
            break
    return out


def guess_size(*texts: Any) -> str:
    for t in texts:
        m = _SIZE_RE.search(str(t or ""))
        if m:
            return m.group(1).replace(" ", "")
    return ""


def parse_rss(raw: bytes) -> list[dict[str, Any]]:
    """Tolerant RSS 2.0 / RDF item parser for torrent feeds."""
    if not raw or not raw.strip():
        return []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        root = ET.fromstring(_sanitize_xml(raw))
    items: list[dict[str, Any]] = []
    for el in root.iter():
        if _local(el.tag).lower() != "item":
            continue
        rec: dict[str, Any] = {"title": "", "link": "", "description": "", "pub_raw": "", "enclosure": "",
                               "categories": [], "guid": "", "info_hash": "", "size_text": ""}
        for child in el:
            name = _local(child.tag).lower()
            if name == "title" and not rec["title"]:
                rec["title"] = clean_text("".join(child.itertext()), 400)
            elif name == "link" and not rec["link"]:
                val = (child.text or "").strip() or (child.get("href") or "").strip()
                if val:
                    rec["link"] = canonical_url(val)
            elif name == "guid" and not rec["guid"]:
                rec["guid"] = (child.text or "").strip()
            elif name == "infohash" and not rec["info_hash"]:
                rec["info_hash"] = (child.text or "").strip()
            elif name == "size" and not rec["size_text"]:
                rec["size_text"] = (child.text or "").strip()
            elif name in ("description", "encoded", "content") and not rec["description"]:
                rec["description"] = "".join(child.itertext())
            elif name in ("pubdate", "published", "updated", "date", "created") and not rec["pub_raw"]:
                rec["pub_raw"] = (child.text or "").strip()
            elif name == "enclosure" and not rec["enclosure"]:
                u = html.unescape(child.get("url") or "").strip()
                rec["enclosure"] = u if u.lower().startswith("magnet:") else safe_url(u)
            elif name == "torrent":
                for sub in child:
                    sn = _local(sub.tag).lower()
                    if sn in ("pubdate", "date") and not rec["pub_raw"]:
                        rec["pub_raw"] = (sub.text or "").strip()
                    elif sn == "link" and not rec["link"]:
                        val = (sub.text or "").strip()
                        if val:
                            rec["link"] = canonical_url(val)
            elif name == "category":
                c = (child.text or child.get("term") or "").strip()
                if c:
                    rec["categories"].append(c[:60])
        if rec["title"] or rec["link"]:
            items.append(rec)
    return items


def fetch_feed(cfg: dict[str, Any], timeout: float = 30, attempts: int = 2) -> bytes:
    url = str(cfg.get("url") or "")
    last: Exception | None = None
    for i in range(max(1, attempts)):
        try:
            st, _hdrs, body, _nm = http_fetch(
                url,
                use_proxy=not cfg.get("direct", True),
                timeout=timeout,
                headers={"Accept": "application/rss+xml, application/xml, text/xml, */*"},
                max_bytes=6_000_000,
            )
            if st == 200:
                return body
            last = RuntimeError(f"HTTP {st}")
        except Exception as exc:  # noqa: BLE001
            last = exc
        if i + 1 < attempts:
            time.sleep(1.5)
    raise last if last else RuntimeError("feed fetch failed")


def fetch_page(url: str, direct: bool = True, timeout: float = 10) -> str:
    if not url:
        return ""
    try:
        st, _hdrs, body, _nm = http_fetch(
            url,
            use_proxy=not direct,
            timeout=timeout,
            headers={"Accept": "text/html, application/xhtml+xml, */*"},
            max_bytes=1_500_000,
        )
        if st != 200:
            return ""
        return body.decode("utf-8", "replace")
    except Exception:
        return ""
