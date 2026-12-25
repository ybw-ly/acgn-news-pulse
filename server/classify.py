# -*- coding: utf-8 -*-
"""Deterministic classification: category, content tags, entity extraction."""
from __future__ import annotations

from lexicon import (
    CATEGORY_RULES_COMPILED,
    ENTITY_DEFS,
    ENTITY_INDEX,
    ENTITY_PRIMARY,
    SOURCE_HINT_WEIGHT,
    TAG_RULES_COMPILED,
)

ENTITY_KIND = {c: k for c, k, _ in ENTITY_DEFS}
# some canonicals appear twice; keep first kind
for _c, _k, _a in ENTITY_DEFS:
    ENTITY_KIND.setdefault(_c, _k)


def category_scores(text: str, hint: str = "other") -> dict[str, float]:
    scores: dict[str, float] = {}
    for cat, rules in CATEGORY_RULES_COMPILED.items():
        s = 0.0
        for weight, compiled in rules:
            hits = 0
            for _term, rx in compiled:
                if rx.search(text):
                    hits += 1
                    if hits >= 2:
                        break
            s += weight * hits
        scores[cat] = round(s, 2)
    for cat, add in SOURCE_HINT_WEIGHT.get(hint, {}).items():
        scores[cat] = round(scores.get(cat, 0.0) + add, 2)
    return scores


def classify(text: str, hint: str = "other") -> tuple[str, dict[str, float]]:
    scores = category_scores(text, hint)
    if not scores:
        return "other", scores
    # unambiguous IP boost (e.g. "Jujutsu Kaisen" always points at anime)
    for ent in extract_entities(text, 6):
        pc = ENTITY_PRIMARY.get(ent)
        if pc:
            scores[pc] = round(scores.get(pc, 0.0) + 2.0, 2)
    hint_cats = SOURCE_HINT_WEIGHT.get(hint, {})
    hint_cat = max(hint_cats, key=lambda c: hint_cats[c]) if hint_cats else None
    order = sorted(scores.items(), key=lambda kv: (-kv[1], 0 if kv[0] == hint_cat else 1, kv[0]))
    top, top_score = order[0]
    # 1) not enough evidence: fall back to the source's own beat (site section hint)
    if top_score < 2.4:
        if hint_cat and scores.get(hint_cat, 0.0) >= 1.5:
            return hint_cat, scores
        return "other", scores
    # 2) ties are already resolved in favour of the hint via the sort key above;
    #    content signals that beat the hint (even narrowly) win.
    return top, scores


def detect_tags(text: str, limit: int = 6) -> list[str]:
    found: list[tuple[str, int]] = []
    for idx, (tag, compiled) in enumerate(TAG_RULES_COMPILED.items()):
        hits = 0
        for _term, rx in compiled:
            if rx.search(text):
                hits += 1
                if hits >= 2:
                    break
        if hits:
            found.append((tag, idx))
    found.sort(key=lambda x: x[1])
    return [t for t, _ in found[:limit]]


def extract_entities(text: str, limit: int = 8) -> list[str]:
    seen: dict[str, int] = {}
    for canon, _kind, rx in ENTITY_INDEX:
        m = rx.search(text)
        if m:
            pos = m.start()
            if canon not in seen or pos < seen[canon]:
                seen[canon] = pos
    ordered = sorted(seen.items(), key=lambda kv: kv[1])
    return [c for c, _ in ordered[:limit]]


def importance(tags: list[str], entities: list[str], source_kind: str, category: str) -> float:
    score = 1.0
    score += 0.35 * min(len(tags), 5)
    score += 0.45 * min(len(entities), 6)
    if source_kind == "official":
        score += 0.6
    elif source_kind in ("industry", "database"):
        score += 0.25
    high_value = {"official", "pv", "date", "sales", "business", "award", "adapt", "sequel", "delay"}
    score += 0.3 * len(set(tags) & high_value)
    if category == "other":
        score -= 0.4
    return round(score, 2)
