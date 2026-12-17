"""
Capture screen.html as the image sequence laptop_scene.py puts on the display.

  uv run --no-project --python 3.11 --with playwright --with pillow python -I capture_screen.py <out folder> [--times 2.0,3.4]

Writes screen_001.png, screen_002.png ... one per film frame from the moment the screen turns on
(screen_001 is film time POWER) to the end of the film. With --times it writes stills at those times instead.

First it makes taskbar-desktop.png from taskbar.png (a real Windows 11 taskbar screenshot, with VS Code focused
and ANVIL running): the same bar with nothing focused and ANVIL not yet running, for the desktop before the click.
"""

import argparse
import pathlib

from PIL import Image
from playwright.sync_api import sync_playwright

FPS = 30
HERE = pathlib.Path(__file__).resolve().parent

# Pixel boxes in taskbar.png (x0, y0, x1, y1), measured from the screenshot
VSCODE_TILE = (1131, 0, 1176, 45)    # focus tile behind VS Code, with its blue accent line
CHROME_DASH = (1192, 37, 1202, 42)   # a grey "running" dash
ANVIL_DASH = (1236, 37, 1247, 42)
DONOR_DX = 300                       # empty taskbar this far to the right supplies clean background grain


def make_desktop_taskbar():
    src = Image.open(HERE / "taskbar.png").convert("RGB")
    out = src.copy()
    px, opx = src.load(), out.load()

    def donor(x, y):
        return px[x + DONOR_DX, y]

    # lift the focus tile: grey tile pixels become plain bar; the coloured icon stays
    x0, y0, x1, y1 = VSCODE_TILE
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b = px[x, y]
            if max(r, g, b) - min(r, g, b) < 14 and max(r, g, b) < 80:
                opx[x, y] = donor(x, y)
    # the blue accent line goes too, and VS Code gets a grey dash like Chrome's (running, not focused)
    for y in range(35, 45):
        for x in range(x0, x1):
            opx[x, y] = donor(x, y)
    dash = src.crop(CHROME_DASH)
    out.paste(dash, (1152 - dash.width // 2, CHROME_DASH[1]))
    # ANVIL isn't running yet
    x0, y0, x1, y1 = ANVIL_DASH
    for y in range(y0, y1):
        for x in range(x0, x1):
            opx[x, y] = donor(x, y)
    out.save(HERE / "taskbar-desktop.png")


ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--times", default="")
args = ap.parse_args()

make_desktop_taskbar()

src = (HERE / "screen.html").resolve()
out = pathlib.Path(args.out).resolve()
out.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width": 1920, "height": 1200}, device_scale_factor=1)
    page.goto(src.as_uri() + "?rec")
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready")
    film = page.evaluate("FILM")
    screen = page.locator("#screen")
    if args.times:
        for t in (float(x) for x in args.times.split(",")):
            page.evaluate(f"renderAt({t})")
            screen.screenshot(path=str(out / f"still_{t:.2f}.png"))
    else:
        n = int(round((film["end"] - film["power"]) * FPS)) + 2
        for i in range(n):
            page.evaluate(f"renderAt({film['power'] + i / FPS})")
            screen.screenshot(path=str(out / f"screen_{i + 1:03d}.png"))
        print("wrote", n, "frames to", out)
    browser.close()
