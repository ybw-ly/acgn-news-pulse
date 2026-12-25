# -*- coding: utf-8 -*-
"""Work-level grouping (alt-title + traditional/simplified merge) + Bangumi metadata."""
from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any

from common import ROOT, http_fetch, iso, sha1

from resources import normalize

_ALIASES: dict[str, str] | None = None


def load_aliases() -> dict[str, str]:
    """config/resource_aliases.json -> {normalized key: bangumi search query}."""
    global _ALIASES
    if _ALIASES is None:
        _ALIASES = {}
        try:
            raw = json.loads((ROOT / "config" / "resource_aliases.json").read_text(encoding="utf-8-sig"))
            for k, v in (raw or {}).items():
                nk = normalize.norm_key(k)
                if nk and v:
                    _ALIASES[nk] = str(v)
        except Exception:
            _ALIASES = {}
    return _ALIASES


def _alt_list(raw: str) -> list[str]:
    try:
        data = json.loads(raw or "[]")
        return [str(x) for x in data if x]
    except Exception:
        return []


def ensure_work(conn, parsed: dict[str, Any]) -> tuple[str, bool]:
    """Return (work_id, created). Matches primary/alt title keys (folded to Simplified)."""
    keys: list[str] = []
    for k in [normalize.norm_key(parsed.get("title") or "")] + [normalize.norm_key(a) for a in parsed.get("alt_titles") or []]:
        if k and k not in keys:
            keys.append(k)
    if not keys:
        return "", False
    key_set = set(keys)
    rows = conn.execute("SELECT id, title, title_key, alt_titles, bgm_id, created_at FROM works").fetchall()
    matches = []
    for w in rows:
        wkeys = {normalize.norm_key(w["title_key"])} | {normalize.norm_key(a) for a in _alt_list(w["alt_titles"])}
        wkeys.discard("")
        if wkeys & key_set:
            matches.append(w)
    if matches:
        matches.sort(key=lambda w: (0 if w["bgm_id"] else 1, w["created_at"] or "", w["id"]))
        primary = matches[0]
        alts = set(_alt_list(primary["alt_titles"])) | set(parsed.get("alt_titles") or []) | {parsed["title"]}
        for w in matches[1:]:
            alts |= set(_alt_list(w["alt_titles"]))
            alts.add(w["title"])
            conn.execute("UPDATE resources SET work_id=? WHERE work_id=?", (primary["id"], w["id"]))
            conn.execute("DELETE FROM works WHERE id=?", (w["id"],))
        pk = normalize.norm_key(primary["title"])
        alt_list = [a for a in alts if a and normalize.norm_key(a) != pk]
        conn.execute(
            "UPDATE works SET alt_titles=?, updated_at=? WHERE id=?",
            (json.dumps(alt_list[:20], ensure_ascii=False), iso(), primary["id"]),
        )
        return primary["id"], False
    wid = "w_" + sha1(keys[0])[:10]
    now = iso()
    conn.execute(
        "INSERT OR IGNORE INTO works(id, title, title_key, alt_titles, created_at, updated_at) VALUES(?,?,?,?,?,?)",
        (wid, parsed["title"], keys[0], json.dumps(parsed.get("alt_titles") or [], ensure_ascii=False), now, now),
    )
    return wid, True


def merge_same_bgm(conn) -> int:
    """Merge works that resolved to the same Bangumi subject id."""
    merged = 0
    groups = conn.execute("SELECT bgm_id, COUNT(*) n FROM works WHERE bgm_id IS NOT NULL GROUP BY bgm_id HAVING n > 1").fetchall()
    for g in groups:
        ws = conn.execute("SELECT * FROM works WHERE bgm_id=?", (g["bgm_id"],)).fetchall()
        counts = {w["id"]: conn.execute("SELECT COUNT(*) FROM resources WHERE work_id=?", (w["id"],)).fetchone()[0] for w in ws}
        ws = sorted(ws, key=lambda w: (-counts.get(w["id"], 0), w["created_at"] or "", w["id"]))
        primary = ws[0]
        alts = set(_alt_list(primary["alt_titles"])) | {primary["title"]}
        for w in ws[1:]:
            alts |= set(_alt_list(w["alt_titles"]))
            alts.add(w["title"])
            conn.execute("UPDATE resources SET work_id=? WHERE work_id=?", (primary["id"], w["id"]))
            conn.execute("DELETE FROM works WHERE id=?", (w["id"],))
            merged += 1
        pk = normalize.norm_key(primary["title"])
        alt_list = [a for a in alts if a and normalize.norm_key(a) != pk]
        conn.execute("UPDATE works SET alt_titles=?, updated_at=? WHERE id=?",
                     (json.dumps(alt_list[:20], ensure_ascii=False), iso(), primary["id"]))
    return merged


def _bgm_search(candidate: str) -> tuple[dict[str, Any] | None, int]:
    q = urllib.parse.quote(candidate)
    url = f"https://api.bgm.tv/search/subject/{q}?type=2&responseGroup=small&max_results=3"
    try:
        st, _h, body, _nm = http_fetch(
            url, use_proxy=True, timeout=8,
            headers={"User-Agent": "DimensionPulse/1.0 (acg-pulse local)"}, max_bytes=200_000,
        )
        if st != 200:
            return None, 0
        data = json.loads(body.decode("utf-8", "replace"))
        return data, int(data.get("results") or 0)
    except Exception:
        return None, 0


def _candidate_queries(title: str, alts: list[str]) -> list[str]:
    out: list[str] = []

    def add(v: str) -> None:
        v = re.sub(r"\s+", " ", str(v or "")).strip(" -–—·:：")
        if v and v not in out:
            out.append(v)

    for t in [title, *alts]:
        t = str(t or "").strip()
        if not t:
            continue
        add(t)
        add(normalize.to_simplified(t))
        m = re.match(r"^([A-Za-z][A-Za-z0-9''!&.\-: ]{1,32})", t)
        if m:
            add(m.group(1).strip())
        m = re.match(r"^([\u4e00-\u9fff0-9！？!?]+)", t)
        if m:
            add(m.group(1).strip())
            add(normalize.to_simplified(m.group(1).strip()))
    return out


def enrich_work(conn, work_id: str, title: str = "") -> bool:
    """Try title + alt titles (plus alias table / cleaned candidates) on Bangumi."""
    row = conn.execute("SELECT title, title_key, alt_titles FROM works WHERE id=?", (work_id,)).fetchone()
    if not row:
        return False
    alts = _alt_list(row["alt_titles"])
    cands = [row["title"], *alts, title]
    keys_all = {normalize.norm_key(c) for c in cands if normalize.norm_key(c)}
    aliases = load_aliases()
    alias_query = ""
    for c in cands:
        ck = normalize.norm_key(c)
        if not ck:
            continue
        for ak, av in aliases.items():
            if ak and (ak == ck or ak in ck):
                alias_query = av
                break
        if alias_query:
            break
    queries: list[str] = []
    if alias_query:
        queries.append(alias_query)
    for q in _candidate_queries(row["title"], alts):
        if q not in queries:
            queries.append(q)
    keys_all |= {normalize.norm_key(q) for q in queries if normalize.norm_key(q)}
    pick = None
    for i, cand in enumerate(queries[:8]):
        data, results = _bgm_search(cand)
        if not data:
            continue
        lst = [it for it in (data.get("list") or []) if int(it.get("type") or 0) == 2]
        if i == 0 and alias_query and lst:
            alias_key = normalize.norm_key(alias_query)
            exact = None
            for it in lst:
                names = [normalize.norm_key(x) for x in (it.get("name_cn"), it.get("name")) if x]
                if alias_key in names:
                    exact = it
                    break
            pick = exact or lst[0]
            break
        for it in lst:
            names = [normalize.norm_key(x) for x in (it.get("name_cn"), it.get("name")) if x]
            if any(n and (n in keys_all or any(len(k) > 1 and (n in k or k in n) for k in keys_all)) for n in names):
                pick = it
                break
        if not pick and results == 1 and lst:
            pick = lst[0]
        if pick:
            break
    if not pick:
        return False
    cover = ((pick.get("images") or {}).get("large") or "").replace("http://", "https://")
    conn.execute(
        "UPDATE works SET bgm_id=?, title_zh=?, title_orig=?, cover_url=?, updated_at=? WHERE id=?",
        (pick.get("id"), pick.get("name_cn") or "", pick.get("name") or "", cover, iso(), work_id),
    )
    return True
