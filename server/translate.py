# -*- coding: utf-8 -*-
"""Chinese translation for titles/summaries via local Ollama only.

2026-12-20: 自动翻译/摘要翻译全部改走本机 Ollama (127.0.0.1:11434, qwen3:14b, think=false)，
不再调用 Google / MyMemory / DeepSeek 等外网接口；已有 SQLite 翻译缓存继续复用。
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

from common import iso, settings, sha1
from db import connect

LOG = logging.getLogger("translate")
TARGET = "zh-CN"
TARGET_RECORD = "zh-CN"

_CFG = settings().get("translate", {})
OLLAMA_URL = os.environ.get("OLLAMA_URL", str(_CFG.get("ollama_url") or "http://127.0.0.1:11434")).rstrip("/")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL") or str(_CFG.get("ollama_model") or "qwen3:14b")
OLLAMA_TIMEOUT = float(_CFG.get("ollama_timeout", 90))


def _cache_key(text: str, target: str = TARGET) -> str:
    return f"{sha1(text.strip())}:{target}"


def cache_get(conn, text: str, target: str = TARGET) -> str | None:
    row = conn.execute("SELECT text FROM translations WHERE hash=? AND target=?",
                       (_cache_key(text, target), target)).fetchone()
    return row["text"] if row else None


def cache_put(conn, text: str, translated: str, provider: str, target: str = TARGET) -> None:
    conn.execute(
        "INSERT INTO translations(hash,target,text,provider,created_at) VALUES(?,?,?,?,?) "
        "ON CONFLICT(hash,target) DO UPDATE SET text=excluded.text, provider=excluded.provider, created_at=excluded.created_at",
        (_cache_key(text, target), target, translated, provider, iso()),
    )
    conn.commit()


# ---------------------------------------------------------------------------
# 本机 Ollama（只走回环，不走代理）
# ---------------------------------------------------------------------------
_GLOSSARY = (
    "常用译名：Chainsaw Man=电锯人；Jujutsu Kaisen=咒术回战；Demon Slayer=鬼灭之刃；World Trigger=境界触发者；"
    "Haikyuu=排球少年；Frieren=葬送的芙莉莲；The Apothecary Diaries=药屋少女的呢喃；Oshi no Ko=我推的孩子；"
    "Bocchi the Rock=孤独摇滚；SPY x FAMILY=间谍过家家；One Piece=海贼王；Dragon Ball=龙珠；"
    "Pokémon=宝可梦；Zelda=塞尔达传说；Mario=超级马力欧；Final Fantasy=最终幻想；Dragon Quest=勇者斗恶龙；"
    "Monster Hunter=怪物猎人；Elden Ring=艾尔登法环；Persona=女神异闻录；Genshin Impact=原神；"
    "Honkai: Star Rail=崩坏：星穹铁道；Zenless Zone Zero=绝区零；Wuthering Waves=鸣潮；Arknights=明日方舟；"
    "Blue Archive=蔚蓝档案；League of Legends=英雄联盟；Valorant=无畏契约；Marvel=漫威；Avengers=复仇者联盟；"
    "Dune=沙丘；Star Wars=星球大战；Game of Thrones=权力的游戏；Stranger Things=怪奇物语；"
    "The Game Awards=TGA 游戏大奖；Nintendo Direct=任天堂直面会；Jump Festa 保持原名。"
)
_SYSTEM_BATCH = (
    "你是 ACGN 新闻标题翻译器。用户给出一个 JSON 字符串数组，请把每条标题逐条翻译成简体中文，"
    "使用作品、人物、公司、平台在大陆 ACGN 圈的通行译名；不要保留日文假名或英文标题（除非确无通行译名，此时音译或意译并在括号保留原名）。"
    + _GLOSSARY +
    "只输出 JSON 对象 {\"translations\":[...]}，数组长度与输入一致、顺序一致，元素为译文字符串，不要解释。"
)
_SYSTEM_SINGLE = (
    "你是 ACGN 新闻翻译。把用户给出的标题或摘要翻译成简体中文，使用通行译名，只输出译文，不要解释、不要加引号。"
    + _GLOSSARY
)


def _ollama_generate(prompt: str, *, format_json: bool = False, timeout: float = OLLAMA_TIMEOUT,
                     num_predict: int = 500) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "options": {"temperature": 0.15, "num_predict": int(num_predict)},
    }
    if format_json:
        payload["format"] = "json"
    req = urllib.request.Request(
        OLLAMA_URL + "/api/generate",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=max(10.0, float(timeout))) as resp:
            js = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:200]
        except Exception:
            pass
        raise RuntimeError(f"ollama HTTP {exc.code}: {detail}") from exc
    out = str(js.get("response") or "").strip()
    out = re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()
    if not out:
        raise RuntimeError("ollama 返回空译文")
    return out


def _parse_json_obj(raw: str):
    s = (raw or "").strip()
    try:
        return json.loads(s)
    except Exception:
        i, j = s.find("{"), s.rfind("}")
        if i >= 0 and j > i:
            return json.loads(s[i:j + 1])
        raise


def _ollama_batch(texts: list[str], timeout: float = 180) -> list[str]:
    prompt = _SYSTEM_BATCH + "\n\n输入：" + json.dumps(texts, ensure_ascii=False)
    raw = _ollama_generate(
        prompt, format_json=True, timeout=timeout,
        num_predict=min(4000, 160 * len(texts) + 300),
    )
    data = _parse_json_obj(raw)
    arr = data.get("translations") if isinstance(data, dict) else None
    if not isinstance(arr, list) or len(arr) != len(texts):
        raise RuntimeError("ollama batch length mismatch")
    out = [str(x or "").strip() for x in arr]
    if any(not x for x in out):
        raise RuntimeError("ollama batch returned empty item")
    return out


def _ollama_single(text: str, timeout: float = OLLAMA_TIMEOUT) -> str:
    prompt = _SYSTEM_SINGLE + "\n\n文本：\n" + (text or "")[:1500]
    out = _ollama_generate(prompt, timeout=max(60.0, float(timeout)), num_predict=480)
    return out.strip().strip('"').strip()


def translate(text: str, use_cache_conn=None, timeout: float = OLLAMA_TIMEOUT) -> tuple[str, str]:
    """Translate text to Simplified Chinese with local Ollama. Returns (translated, provider)."""
    text = (text or "").strip()
    if not text:
        return "", ""
    if use_cache_conn is not None:
        hit = cache_get(use_cache_conn, text)
        if hit:
            return hit, "cache"
    provider = f"ollama:{OLLAMA_MODEL}"
    out = _ollama_single(text, timeout=timeout)
    if not out:
        raise RuntimeError("translation failed: empty output")
    if use_cache_conn is not None:
        try:
            cache_put(use_cache_conn, text, out, provider)
        except Exception:
            pass
    return out, provider


# ---------------------------------------------------------------------------
# Background title translation worker
# ---------------------------------------------------------------------------
_translate_lock = threading.Lock()


def pending_count(conn) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM articles WHERE translated=0 AND lang NOT IN ('zh','zh-Hant') AND title<>''"
    ).fetchone()[0]


def translate_article_title(conn, article_id: str) -> bool:
    row = conn.execute("SELECT id, title, lang FROM articles WHERE id=?", (article_id,)).fetchone()
    if not row:
        return False
    text = row["title"]
    try:
        out, provider = translate(text, use_cache_conn=conn)
        conn.execute("UPDATE articles SET title_zh=?, translated=1 WHERE id=?", (out[:400], article_id))
        conn.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        LOG.info("title translation failed %s: %s", article_id[:8], str(exc)[:100])
        conn.execute(
            "UPDATE articles SET summary_zh_attempts=summary_zh_attempts+1, "
            "translated=CASE WHEN summary_zh_attempts+1>=3 THEN -1 ELSE 0 END WHERE id=?",
            (article_id,),
        )
        conn.commit()
        return False


def translate_pending_once(limit: int | None = None) -> tuple[int, int]:
    """Translate up to <limit> pending titles. Returns (ok, failed)."""
    cfg = settings().get("translate", {})
    limit = int(limit or cfg.get("batch_per_cycle", 20))
    timeout = float(cfg.get("timeout", 60))
    batch_timeout = float(cfg.get("batch_timeout", 180))
    if not _translate_lock.acquire(blocking=False):
        return 0, 0
    ok = failed = 0
    try:
        conn = connect()
        try:
            rows = conn.execute(
                "SELECT id, title FROM articles WHERE translated=0 AND lang NOT IN ('zh','zh-Hant') AND title<>'' "
                "ORDER BY published_at DESC LIMIT ?", (limit,)
            ).fetchall()
            todo: list[tuple[str, str]] = []
            for r in rows:
                aid, text = r["id"], r["title"]
                hit = cache_get(conn, text)
                if hit:
                    conn.execute("UPDATE articles SET title_zh=?, translated=1 WHERE id=?", (hit[:400], aid))
                    ok += 1
                else:
                    todo.append((aid, text))
            if ok:
                conn.commit()
            batch_size = int(cfg.get("batch_size", 20))
            idx = 0
            while idx < len(todo):
                batch = todo[idx: idx + batch_size]
                idx += batch_size
                texts = [t for _, t in batch]
                try:
                    outs = _ollama_batch(texts, timeout=batch_timeout)
                except Exception as exc:  # noqa: BLE001
                    LOG.warning("ollama batch failed (%s), falling back per-item", str(exc)[:140])
                    outs = None
                if outs:
                    provider = f"ollama:{OLLAMA_MODEL}"
                    for (aid, text), out in zip(batch, outs):
                        cache_put(conn, text, out, provider)
                        conn.execute("UPDATE articles SET title_zh=?, translated=1 WHERE id=?", (out[:400], aid))
                        ok += 1
                    conn.commit()
                    continue
                for aid, text in batch:
                    try:
                        out, provider = translate(text, use_cache_conn=conn, timeout=timeout)
                        conn.execute("UPDATE articles SET title_zh=?, translated=1 WHERE id=?", (out[:400], aid))
                        conn.commit()
                        ok += 1
                    except Exception as exc:  # noqa: BLE001
                        failed += 1
                        LOG.info("title translation failed %s: %s", aid[:8], str(exc)[:120])
                        conn.execute(
                            "UPDATE articles SET summary_zh_attempts=summary_zh_attempts+1, "
                            "translated=CASE WHEN summary_zh_attempts+1>=3 THEN -1 ELSE 0 END WHERE id=?",
                            (aid,),
                        )
                        conn.commit()
        finally:
            conn.close()
    finally:
        _translate_lock.release()
    return ok, failed


def translate_worker(stop_event: threading.Event, log=None) -> None:
    log = log or LOG
    cfg = settings().get("translate", {})
    if not cfg.get("enabled", True):
        return
    interval = float(cfg.get("interval_sec", 6))
    stop_event.wait(4)
    while not stop_event.is_set():
        try:
            ok, failed = translate_pending_once()
            if ok or failed:
                log.info("translated titles ok=%d failed=%d", ok, failed)
            wait = interval if failed < 3 else max(interval * 3, 40)
        except Exception as exc:  # noqa: BLE001
            log.warning("translate worker error: %s", str(exc)[:160])
            wait = interval * 2
        stop_event.wait(wait)


def translate_summary_on_demand(aid: str) -> dict:
    conn = connect()
    try:
        row = conn.execute("SELECT id, summary, summary_zh, lang FROM articles WHERE id=?", (aid,)).fetchone()
        if not row:
            return {"ok": False, "error": "not found"}
        if row["lang"] in ("zh", "zh-Hant"):
            return {"ok": True, "id": aid, "summary_zh": row["summary"] or "", "provider": "native"}
        if row["summary_zh"]:
            return {"ok": True, "id": aid, "summary_zh": row["summary_zh"], "provider": "cache"}
        summary = (row["summary"] or "").strip()
        if not summary:
            return {"ok": True, "id": aid, "summary_zh": "", "provider": "empty"}
        text = summary[:520]
        out, provider = translate(text, use_cache_conn=conn, timeout=OLLAMA_TIMEOUT)
        conn.execute("UPDATE articles SET summary_zh=? WHERE id=?", (out[:900], aid))
        conn.commit()
        return {"ok": True, "id": aid, "summary_zh": out[:900], "provider": provider}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "id": aid, "error": str(exc)[:140]}
    finally:
        conn.close()


def background_for_article(aid: str) -> dict:
    """用本机 Ollama 为一条情报生成/读取「背景介绍」（SQLite 缓存 backgrounds 表）。"""
    import ollama_bg
    conn = connect()
    try:
        row = conn.execute(
            "SELECT id,title,title_zh,summary,summary_zh,source_name,published_at,lang FROM articles WHERE id=?",
            (aid,),
        ).fetchone()
        if not row:
            return {"ok": False, "error": "not found"}
        title = (row["title_zh"] or row["title"] or "").strip()
        summary = (row["summary_zh"] or row["summary"] or "").strip()
        material = (
            f"标题：{title}\n来源：{row['source_name'] or ''}\n"
            f"发布时间：{row['published_at'] or ''}\n摘要：{summary[:1600]}"
        )
        res = ollama_bg.background_for(conn, "acg:" + str(aid), material, kind="ACGN 情报")
        if res.get("ok"):
            res["id"] = aid
        return res
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": f"背景介绍生成失败：{type(exc).__name__}: {str(exc)[:160]}"}
    finally:
        conn.close()
