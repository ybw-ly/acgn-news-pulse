# -*- coding: utf-8 -*-
"""Unit tests for the resource channel: release-title parsing + link helpers (no network)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

from resources import base, normalize  # noqa: E402


class ReleaseTitleTests(unittest.TestCase):
    def test_episode_single(self):
        p = normalize.parse_title("[沸班亚马制作组] 青之箱 第二季 - 09 [BILIBILI WebRip 2160p H265 Veryslow EAC3][简繁内封字幕]")
        self.assertEqual(p["title"], "青之箱")
        self.assertEqual(p["title_key"], "青之箱")
        self.assertEqual(p["season"], 2)
        self.assertEqual(p["episode"], "09")
        self.assertEqual(p["group_name"], "沸班亚马制作组")
        self.assertIn("2160p", p["quality"])
        self.assertIn("H265", p["quality"])
        self.assertEqual(p["lang"], "简繁内嵌")

    def test_batch_range_and_alt_title(self):
        p = normalize.parse_title("[LoliHouse] 与暗黑召唤师秘密恋爱中(无修版) / Dark Summoner to Dekiteiru (UNCENSORED) [01-12 合集][WebRip 1080p HEVC-10bit AAC][无字幕][Fin]")
        self.assertEqual(p["title"], "与暗黑召唤师秘密恋爱中")
        self.assertEqual(p["episode"], "01-12")
        self.assertTrue(p["batch"])
        self.assertEqual(p["lang"], "无字幕")
        self.assertEqual(p["group_name"], "LoliHouse")
        self.assertEqual(p["alt_titles"][0], "Dark Summoner to Dekiteiru")

    def test_mikan_bilingual_leading_groups(self):
        p = normalize.parse_title("[jibaketa合成&音频压制][TVB粤语]秘密的偶像公主 / Himitsu no AiPri S2 - 12 [粤语+无字幕][WEB 1920x1080 AVC AAC YUE]")
        self.assertEqual(p["title"], "秘密的偶像公主")
        self.assertEqual(p["season"], 2)
        self.assertEqual(p["episode"], "12")
        self.assertEqual(p["lang"], "粤语")
        self.assertIn("TVB粤语", p["group_name"])

    def test_season_and_arc_stripped(self):
        p = normalize.parse_title("[7³ACG] 欢迎来到实力至上主义的教室 第四季 2年级篇 第一学期/Youkoso Jitsuryoku Shijou Shugi no Kyoushitsu e S04 | 01-16 [简繁字幕] BDrip 1080p x265")
        self.assertEqual(p["title"], "欢迎来到实力至上主义的教室")
        self.assertEqual(p["season"], 4)
        self.assertEqual(p["episode"], "01-16")
        self.assertTrue(p["batch"])
        self.assertEqual(p["lang"], "简繁字幕")

    def test_same_work_across_sources(self):
        a = normalize.parse_title("[沸班亚马制作组] 青之箱 第二季 - 09 [BILIBILI WebRip 2160p H265 Veryslow EAC3][简繁内封字幕]")
        b = normalize.parse_title("[沸班亚马制作组] 青之箱 第二季 - 09 [AMZN WebRip 1080p H265 Veryslow EAC3][简繁内封字幕]")
        self.assertEqual(a["title_key"], b["title_key"])

    def test_unclosed_leading_bracket(self):
        p = normalize.parse_title("[转生哥布林有问题吗？ / Tensei Goblin dakedo Shitsumon Aru? [01-12 合集][WebRip 1080p HEVC-10bit AAC][简繁内封字幕][Fin]")
        self.assertEqual(p["title"], "转生哥布林有问题吗？")
        self.assertEqual(p["episode"], "01-12")

    def test_movie(self):
        p = normalize.parse_title("[VCB-Studio] 剧场版 我内心的糟糕念头 / Gekijouban Boku no Kokoro no Yabai Yatsu 10-bit 1080p HEVC BDRip [MOVIE Fin]")
        self.assertTrue(p["is_movie"])
        self.assertEqual(p["episode"], "")

    def test_acgrip_fullwidth_slash_and_chs_cht(self):
        p = normalize.parse_title("[漫音字幕组] 与你相恋到生命尽头 平安夜特别动画／Kimi to Koi o Suru Made Inochi no Hate Made：Christmas Eve Special Animation [WEBRip][1080P][CHS+CHT][MP4]")
        self.assertEqual(p["title"], "与你相恋到生命尽头 平安夜特别动画")
        self.assertEqual(p["group_name"], "漫音字幕组")
        self.assertEqual(p["lang"], "简繁字幕")
        self.assertIn("1080p", p["quality"])
        self.assertIn("WebRip", p["quality"])

    def test_acgrip_team_named_zimuzu(self):
        p = normalize.parse_title("[绿茶字幕组] 药屋少女的呢喃 [55][1080p][简繁字幕]")
        self.assertEqual(p["title"], "药屋少女的呢喃")
        self.assertEqual(p["group_name"], "绿茶字幕组")
        self.assertEqual(p["episode"], "55")

    def test_trad_simp_keys_fold(self):
        self.assertEqual(normalize.norm_key("鐵旅！meet with 鐵道少女"), normalize.norm_key("铁旅！meet with 铁道少女"))
        self.assertEqual(normalize.norm_key("GROTESQQQUE 劇場版"), normalize.norm_key("GROTESQQQUE 剧场版"))

    def test_grotesqqque_movie_clean(self):
        p = normalize.parse_title("「GROTESQQQUE-グロテスク-」GROTESQQQUE 劇場版 S01E01~03")
        self.assertEqual(p["title_key"], "grotesqqque剧场版")

    def test_brackets_and_romaji_tail_clean(self):
        p = normalize.parse_title("冰之城墙「氷の城壁」The Ramparts of Ice S02E13")
        self.assertEqual(p["title"], "冰之城墙")

    def test_carrier_title_clean(self):
        p = normalize.parse_title("[整理搬运] 龙与虎 (とらドラ ! ) (Tiger×Dragon ! / Toradora ! )：TV动画+OVA篇+小说+漫画+CD+其他；日语音轨; 外挂简中字幕 (整理时间：2026.03.16)")
        self.assertEqual(p["title"], "龙与虎")

    def test_cats_eye_title_clean(self):
        p = normalize.parse_title("43yrs ago - [1983-1985] Cat's Eye_貓眼(CAT'S EYE キャッツ♥アイ)_TV")
        self.assertEqual(p["title"], "Cat's Eye 貓眼")
        self.assertEqual(p["title_key"], "catseye猫眼")

    def test_team_in_lenticular_brackets(self):
        p = normalize.parse_title("【今晚月色真美】[女友的朋友 / 彼女の友達 / Kanojo no Tomodachi][WebRip][1080P][HEVC-10bit][AAC][繁日內嵌][無修正]")
        self.assertEqual(p["title"], "女友的朋友")
        self.assertIn("彼女の友達", p["alt_titles"])

    def test_gm_team_bracket_chain(self):
        p = normalize.parse_title("[GM-Team][国漫][灵境行者][Spirit Realm Walker][2026][18][HEVC][GB][4K]")
        self.assertEqual(p["title"], "灵境行者")
        self.assertEqual(p["episode"], "18")
        self.assertIn("Spirit Realm Walker", p["alt_titles"])


class LinkHelperTests(unittest.TestCase):
    def test_extract_magnets_unescape(self):
        text = '<a href="magnet:?xt=urn:btih:ABC&amp;dn=x&amp;tr=udp%3A%2F%2Ft.example%3A80">m</a> and magnet:?xt=urn:btih:ABC&dn=x&tr=udp%3A%2F%2Ft.example%3A80'
        ms = base.extract_magnets(text, 3)
        self.assertEqual(len(ms), 1)
        self.assertTrue(ms[0].startswith("magnet:?xt=urn:btih:ABC&dn=x"))

    def test_guess_size(self):
        self.assertEqual(base.guess_size("[952 MB]"), "952MB")


if __name__ == "__main__":
    unittest.main()
