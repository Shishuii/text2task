"""Graduated measuring cylinder with a concave meniscus.

Skills: read a linear scale at the bottom of the meniscus (not where the liquid climbs the
glass), know the scale's smallest division, and compute the volume still needed to reach a
mark. MeasureBench names the meniscus edge as a typical misreading; quotes are in `meta`.
"""
from __future__ import annotations

import random

import numpy as np
from PIL import Image, ImageDraw
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.common import contrast_map, degrade, font

# (capacity, major, minor) in mL
SCALES = {
    0: [(50, 10, 2), (100, 10, 2)],
    1: [(25, 5, 0.5), (100, 10, 1), (250, 50, 5), (10, 1, 0.2)],
    2: [(100, 10, 1), (500, 100, 5), (50, 5, 0.5), (10, 1, 0.1)],
}
SNAP = {0: 1.0, 1: 0.5, 2: 0.0}            # value snaps to this fraction of a minor (0 = none)
MENISCUS = {0: 0.3, 1: 1.0, 2: 1.6}        # meniscus rise at the glass, in minor divisions
W, H = 384, 800
XL, XR = 152.0, 236.0                      # inner walls
XC = (XL + XR) / 2
Y_ZERO, Y_CAP, Y_FLOOR = 700.0, 140.0, 712.0
BAND = 3.0                                 # px of dark meniscus band above the reading line
GLASS = (226, 236, 242)


class CylinderSpec(BaseModel):
    seed: int
    level: int
    capacity: float
    major: float
    minor: float
    volume: float
    target_mark: float
    meniscus_minor: float
    liquid: tuple[int, int, int] = (150, 190, 225)      # nuisance from here down
    background: tuple[int, int, int] = (236, 238, 236)
    ink: tuple[int, int, int] = (30, 30, 34)
    blur: float = 0.0
    jpeg_quality: int = 95
    noise_sd: float = 0.0

    @property
    def px_per_ml(self) -> float:
        return (Y_ZERO - Y_CAP) / self.capacity

    def y_of(self, v: float) -> float:
        return Y_ZERO - v * self.px_per_ml

    @property
    def minor_px(self) -> float:
        return self.minor * self.px_per_ml


def _darker(c, k=0.55):
    return tuple(int(x * k) for x in c)


class CylinderGenerator:
    name = "measuring_cylinder"
    version = "0.1.0"
    meta = {
        "domain": "meter reading",
        "image": "flat 2D drawing, 384 x 800 px graduated cylinder",
        "description": "Graduated cylinder with a concave meniscus; read the volume at the "
                       "bottom of the meniscus, state the smallest division, and compute how "
                       "much to add to reach a mark.",
        "tags": ["meter", "lab", "linear", "meniscus", "2d"], "status": "verified",
        "requires": [], "contract_test": "tests/test_cylinder_contract.py",
        "readout": "linear",
        "prior_work": [
            {"source": "measurebench_page", "title": "MeasureBench project page",
             "url": "https://flageval-baai.github.io/MeasureBenchPage/",
             "quote": "wrong minor-tick count or reading the wrong edge of the meniscus",
             "used_for": "a visible meniscus whose glass edge gives a wrong reading, and a "
                         "minor-division question"},
            {"source": "measurebench", "title": "MeasureBench (CVPR 2026)",
             "url": "https://arxiv.org/abs/2510.26865",
             "quote": "Linear: Instruments with linear scales and no pointers",
             "used_for": "linear readout class; measuring cylinders are in its synthetic set"},
        ],
    }

    def knobs(self) -> list[Knob]:
        return [
            Knob("scales", "semantic", [SCALES[k] for k in (0, 1, 2)]),
            Knob("value_snap", "semantic", ["minor tick", "half minor", "continuous"]),
            Knob("meniscus_rise_minor", "nuisance", [MENISCUS[k] for k in (0, 1, 2)]),
            Knob("liquid_colour", "nuisance", ["blue", "blue, green or amber",
                                               "blue, green or amber"]),
            Knob("blur", "nuisance", [0.0, 0.5, 0.9]),
            Knob("jpeg_quality", "nuisance", [95, 80, 60]),
        ]

    def sample_spec(self, seed: int, level: int) -> CylinderSpec:
        rng = random.Random(seed)
        cap, major, minor = rng.choice(SCALES[level])
        snap = SNAP[level] * minor
        v = rng.uniform(0.15 * cap, cap - 2 * major)
        if snap:
            v = round(v / snap) * snap
        v = round(v, 4)
        marks = [major * k for k in range(1, round(cap / major) + 1) if major * k > v + minor]
        target = marks[rng.randrange(min(2, len(marks)))]
        liquids = [(150, 190, 225), (150, 205, 160), (225, 190, 120)]
        return CylinderSpec(
            seed=seed, level=level, capacity=cap, major=major, minor=minor, volume=v,
            target_mark=target, meniscus_minor=MENISCUS[level],
            liquid=liquids[0] if level == 0 else rng.choice(liquids),
            background=rng.choice([(236, 238, 236), (214, 220, 226), (240, 234, 222)]),
            blur=[0.0, 0.5, 0.9][level], jpeg_quality=[95, 80, 60][level],
            noise_sd=[0.0, 2.0, 3.5][level])

    def render(self, s: CylinderSpec) -> Render:
        ss = 3
        o = (ss - 1) / 2

        def P(x, y):
            return x * ss + o, y * ss + o

        img = Image.new("RGB", (W * ss, H * ss), s.background)
        d = ImageDraw.Draw(img)
        # base and walls
        d.polygon([P(XL - 50, 760), P(XR + 50, 760), P(XR + 30, 724), P(XL - 30, 724)],
                  fill=(205, 215, 222))
        d.rectangle([*P(XL - 4, 50), *P(XR + 4, 724)], fill=(205, 215, 222))
        d.rectangle([*P(XL, 56), *P(XR, Y_FLOOR)], fill=GLASS)
        d.polygon([P(XR + 4, 50), P(XR + 16, 42), P(XR + 16, 50)], fill=(205, 215, 222))
        # liquid under a concave meniscus: lowest at the centre, climbing the glass
        yv = s.y_of(s.volume)
        rise = s.meniscus_minor * s.minor_px
        xs = np.linspace(XL, XR, 120)
        u = np.abs(xs - XC) / ((XR - XL) / 2)
        curve = yv - rise * u ** 3
        d.polygon([P(XL, Y_FLOOR), *[P(x, y) for x, y in zip(xs, curve)], P(XR, Y_FLOOR)],
                  fill=s.liquid)
        band = [P(x, y - BAND) for x, y in zip(xs, curve)] + \
               [P(x, y) for x, y in zip(xs[::-1], curve[::-1])]
        d.polygon(band, fill=_darker(s.liquid))
        # graduations on the left of the front face
        n = round(s.capacity / s.minor)
        per_major = round(s.major / s.minor)
        for k in range(1, n + 1):
            y = s.y_of(k * s.minor)
            major = k % per_major == 0
            half = per_major % 2 == 0 and k % (per_major // 2) == 0
            length = 34 if major else 26 if half else 18
            d.line([P(XL + 4, y), P(XL + 4 + length, y)], fill=s.ink,
                   width=(2 if major else 1) * ss)
            if major:
                d.text(P(XL - 10, y), f"{k * s.minor:g}", fill=s.ink, font=font(15 * ss),
                       anchor="rm")
        d.text(P(XL - 10, Y_CAP - 34), "mL", fill=s.ink, font=font(15 * ss), anchor="rm")
        d.text(P(XC + 14, 92), "IN 20°C", fill=s.ink, font=font(11 * ss), anchor="lm")
        img = img.resize((W, H), Image.LANCZOS)
        img = degrade(img, s.blur, s.jpeg_quality, s.noise_sd, seed=s.seed)
        return Render(img, {"reading_y": yv, "rise_px": rise, "minor_px": s.minor_px})

    def families(self) -> list[Family]:
        return [
            Family("read_volume", "read", "number_unit",
                   lambda s: "What volume of liquid does the measuring cylinder hold, in mL? "
                             "Finish with a line 'Answer: <number> mL'.",
                   lambda s: (s.volume, "mL"), lambda s: 0.5 * s.minor),
            Family("minor_division", "scale understanding", "number_unit",
                   lambda s: "What volume does one smallest division on this cylinder's scale "
                             "represent? Finish with a line 'Answer: <number> mL'.",
                   lambda s: (s.minor, "mL"), lambda s: 1e-6),
            Family("to_mark", "arithmetic", "number_unit",
                   lambda s: f"How much more liquid, in mL, must be added to reach the "
                             f"{s.target_mark:g} mL mark? Finish with a line "
                             "'Answer: <number> mL'.",
                   lambda s: (round(s.target_mark - s.volume, 4), "mL"),
                   lambda s: 0.5 * s.minor),
        ]

    def domain_checks(self, s: CylinderSpec, r: Render) -> list[CheckResult]:
        m = contrast_map(r.image, _darker(s.liquid), GLASS)

        def surface_y(x: float) -> float:
            """Top of the dark band in the columns at x, by the sub-pixel 0.5 crossing."""
            y0 = int(Y_CAP) - 20                     # below the printed text on the glass
            col = m[y0:int(Y_FLOOR) - 2, int(x) - 1:int(x) + 2].mean(axis=1)
            j = next((k for k in range(1, len(col) - 3) if col[k:k + 2].min() > 0.5), None)
            if j is None:
                return float("nan")
            return y0 + j - 1 + (0.5 - col[j - 1]) / max(col[j] - col[j - 1], 1e-6) + 0.25

        centre = surface_y(XC + 1) + BAND            # bottom of the meniscus band
        found = (Y_ZERO - centre) / s.px_per_ml
        err = abs(found - s.volume) if np.isfinite(found) else float("inf")
        u = 0.85
        edge = surface_y(XC + u * (XR - XL) / 2) + BAND  # right side: no graduations there
        rise = centre - edge
        want = s.meniscus_minor * s.minor_px * u ** 3  # from the spec, never from the render
        return [
            CheckResult("meniscus_bottom_recovered", err <= 0.25 * s.minor,
                        {"found_ml": found, "spec_ml": s.volume, "err_minor": err / s.minor}),
            CheckResult("meniscus_shape", bool(abs(rise - want) <= max(1.5, 0.3 * want)),
                        {"rise_px": rise, "expected_px": want}),
            CheckResult("ticks_legible", s.minor_px >= 4.0, {"minor_px": s.minor_px}),
        ]
