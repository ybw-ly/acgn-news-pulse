# -*- coding: utf-8 -*-
"""Release title parser: fansub / title / season / episode / quality / lang.

Samples and expectations live in tests/test_resources.py. Parser follows the
shape of AnimeGarden packages/anipar (fansub, episodes, title, file, keyword).
Title keys are folded to Simplified Chinese via ts_characters.json (OpenCC
TSCharacters, Apache-2.0) so traditional/simplified duplicates group together.
"""
from __future__ import annotations

import html
import json
import pathlib
import re
from typing import Any

from common import sha1

_GROUP_BAD = re.compile(
    r"(?i)(\d{3,4}p|4K|8K|WebRip|WEB-?DL|BDRip|DVDRip|合集|全集|Fin|HEVC|AVC|AAC|10bit|MKV|MP4|"
    r"简繁|简中|繁中|简体|繁体|简日|繁日|内嵌|外挂|双语|无字幕|中文字幕|CHS|CHT)"
)
_BRACKET_RE = re.compile(r"\[([^\[\]]*)\]")
_PAREN_RE = re.compile(r"[\(（][^\(\)（）]*[\)）]")
_TEAM_HINT = re.compile(r"(?i)(组|組|社|屋|队|隊|team|sub|字幕|压制|搬運|搬运|制作|漢化|汉化|工作室|发布|rip|fansub|acg|raw)")
_BRACKET_NOISE = re.compile(r"(?i)^(国漫|日漫|欧美|动画|动漫|GB|BIG5|CHS|CHT|简|繁|简繁|WEB|WEB-DL|MP4|MKV|HEVC|AVC|AAC|4K|8K|\d{4}|\d{1,4}|\d{3,4}P|[0-9]+bit)$")
_PUNCT = r"[\s\-_:：·!！?？,，。.、~～/\\()（）\[\]【】\"'“”‘’|｜]"
_PUNCT_RE = re.compile(_PUNCT)

_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

_SRC_MAP = {
    "webdl": "WEB-DL", "webrip": "WebRip", "bdrip": "BDRip", "bdremux": "Remux",
    "remux": "Remux", "dvdrip": "DVDRip", "hdtv": "HDTV", "tvrip": "TVRip",
}
_CODEC_MAP = {"x265": "H265", "h265": "H265", "h.265": "H265", "hevc": "HEVC",
              "x264": "H264", "h264": "H264", "h.264": "H264", "avc": "AVC", "av1": "AV1"}

_TS_PATH = pathlib.Path(__file__).with_name("ts_characters.json")
_TS_MAP: dict[str, str] | None = None


def _ts_map() -> dict[str, str]:
    global _TS_MAP
    if _TS_MAP is None:
        try:
            _TS_MAP = json.loads(_TS_PATH.read_text(encoding="utf-8"))
        except Exception:
            _TS_MAP = {}
    return _TS_MAP


def to_simplified(text: str) -> str:
    m = _ts_map()
    if not m:
        return str(text or "")
    return "".join(m.get(ch, ch) for ch in str(text or ""))


def norm_key(text: str) -> str:
    return _PUNCT_RE.sub("", to_simplified(str(text or "")).lower())


def _strip_parens(text: str) -> str:
    prev = None
    s = str(text or "")
    for _ in range(4):
        if s == prev:
            break
        prev = s
        s = _PAREN_RE.sub(" ", s)
    return s


def _season_num(tok: str) -> int:
    tok = tok.strip()
    if tok.isdigit():
        return int(tok)
    if tok in _CN_NUM:
        return _CN_NUM[tok]
    if tok.startswith("十") and len(tok) == 2 and tok[1] in _CN_NUM:
        return 10 + _CN_NUM[tok[1]]
    return 0


def _clean_title(part: str, cut_latin: bool = False) -> str:
    s = str(part or "")
    s = _strip_parens(s)
    s = re.sub(r"\{[^{}]*\}", " ", s)
    s = re.sub(r"[「『《][^」』》]*[」』》]", " ", s)
    s = s.replace("_", " ")
    s = re.sub(r"^\s*\d+\s*(?:yrs?|years?|days?|hours?|mins?)\s+ago\s*[-–—]\s*", " ", s, flags=re.I)
    s = re.sub(r"第[一二三四五六七八九十\d]+季", " ", s)
    s = re.sub(r"(?i)\bSeason\s*\d+\b", " ", s)
    s = re.sub(r"(?i)\bS\d{1,2}\b", " ", s)
    s = re.sub(r"(?i)\bS\d{1,2}E\d{1,3}\b.*$", " ", s)
    s = re.sub(r"\d{1,2}年级篇", " ", s)
    s = re.sub(r"第[一二三四五六七八九十\d]+学期", " ", s)
    s = re.sub(r"(?i)^(?:EP?|SP)\s*\d+(?:[-~]\d+)?\b", " ", s)
    s = re.sub(r"\s+[-–—]\s*\d{1,3}(?:v\d)?\b", " ", s)
    s = re.sub(r"(?i)\b\d{3,4}p\b.*$", " ", s)
    m = re.search(r"[：:]\s*(?:TV|全集|动画|整理|日语|字幕|簡|简|繁|外挂|内嵌|WEB|BD)", s, re.I)
    if m and m.start() >= 1:
        s = s[:m.start()]
    s = re.sub(r"(?i)\s*\bTV\s*$", " ", s)
    s = re.sub(r"(?i)\s*\bEND\b\s*$", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" -–—·:：/|｜")
    if cut_latin:
        m = re.match(r"^([\u4e00-\u9fff][^A-Za-z]*?)\s*[A-Za-z].*$", s)
        if m and m.group(1).strip():
            s = m.group(1).strip()
    return s


def _find_season(s: str) -> int:
    m = re.search(r"第\s*([一二三四五六七八九十\d]{1,3})\s*季", s)
    if m:
        n = _season_num(m.group(1))
        if n:
            return n
    m = re.search(r"(?i)\bSeason\s*(\d{1,2})\b", s)
    if m:
        return int(m.group(1))
    m = re.search(r"(?i)\bS(\d{1,2})\b", s)
    if m:
        return int(m.group(1))
    return 0


def _find_episode(s: str, brackets: list[str]) -> tuple[str, bool]:
    batch = ("合集" in s) or ("全集" in s) or bool(re.search(r"(?i)\bFin\b", s))
    m = re.search(r"(?i)\bS\d{1,2}E(\d{1,3})\b", s)
    if m:
        return m.group(1).zfill(2), batch
    m = re.search(r"第\s*(\d{1,3})\s*[话話集]", s)
    if m:
        return m.group(1).zfill(2), batch
    m = re.search(r"(?<!\d)(\d{1,3})\s*[-~]\s*(\d{1,3})\s*(?:合集|全集)", s)
    if m:
        return f"{int(m.group(1)):02d}-{int(m.group(2)):02d}", True
    body_wo_br = _BRACKET_RE.sub(" ", s)
    m = re.search(r"\s[-–—]\s*(\d{1,3})(?:v\d)?\b", body_wo_br)
    if m:
        return m.group(1).zfill(2), batch
    m = re.search(r"\|\s*(\d{1,3})(?:\s*[-~]\s*(\d{1,3}))?\b", s)
    if m:
        if m.group(2):
            return f"{int(m.group(1)):02d}-{int(m.group(2)):02d}", True
        return m.group(1).zfill(2), batch
    for b in brackets:
        m = re.match(r"^\s*(\d{1,3})(?:\s*[-~]\s*(\d{1,3}))?(?:v\d)?\s*(?:合集|全集)?\s*$", b)
        if m:
            if m.group(2):
                return f"{int(m.group(1)):02d}-{int(m.group(2)):02d}", True
            return m.group(1).zfill(2), batch
    m = re.search(r"(?i)\bEP?\s*(\d{1,3})\b", body_wo_br)
    if m:
        return m.group(1).zfill(2), batch
    m = re.search(r"(?i)\bS\d{1,2}E(\d{1,3})\s*[~-]\s*E?(\d{1,3})\b", s)
    if m:
        return f"{m.group(1).zfill(2)}-{m.group(2).zfill(2)}", True
    return "", batch


def _find_quality(s: str) -> str:
    toks: list[str] = []
    res = re.search(r"(?i)\b(8K|4K|4320p|2160p|1080p|720p|480p)\b", s)
    if res:
        r = res.group(1)
        toks.append(r.upper() if r.lower() in ("4k", "8k") else r.lower())
    src = re.search(r"(?i)\b(WEB-?DL|WebRip|BDRip|BD-?Remux|Remux|DVDRip|HDTV|TVRip)\b", s)
    if src:
        k = re.sub(r"[^a-z]", "", src.group(1).lower())
        toks.append(_SRC_MAP.get(k, src.group(1)))
    seen_c: set[str] = set()
    for c in re.findall(r"(?i)\b(?:HEVC|x265|H\.?265|AVC|x264|H\.?264|AV1)\b", s):
        k = c.lower()
        v = _CODEC_MAP.get(k, c.upper())
        if (v in ("H265", "HEVC") and ({v, "H265", "HEVC"} & seen_c)) or v in seen_c:
            continue
        seen_c.add(v)
        toks.append(v)
    seen_a: set[str] = set()
    for a in re.findall(r"(?i)\b(EAC3|AC3|AAC|FLAC|DTS(?:-HD)?|OPUS)\b", s):
        v = a.upper()
        if v not in seen_a:
            seen_a.add(v)
            toks.append(v)
    bit = re.search(r"(?i)\b(10|8)[- ]?bit\b", s)
    if bit:
        toks.append(bit.group(0).lower().replace("-", "").replace(" ", ""))
    return " · ".join(toks[:5])


def _find_lang(s: str) -> str:
    if re.search(r"简繁内封|简繁日内嵌|简繁内嵌", s):
        return "简繁内嵌"
    if re.search(r"(?i)CHS\s*[+&/]\s*CHT|CHT\s*[+&/]\s*CHS", s):
        return "简繁字幕"
    if re.search(r"简繁双语|简繁字幕|简繁", s):
        return "简繁字幕"
    if re.search(r"简日|简中|简体|CHS", s, re.I):
        return "简中"
    if re.search(r"繁日|繁中|繁体|CHT", s, re.I):
        return "繁中"
    if re.search(r"粤语|TVB粤语|\bYUE\b", s, re.I):
        return "粤语"
    if re.search(r"无字幕", s):
        return "无字幕"
    if re.search(r"双语", s):
        return "双语"
    if re.search(r"内嵌", s):
        return "内嵌"
    if re.search(r"外挂", s):
        return "外挂"
    return ""


def parse_title(raw_title: str) -> dict[str, Any]:
    raw = str(raw_title or "").strip()
    s = re.sub(r"\s+", " ", html.unescape(raw)).strip()
    groups: list[str] = []
    rest = s
    for idx in range(4):
        m = re.match(r"^[\[【]([^\[\]【】]{1,40})[\]】]\s*", rest)
        if not m:
            break
        cand = m.group(1).strip()
        if _GROUP_BAD.search(cand) or "/" in cand or "／" in cand:
            break
        # beyond the first two leading groups, only keep team-like tokens
        if idx >= 2 and not _TEAM_HINT.search(cand):
            break
        groups.append(cand)
        rest = rest[m.end():]
    if rest.startswith("[") and not re.match(r"^\[[^\[\]]*\]", rest):
        rest = rest[1:].lstrip("｜| ")
    rest = rest.strip()
    brackets = [b.strip() for b in _BRACKET_RE.findall(rest)]
    body = _BRACKET_RE.sub(" ", rest)
    body = _strip_parens(body)
    body = re.sub(r"\{[^{}]*\}", " ", body)
    body = re.sub(r"\s+", " ", body).strip()
    main_part = re.split(r"[|｜]", body)[0]
    raw_parts = [p.strip(" -–—·:：") for p in re.split(r"\s*[/／]\s*", main_part) if p.strip(" -–—·:：")]
    if not raw_parts and main_part.strip():
        raw_parts = [main_part.strip()]
    cleaned = [_clean_title(p, cut_latin=bool(re.search(r"[「『《]", p))) for p in raw_parts]
    cleaned = [c for c in cleaned if c]
    alts: list[str] = []
    if cleaned:
        title = cleaned[0]
        alts = cleaned[1:] + raw_parts[1:]
    else:
        title = ""
        cands_b = [b for b in brackets if b and not _BRACKET_NOISE.match(b) and not re.match(r"^\d{1,4}$", b) and not _GROUP_BAD.search(b)]
        if cands_b:
            cjk = [b for b in cands_b if re.search(r"[\u4e00-\u9fff]", b)]
            pick = (cjk or cands_b)[0]
            if re.search(r"[/／]", pick):
                segs = [x.strip() for x in re.split(r"\s*[/／]\s*", pick) if x.strip()]
                title = (_clean_title(segs[0], cut_latin=True) or segs[0]) if segs else ""
                alts = segs[1:] + [b for b in cands_b if b != pick]
            else:
                title = _clean_title(pick, cut_latin=True) or pick
                alts = [b for b in cands_b if b != pick]
        if not title:
            title = _clean_title(main_part) or s[:40]
    title_key = norm_key(title) or sha1(s)[:10]
    season = _find_season(s)
    episode, batch = _find_episode(s, brackets)
    return {
        "raw": raw,
        "group_name": " · ".join(groups),
        "title": title,
        "title_key": title_key,
        "alt_titles": alts[:4],
        "season": season,
        "episode": episode,
        "batch": batch,
        "quality": _find_quality(s),
        "lang": _find_lang(s),
        "is_movie": bool(re.search(r"剧场版|(?i:\bMOVIE\b)", s)),
    }
