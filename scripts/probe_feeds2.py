# -*- coding: utf-8 -*-
"""Second-pass probe: alternate feed URLs + JSON APIs (AniList/Bangumi/Steam/translate)."""
from __future__ import annotations

import concurrent.futures as cf
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from probe_feeds import UA, parse_feed, parse_date, probe

ALT = [
    # Japanese alternates
    ("famitsu-new", "https://www.famitsu.com/rss/new.xml", "ja"),
    ("famitsu-news", "https://www.famitsu.com/news/rss/index.xml", "ja"),
    ("dengeki-rdf", "https://dengekionline.com/rss/index.rdf", "ja"),
    ("gamewatch-rdf", "https://game.watch.impress.co.jp/rss/index.rdf", "ja"),
    ("impress-game", "https://game.watch.impress.co.jp/data/rss/1.0/gm/feed.rdf", "ja"),
    ("natalie-comic2", "https://natalie.mu/comic/rss/index.rdf", "ja"),
    ("natalie-eiga2", "https://natalie.mu/eiga/rss/index.rdf", "ja"),
    ("natalie-news", "https://natalie.mu/news/rss/index.rdf", "ja"),
    ("animage-rdf", "https://animageplus.jp/rss/index.rdf", "ja"),
    ("animatetimes2", "https://www.animatetimes.com/rss/index.xml", "ja"),
    ("mantan2", "https://mantan-web.jp/rss/index.rdf", "ja"),
    ("akiba2", "https://akiba-souken.com/rss/index.rdf", "ja"),
    ("nlab-ent", "https://nlab.itmedia.co.jp/rss/1.0/ent.rdf", "ja"),
    ("itmedia-net", "https://rss.itmedia.co.jp/rss/2.0/news_bursts.xml", "ja"),
    ("anime-recorder", "https://anime-recorder.com/feed/", "ja"),
    ("anime-tokyo", "https://animetokyo.jp/feed/", "ja"),
    ("seiyu-blog", "https://seigura.com/feed/", "ja"),
    ("inside-games", "https://www.inside-games.jp/rss/index.rdf", "ja"),
    ("nintendo-jp", "https://www.nintendo.co.jp/topics/rss/index.xml", "ja"),
    ("denfami", "https://news.denfaminicogamer.jp/feed", "ja"),
    # English extras
    ("screenrant", "https://screenrant.com/feed/", "en"),
    ("denofgeek", "https://www.denofgeek.com/feed/", "en"),
    ("bloodydisgusting", "https://bloody-disgusting.com/feed/", "en"),
    ("gamerant", "https://gamerant.com/feed/", "en"),
    ("thegamer", "https://www.thegamer.com/feed/", "en"),
    ("nichegamer", "https://nichegamer.com/feed/", "en"),
    ("dualshockers", "https://www.dualshockers.com/feed/", "en"),
    ("comicbook", "https://comicbook.com/feed/", "en"),
    ("animenewsnetwork", "https://www.animenewsnetwork.com/all/rss.xml", "en"),
    ("anime-trending", "https://animetrending.com/feed/", "en"),
    ("honeys-anime", "https://honeysanime.com/feed/", "en"),
    ("anime-planet", "https://www.anime-planet.com/rss/", "en"),
    ("animeuknews", "https://animeuknews.net/feed/", "en"),
    ("yenpress", "https://yenpress.com/feed/", "en"),
    ("sevenseas", "https://sevenseasentertainment.com/feed/", "en"),
    ("vizmedia", "https://www.viz.com/blog/rss/", "en"),
    ("crunchyroll-feed", "https://www.crunchyroll.com/rss/anime", "en"),
    ("ign-games", "https://feeds.feedburner.com/ign/games-all", "en"),
    ("collider-movies", "https://collider.com/category/movies/feed/", "en"),
    ("variety-film", "https://variety.com/v/film/feed/", "en"),
    ("variety-tv", "https://variety.com/v/tv/feed/", "en"),
    ("deadline-film", "https://deadline.com/v/film/feed/", "en"),
    ("empire", "https://www.empireonline.com/rss/", "en"),
    ("digitalspy", "https://www.digitalspy.com/feed/", "en"),
    ("animeflix", "https://animeflix.net/feed/", "en"),
    # Chinese extras (direct)
    ("gamelook", "https://www.gamelook.com.cn/feed", "zh"),
    ("youxiputao", "https://youxiputao.com/rss", "zh"),
    ("youxiputao2", "https://www.youxiputao.com/feed", "zh"),
    ("gameres", "https://www.gameres.com/feed", "zh"),
    ("sohu-acg", "https://www.sohu.com/rss", "zh"),
    ("3dmgame2", "https://www.3dmgame.com/rss/index.xml", "zh"),
    ("gamersky2", "https://www.gamersky.com/rss/index.xml", "zh"),
    ("gnn2", "https://gnn.gamer.com.tw/rss.xml", "zh-Hant"),
    ("gnn3", "https://gnn.gamer.com.tw/index.php?rss", "zh-Hant"),
    ("bahamut", "https://www.gamer.com.tw/rss.php", "zh-Hant"),
    ("hoyo", "https://www.hoyolab.com/rss", "zh"),
    ("bilibili-game", "https://www.biligame.com/rss", "zh"),
    ("acg17", "https://www.acg17.com/feed", "zh"),
    ("acgdoge", "https://www.acgdoge.net/feed", "zh"),
    ("moeimg", "https://moeimg.net/feed", "zh"),
    ("ecywang", "https://www.ecywang.com/feed", "zh"),
    ("dmzj", "https://www.dmzj.com/rss", "zh"),
    ("qoo-app", "https://news.qoo-app.com/feed", "zh-Hant"),
    # Korean
    ("inven", "https://www.inven.co.kr/rss/", "ko"),
    ("thisisgame", "https://www.thisisgame.com/rss/", "ko"),
    ("gamemeca", "https://www.gamemeca.com/rss.php", "ko"),
    ("ruliweb", "https://bbs.ruliweb.com/news/rss", "ko"),
    ("naver-game", "https://feeds.feedburner.com/navergame", "ko"),
]


def post_json(opener, url, payload, headers=None):
    h = {"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"}
    if headers:
        h.update(headers)
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    t0 = time.time()
    with opener.open(req, timeout=20) as r:
        raw = r.read(2_000_000)
        return r.status, int((time.time() - t0) * 1000), json.loads(raw)


def main():
    direct = {"gamelook", "youxiputao", "youxiputao2", "gameres", "sohu-acg", "3dmgame2", "gamersky2",
              "gnn2", "gnn3", "bahamut", "hoyo", "bilibili-game", "acg17", "acgdoge", "moeimg", "ecywang",
              "dmzj", "qoo-app", "anime-tokyo", "seiyu-blog"}
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    cands = [c for c in ALT if not only or c[0] in only]
    res = []
    with cf.ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(probe, c, c[0] in direct) for c in cands]
        for f in cf.as_completed(futs):
            res.append(f.result())
    order = {c[0]: i for i, c in enumerate(cands)}
    res.sort(key=lambda r: order[r["name"]])
    for r in res:
        if r.get("status") == 200 and r.get("items"):
            print(f"{r['name']:<18} {r['status']} {r['items']:<4} {str(r.get('latest')):<17} {r.get('ms')}ms  {(r.get('sample') or '')[:50]}")
        else:
            print(f"{r['name']:<18} FAIL {str(r.get('status')) or ''} {str(r.get('error') or ('items='+str(r.get('items'))))[:70]}")
    print(f"\nOK {sum(1 for r in res if r.get('status') == 200 and r.get('items'))}/{len(res)}")

    if only:
        return
    # ---- API checks ----
    print("\n--- APIs ---")
    op = urllib.request.build_opener()
    # AniList POST
    try:
        q = """query { Page(page:1, perPage:5) { media(sort: TRENDING_DESC, type: ANIME) { id title { romaji english native } averageScore popularity startDate { year month day } siteUrl coverImage { large } } } }"""
        st, ms, js = post_json(op, "https://graphql.anilist.co", {"query": q})
        lst = js["data"]["Page"]["media"]
        print("anilist-trending-anime", st, ms, [m["title"]["romaji"] for m in lst])
    except Exception as e:
        print("anilist-trending-anime FAIL", type(e).__name__, str(e)[:120])
    try:
        q = """query { Page(page:1, perPage:5) { media(sort: TRENDING_DESC, type: MANGA) { id title { romaji english native } popularity siteUrl } } }"""
        st, ms, js = post_json(op, "https://graphql.anilist.co", {"query": q})
        print("anilist-trending-manga", st, ms, [m["title"]["romaji"] for m in js["data"]["Page"]["media"]])
    except Exception as e:
        print("anilist-trending-manga FAIL", type(e).__name__, str(e)[:120])
    try:
        q = """query { Page(page:1, perPage:5) { airingSchedules(sort: TIME_DESC) { episode airingAt media { title { romaji } } } } }"""
        st, ms, js = post_json(op, "https://graphql.anilist.co", {"query": q})
        print("anilist-airing", st, ms, len(js["data"]["Page"]["airingSchedules"]))
    except Exception as e:
        print("anilist-airing FAIL", type(e).__name__, str(e)[:120])
    # Bangumi calendar: proxy / direct
    for label, use_proxy in (("proxy", True), ("direct", False)):
        try:
            o = urllib.request.build_opener() if use_proxy else urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req2 = urllib.request.Request("https://api.bgm.tv/calendar", headers={"User-Agent": "AcgPulse/1.0 (https://example.local)", "Accept": "application/json"})
            t0 = time.time()
            with o.open(req2, timeout=20) as r:
                js = json.loads(r.read(3_000_000))
            print("bangumi-calendar", label, r.status, int((time.time() - t0) * 1000), "days", len(js), "titles", sum(len(d.get("items", [])) for d in js), js[0]["items"][0]["name"] if js and js[0].get("items") else "")
            break
        except Exception as e:
            print("bangumi-calendar", label, "FAIL", type(e).__name__, str(e)[:100])
    # Steam featured details
    try:
        req2 = urllib.request.Request("https://store.steampowered.com/api/featuredcategories?cc=cn&l=schinese", headers={"User-Agent": UA})
        with op.open(req2, timeout=20) as r:
            js = json.loads(r.read(3_000_000))
        for k in ("top_sellers", "new_releases", "coming_soon", "specials"):
            its = js.get(k, {}).get("items", [])
            print("steam", k, len(its), [i.get("name") for i in its[:3]])
    except Exception as e:
        print("steam featured FAIL", type(e).__name__, str(e)[:100])
    # translate probe
    for text, sl in (("チェンソーマン 刺客篇 2027年夏に放送開始", "ja"), ("Chainsaw Man Assassins Arc TV anime reveals new cast", "en")):
        try:
            u = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=" + sl + "&tl=zh-CN&dt=t&q=" + urllib.parse.quote(text)
            req2 = urllib.request.Request(u, headers={"User-Agent": UA})
            with op.open(req2, timeout=12) as r:
                js = json.loads(r.read(200_000))
            print("translate", sl, "OK", "".join(x[0] for x in js[0])[:60])
        except Exception as e:
            print("translate", sl, "FAIL", type(e).__name__, str(e)[:120])
    # DeepSeek probe (key from briefing.local.json, never printed)
    try:
        cfg = json.load(open(r"<WORKSPACE>\有声书阅读器\data\briefing.local.json", encoding="utf-8"))
        key = cfg.get("api_key")
        payload = {"model": cfg.get("model", "deepseek-chat"),
                   "messages": [{"role": "user", "content": "把这句译成简体中文，只输出译文：Giant Ojosama Anime Reveals Cast Member"}],
                   "temperature": 0.2, "max_tokens": 60}
        st, ms, js = post_json(op, cfg.get("base_url", "https://api.deepseek.com/v1").rstrip("/") + "/chat/completions", payload,
                               {"Authorization": "Bearer " + key})
        print("deepseek", st, ms, js["choices"][0]["message"]["content"][:60])
    except Exception as e:
        print("deepseek FAIL", type(e).__name__, str(e)[:160])


if __name__ == "__main__":
    main()
