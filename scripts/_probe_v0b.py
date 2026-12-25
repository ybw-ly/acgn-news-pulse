# -*- coding: utf-8 -*-
import sys, json, time
sys.path.insert(0, r"<WORKSPACE>\agentworkplace3\acg-pulse\server")
from common import http_fetch
UA = {"User-Agent": "DimensionPulse/1.0 (acg-pulse local)", "Content-Type": "application/json", "Accept": "application/json"}


def post(url, body):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    t = time.time()
    st, h, b, nm = http_fetch(url, use_proxy=True, timeout=25, headers=UA, max_bytes=5_000_000, method="POST", data=data)
    return st, b, time.time() - t


st, b, dt = post("https://api.bgm.tv/v0/search/subjects?limit=50&offset=0", {"filter": {"type": [2, 6], "air_date": [">=1970-01-01"]}, "sort": "rank"})
print("status", st, "bytes", len(b), "time", round(dt, 2))
d = json.loads(b.decode("utf-8", "replace"))
print("total:", d.get("total"))
for it in (d.get("data") or [])[:3]:
    print("=" * 50)
    print(json.dumps({k: (v if k not in ("summary", "images", "tags", "infobox") else "...") for k, v in it.items()}, ensure_ascii=False)[:600])
    print("date:", it.get("date"), "platform:", it.get("platform"))
    print("summary:", (it.get("summary") or "")[:100])
    print("infobox:", json.dumps(it.get("infobox"), ensure_ascii=False)[:500])
    print("tags:", [t.get("name") for t in (it.get("tags") or [])][:10])

st, b, dt = post("https://api.bgm.tv/v0/search/subjects?limit=3&offset=0", {"filter": {"type": [2], "air_date": [">=2026-09-01"], "nsfw": False}, "sort": "rank"})
print("\nrecent anime:", st, round(dt, 2))
try:
    d = json.loads(b.decode("utf-8", "replace"))
    print("total", d.get("total"))
    for it in (d.get("data") or [])[:3]:
        print("  ", it.get("id"), it.get("name_cn"), "| date", it.get("date"), "| platform", it.get("platform"), "| tags", [t.get("name") for t in (it.get("tags") or [])][:5])
except Exception as e:
    print("err", e, b[:200])
