"""Download openly licensed real photos (charts on paper, screens, slides, boards) from Openverse
(api.openverse.org, anonymous use) to use as realism references for the photoreal chart variants.
Saves JPEGs (long side <= 1280 px) and credits.json (title, creator, licence, source page) for
attribution. Only CC0, public-domain mark, CC BY and CC BY-SA photos are kept.

    python scripts/fetch_photo_refs.py --out data/photo_refs --per-query 6
"""
from __future__ import annotations

import argparse
import io
import json
import time
from pathlib import Path

import httpx
from PIL import Image

API = "https://api.openverse.org/v1/images/"
UA = {"User-Agent": "vtf-photo-refs/0.1 (research dataset script)"}
QUERIES = [
    "chart presentation", "graph screen", "monitor graph", "laptop chart", "projector slide",
    "conference slide", "classroom projector", "meeting presentation", "whiteboard graph",
    "poster session", "stock market screen", "trading screen", "dashboard screen",
    "newspaper chart", "infographic", "desk papers", "statistics slide", "graph paper",
    "bar chart", "line graph", "smartphone chart", "printed report",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/photo_refs")
    ap.add_argument("--per-query", type=int, default=6)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cred_path = out / "credits.json"
    credits = json.loads(cred_path.read_text()) if cred_path.exists() else []
    seen = {c["id"] for c in credits if "id" in c}
    with httpx.Client(headers=UA, timeout=60, follow_redirects=True) as c:
        for q in QUERIES:
            r = c.get(API, params={"q": q, "license": "by,by-sa,cc0,pdm", "page_size": 20,
                                   "category": "photograph", "mature": "false"})
            if r.status_code != 200:
                print(q, "-> HTTP", r.status_code, flush=True)
                time.sleep(10)
                continue
            got = 0
            for x in r.json().get("results", []):
                if got >= a.per_query or x["id"] in seen:
                    continue
                if min(x.get("width") or 0, x.get("height") or 0) < 600:
                    continue
                try:
                    img = c.get(x["url"], timeout=30)
                    im = Image.open(io.BytesIO(img.content)).convert("RGB")
                except Exception:
                    continue
                im.thumbnail((1280, 1280))
                name = f"ref_{len(credits):03d}.jpg"
                im.save(out / name, quality=92)
                seen.add(x["id"])
                credits.append({"file": name, "id": x["id"], "title": x.get("title"),
                                "creator": x.get("creator"),
                                "licence": f"{x['license']} {x.get('license_version') or ''}".strip(),
                                "licence_url": x.get("license_url"),
                                "page": x.get("foreign_landing_url"), "source": x.get("source"),
                                "query": q})
                cred_path.write_text(json.dumps(credits, indent=1))
                got += 1
            print(q, "->", got, "total", len(credits), flush=True)
            time.sleep(2)
    print("saved", len(credits), "photos to", out)


if __name__ == "__main__":
    main()
