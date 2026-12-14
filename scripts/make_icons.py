"""
make_icons.py — builds the app icons for the player site and the DM page.

Each icon is one of the dragon drawings in SVGs/, coloured and placed on a
dark tile, then rendered to PNG with headless Chrome (or Edge), so
no image libraries are needed.

    python scripts/make_icons.py            # write every icon
    python scripts/make_icons.py --preview  # write icon-preview.png only, to compare the dragons

Output:
    players/icons/  icon-192.png, icon-512.png, maskable-192.png, maskable-512.png,
                    apple-touch-icon.png (180), favicon-32.png, icon.svg
    icons/          the same set for the DM page
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SVG_DIR = ROOT / "SVGs"

# Which dragon each app uses, and its colours (taken from each page's CSS).
APPS = {
    "players": {
        "out": ROOT / "players" / "icons",
        "dragon": "dragon-mode-standard.svg",
        "bg_inner": "#2a2418", "bg_outer": "#0f0e0b",
        "fg_light": "#e8c96a", "fg_dark": "#8b6914", "ring": "#c9a84c",
    },
    "dm": {
        "out": ROOT / "icons",
        "dragon": "dragon-with-wings.svg",
        "bg_inner": "#2a1616", "bg_outer": "#121212",
        "fg_light": "#e05252", "fg_dark": "#8b1a1a", "ring": "#c53131",
    },
}

PALETTES = {k: {kk: vv for kk, vv in v.items() if kk not in ("out", "dragon")} for k, v in APPS.items()}


def read_dragon(name):
    """Return (viewBox numbers, inner path markup) for an SVG in SVGs/."""
    text = (SVG_DIR / name).read_text(encoding="utf-8")
    vb = [float(x) for x in re.search(r'viewBox="([^"]+)"', text).group(1).replace(",", " ").split()]
    paths = "".join(re.findall(r"<path\b[^>]*/>", text, flags=re.S))
    paths = re.sub(r'\s(fill|stroke)="[^"]*"', "", paths)
    return vb, paths


def icon_svg(dragon, pal, size, art_frac, ring=True, uid="a"):
    """A square icon: radial dark tile, optional thin ring, centred dragon.

    art_frac is how much of the tile width the dragon may fill. Maskable icons
    keep everything inside the central 80% circle that Android may crop to.
    """
    (vx, vy, vw, vh), paths = read_dragon(dragon)
    box = size * art_frac
    scale = box / max(vw, vh)
    w, h = vw * scale, vh * scale
    tx, ty = (size - w) / 2 - vx * scale, (size - h) / 2 - vy * scale
    ring_svg = ""
    if ring:
        r = size * 0.43
        ring_svg = (f'<circle cx="{size/2}" cy="{size/2}" r="{r}" fill="none" '
                    f'stroke="{pal["ring"]}" stroke-opacity="0.55" stroke-width="{size*0.012}"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {size} {size}">
  <defs>
    <radialGradient id="bg{uid}" cx="50%" cy="42%" r="70%">
      <stop offset="0" stop-color="{pal["bg_inner"]}"/><stop offset="1" stop-color="{pal["bg_outer"]}"/>
    </radialGradient>
    <linearGradient id="fg{uid}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{pal["fg_light"]}"/><stop offset="1" stop-color="{pal["fg_dark"]}"/>
    </linearGradient>
  </defs>
  <rect width="{size}" height="{size}" fill="url(#bg{uid})"/>
  {ring_svg}
  <g transform="translate({tx:.2f} {ty:.2f}) scale({scale:.5f})" fill="url(#fg{uid})">{paths}</g>
</svg>'''


def find_browser():
    for p in [
        os.environ.get("ICON_BROWSER", ""),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("msedge") or "", shutil.which("google-chrome") or "", shutil.which("chromium") or "",
    ]:
        if p and Path(p).exists():
            return p
    sys.exit("Couldn't find Chrome or Edge to render the icons. Set ICON_BROWSER to its path.")


def render(svg_markup, width, height, out_png, browser, tmp):
    html = Path(tmp) / "render.html"
    html.write_text(
        '<!DOCTYPE html><html><head><style>html,body{margin:0;padding:0;overflow:hidden;background:transparent}'
        'svg{display:block}</style></head><body>' + svg_markup + "</body></html>",
        encoding="utf-8")
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
        f"--user-data-dir={Path(tmp) / 'profile'}", "--force-device-scale-factor=1",
        "--default-background-color=00000000", f"--window-size={width},{height}",
        f"--screenshot={out_png}", html.as_uri(),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
    if not out_png.exists():
        sys.exit(f"Rendering failed for {out_png}")


def preview(browser, tmp, out):
    """One sheet: each dragon as the player (gold) and DM (red) icon, plus how the
    player icon looks when cropped to a circle (Android) and a rounded square (iPhone)."""
    dragons = sorted(p.name for p in SVG_DIR.glob("*.svg"))
    cell = 220
    parts = ['<div style="font:15px Georgia;color:#d4c4a0;background:#0b0a08;padding:16px;width:%dpx">' % (cell * 4 + 40)]
    for d in dragons:
        parts.append(f'<div style="margin:10px 0 6px">{d}</div><div style="display:flex;gap:14px;align-items:center">')
        for i, (pal, clip) in enumerate([("players", "18%"), ("players", "50%"), ("dm", "18%"), ("dm", "50%")]):
            svg = icon_svg(d, PALETTES[pal], 192, 0.62, uid=f"{d[:6]}{i}")
            parts.append(f'<div style="width:192px;height:192px;border-radius:{clip};overflow:hidden">{svg}</div>')
        parts.append("</div>")
    parts.append('<div style="margin-top:10px;font-size:13px;color:#7a6a50">Gold = player site, red = DM page. '
                 'Rounded square = iPhone, circle = Android.</div></div>')
    render("".join(parts), cell * 4 + 72, 3 * 236 + 90, out, browser, tmp)


def build(browser, tmp):
    for app, cfg in APPS.items():
        pal, out = PALETTES[app], cfg["out"]
        out.mkdir(parents=True, exist_ok=True)
        jobs = [
            ("icon-192.png", 192, 0.62, True),
            ("icon-512.png", 512, 0.62, True),
            ("maskable-192.png", 192, 0.50, False),   # inside Android's 80% safe circle
            ("maskable-512.png", 512, 0.50, False),
            ("apple-touch-icon.png", 180, 0.62, True),
            ("favicon-32.png", 32, 0.86, False),
        ]
        for name, size, frac, ring in jobs:
            render(icon_svg(cfg["dragon"], pal, size, frac, ring), size, size, out / name, browser, tmp)
            print("  wrote", (out / name).relative_to(ROOT))
        (out / "icon.svg").write_text(icon_svg(cfg["dragon"], pal, 512, 0.62, True), encoding="utf-8")
        print("  wrote", (out / "icon.svg").relative_to(ROOT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", metavar="PNG", nargs="?", const=str(ROOT / "icon-preview.png"),
                    help="only write a comparison sheet of all dragons")
    args = ap.parse_args()
    browser = find_browser()
    with tempfile.TemporaryDirectory() as tmp:
        if args.preview:
            preview(browser, tmp, args.preview)
            print("wrote", args.preview)
        else:
            build(browser, tmp)


if __name__ == "__main__":
    main()
