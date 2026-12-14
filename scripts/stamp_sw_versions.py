"""
stamp_sw_versions.py — gives each app's service worker a new VERSION whenever
the files that app serves change, so phones replace their saved copy.

Runs automatically before every commit (see .githooks/pre-commit; enable once per
clone with:  git config core.hooksPath .githooks). You can also run it by hand:

    python scripts/stamp_sw_versions.py          # stamp from the staged files, git add the workers
    python scripts/stamp_sw_versions.py --check  # just print the versions

The version is a short hash of the staged contents of the app's files (plus the
worker's own code), so commits that don't touch an app leave its version alone.
"""

import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

APPS = [
    {   # Player app: everything in players/, its data, and the world map image.
        "sw": "players/sw.js",
        "paths": ["players", "data/players", "data/locations.json", "Map of Faerun.jpeg"],
    },
    {   # DM app: the page, its icons and manifest. Data files are cached as used and
        # always fetched fresh when online, so they don't need a new version.
        "sw": "sw.js",
        "paths": ["index.html", "manifest.webmanifest", "icons", "SVGs"],
    },
]

VERSION_RE = re.compile(r'^const VERSION = "[^"]*";', re.M)


def git(*args, binary=False):
    out = subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout
    return out if binary else out.decode("utf-8")


def staged_sw(sw):
    """The worker's staged text, or the working copy if it isn't staged yet."""
    try:
        return git("show", f":{sw}")
    except subprocess.CalledProcessError:
        return (ROOT / sw).read_text(encoding="utf-8")


def version_for(app):
    h = hashlib.sha1()
    listing = git("ls-files", "-s", "-z", "--", *app["paths"]).split("\0")
    for line in sorted(l for l in listing if l):
        meta, path = line.split("\t", 1)
        if path == app["sw"]:
            continue
        h.update(f"{meta.split()[1]} {path}\n".encode("utf-8"))   # blob hash + path
    h.update(VERSION_RE.sub("", staged_sw(app["sw"])).encode("utf-8"))
    return h.hexdigest()[:12]


def main():
    check = "--check" in sys.argv
    for app in APPS:
        sw = ROOT / app["sw"]
        version = version_for(app)
        text = sw.read_text(encoding="utf-8")
        if not VERSION_RE.search(text):
            sys.exit(f"{app['sw']}: no 'const VERSION = \"...\";' line found")
        new = VERSION_RE.sub(f'const VERSION = "{version}";', text, count=1)
        print(f"{app['sw']}: {version}")
        if check or new == text:
            continue
        sw.write_text(new, encoding="utf-8", newline="\n")
        git("add", "--", app["sw"])


if __name__ == "__main__":
    main()
