"""Contact sheet: python scripts/contact_sheet.py <images_dir> <out.png> [n=9] [tile=256]"""
import sys
from pathlib import Path

from PIL import Image

src, out = Path(sys.argv[1]), Path(sys.argv[2])
n = int(sys.argv[3]) if len(sys.argv) > 3 else 9
tile = int(sys.argv[4]) if len(sys.argv) > 4 else 256
ps = sorted([*src.glob("*.png"), *src.glob("*.jpg")], key=lambda p: (int(p.stem.rsplit("-", 1)[-1].split("_")[0]) if p.stem.rsplit("-", 1)[-1].split("_")[0].isdigit() else 0, p.stem))[:n]
cols = 3 if n <= 9 else 4
rows = (len(ps) + cols - 1) // cols
sheet = Image.new("RGB", (cols * tile, rows * tile), "white")
for i, p in enumerate(ps):
    im = Image.open(p).convert("RGB")
    im.thumbnail((tile, tile))
    sheet.paste(im, ((i % cols) * tile, (i // cols) * tile))
sheet.save(out)
print(out, len(ps))
