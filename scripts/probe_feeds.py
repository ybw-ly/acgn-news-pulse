# -*- coding: utf-8 -*-
"""Probe candidate RSS/Atom/API sources for the ACG intel site.

Usage: python probe_feeds.py [--json out.json]
Prints per-source: status, bytes, item count, latest item UTC date.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36 AcgPulseProbe/1.0")

CANDIDATES = [
    # ---- English anime / manga ----
    ("ann-news", "https://www.animenewsnetwork.com/news/rss.xml", "en"),
    ("ann-interesting", "https://www.animenewsnetwork.com/interest/rss.xml", "en"),
    ("anime-corner", "https://animecorner.me/feed/", "en"),
    ("crunchyroll-news", "https://www.crunchyroll.com/newsrss", "en"),
    ("mal-news", "https://myanimelist.net/rss/news.xml", "en"),
    ("otakuusa", "https://otakuusamagazine.com/feed/", "en"),
    ("anime-herald", "https://www.animeherald.com/feed/", "en"),
    ("siliconera", "https://www.siliconera.com/feed/", "en"),
    ("noisypixel", "https://noisypixel.net/feed/", "en"),
    ("rpgsite", "https://www.rpgsite.net/rss", "en"),
    # ---- English games ----
    ("gematsu", "https://www.gematsu.com/feed", "en"),
    ("gematsu-asia", "https://www.gematsu.com/category/asia/feed", "en"),
    ("vg247", "https://www.vg247.com/feed", "en"),
    ("eurogamer", "https://www.eurogamer.net/feed", "en"),
    ("ign-all", "https://feeds.feedburner.com/ign/all", "en"),
    ("gamespot", "https://www.gamespot.com/feeds/mashup/", "en"),
    ("pcgamer", "https://www.pcgamer.com/rss/", "en"),
    ("rps", "https://www.rockpapershotgun.com/feed", "en"),
    ("polygon", "https://www.polygon.com/rss/index.xml", "en"),
    ("kotaku", "https://kotaku.com/rss", "en"),
    ("ps-blog", "https://blog.playstation.com/feed/", "en"),
    ("xbox-wire", "https://news.xbox.com/en-us/feed/", "en"),
    ("nintendo-life", "https://www.nintendolife.com/feeds/latest", "en"),
    ("push-square", "https://www.pushsquare.com/feeds/latest", "en"),
    ("steam-news", "https://store.steampowered.com/feeds/news.xml", "en"),
    ("gi-biz", "https://www.gamesindustry.biz/feed", "en"),
    ("vgc", "https://www.videogameschronicle.com/feed/", "en"),
    ("gamedeveloper", "https://www.gamedeveloper.com/rss.xml", "en"),
    ("destructoid", "https://www.destructoid.com/feed/", "en"),
    ("gamesradar", "https://www.gamesradar.com/rss/", "en"),
    # ---- English film / tv / animation industry ----
    ("variety", "https://variety.com/feed/", "en"),
    ("deadline", "https://deadline.com/feed/", "en"),
    ("thr", "https://www.hollywoodreporter.com/feed/", "en"),
    ("collider", "https://collider.com/feed/", "en"),
    ("slashfilm", "https://www.slashfilm.com/feed/", "en"),
    ("indiewire", "https://www.indiewire.com/feed/", "en"),
    ("thewrap", "https://www.thewrap.com/feed/", "en"),
    ("animation-mag", "https://www.animationmagazine.net/feed/", "en"),
    ("cartoon-brew", "https://www.cartoonbrew.com/feed", "en"),
    ("movieweb", "https://movieweb.com/feed/", "en"),
    ("screendaily", "https://www.screendaily.com/rss", "en"),
    ("firstshowing", "https://www.firstshowing.net/feed/", "en"),
    # ---- Japanese anime / manga / seiyuu ----
    ("animeanime", "https://animeanime.jp/rss/index.rdf", "ja"),
    ("natalie-comic", "https://natalie.mu/comic/rss", "ja"),
    ("natalie-eiga", "https://natalie.mu/eiga/rss", "ja"),
    ("mantan", "https://mantan-web.jp/rss/index.rdf", "ja"),
    ("oricon-anime", "https://www.oricon.co.jp/rss/news/oricon_anime.xml", "ja"),
    ("animatetimes", "https://animatetimes.com/rss/index.xml", "ja"),
    ("akiba-souken", "https://akiba-souken.com/rss/index.rdf", "ja"),
    ("lisani", "https://www.lisani.jp/feed/", "ja"),
    ("animageplus", "https://animageplus.jp/feed", "ja"),
    ("otakusoken", "https://otakusoken.com/feed", "ja"),
    ("nlab-anime", "https://nlab.itmedia.co.jp/rss/1.0/renai.rdf", "ja"),
    # ---- Japanese games ----
    ("4gamer", "https://www.4gamer.net/rss/index.xml", "ja"),
    ("famitsu", "https://www.famitsu.com/feed", "ja"),
    ("dengeki-online", "https://dengekionline.com/feed/", "ja"),
    ("game-watch", "https://game.watch.impress.co.jp/rss.xml", "ja"),
    ("denfaminico", "https://news.denfaminicogamer.jp/feed", "ja"),
    ("automaton-jp", "https://automaton-media.com/feed/", "ja"),
    ("gamespark", "https://www.gamespark.jp/rss/index.rdf", "ja"),
    ("ign-japan", "https://jp.ign.com/feed.xml", "ja"),
    ("itmedia-games", "https://www.itmedia.co.jp/games/rss/index.rdf", "ja"),
    # ---- Chinese (direct) ----
    ("gcores", "https://www.gcores.com/rss", "zh"),
    ("chuapp", "https://www.chuapp.com/feed", "zh"),
    ("chuapp-rss", "https://www.chuapp.com/rss", "zh"),
    ("yystv", "https://www.yystv.cn/rss/feed", "zh"),
    ("indienova", "https://indienova.com/feed/articles", "zh"),
    ("3dmgame", "https://www.3dmgame.com/rss/", "zh"),
    ("gamersky", "https://www.gamersky.com/rss/", "zh"),
    ("vgtime", "https://www.vgtime.com/rss.jhtml", "zh"),
    ("gamer-gnn", "https://gnn.gamer.com.tw/rss.xml", "zh-Hant"),
    ("4gamers-tw", "https://www.4gamers.com.tw/rss", "zh-Hant"),
    ("erbing", "https://www.erbingapp.com/rss", "zh"),
    ("acfan", "https://www.acfan.fun/feed", "zh"),
    # ---- APIs ----
    ("anilist-api", "https://graphql.anilist.co", "api"),
    ("bangumi-calendar", "https://api.bgm.tv/calendar", "api"),
    ("steam-top-sellers", "https://store.steampowered.com/api/featuredcategories?cc=cn&l=schinese", "api"),
    ("steam-most-played", "https://api.steampowered.com/ISteamChartsService/GetMostPlayedGames/v1/", "api"),
]

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rss1": "http://purl.org/rss/1.0/",
    "dc": "http://purl.org/dc/elements/1.1/",
    "content": "http://purl.org/rss/1.0/modules/content/",
}


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f%z"):
        try:
            d = datetime.strptime(s.replace("Z", "+0000") if fmt.endswith("%z") else s, fmt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=timezone.utc)
            return d.astimezone(timezone.utc)
        except Exception:
            continue
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None


def local_tag(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def parse_feed(raw: bytes):
    root = ET.fromstring(raw)
    tag = local_tag(root.tag)
    items = []
    if tag == "feed":
        for it in root.findall("atom:entry", NS):
            title = (it.findtext("atom:title", "", NS) or "").strip()
            link = ""
            for l in it.findall("atom:link", NS):
                if l.get("rel") in (None, "alternate"):
                    link = l.get("href") or ""
                    break
            date = it.findtext("atom:updated", "", NS) or it.findtext("atom:published", "", NS) or it.findtext("atom:issued", "", NS)
            items.append((title, link, date))
    elif tag == "rss":
        ch = root.find("channel")
        for it in ch.findall("item"):
            items.append(((it.findtext("title") or "").strip(), (it.findtext("link") or "").strip(),
                          it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date") or ""))
    elif tag == "RDF":
        for it in root.findall("rss1:item", NS):
            items.append(((it.findtext("rss1:title", "", NS) or "").strip(),
                          (it.findtext("rss1:link", "", NS) or "").strip(),
                          it.findtext("dc:date", "", NS) or it.findtext("rss1:date", "", NS) or ""))
    return items


def probe(item, direct=False):
    name, url, lang = item
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if direct else urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, application/json, text/xml, */*"})
    t0 = time.time()
    try:
        with opener.open(req, timeout=18) as r:
            raw = r.read(4_000_000)
            code = r.status
            ctype = r.headers.get("Content-Type", "")
        ms = int((time.time() - t0) * 1000)
        if lang == "api":
            info = {"name": name, "url": url, "lang": lang, "status": code, "bytes": len(raw), "ms": ms,
                    "ctype": ctype[:60], "items": None, "latest": None,
                    "json_keys": list(json.loads(raw).keys())[:8] if raw[:1] in (b"{", b"[") else None}
            return info
        items = parse_feed(raw)
        dates = [d for d in (parse_date(x[2]) for x in items) if d]
        latest = max(dates).strftime("%Y-%m-%d %H:%M") if dates else None
        sample = items[0][0][:46] if items else ""
        return {"name": name, "url": url, "lang": lang, "status": code, "bytes": len(raw), "ms": ms,
                "ctype": ctype[:60], "items": len(items), "latest": latest, "sample": sample}
    except Exception as e:
        return {"name": name, "url": url, "lang": lang, "status": None, "error": f"{type(e).__name__}: {str(e)[:150]}"}


def main():
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    cands = [c for c in CANDIDATES if not only or c[0] in only]
    # 国内站点直连，其他走系统代理
    direct_names = {"gcores", "chuapp", "chuapp-rss", "yystv", "indienova", "3dmgame", "gamersky", "vgtime",
                    "gamer-gnn", "4gamers-tw", "erbing", "acfan", "bangumi-calendar"}
    results = []
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        futs = {ex.submit(probe, c, c[0] in direct_names): c for c in cands}
        for f in cf.as_completed(futs):
            results.append(f.result())
    order = {c[0]: i for i, c in enumerate(cands)}
    results.sort(key=lambda r: order[r["name"]])
    ok = 0
    for r in results:
        if r.get("status") == 200 and (r.get("items") or r["lang"] == "api"):
            ok += 1
        print(f"{r['name']:<20} {str(r.get('status')):<5} {str(r.get('items')):<5} {str(r.get('latest')):<17} {str(r.get('ms'))+'ms':<8} {(r.get('sample') or r.get('error') or r.get('json_keys') or '')[:70]}")
    print(f"\nOK {ok}/{len(results)}")
    for a in sys.argv[1:]:
        if a.startswith("--json="):
            with open(a.split("=", 1)[1], "w", encoding="utf-8") as fh:
                json.dump(results, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
