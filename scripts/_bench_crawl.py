# -*- coding: utf-8 -*-
import sys, json, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, r"<WORKSPACE>\agentworkplace3\acg-pulse\server")
from common import http_fetch
UA = {"User-Agent": "DimensionPulse/1.0 (acg-pulse local)", "Content-Type": "application/json", "Accept": "application/json"}


def page(off):
    body = {"filter": {"type": [2], "air_date": [">=1970-01-01"], "nsfw": False}, "sort": "rank"}
    data = json.dumps(body).encode("utf-8")
    t0 = time.time()
    st, h, b, nm = http_fetch(f"https://api.bgm.tv/v0/search/subjects?limit=50&offset={off}", use_proxy=True, timeout=25,
                              headers=UA, max_bytes=5_000_000, method="POST", data=data)
    return st, len(b), time.time() - t0


t = time.time()
with ThreadPoolExecutor(max_workers=5) as ex:
    out = list(ex.map(page, [i * 50 for i in range(20)]))
print("20 pages in", round(time.time() - t, 2), "s; statuses", [x[0] for x in out][:20], "avg bytes", sum(x[1] for x in out) // len(out), "times", [round(x[2], 1) for x in out][:5])
