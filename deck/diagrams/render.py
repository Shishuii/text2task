"""Screenshot deck/diagrams/*.html to deck/assets/diagram_<name>.png at 2x (run by deck/rebuild.sh).
Needs Playwright with Firefox: ~/anaconda3/envs/py11/bin/python deck/diagrams/render.py"""
from pathlib import Path
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
out = here.parent / "assets"
with sync_playwright() as p:
    b = p.firefox.launch()
    pg = b.new_page(viewport={"width": 1300, "height": 700}, device_scale_factor=2)
    for name in ("architecture", "flow", "ui"):
        pg.goto((here / f"{name}.html").as_uri()); pg.wait_for_timeout(300)
        pg.locator("#canvas").screenshot(path=str(out / f"diagram_{name}.png"))
        print("wrote", out / f"diagram_{name}.png")
    b.close()
