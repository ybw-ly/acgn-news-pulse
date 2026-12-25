# -*- coding: utf-8 -*-
"""Unit tests for pure functions (stdlib unittest, no network, no production DB writes)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

import classify  # noqa: E402
import common  # noqa: E402
import lexicon  # noqa: E402


class FeedParseTests(unittest.TestCase):
    def test_rss2(self):
        raw = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>T</title>
        <item><title>Hello &amp; World</title><link>https://example.com/a?utm_source=x&amp;id=2</link>
        <description><![CDATA[<p>Summary <b>text</b>&nbsp;here</p><img src="https://img.example.com/1.jpg">]]></description>
        <pubDate>Sat, 19 Dec 2026 10:00:00 +0900</pubDate><category>Anime</category></item></channel></rss>"""
        items = common.parse_feed(raw)
        self.assertEqual(len(items), 1)
        it = items[0]
        self.assertEqual(it["title"], "Hello & World")
        self.assertEqual(it["url"], "https://example.com/a?id=2")
        self.assertEqual(it["summary"], "Summary text here")
        self.assertEqual(it["image"], "https://img.example.com/1.jpg")
        self.assertEqual(it["categories"], ["Anime"])
        dt = common.parse_date(it["date_raw"])
        self.assertEqual(common.iso(dt), "2026-12-19T01:00:00Z")

    def test_atom(self):
        raw = b"""<?xml version="1.0" encoding="utf-8"?>
        <feed xmlns="http://www.w3.org/2005/Atom"><title>F</title>
        <entry><title>Atom Title</title><link rel="alternate" href="https://example.org/post/1"/>
        <updated>2026-12-20T03:00:00Z</updated><summary>Short</summary></entry></feed>"""
        items = common.parse_feed(raw)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Atom Title")
        self.assertEqual(items[0]["url"], "https://example.org/post/1")
        self.assertEqual(items[0]["published_at"] if "published_at" in items[0] else common.iso(common.parse_date(items[0]["date_raw"])),
                         "2026-12-20T03:00:00Z")

    def test_rdf(self):
        raw = b"""<?xml version="1.0"?><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
        xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/">
        <channel rdf:about="https://example.jp/"><title>J</title></channel>
        <item rdf:about="https://example.jp/n/1"><title>Japanese News</title><link>https://example.jp/n/1</link>
        <dc:date>2026-12-20T12:00:00+09:00</dc:date><description>desc</description></item></rdf:RDF>"""
        items = common.parse_feed(raw)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "Japanese News")
        self.assertEqual(common.iso(common.parse_date(items[0]["date_raw"])), "2026-12-20T03:00:00Z")

    def test_malformed_entities(self):
        raw = b"""<rss version="2.0"><channel><item><title>A &nbsp; B &hearts; C</title>
        <link>https://example.com/x</link><description>bad &bogus; entity</description></item></channel></rss>"""
        items = common.parse_feed(raw)
        self.assertEqual(len(items), 1)
        self.assertIn("A", items[0]["title"])
        self.assertIn("C", items[0]["title"])

    def test_empty(self):
        self.assertEqual(common.parse_feed(b""), [])


class UtilTests(unittest.TestCase):
    def test_canonical_url(self):
        u = common.canonical_url("https://Example.com/path/?utm_source=x&id=3&fbclid=abc#frag")
        self.assertEqual(u, "https://example.com/path?id=3")
        self.assertEqual(common.canonical_url("javascript:alert(1)"), "javascript:alert(1)")

    def test_safe_url(self):
        self.assertEqual(common.safe_url("//cdn.example.com/a.jpg"), "https://cdn.example.com/a.jpg")
        self.assertEqual(common.safe_url("javascript:alert(1)"), "")
        self.assertEqual(common.safe_url("data:image/png;base64,xxx"), "")

    def test_strip_html(self):
        self.assertEqual(common.strip_html("<p>a<br>b</p><script>x()</script>c&nbsp;d"), "a b c d")
        self.assertEqual(common.clean_text("x" * 100, 10), "x" * 9 + "…")

    def test_parse_date(self):
        self.assertEqual(common.iso(common.parse_date("2026-12-20T12:00:00+09:00")), "2026-12-20T03:00:00Z")
        self.assertEqual(common.iso(common.parse_date("2026-12-20 08:00:00")), "2026-12-20T08:00:00Z")
        self.assertIsNone(common.parse_date("not a date"))
        self.assertEqual(common.locale_hour("2026-12-20T03:10:00Z", 8), "2026-12-20T11")

    def test_iso_ago(self):
        self.assertRegex(common.iso_ago(hours=1), r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class ClassifyTests(unittest.TestCase):
    def test_anime_entity_beats_comicbook_hint(self):
        text = ("Jujutsu Kaisen Creator Breaks Silence on Season 4 With Special Jump Festa 2027 Message "
                "Jujutsu Kaisen Season 4 has finally revealed its release window along with an exciting trailer.")
        cat, _scores = classify.classify(text, "screen")
        self.assertEqual(cat, "anime")

    def test_game_from_announcement(self):
        text = "Nintendo Direct announces new Mario Kart game for Switch 2 with gameplay trailer and release date"
        cat, _ = classify.classify(text, "game")
        self.assertEqual(cat, "game")

    def test_screen_from_film(self):
        text = "Denis Villeneuve Says Dune 3 Has No AI, Box Office Tracking Strong"
        cat, _ = classify.classify(text, "screen")
        self.assertEqual(cat, "screen")

    def test_japanese_anime(self):
        text = "「劇場版ハイキュー!! VS 小さな巨人」27年6月4日公開！新キャラ5人の声優発表！"
        cat, _ = classify.classify(text, "anime")
        self.assertEqual(cat, "anime")

    def test_korean_game(self):
        text = "콘서트와 업데이트까지, 2026 로스트아크 윈터 쇼케이스 풍경, 신작 게임 출시"
        cat, _ = classify.classify(text, "game")
        self.assertEqual(cat, "game")

    def test_hint_fallback(self):
        cat, _ = classify.classify("Cute plushie photos from the event", "game")
        self.assertEqual(cat, "game")

    def test_tags_and_entities(self):
        text = "Demon Slayer Season 4 reveal trailer announces premiere date; cast returns, box office record"
        tags = classify.detect_tags(text)
        for t in ("pv", "date", "official", "cast", "sales"):
            self.assertIn(t, tags)
        ents = classify.extract_entities("Genshin Impact and Honkai: Star Rail collab; Ufotable and MAPPA")
        self.assertIn("原神", ents)
        self.assertIn("崩坏：星穹铁道", ents)
        self.assertIn("ufotable", ents)
        self.assertIn("MAPPA", ents)

    def test_no_false_generic_entity(self):
        self.assertNotIn("命运", classify.extract_entities("命运多舛的一年"))
        self.assertIn("命运", classify.extract_entities("Destiny 2 gets a new update"))

    def test_importance_bounds(self):
        a = classify.importance(["official", "pv"], ["原神"], "official", "anime")
        b = classify.importance([], [], "media", "other")
        self.assertGreater(a, b)

    def test_lexicon_sanity(self):
        self.assertGreaterEqual(len(lexicon.ENTITY_DEFS), 120)
        self.assertEqual(len(lexicon.ENTITY_INDEX), len({rx.pattern for _, _, rx in lexicon.ENTITY_INDEX}))
        self.assertIn("anime", lexicon.CATEGORIES)
        self.assertEqual(lexicon.SOURCE_HINT_WEIGHT["screen"]["screen"], 1.8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
