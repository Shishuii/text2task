"""doc_3d generator: invoices, receipts and order forms photographed on a desk.

Design: runs/20261206-190920/design.json (revision 2). Answers come only from the Decimal content
of the spec (Family.program). The page texture is drawn exactly from the spec by document.py; the
photo is a Blender 4.2 Cycles render (backend "blender", needs BLENDER) of that texture on a page
curled and folded by geometry.py. Backend "preview" is a numpy render of the same geometry with
no shadows; it exists so the gates and the contract can be tested on machines without Blender.

Departures from design.json, and why:
- One module document.py holds content, layout and texture; the package is doc_3d (the library
  scaffold's name), not doc3d.
- Texture at 150 dpi, not 300: body cap height is still about 16 texels, above the 12 to 14 photo
  px it lands on, and it keeps the gates fast enough for a 600-scene contract run.
- The UV map is the exact analytic ray cast of geometry.py's mesh, not a Blender float AOV (see
  geometry.py). crop_identity on the photo is what verifies registration.
- Folds are straight creases across the page width (letter folds), placed between queried slots.
- Props are boxes; quota strata top-up is left to the build harness, as before.
- The receipt is 118 mm wide so the four unabbreviated column headers fit in Liberation Mono.
- render_budget: 32 Cycles samples plus OIDN, device from VTF_CYCLES_DEVICE with CPU fallback.

Status (2026-12-06): DRAFT, not registered. Preview backend: offline contract tests pass (incl.
all seven negative tests) and the gate pass rate is 200/200 at L0 and L1 (after the fixes noted
at FILL, ZOOM_MARGIN_PX and gates.DELTA), but only 177/200 at L2 (runs/20261206-190920/
passrate_l2.json): print near the bottom of the page leaves the frame or is hidden, and header
print falls under contrast 35 with the dim lamp. The precheck does not yet predict these.
Blender backend (tests/test_doc_3d_contract.py, in the build tool's environment): spec
determinism, nuisance invariance, balance and both Blender negative tests (tampered Total, toggled
tick) pass; the pass-rate tests cannot run until the generator is registered, because
harness.build looks generators up in the registry. Light power on Blender is uncalibrated.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
from decimal import Decimal
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.doc_3d import document as doc
from vtf.generators.doc_3d import gates
from vtf.generators.doc_3d import geometry as geo

SCRIPT = Path(__file__).with_name("blender_scene.py")
EL = [(82, 90), (60, 75), (50, 62)]
YAW = [5, 20, 30]
ROLL = [0, 10, 15]
# Page extent as a fraction of the frame. L1 and L2 frame tighter to keep cap height >= 10 px
# under foreshortening (calibration.json: at 0.82 to 0.92 most L1/L2 scenes fell to 7 to 9 px).
# L2 may crop the page margins (design: page_corners_in_frame is waived at L2).
FILL = [(0.80, 0.92), (0.88, 0.93), (0.93, 1.0)]
ZOOM_MARGIN_PX = 0.3   # headroom above the min_text_height gate when the sampler zooms in; 1.0
#                        pushed A4 corners out of frame at L1 (passrate_l1.json, 9 of 200)
LENS = (45, 70)    # longer lenses than 35 mm: less size falloff toward the far edge
BEND = [(0, 0), (5, 20), (0, 15)]
ROUGH = [(0.85, 0.95), (0.5, 0.7), (0.15, 0.3)]
GLARE_MIN_DEG = [0.0, 15.0, 45.0]   # mirror direction must miss every lamp by this much
MIN_REL_LIGHT = 0.55   # passrate_l2.json: 35 of 200 L2 scenes had header print under a dim,
#                        distant single lamp with contrast 17 to 34 (gate 35)
# L2 sampler margins (see _precheck_l2): printed ink after the 0.5 texel preview blur and the
# L2 photo blur is grey, not black, in small type; 0.25 albedo models that
INK_ALBEDO = 0.25
PRED_CONTRAST_MIN = 70.0
PRED_PAPER_MAX = 0.93
FONTS = [["DejaVu Sans"], ["DejaVu Sans", "Liberation Sans", "DejaVu Serif"],
         ["DejaVu Sans", "Liberation Sans", "Liberation Serif", "Liberation Mono"]]
TICKS = [["x"], ["x", "check"], ["x", "check"]]
DATES = [["YYYY-MM-DD"], ["YYYY-MM-DD", "D Mon YYYY"],
         ["YYYY-MM-DD", "D Mon YYYY", "Month D, YYYY"]]
PROP_KINDS = [((37, 75, 8), (0.03, 0.03, 0.035)), ((75, 105, 22), (0.35, 0.08, 0.06)),
              ((38, 38, 7), (0.9, 0.8, 0.2))]
SAMPLES = 32
ATTEMPTS = [20, 20, 80]   # scene attempts per level. L2 was 20; its stricter precheck rejects most
#                           L2 scenes of long receipts and forms (runs/.../diag_l2.json)


def kelvin_rgb(k: float) -> tuple[float, float, float]:
    t = (k - 3500) / 3000
    return (1.0, 0.82 + 0.15 * t, 0.66 + 0.34 * t)


class Doc3dSpec(BaseModel):
    seed: int
    level: int
    content: doc.Content       # semantic: every answer comes from here
    style: doc.Style           # nuisance: font, tick style, date format
    scene: geo.Scene           # nuisance: deformation, camera, lights, desk, props, post


def _blender() -> str:
    b = os.getenv("BLENDER") or shutil.which("blender")
    if not b:
        raise RuntimeError("Blender not found: set BLENDER=/path/to/blender")
    return b


def blender_available() -> bool:
    try:
        _blender()
        return True
    except RuntimeError:
        return False


def _solve_camera(sc: geo.Scene, el: float, yaw: float, fill: float, target) -> geo.Scene:
    """Distance so the page's projected extent fills `fill` of the frame on its tighter axis."""
    e, y = math.radians(el), math.radians(yaw)
    dirv = np.array([math.cos(e) * math.sin(y), -math.cos(e) * math.cos(y), math.sin(e)])
    vs, Y, Z = geo.curve(sc)
    W = sc.page_w
    pts = np.stack([np.concatenate([np.full(len(vs), -W / 2), np.full(len(vs), W / 2)]),
                    np.concatenate([Y, Y]), np.concatenate([Z, Z])], -1)[::7]
    d = 600.0
    for _ in range(5):
        sc = sc.model_copy(update={"cam_pos": tuple(np.array(target) + d * dirv),
                                   "cam_target": tuple(target)})
        q = geo.project(sc, pts)
        ext = max((q[:, 0].max() - q[:, 0].min()) / sc.res[0], (q[:, 1].max() - q[:, 1].min()) / sc.res[1])
        d *= ext / fill
    return sc.model_copy(update={"cam_pos": tuple(np.array(target) + d * dirv)})


def _min_heights(sc: geo.Scene, q: list[doc.Slot]) -> tuple[float, float]:
    cap, tick = 99.0, 99.0
    for sl in q:
        cy = sl.y + 0.3 * sl.h
        for ux in (sl.x, sl.x + sl.w / 2, sl.x + sl.w):
            hh = doc.BOX_MM if sl.kind == "box" else doc.CAP_MM
            a = geo.project(sc, geo.world(sc, [ux, ux, ux + hh], [cy, cy + hh, cy]))
            dv, du = np.linalg.norm(a[1] - a[0]), np.linalg.norm(a[2] - a[0])
            if sl.kind == "box":
                tick = min(tick, dv, du)
            else:
                cap = min(cap, dv)
    return cap, tick


def _zoom_for_text(s: Doc3dSpec) -> Doc3dSpec:
    """Move the camera toward its target until the smallest queried text is >= 1 px above the
    min_text_height gate. Framing gates (corners at L0/L1, boxes at all levels) still apply."""
    W, H, slots = doc.layout(s.content, s.style)
    q = [sl for sl in slots if sl.key in gates.queried(s.content)]
    sc = s.scene
    for _ in range(3):
        cap, tick = _min_heights(sc, q)
        r = min(cap / (gates.MIN_CAP_PX + ZOOM_MARGIN_PX), tick / (gates.MIN_TICK_PX + ZOOM_MARGIN_PX))
        if r >= 1:
            break
        T, C = np.array(sc.cam_target), np.array(sc.cam_pos)
        sc = sc.model_copy(update={"cam_pos": tuple(T + (C - T) * r * 0.98)})
    return s.model_copy(update={"scene": sc})


def _dense_points(sl: doc.Slot, pad_u: float, pad_v: float, nu: int, nv: int):
    us, vs = np.meshgrid(np.linspace(sl.x - pad_u, sl.x + sl.w + pad_u, nu),
                         np.linspace(sl.y - pad_v, sl.y + sl.h + pad_v, nv))
    return us.ravel(), vs.ravel()


def _precheck_l2(s: Doc3dSpec, q: list[doc.Slot]) -> bool:
    """Extra L2 checks for the failures in passrate_l2.json (177/200 before this check):
    queried slots leaving the frame (boxes_in_frame had no precheck), props clipping slot edges
    between the 7x3 visibility points, and print washed out by the glossy highlight or the dim
    lamp. Contrast is predicted with the preview's own shading, auto exposure (90th percentile of
    every page pixel, so a large glossy highlight darkens the rest of the page) and gamma, at half
    resolution; the coarse 12x16 grid exposure above missed this (seed 122: header paper measured
    63 grey levels against about 180 predicted). PRED_CONTRAST_MIN and PRED_PAPER_MAX are sampler
    margins above the contrast_and_glare gate (35 grey levels, 2 % of pixels at 250+), not gate
    thresholds."""
    sc = s.scene
    rx, ry = sc.res
    for sl in q:
        us, vs = _dense_points(sl, 1.0, 0.5, 9, 3)
        p = geo.project(sc, geo.world(sc, us, vs))
        if not ((p[:, 0] >= 12) & (p[:, 0] <= rx - 12) & (p[:, 1] >= 12) & (p[:, 1] <= ry - 12)).all():
            return False
    uvm = geo.uv_map(sc, 0.5)
    on = uvm["page"]
    if not on.any():
        return False
    D = uvm["D"][on]
    P = np.array(sc.cam_pos) + D * np.nan_to_num(uvm["t"][on], nan=0.0)[:, None]
    shade, spec = geo.light_terms(sc, P, uvm["normal"][on],
                                  -D / np.linalg.norm(D, axis=-1, keepdims=True))
    tint = np.array(sc.paper_tint)
    paper = np.zeros(on.shape + (3,), np.float32)
    ink = np.zeros(on.shape + (3,), np.float32)
    paper[on] = shade * tint + spec[:, None]
    ink[on] = INK_ALBEDO * shade * tint + spec[:, None]
    k = 0.86 / max(float(np.percentile(paper[on].max(-1), 90)), 1e-6)
    gw = np.array([0.299, 0.587, 0.114], np.float32)
    hh, ww = on.shape
    for sl in q:
        us, vs = _dense_points(sl, 0.0, -0.2 * sl.h, 13, 3)
        p = geo.project(sc, geo.world(sc, us, vs)) * 0.5
        c = np.clip(p[:, 0].astype(int), 0, ww - 1)
        r = np.clip(p[:, 1].astype(int), 0, hh - 1)
        pp, ii = paper[r, c] * k, ink[r, c] * k
        con = 255 * (np.clip(pp @ gw, 0, 1) ** (1 / 1.15) - np.clip(ii @ gw, 0, 1) ** (1 / 1.15))
        if con.min() < PRED_CONTRAST_MIN or pp.max() > PRED_PAPER_MAX:
            return False
    for sl in q:
        us, vs = _dense_points(sl, 1.5, 1.0, 15, 5)
        if not geo.visible(sc, uvm, us, vs, 0.5, margin=8).all():
            return False
    return True


def _precheck(s: Doc3dSpec) -> bool:
    """Cheap half-resolution visibility, framing, fold, text height and glare check on the spec."""
    c, sc = s.content, s.scene
    W, H, slots = doc.layout(c, s.style)
    by = {sl.key: sl for sl in slots}
    q = [by[k] for k in gates.queried(c) if k in by]
    if s.level < 2:
        p = geo.project(sc, geo.world(sc, [0, W, W, 0], [0, 0, H, H]))
        if not ((p >= 12).all() and (p[:, 0] <= sc.res[0] - 12).all() and (p[:, 1] <= sc.res[1] - 12).all()):
            return False
    if any(sl.y - 2.0 < vf < sl.y + sl.h + 2.0 for sl in q for vf, _ in sc.folds):
        return False
    # lighting: queried print must get at least MIN_REL_LIGHT of the exposure reference (90th
    # percentile of page brightness, what auto exposure keys on) and must not clip
    gu, gv = np.meshgrid(np.linspace(5, W - 5, 12), np.linspace(5, H - 5, 16))
    sh, sp = geo.page_light(sc, gu.ravel(), gv.ravel())
    ref = float(np.percentile(0.95 * sh + sp, 90))
    su = np.array([x for sl in q for x in (sl.x, sl.x + sl.w / 2, sl.x + sl.w)])
    sv = np.array([sl.y + sl.h / 2 for sl in q for _ in range(3)])
    sh_q, sp_q = geo.page_light(sc, su, sv)
    if (sh_q / ref).min() < MIN_REL_LIGHT or ((0.95 * sh_q + sp_q) / ref * 0.86).max() > 0.97:
        return False
    if s.level == 2 and not _precheck_l2(s, q):
        return False
    uvm = geo.uv_map(sc, 0.5)
    for sl in q:
        us, vs = gates._slot_points(sl, 7)
        if not geo.visible(sc, uvm, us, vs, 0.5, margin=8).all():
            return False
        cy = sl.y + 0.3 * sl.h
        for ux in (sl.x, sl.x + sl.w):
            hh = doc.BOX_MM if sl.kind == "box" else doc.CAP_MM
            a = geo.project(sc, geo.world(sc, [ux, ux, ux + hh], [cy, cy + hh, cy]))
            need = gates.MIN_TICK_PX if sl.kind == "box" else gates.MIN_CAP_PX
            h = min(np.linalg.norm(a[1] - a[0]), np.linalg.norm(a[2] - a[0])) if sl.kind == "box" \
                else np.linalg.norm(a[1] - a[0])
            if h < need + 0.2:
                return False
        if GLARE_MIN_DEG[s.level] and geo.mirror_angle(sc, sl.x + sl.w / 2, cy) < GLARE_MIN_DEG[s.level]:
            return False
    return True


def _sample_scene(rng: random.Random, level: int, c: doc.Content, style: doc.Style) -> geo.Scene:
    W, H, slots = doc.layout(c, style)
    res = (1000, 2000) if c.doc_type == "receipt" else (1200, 1600)
    folds = []
    if level == 2:
        qs = [sl for sl in slots if sl.key in gates.queried(c)]
        for _ in range(rng.randint(1, 2)):
            for _ in range(50):
                vf = round(rng.uniform(0.15 * H, 0.85 * H), 2)
                if all(not (sl.y - 2.5 < vf < sl.y + sl.h + 2.5) for sl in qs) \
                        and all(abs(vf - f) > 20 for f, _ in folds):
                    folds.append((vf, round(rng.choice([-1, 1]) * rng.uniform(10, 35), 2)))
                    break
    kelvin = [(5000, 6000), (3500, 6500), (3500, 6500)][level]
    col = kelvin_rgb(rng.uniform(*kelvin))
    if level == 0:
        lights = [geo.Light(pos=(sx * rng.uniform(250, 400), rng.uniform(-300, 100), rng.uniform(800, 1100)),
                            power=rng.uniform(0.8, 1.0), size=rng.uniform(400, 600), color=col)
                  for sx in (-1, 1)]
        ambient = rng.uniform(0.25, 0.35)
    elif level == 1:
        lights = [geo.Light(pos=(rng.uniform(-500, 500), rng.uniform(-400, 400), rng.uniform(700, 1100)),
                            power=rng.uniform(0.6, 1.0), size=rng.uniform(200, 500), color=col),
                  geo.Light(pos=(rng.uniform(-4000, 4000), rng.uniform(-4000, 4000), 6000.0),
                            power=rng.uniform(15, 30), size=rng.uniform(100, 300),
                            color=kelvin_rgb(rng.uniform(*kelvin)))]
        ambient = rng.uniform(0.15, 0.3)
    else:
        lights = [geo.Light(pos=(rng.uniform(-600, 600), rng.uniform(-500, 500), rng.uniform(500, 900)),
                            power=rng.uniform(0.25, 0.4), size=rng.uniform(50, 150), color=col)]
        ambient = rng.uniform(0.08, 0.15)
    rough = rng.uniform(*ROUGH[level])
    wood = [((0.36, 0.22, 0.12), (0.5, 0.33, 0.18)), ((0.25, 0.15, 0.08), (0.36, 0.24, 0.13)),
            ((0.55, 0.45, 0.33), (0.66, 0.55, 0.42))]
    if level == 0:
        g = rng.uniform(0.25, 0.45)
        da, db = (g, g, g * 0.95), (g + 0.02, g + 0.02, g * 0.97)
    else:
        da, db = rng.choice(wood)
    post = [(0.0, 95, 0.0), (rng.uniform(0, 0.8), rng.randint(80, 95), 0.0),
            (rng.uniform(0.4, 1.0), rng.randint(65, 85), rng.uniform(1.5, 4.0))][level]
    sc = geo.Scene(page_w=W, page_h=H, res=res, bend_deg=rng.uniform(*BEND[level]), folds=folds,
                   lens_mm=rng.uniform(*LENS), cam_pos=(0, 0, 1), cam_target=(0, 0, 0),
                   cam_roll=rng.uniform(-ROLL[level], ROLL[level]), lights=lights, ambient=ambient,
                   roughness=rough, clearcoat=rng.uniform(0.5, 1.0) if level == 2 else 0.0,
                   paper_tint=(rng.uniform(0.95, 1), rng.uniform(0.94, 0.99), rng.uniform(0.88, 0.97)),
                   desk_color_a=da, desk_color_b=db, desk_grain=rng.uniform(1.5, 4.0), props=[],
                   blur=post[0], jpeg_quality=post[1], noise=post[2], samples=SAMPLES)
    zmax = float(geo.curve(sc)[2].max())
    props = []
    for _ in range([0, rng.randint(0, 1), rng.randint(1, 2)][level]):
        (lx, ly, hz), pc = rng.choice(PROP_KINDS)
        side = rng.choice([-1, 1])
        if level == 1:   # off the page
            cx = side * (W / 2 + ly / 2 + rng.uniform(15, 60))
            z0 = geo.DESK_Z
        else:            # may cover the page margin
            cx = side * (W / 2 + ly / 2 - rng.uniform(3, 12))
            z0 = zmax + 0.5
        props.append(geo.Prop(center=(cx, rng.uniform(-H / 3, H / 3)), half=(lx / 2, ly / 2),
                              height=hz, z0=z0, rot_deg=rng.uniform(-20, 20), color=pc))
    sc = sc.model_copy(update={"props": props})
    zmid = float(geo.curve(sc)[2].mean())
    jit = 0.03 * min(W, H)
    target = (rng.uniform(-jit, jit), rng.uniform(-jit, jit), zmid)
    return _solve_camera(sc, rng.uniform(*EL[level]), rng.uniform(-YAW[level], YAW[level]),
                         rng.uniform(*FILL[level]), target)


class Doc3dGenerator:
    name = "doc_3d"
    version = "0.1.0"
    meta = {"domain": "document understanding",
            "image": "photoreal Blender render of an invoice, receipt or order form on a desk",
            "description": "Fictional invoices, receipts and order forms, curled, folded and "
                           "photographed under varied light; field reading, table lookup, line-item "
                           "arithmetic and checkbox questions with program answers.",
            "tags": ["document", "3d", "photoreal", "blender"], "status": "draft",
            "requires": ["blender>=4.2"], "contract_test": "tests/test_doc_3d_contract.py",
            "offline_test": "tests/test_doc_3d_offline.py",
            "design": "runs/20261206-190920/design.json"}

    def __init__(self, backend: str | None = None):
        self.backend = backend or os.getenv("VTF_DOC3D_BACKEND", "blender")
        self._cache: dict[str, Render] = {}

    def knobs(self) -> list[Knob]:
        return [
            Knob("doc_type", "semantic", [["invoice", "receipt", "form"]] * 3),
            Knob("n_rows", "semantic", doc.N_ROWS),
            Knob("n_checkbox_options", "semantic", doc.N_OPTS),
            Knob("deformation", "nuisance", ["flat", "curl 5 to 20 deg", "1 to 2 folds 10 to 35 deg plus curl up to 15 deg"]),
            Knob("camera", "nuisance", [f"elevation {a}-{b}, yaw +-{y}, roll +-{r}"
                                        for (a, b), y, r in zip(EL, YAW, ROLL)]),
            Knob("lighting", "nuisance", ["two area lights", "area plus sun", "one dim lamp"]),
            Knob("paper_material", "nuisance", ROUGH),
            Knob("desk_and_props", "nuisance", ["plain desk", "wood, 0 to 1 props off the page",
                                                "wood, 1 to 2 props over the margins"]),
            Knob("tick_style", "nuisance", TICKS),
            Knob("font", "nuisance", FONTS),
            Knob("date_format", "nuisance", DATES),
            Knob("post_processing", "nuisance", ["none", "blur 0-0.8, JPEG 80-95",
                                                 "blur 0.4-1.0, JPEG 65-85, noise"]),
        ]

    def sample_content(self, seed: int, level: int) -> tuple[doc.Content, doc.Style]:
        """Content (semantic stream) and style (nuisance stream) of sample_spec(seed, level),
        without the scene; every answer depends on the content alone."""
        c = doc.sample_content(random.Random(f"doc3d-content-{seed}-{level}"), level)
        r = random.Random(f"doc3d-style-{seed}-{level}")
        return c, doc.Style(font=r.choice(FONTS[level]), tick=r.choice(TICKS[level]),
                            date_format=r.choice(DATES[level]))

    def sample_spec(self, seed: int, level: int) -> Doc3dSpec:
        c, style = self.sample_content(seed, level)
        s = None
        for attempt in range(ATTEMPTS[level]):
            rng = random.Random(f"doc3d-scene-{seed}-{level}-{attempt}")
            s = Doc3dSpec(seed=seed, level=level, content=c, style=style,
                          scene=_sample_scene(rng, level, c, style))
            s = _zoom_for_text(s)
            if _precheck(s):
                break
        return s

    # ------------------------------------------------------------ render

    def _photo(self, s: Doc3dSpec, texture: Image.Image, uvm: dict) -> Image.Image:
        sc = s.scene
        if self.backend == "preview":
            arr = geo.preview(sc, np.asarray(texture), s.seed, uvm)
        else:
            arr = self._blender(s, texture)
        nrng = np.random.default_rng(s.seed)
        if sc.blur > 0:
            arr = cv2.GaussianBlur(arr, (0, 0), sc.blur)
        if sc.noise > 0:
            arr = arr + nrng.normal(0, sc.noise, arr.shape).astype(np.float32)
        img = Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=sc.jpeg_quality)
        return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")

    def _blender(self, s: Doc3dSpec, texture: Image.Image) -> np.ndarray:
        sc = s.scene
        vs, Y, Z = geo.curve(sc)
        us = np.linspace(0, sc.page_w, 9)
        verts, uvs, faces = [], [], []
        for j, v in enumerate(vs):
            for i, u in enumerate(us):
                verts.append([(u - sc.page_w / 2) / 1000, Y[j] / 1000, Z[j] / 1000])
                uvs.append([u / sc.page_w, 1 - v / sc.page_h])
        nu = len(us)
        for j in range(len(vs) - 1):
            for i in range(nu - 1):
                a = j * nu + i
                faces.append([a, a + 1, a + nu + 1, a + nu])
        with tempfile.TemporaryDirectory(prefix="vtfdoc-") as tmp:
            tmp = Path(tmp)
            texture.convert("RGB").save(tmp / "page.png")
            job = {"verts": verts, "uvs": uvs, "faces": faces, "texture": str(tmp / "page.png"),
                   "paper_tint": list(sc.paper_tint), "roughness": sc.roughness,
                   "clearcoat": sc.clearcoat, "desk_z": geo.DESK_Z / 1000,
                   "desk_a": list(sc.desk_color_a), "desk_b": list(sc.desk_color_b),
                   "desk_grain_scale": 40.0 / sc.desk_grain,
                   "props": [{"center": [p.center[0] / 1000, p.center[1] / 1000],
                              "half": [p.half[0] / 1000, p.half[1] / 1000],
                              "height": p.height / 1000, "z0": p.z0 / 1000,
                              "rot": math.radians(p.rot_deg), "color": list(p.color)}
                             for p in sc.props],
                   "lights": [{"pos": [x / 1000 for x in L.pos], "size": L.size / 1000,
                               "color": list(L.color),
                               "power": 60.0 * L.power * (np.linalg.norm(L.pos) / 1000) ** 2}
                              for L in sc.lights],
                   "world_strength": 0.6 * sc.ambient, "exposure": 0.0,
                   "lens_mm": sc.lens_mm, "cam_axes": geo.cam_axes(sc).tolist(),
                   "cam_pos": [x / 1000 for x in sc.cam_pos], "res": list(sc.res),
                   "samples": sc.samples, "seed": s.seed,
                   "threads": int(os.getenv("VTF_BLENDER_THREADS", "8")),
                   "out_path": str(tmp / "render.png")}
            (tmp / "job.json").write_text(json.dumps(job))
            p = subprocess.run([_blender(), "-b", "--factory-startup", "-noaudio", "-P", str(SCRIPT),
                                "--", str(tmp / "job.json")], capture_output=True, text=True,
                               timeout=1800)
            if p.returncode != 0 or not (tmp / "render.png").exists():
                raise RuntimeError(f"Blender failed ({p.returncode}): {p.stdout[-1500:]}\n{p.stderr[-1500:]}")
            return np.asarray(Image.open(tmp / "render.png").convert("RGB"), np.float32)

    def render(self, s: Doc3dSpec, overrides: dict[str, str] | None = None,
               toggles: set[str] | None = None) -> Render:
        """overrides/toggles tamper with the printed page (negative tests only)."""
        key = hashlib.sha256((s.model_dump_json() + self.backend + json.dumps(
            [sorted((overrides or {}).items()), sorted(toggles or [])])).encode()).hexdigest()
        if key in self._cache:
            return self._cache[key]
        W, H, slots = doc.layout(s.content, s.style)
        tex = doc.render_texture(W, H, slots, s.style, overrides, toggles)
        uvm = geo.uv_map(s.scene)
        r = Render(self._photo(s, tex, uvm), {"uv": uvm, "backend": self.backend})
        if len(self._cache) > 4:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = r
        return r

    # ------------------------------------------------------------ questions

    def families(self) -> list[Family]:
        num = "Finish with a line 'Answer: <number>'."
        lab = "Finish with a line 'Answer: <text>'."
        t = lambda s: s.content.targets  # noqa: E731
        items = lambda s: s.content.items  # noqa: E731

        def field_q(s):
            c = s.content
            f = c.targets.text_field
            what = {"doc_no": doc.NO_LABEL[c.doc_type], "issuer": doc.ISSUER_Q[c.doc_type],
                    "date": "date (answer as YYYY-MM-DD)"}[f]
            return f"What is the {what} on this {c.doc_type}? {lab}"

        def lookup_q(s):
            col = "Qty" if t(s).lookup_col == "qty" else "Unit price (in dollars)"
            return f"In the item table, what is the {col} of '{items(s)[t(s).lookup_item].name}'? {num}"

        def lookup_a(s):
            it = items(s)[t(s).lookup_item]
            return (float(it.qty) if t(s).lookup_col == "qty" else float(Decimal(it.unit)), "")

        def subset_q(s):
            names = [f"'{items(s)[i].name}'" for i in t(s).subset]
            joined = ", ".join(names[:-1]) + " and " + names[-1]
            return f"What is the combined Amount of {joined}, in dollars? {num}"

        def diff_q(s):
            a, b = t(s).diff
            return (f"How much greater is the Amount of '{items(s)[a].name}' than the Amount of "
                    f"'{items(s)[b].name}', in dollars? {num}")

        def group(s, gi):
            return s.content.groups[gi]

        return [
            Family("read_text_field", "read_printed_field", "label", field_q,
                   lambda s: getattr(s.content, s.content.targets.text_field)),
            Family("read_total", "read_printed_field", "number_unit",
                   lambda s: f"What is the Total on this {s.content.doc_type}, in dollars? {num}",
                   lambda s: (float(doc.total(s.content)), ""), lambda s: 0.005),
            Family("table_lookup", "table_cell_lookup", "number_unit", lookup_q, lookup_a,
                   lambda s: 0.0 if s.content.targets.lookup_col == "qty" else 0.005),
            Family("subset_sum", "arithmetic_over_line_items", "number_unit", subset_q,
                   lambda s: (float(sum(doc.amount(items(s)[i]) for i in t(s).subset)), ""),
                   lambda s: 0.005),
            Family("amount_difference", "arithmetic_over_line_items", "number_unit", diff_q,
                   lambda s: (float(doc.amount(items(s)[t(s).diff[0]]) - doc.amount(items(s)[t(s).diff[1]])), ""),
                   lambda s: 0.005),
            Family("row_count", "arithmetic_over_line_items", "number_unit",
                   lambda s: "How many item rows are in the table, not counting the header or the "
                             f"Subtotal, Tax and Total lines? {num}",
                   lambda s: (float(len(items(s))), "")),
            Family("checkbox_state", "checkbox_state", "yes_no",
                   lambda s: f"Under '{group(s, t(s).check_group).label}', is "
                             f"'{group(s, t(s).check_group).options[t(s).check_option]}' ticked? "
                             "Finish with a line 'Answer: yes' or 'Answer: no'.",
                   lambda s: "yes" if t(s).check_option == group(s, t(s).check_group).ticked else "no"),
            Family("checked_option", "checkbox_state", "label",
                   lambda s: f"Which option is ticked under '{group(s, t(s).choice_group).label}'? {lab}",
                   lambda s: group(s, t(s).choice_group).options[group(s, t(s).choice_group).ticked]),
        ]

    def domain_checks(self, s: Doc3dSpec, r: Render) -> list[CheckResult]:
        return gates.check_all(s, r)
