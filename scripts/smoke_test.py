# -*- coding: utf-8 -*-
"""Live API / static smoke tests for Dimension Pulse. Usage: python smoke_test.py [base_url]"""
from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8776"
RESULTS: list[tuple[bool, str, str]] = []


def check(name: str, cond: bool, detail: str = "") -> bool:
    RESULTS.append((bool(cond), name, detail))
    print(("PASS " if cond else "FAIL ") + name + ((" | " + detail) if detail else ""))
    return bool(cond)


def get(path: str, headers: dict | None = None, timeout: float = 30):
    req = urllib.request.Request(BASE + path, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()


def jget(path: str, **kw):
    st, h, body = get(path, **kw)
    try:
        return st, h, json.loads(body.decode("utf-8"))
    except Exception:
        return st, h, None


def post(path: str, payload: dict | None = None, timeout: float = 120):
    req = urllib.request.Request(BASE + path, data=json.dumps(payload or {}).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8") or "{}")


def main():
    # 1. health
    st, h, js = jget("/api/health")
    check("health 200", st == 200 and js and js.get("ok") is True, str(js))
    check("health service", bool(js and js.get("service") == "acg-pulse" and js.get("articles", 0) > 0))
    check("health CSP", "default-src" in (h.get("Content-Security-Policy") or "") or "default-src" in (h.get("Content-security-policy") or ""))
    check("health X-Content-Type-Options", (h.get("X-Content-Type-Options") or "") == "nosniff")

    # 2. articles + fields
    st, h, art = jget("/api/articles?window=24h&limit=8")
    check("articles 200", st == 200 and art and art.get("ok") is True)
    items = (art or {}).get("items") or []
    check("articles items", len(items) == 8 and art.get("total", 0) >= 8, f"total={art.get('total')}")
    if items:
        need = {"id", "url", "title", "title_zh", "summary", "source_name", "lang", "zone", "category", "tags", "entities", "published_at"}
        check("article fields", need.issubset(set(items[0].keys())))
        check("article sort latest", all(items[i]["published_at"] >= items[i + 1]["published_at"] for i in range(len(items) - 1)))
        check("article urls http", all(it["url"].startswith("http") for it in items))
    f = (art or {}).get("facets") or {}
    check("facets shape", len(f.get("categories") or []) == 6 and len(f.get("zones") or []) == 4 and f.get("sources"))

    # 3. filters
    st, _, a = jget("/api/articles?window=24h&category=game&limit=30")
    check("filter category=game", st == 200 and a["total"] > 0 and all(x["category"] == "game" for x in a["items"]), f"total={a['total']}")
    st, _, a = jget("/api/articles?window=24h&zone=jp&limit=30")
    check("filter zone=jp", st == 200 and a["total"] > 0 and all(x["zone"] == "jp" for x in a["items"]), f"total={a['total']}")
    st, _, a = jget("/api/articles?window=24h&tag=pv&limit=30")
    check("filter tag=pv", st == 200 and a["total"] > 0 and all("pv" in x["tags"] for x in a["items"]), f"total={a['total']}")
    st, _, a = jget("/api/articles?window=7d&source=ann-all&limit=20")
    check("filter source=ann-all", st == 200 and a["total"] > 0 and all(x["source_id"] == "ann-all" for x in a["items"]), f"total={a['total']}")
    st, _, a = jget("/api/articles?window=72h&q=" + urllib.parse.quote("咒术回战"))
    check("search q=咒术回战", st == 200 and a["total"] >= 1 and any("咒术回战" in (x["title"] + x["title_zh"] + x["summary"] + "".join(x["entities"])) for x in a["items"]), f"total={a['total']}")
    st, _, a = jget("/api/articles?window=24h&sort=hot&limit=15")
    ws = [x["weight"] for x in a["items"]]
    check("sort=hot", st == 200 and ws == sorted(ws, reverse=True))
    totals = {}
    for w in ("6h", "24h", "72h", "7d"):
        _, _, a = jget(f"/api/articles?window={w}&limit=1")
        totals[w] = a["total"]
    check("window monotonic", totals["6h"] <= totals["24h"] <= totals["72h"] <= totals["7d"], str(totals))
    st, _, a = jget("/api/articles?window=bogus&limit=1")
    check("bad window fallback", st == 200 and a.get("window") == "24h")

    # 4. pulse
    st, _, p = jget("/api/pulse?window=24h")
    check("pulse 200", st == 200 and p and p.get("ok") is True)
    hourly = p.get("hourly") or []
    check("pulse hourly", len(hourly) == 24 and sum(b["total"] for b in hourly) > 0, f"sum={sum(b['total'] for b in hourly)}")
    check("pulse category sum", sum(c["count"] for c in p["categories"]) == p["total"], f"{sum(c['count'] for c in p['categories'])} vs {p['total']}")
    check("pulse coverage", 0 <= p["coverage"]["pct"] <= 100 and p["coverage"]["non_zh"] > 0, str(p["coverage"]))
    check("pulse health", p["health"]["sources_total"] >= 50, str(p["health"]))
    check("pulse entities/rising", isinstance(p.get("entities"), list) and len(p.get("entities") or []) > 0)

    # 5. radar
    st, _, r = jget("/api/radar")
    check("radar 200", st == 200 and r and r.get("ok") is True and r.get("updated_at"))
    check("radar anilist anime", len((r.get("anilist") or {}).get("anime") or []) >= 10, str(len((r.get("anilist") or {}).get("anime") or [])))
    check("radar anilist manga", len((r.get("anilist") or {}).get("manga") or []) >= 8)
    days = (r.get("bangumi") or {}).get("days") or []
    check("radar bangumi 7 days", len(days) == 7 and sum(len(d.get("items") or []) for d in days) > 40)
    imgs = [it.get("image") for d in days for it in d.get("items") or [] if it.get("image")]
    check("radar bangumi images https", bool(imgs) and all(u.startswith("https://") for u in imgs))
    steam = r.get("steam") or {}
    check("radar steam", all(len(steam.get(k) or []) > 0 for k in ("top_sellers", "new_releases", "coming_soon", "specials")),
          str({k: len(v) for k, v in steam.items()}))

    # 6. briefing + AI
    st, _, b = jget("/api/briefing?window=24h")
    check("briefing 200", st == 200 and b and b.get("ok") is True)
    check("briefing sections", len(b.get("sections") or []) == 6 and len(b.get("top_items") or []) > 0)
    check("briefing stats", b["stats"]["health"]["sources_total"] >= 50 and b["date"])
    st, ai = post("/api/briefing/ai?window=24h")
    ok_ai = st == 200 and ai.get("ok") and (ai.get("text") or {}).get("bullets")
    check("briefing AI (DeepSeek)", bool(ok_ai), f"st={st} cached={ai.get('cached')} model={ai.get('model')} lead={((ai.get('text') or {}).get('lead') or '')[:36]}")
    if ok_ai:
        check("AI text shape", len(ai["text"]["bullets"]) >= 3 and (ai["text"].get("lead") or "") != "")

    # 7. sources + ingest status
    st, _, s = jget("/api/sources")
    sm = (s or {}).get("summary") or {}
    check("sources summary", st == 200 and sm.get("total") == sm.get("enabled") and sm.get("total", 0) >= 55, str(sm))
    check("sources all ok", sm.get("ok") == sm.get("total") and sm.get("error") == 0, str(sm))
    st, _, ist = jget("/api/ingest/status")
    check("ingest status", st == 200 and ist.get("ok") is True and (ist.get("last_run") or {}).get("finished"))
    lr = ist["last_run"]
    check("ingest last run sane", lr.get("sources_ok", 0) + lr.get("sources_failed", 0) + lr.get("sources_304", 0) > 0, f"ok={lr.get('sources_ok')} fail={lr.get('sources_failed')}")

    # 8. static pages/security
    pages = ["/", "/radar.html", "/briefing.html", "/sources.html", "/styles.css", "/ui.js", "/app.js", "/radar.js",
             "/briefing.js", "/sources.js", "/favicon.svg"]
    bad = []
    for p in pages:
        st, hh, body = get(p)
        if st != 200 or len(body) < 100:
            bad.append((p, st))
    check("static pages 200", not bad, str(bad))
    st, hh, body = get("/")
    check("index title", "次元脉冲" in body.decode("utf-8", "replace"))
    check("index CSP", "script-src 'self'" in (hh.get("Content-Security-Policy") or ""))
    st, hh, body = get("/..%2f..%2fserver/app.py")
    check("path traversal blocked", st == 404)
    st, hh, js = jget("/api/does-not-exist")
    check("unknown api 404", st == 404 and js and js.get("ok") is False)
    st, hh, body = get("/api/health", headers={"Accept": "text/html"})
    check("api ignores accept", st == 200)

    # 9. manual refresh endpoint (starts a background ingest; wait for it to finish)
    st, rr = post("/api/refresh")
    check("POST /api/refresh accepted", st == 200 and rr.get("ok") is True, str(rr))
    t0 = time.time()
    done = False
    while time.time() - t0 < 60:
        time.sleep(2)
        _, _, ist = jget("/api/ingest/status")
        if not ist.get("busy"):
            done = True
            break
    check("manual refresh completed", done, f"{(time.time() - t0):.1f}s")

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    print(f"\nSUMMARY {passed}/{len(RESULTS)} PASS")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
