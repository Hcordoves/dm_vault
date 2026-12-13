"""
build_data.py — DM Vault data builder
Fetches all standard content from the open5e API and writes compact JSON
files to this repo's data/ folder (the one the site reads) for GitHub Pages hosting.

Also copies your campaign content (NPCs, locations) from the dm_site cache
folder to data/.

Run from anywhere:
    python scripts/build_data.py --cache "<path to dm_site>\\cache"

The cache folder can also be set with the DM_SITE_CACHE environment variable.
Without either, it looks for a "cache" folder next to this repo's folder.
"""

import argparse
import json
import os
import shutil
import sys
import time
import urllib.request
from pathlib import Path

OPEN5E = "https://api.open5e.com/v1"
OUT    = Path(__file__).parent.parent / "data"
DEFAULT_CACHE = Path(os.environ.get("DM_SITE_CACHE") or Path(__file__).parent.parent.parent / "cache")
CACHE  = DEFAULT_CACHE  # replaced by --cache in main()

# How many items to fetch per page
PAGE_SIZE = 5000

# ── open5e endpoints → output filename ────────────────────────────
ENDPOINTS = {
    "monsters":    "monsters",
    "spells":      "spells",
    "magicitems":  "magic_items",
    "weapons":     "items",
    "races":       "races",
    "classes":     "classes",
    "backgrounds": "backgrounds",
    "feats":       "feats",
}

def fetch_all(endpoint: str) -> list:
    results = []
    url = f"{OPEN5E}/{endpoint}/?limit={PAGE_SIZE}&format=json"
    while url:
        print(f"  fetching {url[:80]}...", end=" ", flush=True)
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                data = json.loads(resp.read())
        except Exception as e:
            print(f"ERROR: {e}")
            break
        page = data.get("results", data) if isinstance(data, dict) else data
        results.extend(page)
        url = data.get("next") if isinstance(data, dict) else None
        print(f"{len(page)} items")
        if url:
            time.sleep(0.25)   # be polite to the API
    return results


def main():
    global CACHE
    parser = argparse.ArgumentParser(description="Build the DM Vault data files in data/.")
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE,
                        help="dm_site cache folder with npcs.json and locations.json "
                             "(default: DM_SITE_CACHE, or a 'cache' folder next to this repo)")
    CACHE = parser.parse_args().cache

    OUT.mkdir(parents=True, exist_ok=True)
    print(f"Output folder: {OUT}")
    print(f"Cache folder:  {CACHE}\n")

    # ── open5e sections ────────────────────────────────────────────
    for endpoint, filename in ENDPOINTS.items():
        print(f"[{filename}] Fetching from open5e/{endpoint}...")
        items = fetch_all(endpoint)
        if not items:
            print(f"  WARNING: no data returned for {endpoint}")
            continue
        out_path = OUT / f"{filename}.json"
        out_path.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        print(f"  → {out_path.name}: {len(items)} items ({out_path.stat().st_size // 1024} KB)\n")

    # ── campaign content from cache ────────────────────────────────
    print("[campaign] Copying NPCs and locations from cache...")
    for name in ("npcs", "locations"):
        src = CACHE / f"{name}.json"
        dst = OUT / f"{name}.json"
        if src.exists():
            shutil.copy2(src, dst)
            data = json.loads(dst.read_text(encoding="utf-8"))
            print(f"  → {name}.json: {len(data)} entries")
        else:
            print(f"  WARNING: {src} not found — skipping (use --cache to point at the dm_site cache folder)")

    print("\nDone! Commit data/ to GitHub to publish the data.")


if __name__ == "__main__":
    main()
