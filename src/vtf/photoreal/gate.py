"""Photo gate for photoreal chart variants.

A generated photo keeps the scene's answers only if what a reader needs is still where the SPEC puts
it, measured in the photo's own frame:

1. register: SIFT matches between the clean render of the spec and the photo, homography by RANSAC;
   the photo is warped back onto the clean canvas.
2. frame: every text item (tick labels, category labels, legend names, title) is located by template
   matching; a second homography fitted to those locations is the photo's axis frame. Smooth
   distortions (paper curl, lens) move the marks and the ruler together and are tolerated.
3. text: each label must correlate with its own text better than with any one-character change or
   any other category or series name rendered in the same place, so a hallucinated digit or a
   swapped name fails.
4. marks: each bar end, line vertex, scatter point, ring and threshold dash must sit within half the
   answer tolerance (t/2, in px) of its frame-predicted place along the value axis.
5. colours: each line vertex or scatter point must be nearer in chromaticity to its own legend swatch
   than to any other (series identity survives relighting).
6. nothing added: no new blob of structure inside the plot box where the clean render is flat
   (an extra bar, point or printed value would change or leak an answer).

The clean render is a function of the spec alone, so this compares the photo with the spec. Answers
are never touched: they still come from Family.program(spec).
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from PIL import Image

from vtf.core.contract import CheckResult
from vtf.generators.linchart import core as C

MIN_INLIERS = 25
TEXT_NCC = 0.55          # label must look like itself ...
TEXT_MARGIN = 0.015      # where true and alternative text differ, the true text must correlate better.
                         # Simulated photos: correct labels >= +0.05, swapped tick labels <= -0.02.
MARK_NCC = 0.45
FRAME_RMS = 1.5          # px, text locations around the fitted frame
TEXTURE_K = 4.0          # added content: local SD this many times the photo's flat-area noise ...
TEXTURE_ABS = 6.0        # ... and at least this many grey levels
CROSS_TOL = 2.5          # px, mark error across the value axis
DIGITS = "0123456789"


def _gray(a: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(a, cv2.COLOR_RGB2GRAY).astype(np.float32) if a.ndim == 3 else a


def register(clean: np.ndarray, photo: np.ndarray) -> tuple[np.ndarray | None, dict]:
    """Homography mapping clean-canvas pixels to photo pixels."""
    sift = cv2.SIFT_create(nfeatures=8000)
    kc, dc = sift.detectAndCompute(_gray(clean).astype(np.uint8), None)
    kp, dp = sift.detectAndCompute(_gray(photo).astype(np.uint8), None)
    if dc is None or dp is None or len(kc) < 10 or len(kp) < 10:
        return None, {"inliers": 0}
    pairs = cv2.BFMatcher(cv2.NORM_L2).knnMatch(dc, dp, k=2)
    good = [m for m, n in (p for p in pairs if len(p) == 2) if m.distance < 0.75 * n.distance]
    if len(good) < MIN_INLIERS:
        return None, {"inliers": len(good)}
    src = np.float32([kc[m.queryIdx].pt for m in good])
    dst = np.float32([kp[m.trainIdx].pt for m in good])
    H, mask = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, 3.0, maxIters=10000, confidence=0.999)
    n = int(mask.sum()) if mask is not None else 0
    return (H if H is not None and n >= MIN_INLIERS else None), {"inliers": n}


def rectify(photo: np.ndarray, H: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    return cv2.warpPerspective(photo, H, size, flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                               borderMode=cv2.BORDER_REPLICATE)


def _match(W: np.ndarray, T: np.ndarray, box, search: int, sy: int | None = None,
           off: tuple[int, int] = (0, 0)):
    """Best NCC location of the clean patch inside W, searching +-search px in x and +-sy in y
    around its own place shifted by off: (ncc, dx, dy) relative to its own place. A patch that is
    uniform along one direction (a bar end, a dashed line) is searched across that direction only."""
    sx, sy = search, (search if sy is None else sy)
    x0, y0, x1, y1 = box
    tpl = T[y0:y1, x0:x1]
    if tpl.size == 0 or tpl.std() < 3:
        return None
    P = max(sx, sy) + max(abs(off[0]), abs(off[1])) + 2
    pad = cv2.copyMakeBorder(W, P, P, P, P, cv2.BORDER_REPLICATE)
    ox, oy = off
    reg = pad[y0 + P + oy - sy:y1 + P + oy + sy, x0 + P + ox - sx:x1 + P + ox + sx]
    res = cv2.matchTemplate(reg, tpl, cv2.TM_CCOEFF_NORMED)
    _, best, _, (ix, iy) = cv2.minMaxLoc(res)

    def sub(a, i, n):  # parabola through the peak and its neighbours
        if 0 < i < n - 1:
            l, c, r = a[i - 1], a[i], a[i + 1]
            d = l - 2 * c + r
            return 0.0 if abs(d) < 1e-9 else float(0.5 * (l - r) / d)
        return 0.0
    dx = ix - sx + ox + sub(res[iy, :], ix, res.shape[1])
    dy = iy - sy + oy + sub(res[:, ix], iy, res.shape[0])
    return float(best), float(dx), float(dy)


def _ncc_masked(a: np.ndarray, b: np.ndarray, m: np.ndarray) -> float:
    return _ncc(a[m], b[m]) if m.sum() >= 4 else 0.0


def _ncc(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    return float((a * b).sum() / max(math.sqrt((a * a).sum() * (b * b).sum()), 1e-6))


def _ibox(b, pad):
    return (int(math.floor(b[0])) - pad, int(math.floor(b[1])) - pad,
            int(math.ceil(b[2])) + pad, int(math.ceil(b[3])) + pad)


def _alternatives(s: C.ChartSpec, it: dict) -> list[str]:
    t = it["text"]
    if it["role"] in ("vtick", "xtick", "thr"):
        alts = {t[:i] + d + t[i + 1:] for i, ch in enumerate(t) if ch.isdigit() for d in DIGITS}
        return sorted(alts - {t})
    if it["role"] == "cat":
        return [c for c in s.categories if c != t]
    if it["role"] == "legend":
        return [n for n in s.series if n != t]
    return []


def value_anchors(s: C.ChartSpec) -> list[dict]:
    """Clean-canvas boxes of every value-bearing feature, with its value axis."""
    out = []
    ax = "x" if s.orientation == "horizontal" else "y"
    if s.kind == "bar":
        hb = C.bar_half(s)
        for j, v in enumerate(s.values[0]):
            c, p = C.cat_center(s, j), C.vpos(s, v)
            box = ((p - 10, c - 0.8 * hb, p + 10, c + 0.8 * hb) if ax == "x"
                   else (c - 0.8 * hb, p - 10, c + 0.8 * hb, p + 10))
            out.append(dict(kind="bar", key=(0, j), box=box, axis=ax, center=(
                (p, c) if ax == "x" else (c, p))))
    R = C.WEIGHTS[s.mark_weight]["R"]
    for key, cx, cy in C.marker_xy(s):
        out.append(dict(kind="mark", key=key, box=(cx - R - 5, cy - R - 5, cx + R + 6, cy + R + 6),
                        axis="y", center=(cx, cy)))
    if s.ring >= 0:
        _, cx, cy = C.marker_xy(s)[s.ring]
        rr = C.ring_radius(s) + 4
        out.append(dict(kind="ring", key=("ring",), box=(cx - rr, cy - rr, cx + rr + 1, cy + rr + 1),
                        axis="y", center=(cx, cy)))
    if s.threshold is not None:
        x0, y0, x1, y1 = C.plot_box(s.canvas)
        p = C.vpos(s, s.threshold)
        for f in (0.2, 0.5, 0.8):
            if ax == "y":
                q = x0 + f * (x1 - x0)
                box, cen = (q - 24, p - 7, q + 24, p + 8), (q, p)
            else:
                q = y0 + f * (y1 - y0)
                box, cen = (p - 7, q - 24, p + 8, q + 24), (p, q)
            out.append(dict(kind="threshold", key=("thr", f), box=box, axis=ax, center=cen))
    return out


def _local_sd(g: np.ndarray, r: int) -> np.ndarray:
    k = (2 * r + 1, 2 * r + 1)
    m = cv2.boxFilter(g, -1, k)
    return np.sqrt(np.maximum(cv2.boxFilter(g * g, -1, k) - m * m, 0))


def _added_structure(s: C.ChartSpec, clean: np.ndarray, W: np.ndarray) -> dict:
    """Blobs of texture where the clean render is flat: an added value, point or bar. Lighting,
    colour cast and blur do not create local texture in a flat area; new content does. The
    threshold is relative to the photo's own noise, measured in the clean render's flat areas."""
    x0, y0, x1, y1 = (int(v) for v in C.plot_box(s.canvas))
    sl = np.s_[y0 + 4:y1 - 3, x0 + 4:x1 - 3]
    Cf, Wf = clean.astype(np.float32), W.astype(np.float32)
    sdC = np.max([_local_sd(Cf[..., c], 2) for c in range(3)], 0)
    flat = cv2.erode((sdC < 1.5).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    sdW = np.max([_local_sd(cv2.GaussianBlur(Wf[..., c], (0, 0), 0.8), 2) for c in range(3)], 0)
    fl = flat[sl]
    noise = float(np.median(sdW[sl][fl])) if fl.any() else 2.0
    hot = (fl & (sdW[sl] > max(TEXTURE_K * noise, TEXTURE_ABS))).astype(np.uint8)
    hot = cv2.morphologyEx(hot, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    _, _, stats, _ = cv2.connectedComponentsWithStats(hot, connectivity=8)
    R = C.WEIGHTS[s.mark_weight]["R"]
    big = [int(st[cv2.CC_STAT_AREA]) for st in stats[1:] if st[cv2.CC_STAT_AREA] >= 1.5 * R * R]
    return {"blobs": len(big), "largest": max(big, default=0), "noise_sd": noise}


def photo_checks(s: C.ChartSpec, clean_img: Image.Image, photo_img: Image.Image
                 ) -> tuple[list[CheckResult], dict]:
    clean = np.asarray(clean_img.convert("RGB"))
    photo = np.asarray(photo_img.convert("RGB"))
    w, h = s.canvas
    H, reg = register(clean, photo)
    if H is None:
        return [CheckResult("photo_registered", False, reg)], {}
    Wrgb = rectify(photo, H, (w, h))
    W, T = _gray(Wrgb), _gray(clean)
    checks = [CheckResult("photo_registered", True, reg)]

    # 2 frame from text
    texts, src, dst = [], [], []
    for it in C.text_items(s):
        box = _ibox(C.text_bbox(it), 3)
        m = _match(W, T, box, 8)
        if m is None:
            continue
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        texts.append((it, box, m))
        if m[0] >= TEXT_NCC:
            src.append((cx, cy))
            dst.append((cx + m[1], cy + m[2]))
    if len(src) < 6:
        checks.append(CheckResult("photo_frame", False, {"text_found": len(src)}))
        return checks, {}
    src_a, dst_a = np.float32(src), np.float32(dst)
    F, fm = cv2.findHomography(src_a, dst_a, cv2.RANSAC, 2.0)
    if F is None:
        checks.append(CheckResult("photo_frame", False, {"text_found": len(src)}))
        return checks, {}
    pred = cv2.perspectiveTransform(src_a[None], F)[0]
    rms = float(np.sqrt(((pred - dst_a) ** 2).sum(1).mean()))
    checks.append(CheckResult("photo_frame", rms <= FRAME_RMS,
                              {"text_found": len(src), "rms_px": rms}))

    def at(x, y):
        return cv2.perspectiveTransform(np.float32([[[x, y]]]), F)[0, 0]

    # 3 text identity
    worst_ncc, worst_margin, bad = 1.0, 1.0, []
    for it, box, m in texts:
        ncc, dx, dy = m
        alts = _alternatives(s, it)
        margin = 1.0
        if alts:
            M = np.float32([[1, 0, -dx], [0, 1, -dy]])
            sh = cv2.warpAffine(W, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            got = sh[box[1]:box[3], box[0]:box[2]]
            ref = C._patch(s, it, box)
            for a in alts:
                alt = C._patch(s, {**it, "text": a}, box)
                if alt.shape != ref.shape:
                    continue
                d = cv2.dilate((np.abs(ref - alt) > 25).astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
                margin = min(margin, _ncc_masked(ref, got, d) - _ncc_masked(alt, got, d))
        worst_ncc, worst_margin = min(worst_ncc, ncc), min(worst_margin, margin)
        if ncc < TEXT_NCC or margin < TEXT_MARGIN:
            bad.append(it["text"])
    checks.append(CheckResult("photo_text", not bad, {"min_ncc": worst_ncc,
                                                      "min_margin": worst_margin, "bad": bad[:6]}))

    # 4 marks in the frame
    tpx = 0.5 * s.t * C.px_per_unit(s)
    worst_axis, worst_cross, worst_mncc, lost = 0.0, 0.0, 1.0, []
    found = {}
    for a in value_anchors(s):
        box = _ibox(a["box"], 0)
        cx, cy = a["center"]
        px, py = at(cx, cy)
        off = (int(round(px - cx)), int(round(py - cy)))
        sv = int(math.ceil(tpx)) + 6
        sc = 0 if a["kind"] in ("bar", "threshold") else 4      # across the value axis
        m = (_match(W, T, box, sv if a["axis"] == "x" else sc, sv if a["axis"] == "y" else sc, off))
        if m is None:
            continue
        ncc, dx, dy = m
        ex, ey = cx + dx - px, cy + dy - py
        if a["kind"] in ("bar", "threshold"):          # position across the axis is not measured
            ex, ey = (0.0, ey) if a["axis"] == "y" else (ex, 0.0)
        e_ax, e_cr = (abs(ey), abs(ex)) if a["axis"] == "y" else (abs(ex), abs(ey))
        worst_mncc = min(worst_mncc, ncc)
        worst_axis, worst_cross = max(worst_axis, e_ax), max(worst_cross, e_cr)
        found[a["key"]] = (cx + dx, cy + dy)
        if ncc < MARK_NCC or e_ax > tpx or e_cr > CROSS_TOL:
            lost.append(str(a["key"]))
    checks.append(CheckResult("photo_marks", not lost, {
        "worst_axis_px": worst_axis, "gate_px": tpx, "worst_cross_px": worst_cross,
        "min_ncc": worst_mncc, "failed": lost[:6]}))

    # 5 series colours
    if s.kind in ("line", "scatter") and len(s.series) > 1:
        def chroma(x, y, r=2):
            p = Wrgb[max(int(round(y)) - r, 0):int(round(y)) + r + 1,
                     max(int(round(x)) - r, 0):int(round(x)) + r + 1].reshape(-1, 3).astype(np.float32)
            v = p.mean(0)
            return v / max(v.sum(), 1.0)
        sw = [chroma(*at(sx, sy)) for sx, sy in C.legend_swatches(s)]
        wrong = 0
        for key, cx, cy in C.marker_xy(s):
            g = key[0] if s.kind == "line" else s.pts[key[0]][2]
            x, y = found.get(key, at(cx, cy))
            c = chroma(x, y)
            if int(np.argmin([np.linalg.norm(c - q) for q in sw])) != g:
                wrong += 1
        checks.append(CheckResult("photo_colours", wrong == 0, {"wrong_series": wrong}))

    # 6 nothing added
    blobs = _added_structure(s, clean, Wrgb)
    checks.append(CheckResult("photo_nothing_added", blobs["blobs"] == 0, blobs))
    return checks, {"H": H.tolist(), "frame": F.tolist()}


def simulate_photo(img: Image.Image, seed: int, strength: float = 1.0) -> Image.Image:
    """Procedural stand-in for a photographed chart, for tests: perspective, page on a surface,
    uneven light, colour cast, blur, noise and JPEG. Keeps all content; moves it smoothly."""
    rng = np.random.default_rng(seed)
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    h, w = a.shape[:2]
    W2, H2 = int(w * 1.35), int(h * 1.35)
    ox, oy = (W2 - w) / 2, (H2 - h) / 2
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    j = 0.05 * strength * np.array([w, h])
    dst = np.float32(np.float32([[ox, oy], [ox + w, oy], [ox + w, oy + h], [ox, oy + h]]) +
        rng.uniform(-1, 1, (4, 2)) * j)
    M = cv2.getPerspectiveTransform(src, dst)
    surface = np.full((H2, W2, 3), rng.uniform(60, 140, 3), np.float32)
    out = cv2.warpPerspective(a, M, (W2, H2), dst=surface.copy(), borderMode=cv2.BORDER_TRANSPARENT)
    yy, xx = np.mgrid[0:H2, 0:W2].astype(np.float32)
    gx, gy = rng.uniform(-1, 1, 2)
    light = 0.92 + 0.12 * strength * (gx * (xx / W2 - 0.5) + gy * (yy / H2 - 0.5))
    cast = 1 + rng.uniform(-0.06, 0.06, 3) * strength
    out = out * light[..., None] * cast
    out = cv2.GaussianBlur(out, (0, 0), 0.4 + 0.5 * strength)
    out = out + rng.normal(0, 2.5 * strength, out.shape)
    ok, enc = cv2.imencode(".jpg", np.clip(out, 0, 255).astype(np.uint8)[..., ::-1],
                           [cv2.IMWRITE_JPEG_QUALITY, int(85 - 10 * strength)])
    return Image.fromarray(cv2.imdecode(enc, cv2.IMREAD_COLOR)[..., ::-1])
