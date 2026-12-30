# LoRaCell social image

The [card](card.html) contains the editable vector scene. It uses the
[site stylesheet](../public/style.css), local Schibsted Grotesk font and
[LoRaCell mark](../public/assets/loracell.svg). The four pages share one
[1200 × 630 PNG](../public/assets/loracell-1g-radio-valley.png).
The image is static. The host needs no browser or rendering service.

From the repository root, in a Python virtual environment, run

```sh
python -m pip install -r requirements-site.txt
python -m playwright install chromium
python sites/loracell/social/render.py
```

After setup the renderer works offline. Check the full image and its
centered 630 × 630 crop. Keep the lettering and both towers between
x = 285 and x = 915 so a square preview preserves them. Check the wide
preview at 320 pixels before publishing. Rasterization may vary by platform.

If the artwork changes, give the PNG a new filename and update both image
URLs and their descriptions in each page so cached previews stay distinct.
