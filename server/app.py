#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Dimension Pulse · 次元脉冲 — ACGN intel tracking & aggregation site.

Standard library only. One Python process + SQLite + static JS frontend.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import briefing as briefing_mod  # noqa: E402
import ingest  # noqa: E402
import queries  # noqa: E402
import queries as pulse_mod  # noqa: E402  (pulse_payload lives in queries.py)
import radar as radar_mod  # noqa: E402
import translate as translate_mod  # noqa: E402
from resources import queries as resources_queries  # noqa: E402
from resources import service as resources_service  # noqa: E402
from catalog import queries as catalog_queries  # noqa: E402
from common import DATA_DIR, ROOT, WEB_DIR, iso, iso_ago, json_response, load_sources, settings, utcnow  # noqa: E402
from db import connect, init_db, kv_get, kv_set, sync_sources  # noqa: E402
from lexicon import LEXICON_VERSION  # noqa: E402

SERVICE = "acg-pulse"
VERSION = "1.0.0"
START_TIME = time.time()
LOG = logging.getLogger("server")

_AI_LOCK = threading.Lock()
_SUMMARY_SEM = threading.Semaphore(3)
_BG_SEM = threading.Semaphore(2)
_IMG_CACHE: dict[str, tuple[float, str, bytes]] = {}
_IMG_LOCK = threading.Lock()
_IMG_TTL = 6 * 3600
_IMG_ALLOWED_HOSTS = {
    "lain.bgm.tv", "s4.anilist.co", "cdn.anilist.co", "s4.anilist.co.",
    "shared.akamai.steamstatic.com", "cdn.akamai.steamstatic.com", "cdn.cloudflare.steamstatic.com",
    "steamcdn-a.akamaihd.net", "store.steampowered.com", "media.steampowered.com",
    "clan.akamai.steamstatic.com", "avatars.akamai.steamstatic.com",
}


def _serve_proxied_image(handler, url: str) -> None:
    """Whitelisted image proxy for radar covers (Bangumi / AniList / Steam) via configured proxy."""
    import time as _time
    import urllib.parse as _up
    from common import http_fetch
    raw = (url or "").strip()
    try:
        parts = _up.urlsplit(raw)
    except Exception:
        parts = None
    if not parts or parts.scheme not in ("http", "https") or (parts.hostname or "").lower() not in _IMG_ALLOWED_HOSTS:
        handler._send(404, b"", "image/jpeg")
        return
    host = (parts.hostname or "").lower()
    key = raw
    now = _time.time()
    with _IMG_LOCK:
        hit = _IMG_CACHE.get(key)
        if hit and hit[0] > now:
            handler._send(200, hit[2], hit[1], {"Cache-Control": "public, max-age=21600"})
            return
    try:
        ref = "https://bgm.tv/" if "bgm.tv" in host else ("https://anilist.co/" if "anilist" in host else "https://store.steampowered.com/")
        st, hdrs, body, _nm = http_fetch(raw, use_proxy=True, timeout=15, max_bytes=1_500_000,
                                       headers={"Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8", "Referer": ref})
        ctype = (hdrs.get("content-type") or "image/jpeg").split(";")[0].strip().lower()
        if st != 200 or not body or not ctype.startswith("image/"):
            handler._send(404, b"", "image/jpeg")
            return
        with _IMG_LOCK:
            if len(_IMG_CACHE) > 400:
                for k in list(_IMG_CACHE.keys())[:80]:
                    _IMG_CACHE.pop(k, None)
            _IMG_CACHE[key] = (now + _IMG_TTL, ctype, body)
        handler._send(200, body, ctype, {"Cache-Control": "public, max-age=21600"})
    except Exception:
        handler._send(404, b"", "image/jpeg")

MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".webmanifest": "application/manifest+json",
}

PUBLIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/radar.html": "radar.html",
    "/briefing.html": "briefing.html",
    "/sources.html": "sources.html",
    "/resources.html": "resources.html",
    "/resources.css": "resources.css",
    "/catalog.html": "catalog.html",
    "/catalog.css": "catalog.css",
    "/styles.css": "styles.css",
    "/ui.js": "ui.js",
    "/share-card.js": "share-card.js",
    "/app.js": "app.js",
    "/radar.js": "radar.js",
    "/briefing.js": "briefing.js",
    "/sources.js": "sources.js",
    "/resources.js": "resources.js",
    "/catalog.js": "catalog.js",
    "/favicon.svg": "favicon.svg",
}

CSP = ("default-src 'self'; img-src 'self' https: data:; style-src 'self' 'unsafe-inline'; "
       "script-src 'self'; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; "
       "frame-ancestors 'none'")


def _bg_refresh(reason: str) -> None:
    try:
        res = ingest.refresh_sources(reason=reason, force_all=True)
        LOG.info("manual refresh done: %s", {k: res.get(k) for k in ("sources_ok", "sources_failed", "new_items", "busy")})
    except Exception as exc:  # noqa: BLE001
        LOG.warning("manual refresh error: %s", str(exc)[:160])


def _bg_refresh_resources(reason: str) -> None:
    try:
        res = resources_service.refresh_resources(reason=reason)
        LOG.info("resource refresh done: %s", {k: res.get(k) for k in ("ok", "busy", "sources_ok", "sources_failed", "new_items")})
    except Exception as exc:  # noqa: BLE001
        LOG.warning("resource refresh error: %s", str(exc)[:160])


def _resource_scheduler_loop(stop_event: threading.Event) -> None:
    minutes = resources_service.schedule_minutes()
    if not minutes:
        return
    LOG.info("resource scheduler: every %d min", minutes)
    while not stop_event.wait(minutes * 60):
        try:
            res = resources_service.refresh_resources(reason="schedule")
            LOG.info("resource schedule done: %s", {k: res.get(k) for k in ("ok", "busy", "sources_ok", "sources_failed", "new_items", "total_resources", "works")})
        except Exception as exc:  # noqa: BLE001
            LOG.warning("resource schedule error: %s", str(exc)[:160])


class Handler(BaseHTTPRequestHandler):
    server_version = "DimensionPulse/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # quieter access log
        if os.environ.get("ACG_VERBOSE"):
            super().log_message(fmt, *args)

    # ---- helpers ----
    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def _qs(self) -> dict:
        parsed = urllib.parse.urlsplit(self.path)
        q = {}
        for k, vals in urllib.parse.parse_qs(parsed.query, keep_blank_values=True).items():
            q[k] = vals[-1] if vals else ""
        return q

    def _path(self) -> str:
        return urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)

    def _is_local(self) -> bool:
        addr = (self.client_address or [""])[0]
        return addr in ("127.0.0.1", "::1", "localhost")

    def _static(self, rel: str) -> None:
        fpath = (WEB_DIR / rel).resolve()
        if not str(fpath).startswith(str(WEB_DIR.resolve())) or not fpath.is_file():
            self._json({"ok": False, "error": "not found"}, 404)
            return
        data = fpath.read_bytes()
        ctype = MIME.get(fpath.suffix.lower(), "application/octet-stream")
        self._send(200, data, ctype, {"Cache-Control": "no-cache"})

    # ---- routing ----
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = self._path()
        qs = self._qs()
        try:
            if path in PUBLIC_FILES:
                self._static(PUBLIC_FILES[path])
                return
            if path.startswith("/api/"):
                self._api_get(path, qs)
                return
            self._json({"ok": False, "error": "not found"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            LOG.exception("GET %s failed", path)
            try:
                self._json({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}"}, 500)
            except Exception:
                pass

    def do_POST(self):
        path = self._path()
        qs = self._qs()
        # drain body (small JSON only)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if 0 < length <= 200_000 else b""
        except Exception:
            body = b""
        try:
            payload = json.loads(body.decode("utf-8", "replace")) if body else {}
            if not isinstance(payload, dict):
                payload = {}
        except Exception:
            payload = {}
        try:
            if path == "/api/refresh":
                if not self._is_local():
                    self._json({"ok": False, "error": "local only"}, 403)
                    return
                th = threading.Thread(target=_bg_refresh, args=("manual",), daemon=True)
                th.start()
                self._json({"ok": True, "started": True})
                return
            if path == "/api/briefing/ai":
                if not self._is_local():
                    self._json({"ok": False, "error": "local only"}, 403)
                    return
                if not _AI_LOCK.acquire(timeout=1):
                    self._json({"ok": False, "error": "生成中，请稍候", "busy": True}, 429)
                    return
                try:
                    conn = connect()
                    try:
                        res = briefing_mod.ai_summary(conn, qs.get("window", "24h"), force=queries.parse_bool(qs.get("force")))
                    finally:
                        conn.close()
                finally:
                    _AI_LOCK.release()
                self._json(res, 200 if res.get("ok") else 502)
                return
            if path == "/api/radar/refresh":
                if not self._is_local():
                    self._json({"ok": False, "error": "local only"}, 403)
                    return
                th = threading.Thread(target=radar_mod.refresh_radar, kwargs={"force": True}, daemon=True)
                th.start()
                self._json({"ok": True, "started": True})
                return
            if path == "/api/resources/refresh":
                if not self._is_local():
                    self._json({"ok": False, "error": "local only"}, 403)
                    return
                th = threading.Thread(target=_bg_refresh_resources, args=("manual",), daemon=True)
                th.start()
                self._json({"ok": True, "started": True})
                return
            self._json({"ok": False, "error": "not found"}, 404)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:  # noqa: BLE001
            LOG.exception("POST %s failed", path)
            try:
                self._json({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}"}, 500)
            except Exception:
                pass

    def _api_get(self, path: str, qs: dict):
        conn = connect()
        try:
            if path == "/api/health":
                total = conn.execute("SELECT COUNT(*) FROM articles WHERE hidden=0").fetchone()[0]
                last = kv_get(conn, "last_ingest_at", "")
                busy = ingest._ingest_lock.locked()
                self._json({"ok": True, "service": SERVICE, "version": VERSION, "articles": total,
                            "last_ingest_at": last, "ingest_busy": busy,
                            "uptime_sec": int(time.time() - START_TIME)})
                return
            if path == "/api/articles":
                self._json(queries.query_articles(conn, qs))
                return
            if path == "/api/pulse":
                self._json(pulse_mod.pulse_payload(conn, qs.get("window", "24h")))
                return
            if path == "/api/radar":
                data = kv_get(conn, "radar")
                if not data:
                    data = radar_mod._empty_radar("radar not ready")
                self._json({"ok": True, **data})
                return
            if path == "/api/briefing":
                b = briefing_mod.build_briefing(conn, qs.get("window", "24h"))
                store = kv_get(conn, "briefing_ai", {}) or {}
                cached = store.get(b.get("ai_key"))
                b["ai"] = cached
                self._json(b)
                return
            if path == "/api/ingest/status":
                self._json({"ok": True, "busy": ingest._ingest_lock.locked(),
                            "last_run": kv_get(conn, "ingest_last_run"),
                            "last_ingest_at": kv_get(conn, "last_ingest_at", "")})
                return
            if path == "/api/sources":
                rows = conn.execute(
                    "SELECT s.*, (SELECT COUNT(*) FROM articles a WHERE a.source_id=s.id) total_articles, "
                    "(SELECT COUNT(*) FROM articles a WHERE a.source_id=s.id AND a.published_at >= ?) recent_articles "
                    "FROM sources s ORDER BY s.zone, s.name", (iso_ago(hours=24),)
                ).fetchall()
                out = []
                for r in rows:
                    out.append({k: r[k] for k in r.keys() if k not in ("etag", "last_modified")})
                self._json({"ok": True, "sources": out,
                            "summary": {"total": len(out), "enabled": sum(1 for x in out if x["enabled"]),
                                        "ok": sum(1 for x in out if x["last_status"] in ("ok", "304")),
                                        "error": sum(1 for x in out if x["last_status"] == "error"),
                                        "pending": sum(1 for x in out if not x["last_status"])}})
                return
            if path == "/api/img":
                _serve_proxied_image(self, qs.get("u", ""))
                return
            if path == "/api/resources":
                self._json(resources_queries.query_resources(conn, qs))
                return
            if path == "/api/resource-sources":
                self._json(resources_queries.list_resource_sources(conn))
                return
            if path.startswith("/api/works/"):
                wid = path[len("/api/works/"):].strip("/")
                res = resources_queries.get_work(conn, wid)
                self._json(res, 200 if res.get("ok") else 404)
                return
            if path == "/api/catalog":
                self._json(catalog_queries.query_catalog(conn, qs))
                return
            if path == "/api/catalog/stats":
                self._json(catalog_queries.catalog_stats(conn))
                return
            if path == "/api/catalog/airing":
                self._json(catalog_queries.airing_catalog(conn, qs))
                return
            if path.startswith("/api/catalog/item/"):
                cid = path[len("/api/catalog/item/"):].strip("/")
                res = catalog_queries.get_catalog_item(conn, cid)
                self._json(res, 200 if res.get("ok") else 404)
                return
            if path == "/api/translate-summary":
                aid = (qs.get("id") or "").strip()
                if not aid:
                    self._json({"ok": False, "error": "missing id"}, 400)
                    return
                if not _SUMMARY_SEM.acquire(timeout=8):
                    self._json({"ok": False, "error": "busy", "busy": True}, 429)
                    return
                try:
                    res = translate_mod.translate_summary_on_demand(aid)
                finally:
                    _SUMMARY_SEM.release()
                self._json(res, 200 if res.get("ok") else 404)
                return
            if path == "/api/background":
                aid = (qs.get("id") or "").strip()
                if not aid:
                    self._json({"ok": False, "error": "missing id"}, 400)
                    return
                if not _BG_SEM.acquire(timeout=8):
                    self._json({"ok": False, "error": "busy", "busy": True}, 429)
                    return
                try:
                    res = translate_mod.background_for_article(aid)
                finally:
                    _BG_SEM.release()
                self._json(res, 200 if res.get("ok") else 404)
                return
            self._json({"ok": False, "error": "not found"}, 404)
        finally:
            conn.close()


def init_runtime() -> None:
    init_db()
    conn = connect()
    try:
        sync_sources(conn, load_sources())
        try:
            resources_service.sync_sources(conn)
        except Exception:
            LOG.warning("resource sources sync failed", exc_info=True)
        # ensure existing zh articles are marked translated=2
        conn.execute("UPDATE articles SET translated=2, title_zh=CASE WHEN title_zh='' THEN title ELSE title_zh END "
                     "WHERE lang IN ('zh','zh-Hant')")
        conn.commit()
        if kv_get(conn, "lexicon_version", 0) != LEXICON_VERSION:
            changed = ingest.reclassify_all(conn)
            kv_set(conn, "lexicon_version", LEXICON_VERSION)
            LOG.info("reclassified articles: changed=%d (lexicon v%s)", changed, LEXICON_VERSION)
    finally:
        conn.close()
    ingest.prune_old(120)


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


def main() -> None:
    from logging.handlers import RotatingFileHandler
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    fh = RotatingFileHandler(DATA_DIR / "server.log", maxBytes=3_000_000, backupCount=4, encoding="utf-8")
    fh.setFormatter(fmt)
    root_logger.addHandler(fh)
    if os.environ.get("ACG_CONSOLE", "1") != "0" and sys.stderr is not None:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root_logger.addHandler(sh)
    cfg = settings()
    host = os.environ.get("HOST", cfg.get("host", "127.0.0.1"))
    port = int(os.environ.get("PORT", cfg.get("port", 8776)))
    init_runtime()
    stop_event = threading.Event()
    if cfg.get("scheduler", True) and not os.environ.get("ACG_NO_BACKGROUND"):
        threading.Thread(target=ingest.scheduler_loop, args=(stop_event,), name="ingest-scheduler", daemon=True).start()
        threading.Thread(target=translate_mod.translate_worker, args=(stop_event,), name="translate-worker", daemon=True).start()
        threading.Thread(target=radar_mod.radar_worker, args=(stop_event,), name="radar-worker", daemon=True).start()
        threading.Thread(target=_resource_scheduler_loop, args=(stop_event,), name="resource-scheduler", daemon=True).start()
    httpd = QuietThreadingHTTPServer((host, port), Handler)
    LOG.info("Dimension Pulse %s listening on http://%s:%d (db=%s)", VERSION, host, port, cfg.get("db_path"))
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        httpd.server_close()


if __name__ == "__main__":
    main()
