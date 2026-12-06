"""Photoreal analog gauge: the 2D dial becomes a texture in a Blender (Cycles) scene with a metal
housing, glass cover, 3D needle, wall, pipe, area lights and a varied camera.

Answers still come only from the gauge spec. Blender exports the exact projection of the needle's
plane, so the needle angle is re-measured in the rendered photo (rays cast in dial coordinates,
mapped through that homography), the same way as the 2D panel check.

Needs Blender 4.2+: set BLENDER=/path/to/blender (the cluster worker image sets it).
"""
from __future__ import annotations

import io
import json
import math
import os
import random
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.gauge.generator import GaugeGenerator, GaugeSpec

SCRIPT = Path(__file__).with_name("blender_scene.py")
TEX_PX = 512        # dial texture size, same as the 2D gauge
TEX_M = 0.1111      # metres spanned by the texture: dial radius 0.45 * TEX_M = 0.05 m
HOUSING_M = 2 * 1.17 * 0.45 * TEX_M  # outer diameter of the bezel
RES = 768
GAUGE = GaugeGenerator()

CAM_AZ = [10, 30, 42]        # max |azimuth| in degrees, per level
CAM_EL = [8, 22, 35]         # max |elevation|
ROLL = [0, 6, 12]
FILL = [(0.6, 0.8), (0.5, 0.8), (0.45, 0.8)]   # housing width as a fraction of the frame
EXPOSURE = [(0.0, 0.3), (-0.5, 0.3), (-0.8, 0.3)]
GLASS = [0.0, 1.0, 1.0]      # probability of a glass cover
GLARE = [0.0, 0.4, 0.5]      # probability of a strong light near the mirror direction
DOF = [None, None, (8.0, 16.0)]
JPEG = [95, 90, 82]
SAMPLES = 64
CASES = {"chrome": ((0.8, 0.8, 0.8), 1.0, 0.15), "black": ((0.02, 0.02, 0.02), 0.0, 0.45),
         "brass": ((0.8, 0.6, 0.3), 1.0, 0.25)}
WALLS = [((0.55, 0.5, 0.42), (0.7, 0.66, 0.58)), ((0.32, 0.4, 0.36), (0.42, 0.5, 0.45)),
         ((0.3, 0.33, 0.4), (0.4, 0.43, 0.5)), ((0.35, 0.35, 0.35), (0.5, 0.5, 0.48))]
NEEDLES = [(0.12, 0.0, 0.0), (0.01, 0.01, 0.01), (0.06, 0.004, 0.0)]  # linear RGB


class Scene3D(BaseModel):
    res: int
    samples: int
    exposure: float
    needle_z: float
    needle_w: float
    needle_color: tuple[float, float, float]
    case_color: tuple[float, float, float]
    case_metallic: float
    case_roughness: float
    glass: bool
    glass_reflect: float
    glass_roughness: float
    wall_noise_scale: float
    wall_color_a: tuple[float, float, float]
    wall_color_b: tuple[float, float, float]
    pipe_color: tuple[float, float, float]
    world_color: tuple[float, float, float]
    world_strength: float
    lights: list[dict]
    lens_mm: float
    cam_az: float
    cam_el: float
    cam_dist: float
    cam_target: tuple[float, float, float]
    cam_roll: float
    dof_fstop: float | None


class Gauge3DSpec(BaseModel):
    seed: int
    level: int
    gauge: GaugeSpec          # semantic: every answer comes from here
    scene: Scene3D            # nuisance: camera, light, materials, glass
    jpeg_quality: int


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


def _min_scale(H: np.ndarray, pts: np.ndarray) -> float:
    """Smallest singular value of the homography's Jacobian over the given points."""
    out = []
    for x, y in pts:
        p = cv2.perspectiveTransform(np.array([[[x, y]], [[x + 1, y]], [[x, y + 1]]], np.float64), H)
        J = np.stack([p[1, 0] - p[0, 0], p[2, 0] - p[0, 0]], axis=1)
        out.append(np.linalg.svd(J, compute_uv=False).min())
    return float(min(out))


class Gauge3DGenerator:
    name = "gauge_3d"
    version = "0.1.0"
    meta = {"domain": "meter reading", "image": "photoreal Blender render, one gauge",
            "description": "Single analog pressure gauge on a wall with housing, glass, lights and "
                           "a varied camera; same dial and answers as analog_gauge.",
            "tags": ["gauge", "3d", "photoreal", "blender"], "status": "verified",
            "requires": ["blender>=4.2"], "contract_test": "tests/test_gauge3d_contract.py"}

    def knobs(self) -> list[Knob]:
        return [
            Knob("scale_preset", "semantic", ["level 0 scales", "level 1 scales", "level 2 scales"]),
            Knob("needle_snap", "semantic", ["minor tick", "half minor", "continuous"]),
            Knob("camera_max_az_el", "nuisance", list(zip(CAM_AZ, CAM_EL))),
            Knob("glass_probability", "nuisance", GLASS),
            Knob("glare_probability", "nuisance", GLARE),
            Knob("exposure", "nuisance", EXPOSURE),
            Knob("depth_of_field", "nuisance", DOF),
            Knob("materials", "nuisance", [list(CASES), "4 wall paints", "3 needle colours"]),
        ]

    def sample_spec(self, seed: int, level: int) -> Gauge3DSpec:
        rng = random.Random(seed)
        g = GAUGE.sample_spec(rng.randrange(2**31), level).model_copy(
            update={"size_px": TEX_PX, "blur": 0.0, "jpeg_quality": 95})
        az = rng.uniform(-CAM_AZ[level], CAM_AZ[level])
        el = rng.uniform(-CAM_EL[level], CAM_EL[level])
        # legibility by construction: minor ticks >= 4.5 px after foreshortening
        n_minor = round((g.vmax - g.vmin) / g.minor_step)
        cos_t = math.cos(math.radians(az)) * math.cos(math.radians(el))
        r_px_per_fill = 0.45 * TEX_M / HOUSING_M * RES   # dial radius in px per unit fill
        f_min = 4.5 / (0.92 * r_px_per_fill * math.radians(g.sweep_deg / n_minor) * cos_t)
        lo, hi = FILL[level]
        fill = rng.uniform(min(max(lo, f_min), hi), hi)
        lens = rng.uniform(35, 70)
        dist = HOUSING_M * lens / (36.0 * fill)
        case_name = rng.choice(sorted(CASES))
        cc, cm, cr = CASES[case_name]
        wa, wb = rng.choice(WALLS)
        # key light in front, somewhat off-axis
        ka, ke, kd = rng.uniform(-60, 60), rng.uniform(10, 60), rng.uniform(0.6, 1.2)
        key = {"pos": [kd * math.sin(math.radians(ka)) * math.cos(math.radians(ke)),
                       kd * math.sin(math.radians(ke)),
                       kd * math.cos(math.radians(ka)) * math.cos(math.radians(ke))],
               "power": rng.uniform(5, 16) * kd ** 2, "size": rng.uniform(0.3, 0.8),
               "color": [1.0, rng.uniform(0.9, 1.0), rng.uniform(0.8, 1.0)]}
        lights = [key]
        if rng.random() < GLARE[level]:  # near the mirror direction of the camera: a glass highlight
            ma, me = -az + rng.uniform(-8, 8), -el + rng.uniform(-8, 8)
            md = rng.uniform(0.5, 1.0)
            lights.append({"pos": [md * math.sin(math.radians(ma)) * math.cos(math.radians(me)),
                                   md * math.sin(math.radians(me)),
                                   md * math.cos(math.radians(ma)) * math.cos(math.radians(me))],
                           "power": rng.uniform(1.5, 5) * md ** 2, "size": rng.uniform(0.1, 0.3),
                           "color": [1, 1, 1]})
        glass = rng.random() < GLASS[level]
        jitter = 0.1 * 0.45 * TEX_M
        scene = Scene3D(
            res=RES, samples=SAMPLES, exposure=rng.uniform(*EXPOSURE[level]),
            needle_z=0.002, needle_w=0.0016, needle_color=rng.choice(NEEDLES),
            case_color=cc, case_metallic=cm, case_roughness=cr,
            glass=glass, glass_reflect=rng.uniform(0.3, 0.8) if glass else 0.0,
            glass_roughness=rng.uniform(0.0, 0.08),
            wall_noise_scale=rng.uniform(3, 30), wall_color_a=wa, wall_color_b=wb,
            pipe_color=rng.choice([(0.6, 0.6, 0.6), (0.15, 0.25, 0.5), (0.5, 0.1, 0.08)]),
            world_color=(rng.uniform(0.7, 1), rng.uniform(0.7, 1), rng.uniform(0.7, 1)),
            world_strength=rng.uniform(0.15, 0.5), lights=lights, lens_mm=lens,
            cam_az=az, cam_el=el, cam_dist=dist,
            cam_target=(rng.uniform(-jitter, jitter), rng.uniform(-jitter, jitter), 0.0),
            cam_roll=rng.uniform(-ROLL[level], ROLL[level]),
            dof_fstop=rng.uniform(*DOF[level]) if DOF[level] else None)
        return Gauge3DSpec(seed=seed, level=level, gauge=g, scene=scene, jpeg_quality=JPEG[level])

    def render(self, s: Gauge3DSpec) -> Render:
        with tempfile.TemporaryDirectory(prefix="vtf3d-") as tmp:
            tmp = Path(tmp)
            tex, _ = GAUGE.draw(s.gauge, needle=False)
            tex.save(tmp / "dial.png")
            job = {"scene": {**s.scene.model_dump(), "needle_deg": s.gauge.angle_for(s.gauge.value)},
                   "seed": s.seed, "texture_px": TEX_PX, "texture_m": TEX_M,
                   "dial_texture": str(tmp / "dial.png"), "out_path": str(tmp / "render.png"),
                   "aux_path": str(tmp / "aux.json"), "mask_dir": str(tmp / "mask"),
                   "threads": int(os.getenv("VTF_BLENDER_THREADS", "8"))}
            (tmp / "job.json").write_text(json.dumps(job))
            p = subprocess.run([_blender(), "-b", "--factory-startup", "-noaudio",
                                "-P", str(SCRIPT), "--", str(tmp / "job.json")],
                               capture_output=True, text=True, timeout=1200)
            if p.returncode != 0 or not (tmp / "render.png").exists():
                raise RuntimeError(f"Blender failed ({p.returncode}): {p.stdout[-1500:]}\n"
                                   f"{p.stderr[-1500:]}")
            img = Image.open(tmp / "render.png").convert("RGB")
            proj = json.loads((tmp / "aux.json").read_text())
            masks = sorted((tmp / "mask").glob("needle_mask_*.png"))
            mask = (np.asarray(Image.open(masks[0]).convert("L"), np.float32) / 255.0
                    if masks else np.zeros(img.size[::-1], np.float32))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=s.jpeg_quality)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        grid = np.array(proj["grid_px"], np.float64)
        Hn, _ = cv2.findHomography(grid, np.array(proj["needle_plane"])[:, :2])
        Hd, _ = cv2.findHomography(grid, np.array(proj["dial_plane"])[:, :2])
        return Render(img, {"H_needle": Hn.tolist(), "H_dial": Hd.tolist(),
                            "rim_image": proj["rim_image"], "needle_mask": mask})

    def families(self) -> list[Family]:
        read, minor, band = GAUGE.families()
        return [
            Family("read_value", read.skill, read.answer_type,
                   lambda s: f"What does pressure gauge {s.gauge.label} in this photo read? "
                             "Finish with a line 'Answer: <number> <unit>'.",
                   lambda s: read.program(s.gauge), lambda s: read.tolerance(s.gauge)),
            Family("minor_division", minor.skill, minor.answer_type,
                   lambda s: "What is the value of one minor (smallest) division on the gauge in "
                             "this photo? Finish with a line 'Answer: <number> <unit>'.",
                   lambda s: minor.program(s.gauge), lambda s: minor.tolerance(s.gauge)),
            Family("in_band", band.skill, band.answer_type,
                   lambda s: "Is the gauge in this photo reading inside its green safe band? "
                             "Finish with a line 'Answer: yes' or 'Answer: no'.",
                   lambda s: band.program(s.gauge)),
        ]

    def domain_checks(self, s: Gauge3DSpec, r: Render) -> list[CheckResult]:
        img = np.asarray(r.image)
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32)
        Hn = np.array(r.aux["H_needle"])
        Hd = np.array(r.aux["H_dial"])
        g = s.gauge
        S = TEX_PX
        cx = cy = S / 2
        R = 0.45 * S
        n_minor = round((g.vmax - g.vmin) / g.minor_step)
        want = g.angle_for(g.value)
        # Needle gate, two parts. Geometry: the needle's object mask from the renderer, taken back
        # to dial coordinates through the needle-plane homography; shadows and reflections cannot
        # move it. Visibility: in the photo itself the needle must stand out from the dial beside it,
        # so a needle washed out by glare or darkness drops the scene.
        mask = r.aux["needle_mask"]
        ys, xs = np.nonzero(mask > 0.5)
        found, err, contrast, n_px = float("nan"), float("inf"), 0.0, 0
        if len(xs) >= 30:
            uv = cv2.perspectiveTransform(np.stack([xs, ys], -1).reshape(-1, 1, 2).astype(np.float64),
                                          np.linalg.inv(Hn)).reshape(-1, 2)
            dx, dy = uv[:, 0] - cx, cy - uv[:, 1]
            rad = np.hypot(dx, dy) / R
            keep = (rad > 0.25) & (rad < 0.85)          # off the hub, tail excluded
            n_px = int(keep.sum())
            if n_px >= 20:
                ang = np.arctan2(dx[keep], dy[keep])
                found = float(np.degrees(np.arctan2(np.sin(ang).mean(), np.cos(ang).mean())))
                err = abs((found - want + 180) % 360 - 180)
                needle_gray = float(np.median(gray[ys[keep], xs[keep]]))
                rr = np.linspace(0.35 * R, 0.75 * R, 15)
                sides = []
                for off in (-7.0, 7.0):  # dial just beside the needle, both sides; one may be shadowed
                    a = np.radians(found + off)
                    p = np.stack([cx + rr * np.sin(a), cy - rr * np.cos(a)], -1).reshape(-1, 1, 2)
                    q = cv2.perspectiveTransform(p, Hn).reshape(-1, 2)
                    sides.append(float(np.median(cv2.remap(
                        gray, q[:, 0:1].astype(np.float32), q[:, 1:2].astype(np.float32),
                        cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE))))
                contrast = max(sides) - needle_gray
        rim = np.array(r.aux["rim_image"])
        res = img.shape[0]
        in_frame = bool((rim[:, 0] > 1).all() and (rim[:, 0] < res - 2).all()
                        and (rim[:, 1] > 1).all() and (rim[:, 1] < res - 2).all()
                        and (rim[:, 2] > 0).all())
        ring = [(cx + 0.92 * R * math.sin(a), cy - 0.92 * R * math.cos(a))
                for a in np.radians(np.linspace(g.start_deg, g.start_deg + g.sweep_deg, 13))]
        tick_px = 0.92 * R * math.radians(g.sweep_deg / n_minor) * _min_scale(Hd, ring)
        margin = min(abs(g.value - g.safe_lo), abs(g.value - g.safe_hi))
        return [
            CheckResult("needle_recovered", err <= 0.25 * g.sweep_deg / n_minor,
                        {"found_deg": found, "spec_deg": want, "err_deg": err, "mask_px": n_px}),
            # 30 grey levels: about 12% of full range; below that a reader cannot reliably find
            # the needle against the dial (glare, dark exposure)
            CheckResult("needle_visible", contrast >= 30, {"contrast": contrast}),
            CheckResult("dial_in_frame", in_frame),
            CheckResult("ticks_legible", tick_px >= 4.0, {"min_minor_tick_px": tick_px}),
            CheckResult("band_margin", margin > 0.5 * g.minor_step, {"margin": margin}),
        ]
