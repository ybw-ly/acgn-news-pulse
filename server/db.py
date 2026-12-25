# -*- coding: utf-8 -*-
"""SQLite storage for Dimension Pulse."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from common import db_path, iso, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    publisher TEXT DEFAULT '',
    url TEXT NOT NULL,
    homepage TEXT DEFAULT '',
    lang TEXT DEFAULT 'en',
    zone TEXT DEFAULT 'en',
    hint TEXT DEFAULT 'other',
    kind TEXT DEFAULT 'media',
    region TEXT DEFAULT '',
    refresh_minutes INTEGER DEFAULT 20,
    max_items INTEGER DEFAULT 30,
    enabled INTEGER DEFAULT 1,
    direct INTEGER DEFAULT 0,
    etag TEXT DEFAULT '',
    last_modified TEXT DEFAULT '',
    last_fetch_at TEXT DEFAULT '',
    last_status TEXT DEFAULT '',
    last_error TEXT DEFAULT '',
    last_items INTEGER DEFAULT 0,
    last_new INTEGER DEFAULT 0,
    total_items INTEGER DEFAULT 0,
    consecutive_failures INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS articles (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT DEFAULT '',
    image_url TEXT DEFAULT '',
    source_id TEXT NOT NULL,
    source_name TEXT DEFAULT '',
    publisher TEXT DEFAULT '',
    lang TEXT DEFAULT 'en',
    zone TEXT DEFAULT 'en',
    category TEXT DEFAULT 'other',
    category_scores TEXT DEFAULT '{}',
    tags TEXT DEFAULT '[]',
    entities TEXT DEFAULT '[]',
    rss_categories TEXT DEFAULT '[]',
    author TEXT DEFAULT '',
    published_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    weight REAL DEFAULT 0,
    fingerprint TEXT DEFAULT '',
    translated INTEGER DEFAULT 0,
    title_zh TEXT DEFAULT '',
    summary_zh TEXT DEFAULT '',
    summary_zh_attempts INTEGER DEFAULT 0,
    hidden INTEGER DEFAULT 0,
    UNIQUE(source_id, fingerprint)
);
CREATE INDEX IF NOT EXISTS ix_articles_pub ON articles(published_at DESC);
CREATE INDEX IF NOT EXISTS ix_articles_cat ON articles(category);
CREATE INDEX IF NOT EXISTS ix_articles_src ON articles(source_id);
CREATE INDEX IF NOT EXISTS ix_articles_zone ON articles(zone);
CREATE INDEX IF NOT EXISTS ix_articles_lang ON articles(lang);
CREATE INDEX IF NOT EXISTS ix_articles_translated ON articles(translated);
CREATE TABLE IF NOT EXISTS translations (
    hash TEXT NOT NULL,
    target TEXT NOT NULL,
    text TEXT NOT NULL,
    provider TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    PRIMARY KEY(hash, target)
);
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS resource_sources (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    homepage TEXT DEFAULT '',
    url TEXT DEFAULT '',
    kind TEXT DEFAULT 'bt',
    enabled INTEGER DEFAULT 1,
    direct INTEGER DEFAULT 1,
    max_items INTEGER DEFAULT 8,
    refresh_minutes INTEGER DEFAULT 30,
    last_fetch_at TEXT DEFAULT '',
    last_status TEXT DEFAULT '',
    last_error TEXT DEFAULT '',
    last_items INTEGER DEFAULT 0,
    total_items INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS works (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    title_key TEXT NOT NULL UNIQUE,
    alt_titles TEXT DEFAULT '[]',
    bgm_id INTEGER,
    title_zh TEXT DEFAULT '',
    title_orig TEXT DEFAULT '',
    cover_url TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS resources (
    id TEXT PRIMARY KEY,
    work_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    source_name TEXT DEFAULT '',
    raw_title TEXT NOT NULL,
    title TEXT DEFAULT '',
    season INTEGER DEFAULT 0,
    episode TEXT DEFAULT '',
    group_name TEXT DEFAULT '',
    quality TEXT DEFAULT '',
    lang TEXT DEFAULT '',
    size TEXT DEFAULT '',
    links TEXT DEFAULT '[]',
    page_url TEXT DEFAULT '',
    published_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    alive INTEGER DEFAULT 1,
    hidden INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_resources_work ON resources(work_id);
CREATE INDEX IF NOT EXISTS ix_resources_pub ON resources(published_at DESC);
CREATE INDEX IF NOT EXISTS ix_resources_src ON resources(source_id);
CREATE TABLE IF NOT EXISTS catalog (
    id INTEGER PRIMARY KEY,
    subject_type INTEGER DEFAULT 2,
    platform TEXT DEFAULT '',
    category TEXT DEFAULT '',
    region TEXT DEFAULT '',
    name TEXT DEFAULT '',
    name_cn TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    date TEXT DEFAULT '',
    year INTEGER,
    cover_url TEXT DEFAULT '',
    score REAL,
    rank INTEGER,
    eps INTEGER,
    tags TEXT DEFAULT '[]',
    meta_tags TEXT DEFAULT '[]',
    status TEXT DEFAULT '',
    infobox_end TEXT DEFAULT '',
    updated_at TEXT DEFAULT '',
    fetched_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_catalog_cat ON catalog(category);
CREATE INDEX IF NOT EXISTS ix_catalog_region ON catalog(region);
CREATE INDEX IF NOT EXISTS ix_catalog_year ON catalog(year);
CREATE INDEX IF NOT EXISTS ix_catalog_status ON catalog(status);
CREATE INDEX IF NOT EXISTS ix_catalog_rank ON catalog(rank);
CREATE INDEX IF NOT EXISTS ix_catalog_score ON catalog(score);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path()), timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


def init_db(conn: sqlite3.Connection | None = None) -> None:
    own = conn is None
    conn = conn or connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        if own:
            conn.close()


def sync_sources(conn: sqlite3.Connection, sources: list[dict[str, Any]]) -> None:
    for s in sources:
        conn.execute(
            """INSERT INTO sources (id, name, publisher, url, homepage, lang, zone, hint, kind, region,
                                    refresh_minutes, max_items, enabled, direct)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                 name=excluded.name, publisher=excluded.publisher, url=excluded.url,
                 homepage=excluded.homepage, lang=excluded.lang, zone=excluded.zone,
                 hint=excluded.hint, kind=excluded.kind, region=excluded.region,
                 refresh_minutes=excluded.refresh_minutes, max_items=excluded.max_items,
                 enabled=excluded.enabled, direct=excluded.direct""",
            (s["id"], s["name"], s.get("publisher", s["name"]), s["url"], s.get("homepage", ""),
             s.get("lang", "en"), s.get("zone", "en"), s.get("hint", "other"), s.get("kind", "media"),
             s.get("region", ""), int(s.get("refresh_minutes", 20)), int(s.get("max_items", 30)),
             1 if s.get("enabled", True) else 0, 1 if s.get("direct") else 0),
        )
    conn.commit()


def kv_get(conn: sqlite3.Connection, key: str, default: Any = None) -> Any:
    row = conn.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    if not row or row["value"] is None:
        return default
    try:
        return json.loads(row["value"])
    except Exception:
        return default


def kv_set(conn: sqlite3.Connection, key: str, value: Any) -> None:
    conn.execute(
        "INSERT INTO kv(key, value, updated_at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
        (key, json.dumps(value, ensure_ascii=False), iso()),
    )
    conn.commit()
