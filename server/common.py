# -*- coding: utf-8 -*-
"""Shared helpers: config, text/date utils, robust RSS/Atom parsing, HTTP."""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
WEB_DIR = ROOT / "web"
DATA_DIR.mkdir(parents=True, exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36 DimensionPulse/1.0")

_SETTINGS_CACHE: dict[str, Any] | None = None
_SETTINGS_MTIME = 0.0


def settings(reload: bool = False) -> dict[str, Any]:
    global _SETTINGS_CACHE, _SETTINGS_MTIME
    p = CONFIG_DIR / "settings.json"
    try:
        mt = p.stat().st_mtime
    except OSError:
        mt = 0.0
    if reload or _SETTINGS_CACHE is None or mt != _SETTINGS_MTIME:
        with open(p, encoding="utf-8") as fh:
            _SETTINGS_CACHE = json.load(fh)
        _SETTINGS_MTIME = mt
    return _SETTINGS_CACHE


def load_sources() -> list[dict[str, Any]]:
    with open(CONFIG_DIR / "sources.json", encoding="utf-8") as fh:
        data = json.load(fh)
    return data["sources"]


def db_path() -> Path:
    s = settings()
    p = Path(s.get("db_path", "data/acg.db"))
    if not p.is_absolute():
        p = ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------
# time
# ---------------------------------------------------------------------------
def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    dt = dt or utcnow()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_ago(seconds: int | float = 0, hours: int | float = 0, days: int | float = 0) -> str:
    return iso(utcnow() - timedelta(seconds=seconds, hours=hours, days=days))


def parse_date(value: Any) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc)
        except Exception:
            return None
    s = str(value).strip()
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:
        pass
    s2 = s.replace("Z", "+00:00") if s.endswith("Z") else s
    try:
        d = datetime.fromisoformat(s2)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:
        pass
    for fmt in ("%Y/%m/%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y-%m-%d %H:%M",
                "%Y年%m月%d日 %H:%M", "%Y年%m月%d日"):
        try:
            d = datetime.strptime(s, fmt).replace(tzinfo=timezone.utc)
            return d
        except Exception:
            continue
    m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})", s)
    if m:
        try:
            return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        except Exception:
            return None
    return None


# ---------------------------------------------------------------------------
# text
# ---------------------------------------------------------------------------
_WS_RE = re.compile(r"\s+")
_TAG_RE = re.compile(r"<[^>]+>")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def strip_html(text: Any) -> str:
    if not text:
        return ""
    s = str(text)
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", " ", s)
    s = _TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = s.replace("\u00a0", " ").replace("\u3000", " ")
    s = _CTRL_RE.sub("", s)
    return _WS_RE.sub(" ", s).strip()


def clean_text(value: Any, limit: int = 700) -> str:
    s = strip_html(value)
    if len(s) > limit:
        s = s[: limit - 1].rstrip() + "…"
    return s


def norm_ws(value: Any) -> str:
    return _WS_RE.sub(" ", str(value or "")).strip()


def sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()


_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
                    "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "ref_src", "cmpid", "partner",
                    "output", "outputtype", "ito", "smid", "guccounter", "guce_referrer",
                    "guce_referrer_sig", "share", "si", "s", "spm", "from", "source",
                    "feature", "at_medium", "at_campaign"}


def canonical_url(url: Any) -> str:
    raw = html.unescape(str(url or "").strip())
    try:
        parts = urllib.parse.urlsplit(raw)
    except Exception:
        return raw
    if parts.scheme not in ("http", "https"):
        return raw
    q = [(k, v) for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=True)
         if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith("utm_")]
    # keep query for query-style article URLs only when meaningful
    path = parts.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path,
                                    urllib.parse.urlencode(q), ""))


def safe_url(url: Any) -> str:
    raw = html.unescape(str(url or "").strip())
    if raw.startswith("//"):
        raw = "https:" + raw
    try:
        parts = urllib.parse.urlsplit(raw)
    except Exception:
        return ""
    if parts.scheme in ("http", "https") and parts.netloc:
        return raw
    return ""


def locale_hour(iso_text: str, offset_hours: int = 8) -> str | None:
    """Return 'YYYY-MM-DDTHH' in UTC+offset for an ISO UTC timestamp."""
    try:
        dt = datetime.strptime(iso_text[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        return (dt + timedelta(hours=offset_hours)).strftime("%Y-%m-%dT%H")
    except Exception:
        return None


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
def make_opener(use_proxy: bool = True, proxy_url: str | None = None) -> urllib.request.OpenerDirector:
    if not use_proxy:
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    proxy = proxy_url if proxy_url is not None else settings().get("proxy", "")
    if proxy:
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener()


def http_fetch(url: str, *, use_proxy: bool = True, timeout: float = 20, headers: dict | None = None,
               etag: str | None = None, last_modified: str | None = None, max_bytes: int = 6_000_000,
               method: str = "GET", data: bytes | None = None) -> tuple[int, dict, bytes, bool]:
    """Return (status, headers, body, not_modified). 304 -> body b''."""
    h = {"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, "
         "application/json, text/xml, text/html, */*", "Accept-Language": "en-US,en;q=0.8,ja;q=0.7,zh-CN;q=0.6"}
    if headers:
        h.update(headers)
    if etag:
        h["If-None-Match"] = etag
    if last_modified:
        h["If-Modified-Since"] = last_modified
    opener = make_opener(use_proxy)
    req = urllib.request.Request(url, headers=h, data=data, method=method)
    try:
        with opener.open(req, timeout=timeout) as r:
            body = r.read(max_bytes)
            return r.status, {k.lower(): v for k, v in r.headers.items()}, body, False
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return 304, {k.lower(): v for k, v in (e.headers or {}).items()}, b"", True
        raise


# ---------------------------------------------------------------------------
# Feed parsing (RSS 2.0 / RSS 1.0 RDF / Atom), tolerant of slight breakage
# ---------------------------------------------------------------------------
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _find_text(el: ET.Element, names: tuple[str, ...]) -> str:
    for child in el:
        if _local(child.tag).lower() in names:
            txt = "".join(child.itertext()).strip()
            if txt:
                return txt
    return ""


def _first_link(el: ET.Element) -> str:
    fallback = ""
    for child in el:
        if _local(child.tag).lower() != "link":
            continue
        href = child.get("href")
        txt = (child.text or "").strip()
        if href:
            rel = (child.get("rel") or "alternate").lower()
            if rel == "alternate":
                return href
            fallback = fallback or href
        elif txt:
            if not fallback:
                fallback = txt
    if fallback:
        return fallback
    guid = _find_text(el, ("guid", "id"))
    if guid.startswith("http"):
        return guid
    return _find_text(el, ("origlink", "feedburner:origlink"))


_IMG_SRC_RE = re.compile(r"""<img[^>]+src=["']([^"']+)["']""", re.I)


def _extract_image(el: ET.Element, raw_html: str) -> str:
    for child in el:
        name = _local(child.tag).lower()
        if name in ("enclosure",):
            u = safe_url(child.get("url"))
            typ = (child.get("type") or "").lower()
            if u and (not typ or typ.startswith("image")):
                return u
        if name in ("content", "thumbnail"):
            u = safe_url(child.get("url"))
            if u:
                return u
        if name == "image":
            u = safe_url(child.get("href") or _find_text(child, ("url",)))
            if u:
                return u
    if raw_html:
        m = _IMG_SRC_RE.search(raw_html)
        if m:
            return safe_url(m.group(1))
    return ""


def _sanitize_xml(raw: bytes) -> bytes:
    txt = raw.decode("utf-8", "replace")
    txt = txt.lstrip("\ufeff \r\n\t")
    txt = re.sub(r"^\s*<\?xml[^>]*\?>", "", txt)
    txt = re.sub(r"<!DOCTYPE[^>]*>", "", txt, flags=re.I)
    txt = _CTRL_RE.sub("", txt)
    # replace named HTML entities other than xml built-ins + numeric
    def repl(m):
        name = m.group(1)
        if name in ("amp", "lt", "gt", "quot", "apos"):
            return m.group(0)
        ch = html.unescape(m.group(0))
        if ch == m.group(0):
            return " "
        return "".join(f"&#{ord(c)};" for c in ch)
    txt = re.sub(r"&([A-Za-z][A-Za-z0-9]+);", repl, txt)
    return txt.encode("utf-8")


def parse_feed(raw: bytes) -> list[dict[str, Any]]:
    """Parse RSS/Atom/RDF bytes into a list of raw item dicts."""
    if not raw or not raw.strip():
        return []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        root = ET.fromstring(_sanitize_xml(raw))
    tag = _local(root.tag).lower()
    entries: list[ET.Element] = []
    if tag == "feed":
        entries = [c for c in root if _local(c.tag).lower() == "entry"]
    elif tag == "rss":
        for ch in root:
            if _local(ch.tag).lower() == "channel":
                entries = [c for c in ch if _local(c.tag).lower() == "item"]
                break
    elif tag == "rdf":
        entries = [c for c in root if _local(c.tag).lower() == "item"]
    else:
        for ch in root.iter():
            if _local(ch.tag).lower() == "item":
                entries.append(ch)
    items: list[dict[str, Any]] = []
    for it in entries:
        title = clean_text(_find_text(it, ("title",)), 300)
        link = canonical_url(_first_link(it))
        raw_html = _find_text(it, ("encoded", "content", "description", "summary", "group"))
        summary = clean_text(raw_html, 800)
        date_raw = _find_text(it, ("pubdate", "published", "issued", "updated", "date", "created",
                                   "modified", "firstpublished"))
        image = _extract_image(it, raw_html)
        cats = []
        for child in it:
            if _local(child.tag).lower() == "category":
                t = (child.text or child.get("term") or "").strip()
                if t:
                    cats.append(t[:60])
        author = clean_text(_find_text(it, ("creator", "author", "byline")), 80)
        if not title and not link:
            continue
        items.append({"title": title, "url": link, "summary": summary, "date_raw": date_raw,
                      "image": image, "categories": cats[:8], "author": author})
    return items


def json_response(handler, obj: Any, status: int = 200) -> None:
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)
