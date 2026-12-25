# -*- coding: utf-8 -*-
"""Briefing builder + optional DeepSeek executive summary."""
from __future__ import annotations

import json
import re
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

from common import http_fetch, iso, iso_ago, settings, utcnow
from lexicon import CATEGORIES, CATEGORY_LABELS, CATEGORY_ORDER, TAG_LABELS
from queries import WINDOW_HOURS, article_dict, parse_window, pulse_payload

LOCAL_TZ = timezone(timedelta(hours=8))


def _rows_for_briefing(conn, hours: int):
    return conn.execute(
        "SELECT * FROM articles WHERE hidden=0 AND published_at >= ? AND published_at <= ?",
        (iso_ago(hours=hours), iso(utcnow() + timedelta(hours=1))),
    ).fetchall()


def build_briefing(conn, window: str = "24h") -> dict:
    window = parse_window(window)
    hours = WINDOW_HOURS[window]
    now = utcnow()
    local_now = now.astimezone(LOCAL_TZ)
    pulse = pulse_payload(conn, window)
    rows = _rows_for_briefing(conn, hours)
    by_cat = {c: [] for c in CATEGORY_ORDER}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)

    def _rank_key(r):
        return ((r["weight"] or 0.0), r["published_at"])

    sections = []
    for cid in CATEGORY_ORDER:
        items = sorted(by_cat.get(cid, []), key=_rank_key, reverse=True)
        picked = []
        per_source: Counter = Counter()
        for r in items:
            sid = r["source_id"]
            if per_source[sid] >= 2:
                continue
            picked.append(article_dict(r) | {"_rank": r["weight"]})
            per_source[sid] += 1
            if len(picked) >= 7:
                break
        for p in picked:
            p.pop("_rank", None)
        sections.append({"id": cid, "label": CATEGORY_LABELS[cid], "color": CATEGORIES[cid]["color"],
                         "count": len(by_cat.get(cid, [])), "items": picked})

    # overall top stories (for AI + front page lead)
    top_all = sorted(rows, key=_rank_key, reverse=True)
    top_items = []
    per_src: Counter = Counter()
    for r in top_all:
        if per_src[r["source_id"]] >= 2:
            continue
        top_items.append(article_dict(r))
        per_src[r["source_id"]] += 1
        if len(top_items) >= 14:
            break

    # radar: today's airing + steam top
    radar = None
    try:
        from db import kv_get
        radar = kv_get(conn, "radar")
    except Exception:
        radar = None
    airing_today = {"weekday": None, "items": []}
    steam_top: list = []
    if radar:
        wd_id = local_now.isoweekday()  # 1=Mon..7=Sun, matches Bangumi weekday id
        for d in (radar.get("bangumi") or {}).get("days") or []:
            if (d.get("weekday") or {}).get("id") == wd_id:
                airing_today = {"weekday": d.get("weekday"), "items": (d.get("items") or [])[:14]}
                break
        steam_top = ((radar.get("steam") or {}).get("top_sellers") or [])[:5]

    briefing = {
        "ok": True,
        "window": window,
        "hours": hours,
        "date": local_now.strftime("%Y-%m-%d"),
        "date_cn": local_now.strftime("%Y年%m月%d日"),
        "weekday_cn": "一二三四五六日"[local_now.isoweekday() - 1],
        "generated_at": iso(now),
        "total": pulse["total"],
        "prev_total": pulse["prev_total"],
        "delta_pct": pulse["delta_pct"],
        "stats": {
            "total": pulse["total"], "delta_pct": pulse["delta_pct"],
            "categories": [{"id": c["id"], "label": c["label"], "color": c["color"], "count": c["count"]}
                           for c in pulse["categories"]],
            "coverage": pulse["coverage"], "health": pulse["health"],
            "rising": pulse["rising"][:8], "entities": pulse["entities"][:10],
        },
        "sections": sections,
        "top_items": top_items,
        "airing_today": airing_today,
        "steam_top": steam_top,
        "ai_key": local_now.strftime("%Y-%m-%d") + "|" + window,
    }
    return briefing


def _ai_config() -> dict:
    cfg = settings().get("ai", {})
    path = cfg.get("config_path", "")
    with open(path, encoding="utf-8") as fh:
        local = json.load(fh)
    return {
        "base_url": (local.get("base_url") or "https://api.deepseek.com/v1").rstrip("/"),
        "model": local.get("model") or "deepseek-chat",
        "api_key": local.get("api_key") or "",
        "timeout": float(cfg.get("timeout", 90)),
        "max_tokens": int(cfg.get("max_tokens", 900)),
    }


def _build_ai_messages(briefing: dict) -> list[dict]:
    lines = []
    for cat in briefing["sections"]:
        if not cat["items"]:
            continue
        lines.append(f"【{cat['label']}】{cat['count']} 条")
        for it in cat["items"][:4]:
            title = it["title_zh"] or it["title"]
            lines.append(f"- {title}（{it['source_name']}）")
    ent = "、".join(f"{e['name']}×{e['count']}" for e in briefing["stats"]["entities"][:8])
    rising = "、".join(f"{e['name']}(+{e['delta']})" for e in briefing["stats"]["rising"][:6])
    airing = "；".join(x["name"] for x in (briefing.get("airing_today") or {}).get("items", [])[:8])
    system = ("你是一位严谨的 ACGN 情报编辑。只根据用户给出的新闻条目标题写简报，不得编造未提供的事实、数字或引语。"
              "语言为简体中文，风格简洁、信息密度高，不使用夸张形容词。作品译名用大陆 ACGN 圈通行译名"
              "（Chainsaw Man=电锯人，World Trigger=境界触发者，Jujutsu Kaisen=咒术回战，Haikyuu=排球少年，"
              "Frieren=葬送的芙莉莲，Oshi no Ko=我推的孩子，The Apothecary Diaries=药屋少女的呢喃），"
              "不要输出日文假名标题；标题中信息不足时直接略过该条。")
    user = (
        f"日期：{briefing['date_cn']}（星期{briefing['weekday_cn']}），统计窗口：过去 {briefing['hours']} 小时，"
        f"共收录 {briefing['total']} 条情报（较上一时段 {briefing['delta_pct']:+.1f}%）。\n"
        f"高频实体：{ent or '无'}。升温实体：{rising or '无'}。\n"
        f"今日放送（Bangumi）：{airing or '无'}。\n\n"
        "以下是按领域整理的候选条目：\n" + "\n".join(lines) + "\n\n"
        "请输出严格 JSON（不要 markdown 代码块），结构：\n"
        '{"lead":"一句话今日主线（40字内）","bullets":["看点1（每条50-90字，标注领域，含相关作品/公司名）", "...共4到6条"],'
        '"watch":["接下来值得关注的1-3件事（只写标题中暗示的定档/放送/发售/上映等）"]}'
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _parse_ai_json(text: str) -> dict:
    s = (text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        js = json.loads(s)
        if isinstance(js, dict):
            return {"lead": str(js.get("lead", ""))[:120],
                    "bullets": [str(x)[:300] for x in (js.get("bullets") or [])][:8],
                    "watch": [str(x)[:200] for x in (js.get("watch") or [])][:4]}
    except Exception:
        pass
    return {"lead": "", "bullets": [s[:600]] if s else [], "watch": []}


def ai_summary(conn, window: str = "24h", force: bool = False) -> dict:
    briefing = build_briefing(conn, window)
    key = briefing["ai_key"]
    from db import kv_get, kv_set
    store = kv_get(conn, "briefing_ai", {}) or {}
    cached = store.get(key)
    if cached and not force:
        return {"ok": True, "cached": True, "key": key, **cached}
    try:
        cfg = _ai_config()
        if not cfg["api_key"]:
            return {"ok": False, "error": "AI 凭据未配置", "key": key}
        payload = {"model": cfg["model"], "messages": _build_ai_messages(briefing),
                   "temperature": 0.3, "max_tokens": cfg["max_tokens"],
                   "response_format": {"type": "json_object"}}
        _st, _h, raw, _nm = http_fetch(
            cfg["base_url"] + "/chat/completions", timeout=cfg["timeout"], method="POST",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["api_key"]},
        )
        js = json.loads(raw.decode("utf-8", "replace"))
        content = ((js.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        parsed = _parse_ai_json(content)
        if not parsed["bullets"] and not parsed["lead"]:
            return {"ok": False, "error": "AI 返回内容为空", "key": key}
        entry = {"text": parsed, "model": cfg["model"], "created_at": iso(), "briefing_at": briefing["generated_at"]}
        store[key] = entry
        if len(store) > 40:
            for k in sorted(store.keys())[:-30]:
                store.pop(k, None)
        kv_set(conn, "briefing_ai", store)
        return {"ok": True, "cached": False, "key": key, **entry}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:160]}", "key": key}
