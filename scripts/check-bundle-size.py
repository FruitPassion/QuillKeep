#!/usr/bin/env python3
"""Fails when the files every page downloads grow past their budget (gzipped bytes).

Run after `npm run build` (from `app/`): the entry files are `app-*.js` and `app-*.css`. Leaflet,
PhotoSwipe and the editor are separate chunks, loaded only by the pages that need them: they do not
count here, which is the point of the budget.
"""

import gzip
import sys
from pathlib import Path

BUDGET = {"app-*.js": 10_000, "app-*.css": 60_000}
ASSETS = Path(__file__).resolve().parent.parent / "app" / "public" / "static" / "assets"

failed = False
for pattern, limit in BUDGET.items():
    files = sorted(ASSETS.glob(pattern))
    if not files:
        print(f"no file matches {pattern} in {ASSETS}: has the front-end been built?")
        sys.exit(2)
    for file in files:
        size = len(gzip.compress(file.read_bytes(), 9))
        verdict = "ok" if size <= limit else "TOO BIG"
        failed |= size > limit
        print(f"{verdict:8} {file.name}: {size:,} bytes gzipped (budget {limit:,})")
sys.exit(1 if failed else 0)
