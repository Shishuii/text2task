"""Capture the dashboard screenshots used on slide 3 (run by hand while the Streamlit app is up).
Writes deck/assets/ui_inspect.png (image and its questions) and ui_receipt.png (verification receipt).
Usage: ~/anaconda3/envs/py11/bin/python deck/diagrams/capture_ui.py [port]
The crop boxes are fixed for the charts project, Inspect stage, bar chart, medium, photo, image 1."""
import sys
from io import BytesIO
from pathlib import Path
from PIL import Image
from playwright.sync_api import sync_playwright

port = sys.argv[1] if len(sys.argv) > 1 else "8601"
out = Path(__file__).resolve().parent.parent / "assets"
with sync_playwright() as p:
    b = p.firefox.launch()                       # own browser instance; the app itself is not touched
    pg = b.new_page(viewport={"width": 1920, "height": 2700}, device_scale_factor=2)
    pg.goto(f"http://localhost:{port}/?page=Projects&project=charts&stage=Inspect", wait_until="networkidle")
    pg.wait_for_timeout(9000)
    im = Image.open(BytesIO(pg.screenshot())).convert("RGB")
    b.close()
im.crop((1122, 888, 3318, 1790)).save(out / "ui_inspect.png")     # photo + first questions with answers
im.crop((1164, 2400, 1934, 3250)).save(out / "ui_receipt.png")    # receipt header + first checks
print("wrote", out / "ui_inspect.png", out / "ui_receipt.png")
