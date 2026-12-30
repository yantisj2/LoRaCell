#!/usr/bin/env python3
# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Render the static social image with the site's own font and mark."""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT.parent / "public" / "assets" / "loracell-1g-radio-valley.png"


def render():
    with sync_playwright() as api:
        browser = api.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 630},
                                device_scale_factor=1, offline=True)
        page.goto((ROOT / "card.html").as_uri())
        page.evaluate("document.fonts.ready")
        if not page.evaluate("""() => document.images[0].naturalWidth > 0 &&
            [...document.fonts].some(f => f.family.includes('Schibsted') && f.status === 'loaded')
        """):
            raise RuntimeError("The local wordmark or Schibsted Grotesk did not load")
        page.screenshot(path=OUTPUT, animations="disabled")
        browser.close()


if __name__ == "__main__":
    render()
