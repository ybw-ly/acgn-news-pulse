# -*- coding: utf-8 -*-
"""Fetch the configured resource adapters (sample mode capped by max_items) into SQLite."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "server"))

from db import init_db  # noqa: E402
from resources import service  # noqa: E402


def main() -> int:
    init_db()
    res = service.refresh_resources(reason="cli")
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
