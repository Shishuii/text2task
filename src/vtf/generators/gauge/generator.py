"""Analog pressure gauge generator: spec -> image, questions, answers, domain checks."""
from __future__ import annotations

import io
import math
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render

# (min, max, major_step, unit) scale presets, grouped by difficulty
SCALES = {
    0: [(0, 100, 10, "psi"), (0, 10, 1, "bar")],
    1: [(0, 160, 20, "psi"), (0, 16, 2, "bar"), (0, 600, 100, "kPa")],
    2: [(0, 25, 5, "bar"), (0, 2.5, 0.5, "MPa"), (0, 400, 50, "kPa")],
}
MINOR_PER_MAJOR = {0: [2], 1: [4, 5], 2: [5, 10]}


class GaugeSpec(BaseModel):
    seed: int
    level: int
    label: str
    unit: str
    vmin: float
    vmax: float
    major_step: float
    minor_per_major: int
    value: float
    safe_lo: float
    safe_hi: float
    size_px: int = 512
    start_deg: float = -135.0  # clockwise from 12 o'clock
    sweep_deg: float = 270.0
    blur: float = 0.0          # nuisance
    jpeg_quality: int = 95     # nuisance

    @property
    def minor_step(self) -> float:
        return self.major_step / self.minor_per_major

    def angle_for(self, v: float) -> float:
        return self.start_deg + (v - self.vmin) / (self.vmax - self.vmin) * self.sweep_deg


def _fmt(v: float) -> str:
    return f"{v:g}"


class GaugeGenerator:
    name = "analog_gauge"
    version = "0.1.0"
    meta = {"domain": "meter reading", "image": "flat 2D drawing, one 512 px dial",
            "description": "Single analog pressure gauge with a green safe band; read the needle, "
                           "the scale division and the in-band decision.",
            "tags": ["gauge", "2d", "single"], "status": "verified", "requires": [],
            "contract_test": "tests/test_gauge_contract.py"}

    def knobs(self) -> list[Knob]:
        return [
            Knob("scale_preset", "semantic", [SCALES[0], SCALES[1], SCALES[2]]),
            Knob("minor_per_major", "semantic", [MINOR_PER_MAJOR[k] for k in (0, 1, 2)]),
            Knob("needle_snap", "semantic", ["minor tick", "half minor", "continuous"]),
            Knob("blur", "nuisance", [0.0, 0.8, 1.6]),
            Knob("jpeg_quality", "nuisance", [95, 70, 40]),
        ]

    def sample_spec(self, seed: int, level: int, scale: tuple | None = None) -> GaugeSpec:
        """`scale` = (vmin, vmax, major_step, unit) pins the scale (used by the panel generator).
        Omitted, the scale is drawn from SCALES[level] exactly as before."""
        rng = random.Random(seed)
        vmin, vmax, major, unit = scale if scale is not None else rng.choice(SCALES[level])
        mpm = rng.choice(MINOR_PER_MAJOR[level])
        minor = major / mpm
        n_major = round((vmax - vmin) / major)
        a = rng.randint(1, max(1, n_major // 3))
        b = rng.randint(2, max(2, n_major // 2))
        lo, hi = vmin + a * major, min(vmax - major, vmin + (a + b) * major)
        tol = 0.5 * minor
        want_in = rng.random() < 0.5  # balance the in_band answers 50/50
        for _ in range(1000):  # ambiguity guard: never sit within tolerance of a band edge
            if level == 0:
                v = vmin + rng.randint(0, round((vmax - vmin) / minor)) * minor
            elif level == 1:
                v = vmin + rng.randint(0, round((vmax - vmin) / (minor / 2))) * (minor / 2)
            else:
                v = rng.uniform(vmin, vmax)
            v = round(v, 4)
            if abs(v - lo) > tol and abs(v - hi) > tol and (lo <= v <= hi) == want_in:
                break
        return GaugeSpec(
            seed=seed, level=level, label=f"PI-{rng.randint(100, 999)}", unit=unit,
            vmin=vmin, vmax=vmax, major_step=major, minor_per_major=mpm, value=v,
            safe_lo=lo, safe_hi=hi, blur=[0.0, 0.8, 1.6][level],
            jpeg_quality=[95, 70, 40][level],
        )

    def render(self, s: GaugeSpec) -> Render:
        img, aux = self.draw(s)
        # nuisance degradations (recorded in the spec, never affect answers)
        if s.blur > 0:
            img = img.filter(ImageFilter.GaussianBlur(s.blur))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=s.jpeg_quality)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        return Render(img, aux)

    def draw(self, s: GaugeSpec, needle: bool = True) -> tuple[Image.Image, dict]:
        """Clean drawing with no nuisance applied. `needle=False` leaves the needle and hub off."""
        S = s.size_px
        cx = cy = S / 2
        R = 0.45 * S
        img = Image.new("RGB", (S, S), (236, 236, 232))
        d = ImageDraw.Draw(img)

        def pt(theta_deg: float, r: float) -> tuple[float, float]:
            t = math.radians(theta_deg)
            return cx + r * math.sin(t), cy - r * math.cos(t)

        d.ellipse([cx - R - 10, cy - R - 10, cx + R + 10, cy + R + 10], fill=(60, 60, 60))
        d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=(255, 255, 255))
        # safe band arc (Pillow angles: 0 = 3 o'clock, clockwise)
        rb = 0.83 * R
        d.arc([cx - rb, cy - rb, cx + rb, cy + rb],
              start=s.angle_for(s.safe_lo) - 90, end=s.angle_for(s.safe_hi) - 90,
              fill=(40, 170, 70), width=int(0.06 * R))
        # ticks
        n_minor = round((s.vmax - s.vmin) / s.minor_step)
        font = ImageFont.load_default(size=int(0.065 * S))
        for k in range(n_minor + 1):
            v = s.vmin + k * s.minor_step
            th = s.angle_for(v)
            major = k % s.minor_per_major == 0
            r0 = 0.92 * R - (0.12 * R if major else 0.06 * R)
            d.line([pt(th, r0), pt(th, 0.92 * R)], fill=(20, 20, 20), width=3 if major else 1)
            if major:
                x, y = pt(th, 0.66 * R)
                d.text((x, y), _fmt(v), fill=(20, 20, 20), font=font, anchor="mm")
        small = ImageFont.load_default(size=int(0.05 * S))
        d.text(pt(180, 0.30 * R), s.unit, fill=(20, 20, 20), font=small, anchor="mm")
        d.text(pt(180, 0.48 * R), s.label, fill=(20, 20, 20), font=small, anchor="mm")
        # needle and hub
        th = s.angle_for(s.value)
        if needle:
            d.line([pt(th + 180, 0.10 * R), pt(th, 0.85 * R)], fill=(150, 0, 0), width=5)
            d.ellipse([cx - 0.06 * R, cy - 0.06 * R, cx + 0.06 * R, cy + 0.06 * R],
                      fill=(30, 30, 30))
        minor_px = 0.92 * R * math.radians(s.sweep_deg / n_minor)
        return img, {"center": (cx, cy), "radius": R, "needle_deg": th, "minor_tick_px": minor_px}

    def families(self) -> list[Family]:
        return [
            Family("read_value", "read", "number_unit",
                   lambda s: f"What does pressure gauge {s.label} read? "
                             f"Finish with a line 'Answer: <number> <unit>'.",
                   lambda s: (s.value, s.unit),
                   lambda s: 0.5 * s.minor_step),
            Family("minor_division", "scale understanding", "number_unit",
                   lambda s: f"What is the value of one minor (smallest) division on gauge "
                             f"{s.label}? Finish with a line 'Answer: <number> <unit>'.",
                   lambda s: (s.minor_step, s.unit),
                   lambda s: 1e-6),
            Family("in_band", "threshold decision", "yes_no",
                   lambda s: f"Is gauge {s.label} reading inside its green safe band? "
                             f"Finish with a line 'Answer: yes' or 'Answer: no'.",
                   lambda s: "yes" if s.safe_lo <= s.value <= s.safe_hi else "no"),
        ]

    def domain_checks(self, s: GaugeSpec, r: Render) -> list[CheckResult]:
        """Re-measure the image with classical CV, independent of any model."""
        gray = cv2.cvtColor(np.asarray(r.image), cv2.COLOR_RGB2GRAY).astype(np.float32)
        cx, cy = r.aux["center"]
        R = r.aux["radius"]
        radii = np.linspace(0.15 * R, 0.55 * R, 25)  # inside the numerals, outside the hub
        thetas = np.arange(s.start_deg - 5, s.start_deg + s.sweep_deg + 5, 0.25)
        t = np.radians(thetas)[:, None]
        xs = (cx + radii[None, :] * np.sin(t)).round().astype(int)
        ys = (cy - radii[None, :] * np.cos(t)).round().astype(int)
        darkness = (255 - gray[ys, xs]).mean(axis=1)
        found = float(thetas[int(darkness.argmax())])
        deg_per_minor = s.sweep_deg / round((s.vmax - s.vmin) / s.minor_step)
        err = abs(found - r.aux["needle_deg"])
        margin = min(abs(s.value - s.safe_lo), abs(s.value - s.safe_hi))
        return [
            CheckResult("needle_recovered", err <= 0.25 * deg_per_minor,
                        {"found_deg": found, "spec_deg": r.aux["needle_deg"], "err_deg": err}),
            CheckResult("ticks_legible", r.aux["minor_tick_px"] >= 4.0,
                        {"minor_tick_px": r.aux["minor_tick_px"]}),
            CheckResult("band_margin", margin > 0.5 * s.minor_step, {"margin": margin}),
        ]
