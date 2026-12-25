# -*- coding: utf-8 -*-
"""End-to-end browser test with Playwright (system Chrome) for Dimension Pulse.

Usage: python browser_test.py [base_url]
Writes screenshots to docs/shots/final-*.png
"""
from __future__ import annotations

import sys
import time
import urllib.parse
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8776"
SHOTS = Path(__file__).resolve().parent.parent / "docs" / "shots"
SHOTS.mkdir(parents=True, exist_ok=True)
RESULTS: list[tuple[bool, str, str]] = []


def check(name: str, cond: bool, detail: str = "") -> bool:
    RESULTS.append((bool(cond), name, detail))
    print(("PASS " if cond else "FAIL ") + name + ((" | " + detail) if detail else ""))
    return bool(cond)


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--no-proxy-server"])
        ctx = browser.new_context(viewport={"width": 1600, "height": 1100}, locale="zh-CN")
        page = ctx.new_page()
        errors: list[str] = []

        def on_console(m):
            if m.type == "error" and "Failed to load resource" not in m.text:
                errors.append("console: " + m.text[:200])

        page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)[:200]))
        page.on("console", on_console)

        # ============================ INDEX ============================
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_selector(".card", timeout=20000)
        page.wait_for_function("() => document.querySelector('#pNum').textContent.trim() !== '—'", timeout=15000)
        page.wait_for_selector(".spark", timeout=10000)
        n_cards = page.locator("#timeline .card").count()
        check("index loads cards", n_cards >= 10, f"cards={n_cards}")
        check("index title", "次元脉冲" in page.title())
        check("index pulse number", page.locator("#pNum").inner_text().strip() not in ("—", "0"), page.locator("#pNum").inner_text())
        check("index hero meta", page.locator("#mTotal").inner_text().strip() not in ("", "—"), page.locator("#mTotal").inner_text())
        bar_w = page.evaluate("() => { const b = document.querySelector('#catBars .bar-fill'); return b ? b.getBoundingClientRect().width : 0; }")
        check("index category bars visible", bar_w > 0, f"width={bar_w:.1f}px")
        check("index rising chips", page.locator("#risingChips .echip").count() >= 1)
        check("index source rank", page.locator("#srcRank .rank-row").count() >= 5)
        check("index today airing", page.locator("#todayList .mini-item").count() >= 1)

        # category filter
        with page.expect_response(lambda r: "/api/articles?" in r.url and "category=anime" in r.url, timeout=15000):
            page.click('#catList [data-cat="anime"]')
        page.wait_for_timeout(600)
        pills = page.locator("#timeline .card .pill-cat").all_inner_texts()
        total_anime = page.locator("#resTotal").inner_text().strip()
        check("filter category=anime", len(pills) > 0 and all(x.strip() == "动画" for x in pills), f"total={total_anime}, cards={len(pills)}")
        check("active chip category", "动画" in page.locator("#activeChips").inner_text())

        # tag filter on top
        with page.expect_response(lambda r: "/api/articles?" in r.url and "tag=pv" in r.url and "category=anime" in r.url, timeout=15000):
            page.click('#tagCloud [data-tag="pv"]')
        page.wait_for_timeout(500)
        tags_all = page.evaluate("() => Array.from(document.querySelectorAll('#timeline .card')).every(c => c.textContent.includes('预告'))")
        check("filter tag=pv (combined)", tags_all or page.locator("#timeline .empty-state").count() == 1,
              f"total={page.locator('#resTotal').inner_text()}")

        # reset
        with page.expect_response(lambda r: "/api/articles?" in r.url and "category=" not in r.url and "tag=" not in r.url, timeout=15000):
            page.click("#resetBtn")
        page.wait_for_timeout(700)
        check("reset filters", "动画" not in page.locator("#activeChips").inner_text() and page.locator("#timeline .card").count() >= 10)

        # search (debounced input)
        with page.expect_response(lambda r: "/api/articles?" in r.url and ("q=" + urllib.parse.quote("咒术回战")) in r.url, timeout=15000):
            page.fill("#q", "咒术回战")
        page.wait_for_timeout(600)
        body_text = page.locator("#timeline").inner_text()
        check("search 咒术回战", "咒术回战" in body_text and page.locator("#timeline .card").count() >= 1,
              f"total={page.locator('#resTotal').inner_text()}")
        with page.expect_response(lambda r: "/api/articles?" in r.url and "q=" not in r.url, timeout=15000):
            page.fill("#q", "")
        page.wait_for_timeout(600)

        # sort hot
        with page.expect_response(lambda r: "/api/articles?" in r.url and "sort=hot" in r.url, timeout=15000):
            page.click('#sortSeg [data-sort="hot"]')
        page.wait_for_timeout(500)
        check("sort=hot", "active" in (page.locator('#sortSeg [data-sort="hot"]').get_attribute("class") or ""))
        with page.expect_response(lambda r: "/api/articles?" in r.url and "sort=latest" in r.url, timeout=15000):
            page.click('#sortSeg [data-sort="latest"]')
        page.wait_for_timeout(500)

        # entity chip click
        ent = page.locator("#risingChips [data-entity]").first
        ent_name = (ent.get_attribute("data-entity") or "").strip()
        with page.expect_response(lambda r: "/api/articles?" in r.url and ("q=" in r.url), timeout=15000):
            ent.click()
        page.wait_for_timeout(600)
        check("rising entity search", page.input_value("#q") == ent_name and page.locator("#timeline .card").count() >= 1, ent_name)
        with page.expect_response(lambda r: "/api/articles?" in r.url and "q=" not in r.url, timeout=15000):
            page.click("#resetBtn")
        page.wait_for_timeout(600)

        # load more
        before = page.locator("#timeline .card").count()
        remaining = page.evaluate("() => document.querySelector('#moreBtn').textContent")
        if page.locator("#moreBtn:not(.hidden)").count():
            with page.expect_response(lambda r: "/api/articles?" in r.url and "offset=40" in r.url, timeout=15000):
                page.click("#moreBtn")
            page.wait_for_timeout(600)
            after = page.locator("#timeline .card").count()
            check("load more", after > before, f"{before} -> {after} ({remaining})")
        else:
            check("load more", False, "more button hidden")

        # window switch 7d
        with page.expect_response(lambda r: "/api/articles?" in r.url and "window=7d" in r.url, timeout=15000):
            page.click('#winGrid [data-win="7d"]')
        page.wait_for_timeout(800)
        check("window 7d", page.locator("#winGrid [data-win='7d']").get_attribute("class").find("active") >= 0,
              f"total={page.locator('#resTotal').inner_text()}")
        with page.expect_response(lambda r: "/api/articles?" in r.url and "window=24h" in r.url, timeout=15000):
            page.click("#resetBtn")
        page.wait_for_timeout(800)

        # lazy summary translation: wait for any .js-summary with 译 mark
        try:
            page.wait_for_selector(".card .js-summary .tr-mark", timeout=15000)
            ok_sum = True
        except Exception:
            ok_sum = False
        check("lazy summary translation renders", ok_sum)

        # manual refresh button
        page.click("#refreshBtn")
        page.wait_for_selector(".toast.show", timeout=8000)
        toast1 = page.locator("#toast").inner_text() if False else page.locator(".toast").inner_text()
        check("refresh button toast", len(toast1) > 0, toast1[:40])
        page.wait_for_function("() => !document.querySelector('#refreshBtn').disabled", timeout=70000)
        check("refresh button finishes", True)

        page.screenshot(path=str(SHOTS / "final-index.png"), full_page=False)

        # ============================ RADAR ============================
        page.goto(BASE + "/radar.html", wait_until="domcontentloaded")
        page.wait_for_selector("#animeGrid .rank-card", timeout=20000)
        page.wait_for_selector("#steamList .steam-row", timeout=15000)
        page.wait_for_timeout(1200)
        n_anime = page.locator("#animeGrid .rank-card").count()
        n_manga = page.locator("#mangaGrid .rank-card").count()
        n_bgm = page.locator("#bgmGrid .bgm-card").count()
        n_steam = page.locator("#steamList .steam-row").count()
        check("radar anime cards", n_anime >= 10, str(n_anime))
        check("radar manga cards", n_manga >= 8, str(n_manga))
        check("radar bangumi cards", n_bgm >= 5, str(n_bgm))
        check("radar steam rows", n_steam >= 8, str(n_steam))
        try:
            page.wait_for_function("() => { const im = document.querySelector('#animeGrid .radar-cover img'); return im && im.complete && im.naturalWidth > 0; }", timeout=20000)
        except Exception:
            pass
        try:
            page.wait_for_function("() => { const im = document.querySelector('#bgmGrid .bgm-card img'); return im && im.complete && im.naturalWidth > 0; }", timeout=20000)
        except Exception:
            pass
        nat = page.evaluate("() => { const im = document.querySelector('#animeGrid .radar-cover img'); return im ? im.naturalWidth : 0; }")
        check("radar anilist cover loaded", nat > 0, f"naturalWidth={nat}")
        bnat = page.evaluate("() => { const im = document.querySelector('#bgmGrid .bgm-card img'); return im ? im.naturalWidth : 0; }")
        check("radar bangumi cover loaded", bnat > 0, f"naturalWidth={bnat}")
        page.click('#wdTabs [data-wd="3"]')
        page.wait_for_timeout(400)
        sub_txt = page.locator("#bgmSub").inner_text()
        check("radar weekday switch", page.locator("#bgmGrid .bgm-card").count() >= 3 and ("周三" in sub_txt or "星期三" in sub_txt), sub_txt)
        page.click('#steamTabs [data-steam="new_releases"]')
        page.wait_for_timeout(300)
        check("radar steam tab switch", page.locator("#steamList .steam-row").count() >= 8 and "新品" in page.locator("#steamTabs .active").inner_text())
        page.screenshot(path=str(SHOTS / "final-radar.png"), full_page=False)

        # search redirect from radar to index
        page.fill("#q", "电锯人")
        page.press("#q", "Enter")
        page.wait_for_url("**/?q=*", timeout=10000)
        page.wait_for_timeout(500)
        try:
            page.wait_for_selector("#timeline .card", timeout=20000)
        except Exception:
            diag = page.evaluate("() => ({href: location.href, q: document.querySelector('#q') && document.querySelector('#q').value, res: document.querySelector('#resTotal') && document.querySelector('#resTotal').innerText, html: (document.querySelector('#timeline') || {}).innerHTML ? document.querySelector('#timeline').innerHTML.slice(0,160) : '', text: (document.querySelector('#timeline') || {}).innerText ? document.querySelector('#timeline').innerText.slice(0,160) : ''})")
            print("DIAG", diag, "ERRORS", errors[:6])
        check("radar search redirects to index", "q=" in page.url and page.input_value("#q") == "电锯人" and page.locator("#timeline .card").count() >= 1,
              f"url={page.url.split('?')[-1][:50]} total={page.locator('#resTotal').inner_text()}")

        # ============================ BRIEFING ============================
        page.goto(BASE + "/briefing.html", wait_until="domcontentloaded")
        page.wait_for_selector(".lead-item", timeout=20000)
        page.wait_for_selector(".ai-bullets li", timeout=15000)
        check("briefing lead items", page.locator(".lead-item").count() >= 3, str(page.locator(".lead-item").count()))
        check("briefing sections", page.locator("#briefSections .brief-section").count() >= 4, str(page.locator("#briefSections .brief-section").count()))
        check("briefing stats", page.locator("#briefStats .stat-card").count() == 4)
        n_ai_before = page.locator(".ai-bullets li").count()
        check("briefing AI cached render", n_ai_before >= 3, f"bullets={n_ai_before}")
        # regenerate
        page.click("#aiBtn")
        page.wait_for_function("() => !document.querySelector('#aiBtn').disabled && document.querySelector('#aiBtn').textContent.trim() === '重新生成'", timeout=60000)
        page.wait_for_timeout(500)
        n_ai_after = page.locator(".ai-bullets li").count()
        check("briefing AI regenerate", n_ai_after >= 3, f"bullets={n_ai_before} -> {n_ai_after}")
        check("briefing side panels", page.locator("#briefAiring .mini-item").count() >= 1 and page.locator("#briefSteam .rank-row").count() >= 1)
        with page.expect_response(lambda r: "/api/briefing?window=48h" in r.url, timeout=15000):
            page.click('#briefWinSeg [data-win="48h"]')
        page.wait_for_timeout(700)
        check("briefing window 48h", page.locator("#briefWindowText").inner_text().strip() == "48 小时")
        page.click('#briefWinSeg [data-win="24h"]')
        page.wait_for_timeout(800)
        page.screenshot(path=str(SHOTS / "final-briefing.png"), full_page=False)

        # ============================ SOURCES ============================
        page.goto(BASE + "/sources.html", wait_until="domcontentloaded")
        page.wait_for_selector("#srcBody tr", timeout=15000)
        page.wait_for_timeout(800)
        n_rows = page.locator("#srcBody tr").count()
        check("sources rows", n_rows >= 55, str(n_rows))
        check("sources summary cards", page.locator("#sumCards .stat-card").count() == 4)
        page.click('#zoneTabs [data-zone="jp"]')
        page.wait_for_timeout(300)
        n_jp = page.locator("#srcBody tr").count()
        jp_ok = page.evaluate("() => Array.from(document.querySelectorAll('#srcBody tr')).every(tr => tr.textContent.includes('日系'))")
        check("sources zone filter jp", 0 < n_jp < n_rows and jp_ok, f"{n_rows} -> {n_jp}")
        page.click('#zoneTabs [data-zone=""]')
        page.wait_for_timeout(300)
        check("sources no error rows", page.locator("#srcBody .status-pill.err").count() == 0)
        page.screenshot(path=str(SHOTS / "final-sources.png"), full_page=False)

        check("no JS errors (desktop)", not errors, "; ".join(errors[:3]))
        ctx.close()

        # ============================ MOBILE ============================
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, locale="zh-CN")
        m = mctx.new_page()
        merrors: list[str] = []
        m.on("pageerror", lambda e: merrors.append(str(e)[:160]))
        m.goto(BASE + "/", wait_until="domcontentloaded")
        m.wait_for_selector(".card", timeout=20000)
        m.wait_for_timeout(900)
        sw = m.evaluate("() => document.documentElement.scrollWidth")
        iw = m.evaluate("() => window.innerWidth")
        check("mobile no horizontal overflow", sw <= iw + 1, f"scrollWidth={sw} innerWidth={iw}")
        check("mobile filters collapsed", not m.locator(".side .fgroups").is_visible())
        m.tap("#sideToggle")
        m.wait_for_timeout(300)
        check("mobile filters expand", m.locator(".side .fgroups").is_visible())
        with m.expect_response(lambda r: "/api/articles?" in r.url and "category=anime" in r.url, timeout=15000):
            m.tap('#catList [data-cat="anime"]')
        m.wait_for_timeout(700)
        pills_m = m.locator("#timeline .card .pill-cat").all_inner_texts()
        check("mobile filter works", len(pills_m) > 0 and all(x.strip() == "动画" for x in pills_m), f"cards={len(pills_m)}")
        m.screenshot(path=str(SHOTS / "final-mobile.png"), full_page=False)
        check("no JS errors (mobile)", not merrors, "; ".join(merrors[:2]))
        mctx.close()
        browser.close()

    passed = sum(1 for ok, _, _ in RESULTS if ok)
    print(f"\nSUMMARY {passed}/{len(RESULTS)} PASS")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(run())
