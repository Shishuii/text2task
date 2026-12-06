"""CPU step: put exact chart renders onto photographed blank pages.

For each usable scene (four magenta markers found, page blank and unoccluded) the page quad gives a
homography; the chart is warped onto it and multiplied by the scene's own page shading (the blank
page IS the light falling on the page: albedo x illumination), then blurred, noised and
JPEG-compressed to the scene's look. Output is candidates.jsonl in the format assemble.py gates.

    python -m vtf.photoreal.composite --scenes /data/photoreal/scenes \
        --src /data/library/chart_bar/l0 ... --per-scene-chart 3 --out-root /data/photoreal
"""
from __future__ import annotations

import argparse
import json
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from vtf.photoreal.scenes import MARK, PAGE, marker_centres


def find_page(scene: np.ndarray) -> tuple[np.ndarray | None, dict]:
    """Corner quad of the blank page from its four magenta markers (TL, TR, BR, BL)."""
    a = scene.astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    m = ((r - g > 60) & (b - g > 60) & (np.abs(r - b) < 110)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, cen = cv2.connectedComponentsWithStats(m, connectivity=8)
    blobs = sorted(range(1, n), key=lambda i: -st[i, cv2.CC_STAT_AREA])[:4]
    if len(blobs) < 4 or st[blobs[3], cv2.CC_STAT_AREA] < 30:
        return None, {"reason": "markers", "found": len(blobs)}
    pts = cen[blobs].astype(np.float32)
    c = pts.mean(0)
    ang = np.arctan2(pts[:, 1] - c[1], pts[:, 0] - c[0])
    pts = pts[np.argsort(ang)]                    # clockwise from the top-left in image coords
    pts = np.roll(pts, -int(np.argmin(pts.sum(1))), axis=0)   # TL first
    if cv2.contourArea(pts) < 0.08 * scene.shape[0] * scene.shape[1] or not \
            cv2.isContourConvex(pts.reshape(-1, 1, 2)):
        return None, {"reason": "quad"}
    areas = sorted(int(st[i, cv2.CC_STAT_AREA]) for i in blobs)
    if areas[0] < 0.25 * areas[-1]:
        return None, {"reason": "marker sizes"}
    return pts, {"markers": areas, "mask": (lab > 0)}


def page_homography(pts: np.ndarray) -> np.ndarray:
    return cv2.getPerspectiveTransform(marker_centres(PAGE), pts)


def page_shading(scene: np.ndarray, H: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    """Illumination on the page (scene with markers inpainted) and the page mask; rejects pages
    with things on them (local texture well above the page's own noise)."""
    h, w = scene.shape[:2]
    mask = cv2.warpPerspective(np.full(PAGE[::-1], 255, np.uint8), H, (w, h)) > 127
    marks = np.zeros(PAGE[::-1], np.uint8)
    for x, y in marker_centres(PAGE):
        marks[int(y - MARK):int(y + MARK), int(x - MARK):int(x + MARK)] = 255
    a = scene.astype(np.int16)                      # magenta actually in the photo (any size)
    seen = ((a[..., 0] - a[..., 1] > 25) & (a[..., 2] - a[..., 1] > 25)).astype(np.uint8)
    zone = cv2.dilate(((cv2.warpPerspective(marks, H, (w, h)) > 0) | (seen > 0)).astype(np.uint8),
                      np.ones((21, 21), np.uint8)) > 0
    # fill the marker zones from the surrounding page light (normalised convolution): no tint left
    valid = (~zone & mask).astype(np.float32)
    f = scene.astype(np.float32)
    num = cv2.GaussianBlur(f * valid[..., None], (0, 0), 14)
    den = cv2.GaussianBlur(valid, (0, 0), 14)[..., None]
    clean = f.copy()
    clean[zone] = (num / np.maximum(den, 1e-3))[zone]
    clean = np.clip(clean, 0, 255).astype(np.uint8)
    # outside the page the model sometimes drew the markers larger: fill them from their surroundings
    vo = (~zone).astype(np.float32)
    bg = cv2.GaussianBlur(f * vo[..., None], (0, 0), 6) / np.maximum(cv2.GaussianBlur(vo, (0, 0), 6), 1e-3)[..., None]
    outside = f.copy()
    outside[zone] = bg[zone]
    clean_bg = np.clip(outside, 0, 255).astype(np.uint8)
    g = cv2.cvtColor(clean, cv2.COLOR_RGB2GRAY).astype(np.float32)
    inner = cv2.erode(mask.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    k = (5, 5)
    mu = cv2.boxFilter(g, -1, k)
    sd = np.sqrt(np.maximum(cv2.boxFilter(g * g, -1, k) - mu * mu, 0))
    noise = float(np.median(sd[inner])) if inner.any() else 99.0
    busy = float(((sd > max(4 * noise, 6.0)) & inner).mean() / max(inner.mean(), 1e-6))
    bright = float(np.percentile(g[inner], 50)) if inner.any() else 0.0
    return clean, mask, {"busy_frac": busy, "page_median": bright, "noise_sd": noise,
                         "background": clean_bg}


def composite(scene: np.ndarray, chart: Image.Image, H: np.ndarray, clean: np.ndarray,
              mask: np.ndarray, rng: random.Random, background: np.ndarray | None = None) -> np.ndarray:
    h, w = scene.shape[:2]
    c = np.asarray(chart.convert("RGB").resize(PAGE, Image.LANCZOS)).astype(np.float32) / 255.0
    cw = cv2.warpPerspective(c, H, (w, h), flags=cv2.INTER_AREA if np.linalg.det(H[:2, :2]) < 1
                             else cv2.INTER_LINEAR)
    soft = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 0.7)[..., None]
    shade = clean.astype(np.float32)
    base = (scene if background is None else background).astype(np.float32)
    out = base * (1 - soft) + shade * cw * soft
    out = cv2.GaussianBlur(out, (0, 0), rng.uniform(0.3, 0.8))
    out = out + np.random.default_rng(rng.randrange(2 ** 31)).normal(0, rng.uniform(1.0, 3.0), out.shape)
    ok, enc = cv2.imencode(".jpg", np.clip(out, 0, 255).astype(np.uint8)[..., ::-1],
                           [cv2.IMWRITE_JPEG_QUALITY, rng.randint(78, 93)])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)[..., ::-1]


def analyse_scene(path: str) -> dict:
    scene = np.asarray(Image.open(path).convert("RGB"))
    pts, info = find_page(scene)
    if pts is None:
        return {"scene": path, "ok": False, **info}
    H = page_homography(pts)
    _, _, sh = page_shading(scene, H)
    w_page = float(np.linalg.norm(pts[1] - pts[0]))
    ok = sh["busy_frac"] < 0.01 and sh["page_median"] > 60 and w_page > 600
    reason = None if ok else ("busy page" if sh["busy_frac"] >= 0.01 else
                              "dark page" if sh["page_median"] <= 60 else "page too small")
    return {"scene": path, "ok": ok, "reason": reason, "H": H.tolist(), "page_width_px": w_page,
            **{k: v for k, v in sh.items() if k != "background"}}


def _make(job: dict) -> dict:
    scene = np.asarray(Image.open(job["scene"]).convert("RGB"))
    H = np.asarray(job["H"], np.float64)
    clean, mask, info = page_shading(scene, H)
    rng = random.Random(job["seed"])
    out = composite(scene, Image.open(job["chart"]), H, clean, mask, rng, info["background"])
    Image.fromarray(out).save(job["dest"], quality=95)
    return job


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenes", default="/data/photoreal/scenes")
    ap.add_argument("--src", nargs="+", required=True)
    ap.add_argument("--out-root", default="/data/photoreal")
    ap.add_argument("--per-chart", type=int, default=2, help="photo variants per chart")
    ap.add_argument("--workers", type=int, default=12)
    a = ap.parse_args()
    sdir = Path(a.scenes)
    meta = {json.loads(l)["scene"]: json.loads(l) for l in open(sdir / "scenes.jsonl")}
    paths = sorted(str(p) for p in (sdir / "raw").glob("scene_*.jpg"))
    with ProcessPoolExecutor(a.workers) as ex:
        info = list(ex.map(analyse_scene, paths, chunksize=4))
    good = [x for x in info if x["ok"]]
    (sdir / "scene_report.json").write_text(json.dumps(
        {"scenes": len(info), "usable": len(good),
         "rejected": {r: sum(1 for x in info if not x["ok"] and (x.get("reason") or "") == r)
                      for r in {x.get("reason") or "" for x in info if not x["ok"]}},
         "items": [{k: v for k, v in x.items() if k not in ("H", "background")} for x in info]},
        indent=1, default=float))
    print(f"scenes usable {len(good)}/{len(info)}", flush=True)
    for src in map(Path, a.src):
        out = Path(a.out_root) / (src.parent.name + "_composite") / src.name
        (out / "raw").mkdir(parents=True, exist_ok=True)
        imgs = []
        for line in open(src / "tasks.jsonl"):
            im = json.loads(line)["image"]
            if im not in imgs:
                imgs.append(im)
        jobs = []
        for img in imgs:
            stem = Path(img).stem
            rng = random.Random(f"{src}|{stem}")
            for k, sc in enumerate(rng.sample(good, min(a.per_chart, len(good)))):
                name = f"{stem}_v{k}.jpg"
                v = meta.get(Path(sc["scene"]).name, {})
                jobs.append({"scene": sc["scene"], "H": sc["H"], "chart": str(src / img),
                             "dest": str(out / "raw" / name), "seed": rng.randrange(2 ** 31),
                             "cand": {"source": str(src), "scene_image": img, "variant": k,
                                      "raw": f"raw/{name}", "scene_file": Path(sc["scene"]).name,
                                      **{x: v.get(x) for x in ("medium", "light", "camera", "look",
                                                               "extra", "prompt", "ref", "model",
                                                               "mode", "steps")},
                                      "seed": v.get("seed"), "method": "blank-page composite"}})
        with ProcessPoolExecutor(a.workers) as ex, open(out / "candidates.jsonl", "w") as f:
            for j in ex.map(_make, jobs, chunksize=4):
                f.write(json.dumps(j["cand"]) + "\n")
        print(f"{out}: {len(jobs)} composites", flush=True)


if __name__ == "__main__":
    main()
