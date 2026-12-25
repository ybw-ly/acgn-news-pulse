# -*- coding: utf-8 -*-
"""Adapter registry: source id -> resources.adapters.<id>.fetch(cfg)."""
from __future__ import annotations

from importlib import import_module
from typing import Any

_BUILTIN = {"dmhy": "dmhy", "mikan": "mikan", "acgrip": "acgrip", "nyaa": "nyaa", "acgnx": "acgnx", "kisssub": "kisssub"}


def fetch_source(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    sid = str(cfg.get("id") or "")
    mod_name = _BUILTIN.get(sid, sid)
    if not mod_name:
        raise KeyError("missing source id")
    mod = import_module(f"resources.adapters.{mod_name}")
    return mod.fetch(cfg)
