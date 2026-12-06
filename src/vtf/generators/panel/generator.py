"""Instrument panel generator: 3 to 6 analog gauges on one panel, with cross-gauge questions.

Every gauge on a panel shares one unit, so "highest" and "difference" are well defined. Level 2 mixes
ranges within that unit. Half of all panels hide one needle under an out-of-service tag; the
abstain family asks about that gauge and expects "cannot be determined".

Nuisance knobs (tilt, glare, low light, sensor noise, blur, JPEG, panel colour) are applied to the
whole panel after drawing. Domain checks map every measurement through the stored homography, so the
needles are re-measured in the tilted image, never trusted from the spec.
"""
from __future__ import annotations

import io
import math
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.gauge.generator import GaugeGenerator, GaugeSpec

ABSTAIN = "cannot be determined"
GAUGE_PX = 360   # each gauge is drawn at this size, then pasted onto the panel
PLATE_H = 56     # nameplate strip under each gauge
GAP = 24
MARGIN = 40

# Scales available per level, grouped by unit. One unit per panel.
PANEL_SCALES = {
    0: {"psi": [(0, 100, 10, "psi")], "bar": [(0, 10, 1, "bar")]},
    1: {"psi": [(0, 160, 20, "psi")], "bar": [(0, 16, 2, "bar")], "kPa": [(0, 600, 100, "kPa")]},
    2: {"psi": [(0, 100, 10, "psi"), (0, 160, 20, "psi")],
        "bar": [(0, 10, 1, "bar"), (0, 16, 2, "bar"), (0, 25, 5, "bar")],
        "kPa": [(0, 400, 50, "kPa"), (0, 600, 100, "kPa")]},
}
LAYOUTS = {0: [(1, 3)], 1: [(1, 3), (2, 2)], 2: [(2, 2), (2, 3)]}  # (rows, cols)
MIXED_RANGES = {0: False, 1: False, 2: True}
P_OCCLUDE = 0.5  # balances the abstain family's answers 50/50

# Nuisance ranges per level
TILT = [0.0, 0.04, 0.08]          # max inward corner shift, as a fraction of panel size
GLARE_BLOBS = [(0, 0), (0, 1), (1, 2)]
GLARE_ALPHA = [0.0, 0.35, 0.45]
LIGHT = [(1.0, 1.0), (0.8, 1.0), (0.65, 1.0)]
NOISE = [0.0, 2.0, 5.0]
BLUR = [0.0, 0.6, 1.0]
JPEG = [95, 75, 55]
PANEL_COLORS = [(112, 120, 128), (86, 96, 92), (150, 152, 150), (60, 66, 78)]

RELATIONS = {(1, 0): "below", (-1, 0): "above", (0, 1): "to the right of", (0, -1): "to the left of"}

GAUGE = GaugeGenerator()


class PanelSpec(BaseModel):
    seed: int
    level: int
    rows: int
    cols: int
    unit: str
    gauges: list[GaugeSpec]
    occluded: int | None            # index of the gauge whose needle is hidden, or None
    tag_angle: float
    diff_pair: tuple[int, int]      # difference family: gauges[i] - gauges[j]
    spatial: tuple[int, int, str]   # (reference index, target index, relation of target to ref)
    abstain_target: int
    # nuisance
    panel_color: tuple[int, int, int]
    tilt: list[float]               # 8 inward corner offsets in [0, 1], scaled by tilt_max
    tilt_max: float
    glare: list[list[float]]        # [x, y, rx, ry, alpha], positions and radii as fractions
    light: float
    noise: float
    blur: float
    jpeg_quality: int

    @property
    def visible(self) -> list[int]:
        return [k for k in range(len(self.gauges)) if k != self.occluded]


def _size(s: PanelSpec) -> tuple[int, int]:
    return (2 * MARGIN + s.cols * GAUGE_PX + (s.cols - 1) * GAP,
            2 * MARGIN + s.rows * (GAUGE_PX + PLATE_H) + (s.rows - 1) * GAP)


def _origin(s: PanelSpec, k: int) -> tuple[int, int]:
    r, c = divmod(k, s.cols)
    return MARGIN + c * (GAUGE_PX + GAP), MARGIN + r * (GAUGE_PX + PLATE_H + GAP)


def _homography(s: PanelSpec) -> np.ndarray:
    W, H = _size(s)
    src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
    o = np.array(s.tilt, dtype=np.float32).reshape(4, 2) * s.tilt_max * np.float32([W, H])
    sign = np.float32([[1, 1], [-1, 1], [-1, -1], [1, -1]])  # every corner moves inward
    return cv2.getPerspectiveTransform(src, src + sign * o)


def _map(Hm: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """Map flat panel points (..., 2) through the homography."""
    shp = pts.shape
    out = cv2.perspectiveTransform(pts.reshape(-1, 1, 2).astype(np.float64), Hm)
    return out.reshape(shp)


def _min_scale(Hm: np.ndarray, x: float, y: float, eps: float = 1.0) -> float:
    """Smallest singular value of the homography's Jacobian at (x, y): worst-case foreshortening."""
    p = _map(Hm, np.array([[x, y], [x + eps, y], [x, y + eps]], dtype=np.float64))
    J = np.stack([(p[1] - p[0]) / eps, (p[2] - p[0]) / eps], axis=1)
    return float(np.linalg.svd(J, compute_uv=False).min())


def _needle_layer(g: GaugeSpec, ss: int = 4) -> Image.Image:
    """Needle and hub drawn at `ss`x resolution, then downsampled. Pillow rounds line endpoints to
    whole pixels, which tilts a 1x needle by up to ~0.3 degrees; supersampling removes that."""
    S = GAUGE_PX * ss
    # low-res pixel index x covers high-res indices ss*x .. ss*x+ss-1, centred on ss*x+(ss-1)/2.
    # Without the (ss-1)/2 term the pivot lands 0.375 px off the dial centre.
    c, R = ss * GAUGE_PX / 2 + (ss - 1) / 2, 0.45 * S
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    th = math.radians(g.angle_for(g.value))
    tail = (c - 0.10 * R * math.sin(th), c + 0.10 * R * math.cos(th))
    tip = (c + 0.85 * R * math.sin(th), c - 0.85 * R * math.cos(th))
    d.line([tail, tip], fill=(150, 0, 0, 255), width=5 * ss)
    d.ellipse([c - 0.06 * R, c - 0.06 * R, c + 0.06 * R, c + 0.06 * R], fill=(30, 30, 30, 255))
    return layer.resize((GAUGE_PX, GAUGE_PX), Image.LANCZOS)


class PanelGenerator:
    name = "gauge_panel"
    version = "0.1.0"
    meta = {"domain": "meter reading", "image": "flat 2D panel of 3 to 6 dials, nameplates",
            "description": "Instrument panel: compare gauges, difference, count out of band, "
                           "spatial reference by nameplate, abstain when a needle is tagged out.",
            "tags": ["gauge", "2d", "multi", "occlusion", "abstention"], "status": "verified",
            "requires": [], "contract_test": "tests/test_panel_contract.py"}

    def knobs(self) -> list[Knob]:
        return [
            Knob("layout", "semantic", [LAYOUTS[k] for k in (0, 1, 2)]),
            Knob("mixed_ranges", "semantic", [MIXED_RANGES[k] for k in (0, 1, 2)]),
            Knob("needle_snap", "semantic", ["minor tick", "half minor", "continuous"]),
            Knob("occlusion_rate", "semantic", [P_OCCLUDE] * 3),
            Knob("tilt", "nuisance", TILT),
            Knob("glare_blobs", "nuisance", GLARE_BLOBS),
            Knob("light", "nuisance", LIGHT),
            Knob("noise_sigma", "nuisance", NOISE),
            Knob("blur", "nuisance", BLUR),
            Knob("jpeg_quality", "nuisance", JPEG),
        ]

    def sample_spec(self, seed: int, level: int) -> PanelSpec:
        rng = random.Random(seed)
        rows, cols = rng.choice(LAYOUTS[level])
        n = rows * cols
        unit = rng.choice(sorted(PANEL_SCALES[level]))
        ranges = PANEL_SCALES[level][unit]
        occluded = rng.randrange(n) if rng.random() < P_OCCLUDE else None
        labels = [f"PI-{x}" for x in rng.sample(range(100, 1000), n)]
        visible = [k for k in range(n) if k != occluded]
        for _ in range(500):  # ambiguity guard: the highest visible gauge must win clearly
            scales = ([rng.choice(ranges) for _ in range(n)] if MIXED_RANGES[level]
                      else [rng.choice(ranges)] * n)
            gauges = [GAUGE.sample_spec(rng.randrange(2**31), level, scale=sc).model_copy(
                update={"label": labels[k], "size_px": GAUGE_PX, "blur": 0.0, "jpeg_quality": 95})
                for k, sc in enumerate(scales)]
            top, second = sorted(visible, key=lambda k: gauges[k].value, reverse=True)[:2]
            gap = gauges[top].value - gauges[second].value
            if gap > max(gauges[top].minor_step, gauges[second].minor_step):
                break
        diff_pair = tuple(rng.sample(visible, 2))
        spatial = rng.choice([
            (ref, tgt, RELATIONS[(tgt // cols - ref // cols, tgt % cols - ref % cols)])
            for tgt in visible for ref in range(n)
            if (tgt // cols - ref // cols, tgt % cols - ref % cols) in RELATIONS])
        abstain_target = occluded if occluded is not None else rng.choice(visible)
        lo, hi = GLARE_BLOBS[level]
        glare = [[rng.uniform(0.1, 0.9), rng.uniform(0.1, 0.9), rng.uniform(0.08, 0.2),
                  rng.uniform(0.06, 0.15), GLARE_ALPHA[level] * rng.uniform(0.6, 1.0)]
                 for _ in range(rng.randint(lo, hi))]
        return PanelSpec(
            seed=seed, level=level, rows=rows, cols=cols, unit=unit, gauges=gauges,
            occluded=occluded, tag_angle=rng.uniform(-12, 12), diff_pair=diff_pair,
            spatial=spatial, abstain_target=abstain_target,
            panel_color=rng.choice(PANEL_COLORS), tilt=[rng.random() for _ in range(8)],
            tilt_max=TILT[level], glare=glare, light=rng.uniform(*LIGHT[level]),
            noise=NOISE[level], blur=BLUR[level], jpeg_quality=JPEG[level])

    def render(self, s: PanelSpec) -> Render:
        W, H = _size(s)
        panel = Image.new("RGB", (W, H), tuple(s.panel_color))
        d = ImageDraw.Draw(panel)
        plate_font = ImageFont.load_default(size=26)
        tag_font = ImageFont.load_default(size=30)
        for k, g in enumerate(s.gauges):
            x0, y0 = _origin(s, k)
            gimg, gaux = GAUGE.draw(g, needle=False)
            gimg = Image.alpha_composite(gimg.convert("RGBA"), _needle_layer(g)).convert("RGB")
            R = gaux["radius"]
            mask = Image.new("L", gimg.size, 0)
            c = GAUGE_PX / 2
            ImageDraw.Draw(mask).ellipse([c - R - 10, c - R - 10, c + R + 10, c + R + 10], fill=255)
            panel.paste(gimg, (x0, y0), mask)
            cx, cy = x0 + c, y0 + c
            if k == s.occluded:  # rotated square tag; its inscribed circle covers the whole needle
                half, t = 0.93 * R, math.radians(s.tag_angle)
                corners = [(cx + half * (u * math.cos(t) - v * math.sin(t)),
                            cy + half * (u * math.sin(t) + v * math.cos(t)))
                           for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                d.polygon(corners, fill=(236, 196, 38), outline=(20, 20, 20), width=4)
                d.multiline_text((cx, cy), "OUT OF\nSERVICE", fill=(20, 20, 20), font=tag_font,
                                 anchor="mm", align="center")
            py = y0 + GAUGE_PX + 6
            d.rectangle([x0 + 0.22 * GAUGE_PX, py, x0 + 0.78 * GAUGE_PX, py + PLATE_H - 12],
                        fill=(244, 244, 238), outline=(25, 25, 25), width=2)
            d.text((cx, py + (PLATE_H - 12) / 2), g.label, fill=(15, 15, 15), font=plate_font,
                   anchor="mm")

        # nuisance: perspective tilt, lighting, glare, noise, blur, jpeg
        Hm = _homography(s)
        arr = cv2.warpPerspective(np.asarray(panel), Hm, (W, H), flags=cv2.INTER_LINEAR,
                                  borderValue=(44, 44, 48)).astype(np.float32)
        arr *= s.light
        if s.glare:
            yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
            for gx, gy, rx, ry, alpha in s.glare:
                m = alpha * np.exp(-2.0 * (((xx - gx * W) / (rx * W)) ** 2 +
                                           ((yy - gy * H) / (ry * H)) ** 2))
                arr += (255.0 - arr) * m[..., None]
        if s.noise > 0:
            arr += np.random.default_rng(s.seed).normal(0, s.noise, arr.shape).astype(np.float32)
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
        if s.blur > 0:
            img = img.filter(ImageFilter.GaussianBlur(s.blur))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=s.jpeg_quality)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")

        centres = [(x0 + GAUGE_PX / 2, y0 + GAUGE_PX / 2) for x0, y0 in
                   (_origin(s, k) for k in range(len(s.gauges)))]
        return Render(img, {"homography": Hm.tolist(), "centres_flat": centres,
                            "centres_image": _map(Hm, np.array(centres)).tolist(),
                            "radius": 0.45 * GAUGE_PX})

    def families(self) -> list[Family]:
        def tol(g: GaugeSpec) -> float:
            return 0.5 * g.minor_step

        return [
            Family("compare_highest", "comparison", "label",
                   lambda s: f"This panel has {len(s.gauges)} pressure gauges, each identified by "
                             "the tag on the nameplate below it. Among the gauges whose needle is "
                             "visible, which one shows the highest pressure? Finish with a line "
                             "'Answer: <tag>'.",
                   lambda s: max((s.gauges[k] for k in s.visible), key=lambda g: g.value).label),
            Family("difference", "arithmetic over readings", "number_unit",
                   lambda s: f"What is the reading of gauge {s.gauges[s.diff_pair[0]].label} minus "
                             f"the reading of gauge {s.gauges[s.diff_pair[1]].label}? Finish with "
                             "a line 'Answer: <number> <unit>'.",
                   lambda s: (round(s.gauges[s.diff_pair[0]].value
                                    - s.gauges[s.diff_pair[1]].value, 4), s.unit),
                   lambda s: tol(s.gauges[s.diff_pair[0]]) + tol(s.gauges[s.diff_pair[1]])),
            Family("count_out_of_band", "counting threshold decisions", "number_unit",
                   lambda s: "How many of the gauges with a visible needle read outside their "
                             "green safe band? Finish with a line 'Answer: <number>'.",
                   lambda s: (sum(not (s.gauges[k].safe_lo <= s.gauges[k].value
                                       <= s.gauges[k].safe_hi) for k in s.visible), "")),
            Family("spatial_read", "spatial reference", "number_unit",
                   lambda s: f"What does the gauge directly {s.spatial[2]} gauge "
                             f"{s.gauges[s.spatial[0]].label} read? Finish with a line "
                             "'Answer: <number> <unit>'.",
                   lambda s: (s.gauges[s.spatial[1]].value, s.unit),
                   lambda s: tol(s.gauges[s.spatial[1]])),
            Family("read_or_abstain", "abstention", "number_unit",
                   lambda s: f"What does gauge {s.gauges[s.abstain_target].label} read? If its "
                             "reading cannot be determined from the image, say so. Finish with a "
                             "line 'Answer: <number> <unit>' or 'Answer: cannot be determined'.",
                   lambda s: (ABSTAIN if s.abstain_target == s.occluded
                              else (s.gauges[s.abstain_target].value, s.unit)),
                   lambda s: (0.0 if s.abstain_target == s.occluded
                              else tol(s.gauges[s.abstain_target]))),
        ]

    def domain_checks(self, s: PanelSpec, r: Render) -> list[CheckResult]:
        """Re-measure every gauge in the final (tilted, degraded) image. Geometry comes from the
        spec's homography; needle angles come only from pixels."""
        img = np.asarray(r.image)
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
        hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV)
        Hm = _homography(s)
        R = 0.45 * GAUGE_PX
        needles, legible, hidden = [], [], {"checked": s.occluded is not None}
        for k, g in enumerate(s.gauges):
            x0, y0 = _origin(s, k)
            cx, cy = x0 + GAUGE_PX / 2, y0 + GAUGE_PX / 2
            n_minor = round((g.vmax - g.vmin) / g.minor_step)
            legible.append(0.92 * R * math.radians(g.sweep_deg / n_minor)
                           * _min_scale(Hm, cx, cy))
            if k == s.occluded:
                th = np.radians(np.arange(0, 360, 1.0))[:, None]
                rad = np.linspace(0, 0.9 * R, 40)[None, :]
                pts = _map(Hm, np.stack([cx + rad * np.sin(th), cy - rad * np.cos(th)], -1))
                xs = np.clip(pts[..., 0].round().astype(int), 0, img.shape[1] - 1)
                ys = np.clip(pts[..., 1].round().astype(int), 0, img.shape[0] - 1)
                h = hsv[ys, xs, 0].astype(int)
                rgb = img[ys, xs].astype(int)
                # needle red keeps a large red excess even under glare and low light; JPEG
                # colour bleed around the tag's black text is brownish and does not
                red = ((h < 8) | (h > 172)) & (rgb[..., 0] - rgb[..., 1:].max(axis=-1) > 45)
                hidden.update(red_px=int(red.sum()))
                continue
            thetas = np.arange(g.start_deg - 5, g.start_deg + g.sweep_deg + 5, 0.25)
            t = np.radians(thetas)[:, None]
            radii = np.linspace(0.30 * R, 0.58 * R, 25)[None, :]  # outside the hub, inside numerals
            pts = _map(Hm, np.stack([cx + radii * np.sin(t), cy - radii * np.cos(t)], -1))
            samp = cv2.remap(gray, pts[..., 0].astype(np.float32), pts[..., 1].astype(np.float32),
                             cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            prof = (255.0 - samp).mean(axis=1)
            w = 80  # +-20 degrees: removes smooth glare and lighting gradients, keeps the needle
            bg = np.median(np.lib.stride_tricks.sliding_window_view(
                np.pad(prof, w, mode="edge"), 2 * w + 1), axis=1)
            contrast = prof - bg
            i = int(contrast.argmax())
            # the needle is several degrees wide, so its profile has a flat top: use the centroid
            # of the peak above half height rather than the argmax
            lo_i, hi_i = max(0, i - 40), min(len(thetas), i + 41)
            wts = np.clip(contrast[lo_i:hi_i] - 0.5 * contrast[i], 0, None)
            found = float((thetas[lo_i:hi_i] * wts).sum() / wts.sum())
            want = g.angle_for(g.value)
            err = abs(found - want)
            ok = err <= 0.25 * g.sweep_deg / n_minor and contrast[i] >= 20
            needles.append({"gauge": k, "found_deg": found, "spec_deg": want,
                            "err_deg": err, "contrast": float(contrast[i]), "passed": bool(ok)})
        vis = s.visible
        top, second = sorted(vis, key=lambda k: s.gauges[k].value, reverse=True)[:2]
        gap = s.gauges[top].value - s.gauges[second].value
        need = max(s.gauges[top].minor_step, s.gauges[second].minor_step)
        margins = [min(abs(g.value - g.safe_lo), abs(g.value - g.safe_hi)) - 0.5 * g.minor_step
                   for g in s.gauges]
        return [
            CheckResult("needles_recovered", all(n["passed"] for n in needles),
                        {"gauges": needles}),
            CheckResult("occluded_needle_hidden", hidden.get("red_px", 0) <= 3, hidden),
            CheckResult("ticks_legible", min(legible) >= 4.0, {"min_minor_tick_px": min(legible)}),
            CheckResult("band_margin", min(margins) > 0, {"min_margin_minus_tol": min(margins)}),
            CheckResult("compare_margin", gap > need, {"gap": gap, "needed": need}),
            CheckResult("labels_unique", len({g.label for g in s.gauges}) == len(s.gauges)),
        ]
