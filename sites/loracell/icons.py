# Copyright (c) 2026 Jonathan Yantis. MIT.
"""Export the approved SVG using Python with Playwright Chromium and Pillow."""
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright


def export(public):
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 512, "height": 512}, color_scheme="light")
        page.set_content('<style>body{margin:0;background:#f7f8f4}svg{width:100%;height:100%}</style>'
                         + (public / "assets/favicon.svg").read_text())
        icon = Image.open(BytesIO(page.screenshot())).convert("RGB")
        browser.close()
    icon.save(public / "favicon.ico", sizes=[(s, s) for s in (16, 32, 48, 64)])
    for size, name in [(96, "favicon-96x96"), (180, "apple-touch-icon"),
                       (192, "icon-192"), (512, "icon-512")]:
        icon.resize((size, size), Image.Resampling.LANCZOS).save(public / (name + ".png"))


if __name__ == "__main__":
    export(Path(__file__).resolve().parent / "public")
