"""Liquid-in-glass thermometer with a Celsius scale on the left and Fahrenheit on the right.

Skills: map a liquid column (no pointer) onto a linear scale, pick the right one of two scales,
and make a threshold decision. MeasureBench classes these as linear instruments and reports that
models localise the indicator poorly; quotes are in `meta`.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.common import contrast_map, degrade, font

# (c_min, c_max, c_major, c_minor, f_major, f_minor)
SCALES = {
    0: [(-20, 50, 10, 2, 20, 5), (0, 70, 10, 2, 20, 5)],
    1: [(-30, 50, 10, 1, 20, 2), (-10, 110, 10, 1, 20, 2)],
    2: [(-30, 40, 10, 1, 10, 1), (-10, 60, 10, 1, 10, 1), (-40, 30, 10, 1, 10, 1)],
}
SNAP = {0: 1.0, 1: 0.5, 2: 0.0}  # value snaps to this fraction of a Celsius minor (0 = none)
TILT = {0: 0.0, 1: 0.0, 2: 3.0}
W, H = 360, 800
X0, Y_TOP, Y_BOT, Y_BULB = 180.0, 110.0, 670.0, 700.0  # scale from Y_BOT (c_min) to Y_TOP
GLASS = (232, 236, 238)


def c_to_f(c: float) -> float:
    return c * 9 / 5 + 32


class ThermoSpec(BaseModel):
    seed: int
    level: int
    c_min: float
    c_max: float
    c_major: float
    c_minor: float
    f_major: float
    f_minor: float
    value_c: float
    threshold_c: float
    liquid: tuple[int, int, int] = (200, 30, 35)       # nuisance from here down
    plate: tuple[int, int, int] = (248, 246, 240)
    background: tuple[int, int, int] = (190, 196, 200)
    ink: tuple[int, int, int] = (25, 25, 30)
    tilt_deg: float = 0.0
    highlight: bool = False
    blur: float = 0.0
    jpeg_quality: int = 95
    noise_sd: float = 0.0

    @property
    def px_per_c(self) -> float:
        return (Y_BOT - Y_TOP) / (self.c_max - self.c_min)

    def y_of_c(self, c: float) -> float:
        return Y_BOT - (c - self.c_min) * self.px_per_c

    @property
    def value_f(self) -> float:
        return c_to_f(self.value_c)


class ThermometerGenerator:
    name = "thermometer"
    version = "0.1.0"
    meta = {
        "domain": "meter reading",
        "image": "flat 2D drawing, 360 x 800 px liquid-in-glass thermometer",
        "description": "Thermometer with Celsius and Fahrenheit scales side by side; read the "
                       "liquid column in either unit and decide whether it is above a "
                       "threshold.",
        "tags": ["meter", "thermometer", "linear", "dual scale", "2d"], "status": "verified",
        "requires": [], "contract_test": "tests/test_thermometer_contract.py",
        "readout": "linear",
        "prior_work": [
            {"source": "measurebench", "title": "MeasureBench (CVPR 2026)",
             "url": "https://arxiv.org/abs/2510.26865",
             "quote": "Linear: Instruments with linear scales and no pointers",
             "used_for": "linear readout class; thermometers are in its synthetic set"},
            {"source": "measurebench_page", "title": "MeasureBench project page",
             "url": "https://flageval-baai.github.io/MeasureBenchPage/",
             "quote": "A consistent failure mode is indicator localization",
             "used_for": "the column top is the only indicator; gates guarantee it is exact"},
        ],
    }

    def knobs(self) -> list[Knob]:
        return [
            Knob("scales", "semantic", [SCALES[k] for k in (0, 1, 2)]),
            Knob("value_snap", "semantic", ["Celsius minor tick", "half minor", "continuous"]),
            Knob("tilt_max_deg", "nuisance", [TILT[k] for k in (0, 1, 2)]),
            Knob("liquid_colour", "nuisance", ["red", "red or blue", "red or blue"]),
            Knob("glass_highlight", "nuisance", [False, True, True]),
            Knob("blur", "nuisance", [0.0, 0.5, 0.9]),
            Knob("jpeg_quality", "nuisance", [95, 80, 60]),
        ]

    def sample_spec(self, seed: int, level: int) -> ThermoSpec:
        rng = random.Random(seed)
        cmin, cmax, cmaj, cmin_step, fmaj, fmin = rng.choice(SCALES[level])
        lo, hi = cmin + 2 * cmin_step, cmax - 2 * cmin_step
        want_above = rng.random() < 0.5
        for _ in range(1000):
            snap = SNAP[level] * cmin_step
            v = rng.uniform(lo, hi)
            if snap:
                v = round(v / snap) * snap
            v = round(v, 3)
            t = cmin + cmaj * rng.randint(1, round((cmax - cmin) / cmaj) - 1)
            if abs(v - t) > cmin_step and (v >= t) == want_above:
                break
        return ThermoSpec(
            seed=seed, level=level, c_min=cmin, c_max=cmax, c_major=cmaj, c_minor=cmin_step,
            f_major=fmaj, f_minor=fmin, value_c=v, threshold_c=t,
            liquid=(200, 30, 35) if level == 0 or rng.random() < 0.6 else (40, 80, 190),
            plate=rng.choice([(248, 246, 240), (236, 228, 210), (225, 232, 238)]),
            background=rng.choice([(190, 196, 200), (120, 100, 80), (210, 210, 205)]),
            tilt_deg=round(rng.uniform(-TILT[level], TILT[level]), 2),
            highlight=level > 0 and rng.random() < 0.7,
            blur=[0.0, 0.5, 0.9][level], jpeg_quality=[95, 80, 60][level],
            noise_sd=[0.0, 2.0, 3.5][level])

    def render(self, s: ThermoSpec) -> Render:
        ss = 3
        o = (ss - 1) / 2  # pixel-centre offset: output coordinates are exact

        def P(x, y):
            return x * ss + o, y * ss + o

        img = Image.new("RGB", (W * ss, H * ss), s.background)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([*P(60, 30), *P(300, 770)], radius=24 * ss, fill=s.plate)
        d.text(P(118, 86), "°C", fill=s.ink, font=font(20 * ss), anchor="mm")
        d.text(P(242, 86), "°F", fill=s.ink, font=font(20 * ss), anchor="mm")
        # Celsius ticks on the left
        n = round((s.c_max - s.c_min) / s.c_minor)
        per_major = round(s.c_major / s.c_minor)
        for k in range(n + 1):
            c = s.c_min + k * s.c_minor
            y = s.y_of_c(c)
            major = k % per_major == 0
            d.line([P(144 if major else 156, y), P(171, y)], fill=s.ink,
                   width=(2 if major else 1) * ss)
            if major:
                d.text(P(136, y), f"{c:g}", fill=s.ink, font=font(15 * ss), anchor="rm")
        # Fahrenheit ticks on the right, on the same tube
        f_lo, f_hi = c_to_f(s.c_min), c_to_f(s.c_max)
        f = math.ceil(f_lo / s.f_minor) * s.f_minor
        while f <= f_hi + 1e-9:
            y = s.y_of_c((f - 32) * 5 / 9)
            major = abs(f / s.f_major - round(f / s.f_major)) < 1e-9
            d.line([P(189, y), P(216 if major else 204, y)], fill=s.ink,
                   width=(2 if major else 1) * ss)
            if major:
                d.text(P(224, y), f"{f:g}", fill=s.ink, font=font(15 * ss), anchor="lm")
            f += s.f_minor
        # tube, bore, bulb and liquid
        d.rounded_rectangle([*P(X0 - 8, 70), *P(X0 + 8, Y_BULB + 6)], radius=8 * ss,
                            fill=(214, 220, 224))
        d.rectangle([*P(X0 - 3, 76), *P(X0 + 3, Y_BULB)], fill=GLASS)
        d.ellipse([*P(X0 - 20, Y_BULB + 5), *P(X0 + 20, Y_BULB + 45)], fill=s.liquid)
        top = s.y_of_c(s.value_c)
        d.rectangle([*P(X0 - 3, top), *P(X0 + 3, Y_BULB + 10)], fill=s.liquid)
        if s.highlight:  # glare on the glass, beside the bore
            d.rectangle([*P(X0 + 5, 90), *P(X0 + 7, Y_BULB + 2)], fill=(255, 255, 255))
        if s.tilt_deg:
            img = img.rotate(-s.tilt_deg, resample=Image.BICUBIC, center=P(W / 2, H / 2),
                             fillcolor=s.background)
        img = img.resize((W, H), Image.LANCZOS)
        img = degrade(img, s.blur, s.jpeg_quality, s.noise_sd, seed=s.seed)
        f_minor_px = s.f_minor * 5 / 9 * s.px_per_c
        return Render(img, {"column_top_y": top, "c_minor_px": s.c_minor * s.px_per_c,
                            "f_minor_px": f_minor_px})

    def families(self) -> list[Family]:
        return [
            Family("read_celsius", "read", "number_unit",
                   lambda s: "What temperature does the thermometer show in degrees Celsius? "
                             "Finish with a line 'Answer: <number> C'.",
                   lambda s: (s.value_c, "C"), lambda s: 0.5 * s.c_minor),
            Family("read_fahrenheit", "read (second scale)", "number_unit",
                   lambda s: "What temperature does the thermometer show in degrees Fahrenheit? "
                             "Finish with a line 'Answer: <number> F'.",
                   lambda s: (round(s.value_f, 3), "F"), lambda s: 0.5 * s.f_minor),
            Family("above_threshold", "threshold decision", "yes_no",
                   lambda s: f"Is the temperature at or above {s.threshold_c:g} degrees Celsius? "
                             "Finish with a line 'Answer: yes' or 'Answer: no'.",
                   lambda s: "yes" if s.value_c >= s.threshold_c else "no"),
        ]

    def domain_checks(self, s: ThermoSpec, r: Render) -> list[CheckResult]:
        img = r.image
        if s.tilt_deg:  # undo the known tilt about the image centre before measuring
            img = img.rotate(s.tilt_deg, resample=Image.BICUBIC, center=(W / 2, H / 2),
                             fillcolor=s.background)
        m = contrast_map(img, s.liquid, GLASS)
        col = m[int(Y_TOP) - 30:int(Y_BULB), int(X0) - 1:int(X0) + 2].mean(axis=1)
        full = float(np.median(col[-15:-5]))  # the bore just above the bulb is always liquid
        f = col / max(full, 1e-6)
        # column top = first row from the top where the bore stays liquid, refined to the
        # sub-pixel 0.5 crossing (an area sum would rectify noise above the column)
        j = next((k for k in range(1, len(f) - 6) if f[k:k + 6].min() > 0.5), None)
        if full < 0.3 or j is None:  # no liquid where it must be: the image is wrong
            found_c, err = float("nan"), float("inf")
        else:
            y0 = int(Y_TOP) - 30
            top = y0 + j - 1 + (0.5 - f[j - 1]) / max(f[j] - f[j - 1], 1e-6) + 0.25
            found_c = s.c_min + (Y_BOT - top) / s.px_per_c
            err = abs(found_c - s.value_c)
        return [
            CheckResult("column_recovered", err <= 0.25 * s.c_minor,
                        {"found_c": found_c, "spec_c": s.value_c, "err": err,
                         "err_minor": err / s.c_minor}),
            CheckResult("ticks_legible", min(r.aux["c_minor_px"], r.aux["f_minor_px"]) >= 4.0,
                        {"c_minor_px": r.aux["c_minor_px"], "f_minor_px": r.aux["f_minor_px"]}),
            CheckResult("threshold_margin", abs(s.value_c - s.threshold_c) > s.c_minor,
                        {"margin_c": abs(s.value_c - s.threshold_c)}),
        ]
