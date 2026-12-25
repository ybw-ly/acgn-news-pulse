# -*- coding: utf-8 -*-
"""One-off maintenance: reset titles translated by google_web so DeepSeek re-translates them."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
import common  # noqa: E402
import db  # noqa: E402

conn = db.connect()
keys = {r["hash"] for r in conn.execute("SELECT hash FROM translations WHERE provider='google_web'")}
ids = []
for a in conn.execute("SELECT id, title FROM articles WHERE lang NOT IN ('zh','zh-Hant') AND title_zh<>''"):
    if common.sha1(a["title"].strip()) + ":zh-CN" in keys:
        ids.append(a["id"])
print("google_web cached keys", len(keys), "articles matched", len(ids))
for aid in ids:
    conn.execute("UPDATE articles SET translated=0, title_zh='', summary_zh_attempts=0 WHERE id=?", (aid,))
conn.execute("DELETE FROM translations WHERE provider='google_web'")
conn.commit()
print("states", {r[0]: r[1] for r in conn.execute("SELECT translated, COUNT(*) FROM articles GROUP BY translated")})
print("pending", conn.execute("SELECT COUNT(*) FROM articles WHERE translated=0 AND lang NOT IN ('zh','zh-Hant') AND title<>''").fetchone()[0])
conn.close()
