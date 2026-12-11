#!/usr/bin/env python3
"""Render the GrokLink architecture diagram.

Reads the version string from the repo VERSION file, stamps it into
assets/diagram/groklink-diagram.html, and writes two JPEGs:

  assets/groklink-architecture.jpg
  assets/groklink-infographic.jpg

assets/groklink-architecture-v2.1.1.jpg is left untouched.

Requires Pillow and Playwright with its Chromium browser. Run from anywhere:

  py -3 assets/diagram/render.py
"""

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(__file__).resolve().with_name("groklink-diagram.html")
VERSION_FILE = ROOT / "VERSION"
OUT_ARCHITECTURE = ROOT / "assets" / "groklink-architecture.jpg"
OUT_INFOGRAPHIC = ROOT / "assets" / "groklink-infographic.jpg"
CANVAS = (1280, 720)
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


def read_version() -> str:
    text = VERSION_FILE.read_text(encoding="utf-8").strip()
    if not VERSION_RE.match(text):
        raise SystemExit(f"VERSION must look like 2.1.4, got {text!r}")
    return text


def render_png(html_path: Path, png_path: Path) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit(
            "Rendering needs the playwright package and its Chromium browser."
        ) from exc
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(
            viewport={"width": CANVAS[0], "height": CANVAS[1]},
            device_scale_factor=1,
        )
        page.goto(html_path.as_uri(), wait_until="load")
        page.evaluate("() => document.fonts.ready")
        page.screenshot(path=str(png_path), type="png", full_page=False)
        browser.close()
    if not png_path.is_file() or png_path.stat().st_size < 1000:
        raise SystemExit("Browser did not write a screenshot.")


def to_canvas(png_path: Path) -> Image.Image:
    im = Image.open(png_path).convert("RGB")
    if im.size == CANVAS:
        return im
    sx = im.width / CANVAS[0]
    sy = im.height / CANVAS[1]
    if abs(sx - sy) < 0.02 and abs(sx - round(sx)) < 0.02 and round(sx) >= 2:
        return im.resize(CANVAS, Image.Resampling.LANCZOS)
    # Headless sometimes adds a few pixels of window chrome. Crop the page.
    if im.width >= CANVAS[0] and im.height >= CANVAS[1]:
        return im.crop((0, 0, CANVAS[0], CANVAS[1]))
    fitted = im.resize(CANVAS, Image.Resampling.LANCZOS)
    return fitted


def save_jpeg(im: Image.Image, path: Path) -> None:
    # Drop any embedded profile or comment. Pixels only.
    clean = Image.new("RGB", im.size)
    clean.paste(im)
    clean.save(path, "JPEG", quality=92, optimize=True, subsampling=1)


def assert_painted(im: Image.Image) -> None:
    stat = ImageStat.Stat(im)
    if max(stat.stddev) < 12:
        raise SystemExit("Rendered diagram looks blank.")
    if im.size != CANVAS:
        raise SystemExit(f"Expected {CANVAS}, got {im.size}")


def main() -> int:
    version = read_version()
    template = TEMPLATE.read_text(encoding="utf-8")
    if "{{VERSION}}" not in template:
        raise SystemExit("Template is missing the {{VERSION}} token.")
    stamped = template.replace("{{VERSION}}", version)
    if "PCI" in stamped or "v2.1.1" in stamped:
        raise SystemExit("Template still contains a retired label or version.")
    with tempfile.TemporaryDirectory(prefix="groklink-diagram-") as tmp:
        tmp_path = Path(tmp)
        html_path = tmp_path / "diagram.html"
        png_path = tmp_path / "diagram.png"
        html_path.write_text(stamped, encoding="utf-8", newline="\n")
        render_png(html_path, png_path)
        image = to_canvas(png_path)
    assert_painted(image)
    save_jpeg(image, OUT_ARCHITECTURE)
    save_jpeg(image, OUT_INFOGRAPHIC)
    print(f"version {version}")
    print(f"wrote {OUT_ARCHITECTURE.name} and {OUT_INFOGRAPHIC.name} {CANVAS[0]}x{CANVAS[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
