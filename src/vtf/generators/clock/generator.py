"""Analog wall clock generator: read the time, add minutes, angle between the hands.

Design notes from prior work (sources saved in runs/meter_research/sources, quotes in `meta`):
clock styles follow ClockQA (standard, no second hand, Roman numerals, black dial); the
"similar hand lengths" style targets the swapped-hands failure that It's About Time reports;
MeasureBench classes clocks as dial instruments with two or three pointers.
"""
from __future__ import annotations

import math
import random

import numpy as np
from PIL import Image, ImageDraw
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.common import (ang_err, contrast_map, degrade, font, peak_angle, polar,
                                   ray_profile)

ROMAN = ["XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI"]
NUMERALS = {0: ["arabic"], 1: ["arabic", "roman"], 2: ["roman", "cardinal", "none"]}
MINUTE_STEP = {0: 5, 1: 1, 2: 1}
SECOND_P = {0: 0.0, 1: 0.5, 2: 0.7}
HAND_STYLES = {0: ["classic"], 1: ["classic"], 2: ["classic", "similar"]}
HAND_LEN = {"classic": (0.45, 0.72), "similar": (0.55, 0.70)}  # (hour, minute) x dial radius
ROTATION = {0: 0.0, 1: 6.0, 2: 20.0}
DARK_P = {0: 0.0, 1: 0.2, 2: 0.35}
ADD_MINUTES = [10, 15, 20, 25, 35, 40, 45, 50, 70, 85, 100, 135]
LIGHT = ((246, 244, 238), (25, 25, 28))   # (face, ink)
DARK = ((28, 32, 38), (236, 236, 230))
RED = (200, 35, 35)


class ClockSpec(BaseModel):
    seed: int
    level: int
    hour: int               # 1..12
    minute: int             # 0..59
    second: int | None      # None = no second hand
    add_minutes: int
    numerals: str = "arabic"        # nuisance from here down
    hand_style: str = "classic"
    face: tuple[int, int, int] = LIGHT[0]
    ink: tuple[int, int, int] = LIGHT[1]
    case_color: tuple[int, int, int] = (70, 70, 74)
    background: tuple[int, int, int] = (205, 208, 204)
    rotation_deg: float = 0.0
    brand: str = "QUARTZ"
    blur: float = 0.0
    jpeg_quality: int = 95
    noise_sd: float = 0.0
    size_px: int = 512

    @property
    def s(self) -> float:
        return float(self.second or 0)

    @property
    def hour_deg(self) -> float:
        return ((self.hour % 12) + self.minute / 60 + self.s / 3600) * 30

    @property
    def minute_deg(self) -> float:
        return (self.minute + self.s / 60) * 6

    @property
    def second_deg(self) -> float | None:
        return None if self.second is None else self.second * 6.0


def _hhmm(total_min: int) -> str:
    total_min %= 720
    h, m = divmod(total_min, 60)
    return f"{h if h else 12}:{m:02d}"


def _hand(d: ImageDraw.ImageDraw, cx, cy, th, length, tail, w0, w1, color):
    """Tapered hand polygon: width w0 at the hub, w1 at the tip, `tail` behind the hub."""
    px, py = math.cos(math.radians(th)), math.sin(math.radians(th))  # perpendicular (screen)
    tx, ty = polar(cx, cy, th, length)
    bx, by = polar(cx, cy, th + 180, tail)
    d.polygon([(bx + px * w0 / 2, by + py * w0 / 2), (tx + px * w1 / 2, ty + py * w1 / 2),
               (tx - px * w1 / 2, ty - py * w1 / 2), (bx - px * w0 / 2, by - py * w0 / 2)],
              fill=color)


class ClockGenerator:
    name = "analog_clock"
    version = "0.1.0"
    meta = {
        "domain": "meter reading",
        "image": "flat 2D drawing, one 512 px wall clock",
        "description": "Analog wall clock with two or three hands; read the time, add minutes "
                       "to it, and measure the angle between the hands.",
        "tags": ["meter", "clock", "dial", "2d", "time"], "status": "verified", "requires": [],
        "contract_test": "tests/test_clock_contract.py",
        "readout": "dial",
        "prior_work": [
            {"source": "lostintime", "title": "Lost in Time: Clock and Calendar Understanding "
             "Challenges in Multimodal LLMs (ICLR 2025 workshop)",
             "url": "https://arxiv.org/abs/2502.05092",
             "quote": "black-dial, no-second-hand, Roman numeral, and arrow-hand clocks",
             "used_for": "face styles: Roman numerals, black dial, with and without second hand"},
            {"source": "abouttime", "title": "It's About Time: Analog Clock Reading in the Wild "
             "(CVPR 2022)", "url": "https://arxiv.org/abs/2111.09162",
             "quote": "In this example, the hands appear to be of similar length.",
             "used_for": "level-2 'similar' hands, where only the hour hand's position between "
                         "hour marks tells the hands apart"},
            {"source": "measurebench", "title": "MeasureBench (CVPR 2026)",
             "url": "https://arxiv.org/abs/2510.26865",
             "quote": "whereas clocks often have two or three",
             "used_for": "clocks as dial instruments with two or three pointers"},
        ],
    }

    def knobs(self) -> list[Knob]:
        return [
            Knob("minute_step", "semantic", [MINUTE_STEP[k] for k in (0, 1, 2)]),
            Knob("second_hand_probability", "semantic", [SECOND_P[k] for k in (0, 1, 2)]),
            Knob("numerals", "nuisance", [NUMERALS[k] for k in (0, 1, 2)]),
            Knob("hand_style", "nuisance", [HAND_STYLES[k] for k in (0, 1, 2)]),
            Knob("rotation_max_deg", "nuisance", [ROTATION[k] for k in (0, 1, 2)]),
            Knob("dark_face_probability", "nuisance", [DARK_P[k] for k in (0, 1, 2)]),
            Knob("blur", "nuisance", [0.0, 0.6, 1.0]),
            Knob("jpeg_quality", "nuisance", [95, 80, 60]),
        ]

    def sample_spec(self, seed: int, level: int) -> ClockSpec:
        rng = random.Random(seed)
        step = MINUTE_STEP[level]
        has_sec = rng.random() < SECOND_P[level]
        for _ in range(1000):  # ambiguity guard: hands must not overlap
            h = rng.randint(1, 12)
            m = rng.randrange(0, 60, step)
            sec = rng.randint(0, 59) if has_sec else None
            s = ClockSpec(seed=seed, level=level, hour=h, minute=m, second=sec, add_minutes=0)
            if ang_err(s.hour_deg, s.minute_deg) < 14:
                continue
            if sec is not None and min(ang_err(s.second_deg, s.hour_deg),
                                       ang_err(s.second_deg, s.minute_deg)) < 8:
                continue
            break
        face, ink = DARK if rng.random() < DARK_P[level] else LIGHT
        return s.model_copy(update=dict(
            add_minutes=rng.choice(ADD_MINUTES),
            numerals=rng.choice(NUMERALS[level]), hand_style=rng.choice(HAND_STYLES[level]),
            face=face, ink=ink,
            case_color=rng.choice([(70, 70, 74), (150, 110, 60), (190, 190, 195), (30, 60, 110)]),
            background=rng.choice([(205, 208, 204), (226, 220, 206), (180, 190, 200),
                                   (232, 232, 232)]),
            rotation_deg=round(rng.uniform(-ROTATION[level], ROTATION[level]), 2),
            brand=rng.choice(["QUARTZ", "MERIDIAN", "STATION", "ACME"]),
            blur=[0.0, 0.6, 1.0][level], jpeg_quality=[95, 80, 60][level],
            noise_sd=[0.0, 2.0, 4.0][level]))

    # ---- drawing ---------------------------------------------------------------------------
    def geometry(self, s: ClockSpec) -> dict:
        R = 0.42 * s.size_px
        lh, lm = HAND_LEN[s.hand_style]
        return {"center": (s.size_px / 2, s.size_px / 2), "radius": R,
                "hour_len": lh * R, "minute_len": lm * R, "second_len": 0.86 * R}

    def render(self, s: ClockSpec) -> Render:
        ss = 3
        S = s.size_px * ss
        g = self.geometry(s)
        R = g["radius"] * ss
        cx = cy = S / 2 + (ss - 1) / 2  # output centre lands exactly on size_px / 2
        img = Image.new("RGB", (S, S), s.background)
        d = ImageDraw.Draw(img)
        d.ellipse([cx - 1.1 * R, cy - 1.1 * R, cx + 1.1 * R, cy + 1.1 * R], fill=s.case_color)
        d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=s.face)
        for k in range(60):  # minute and hour ticks
            th = k * 6
            hour_tick = k % 5 == 0
            r0 = (0.86 if hour_tick else 0.91) * R
            d.line([polar(cx, cy, th, r0), polar(cx, cy, th, 0.96 * R)], fill=s.ink,
                   width=int((0.022 if hour_tick else 0.008) * R))
        for k in range(12):
            th = k * 30
            x, y = polar(cx, cy, th, 0.75 * R)
            if s.numerals == "arabic":
                d.text((x, y), str(k or 12), fill=s.ink, font=font(0.15 * R), anchor="mm")
            elif s.numerals == "roman":
                d.text((x, y), ROMAN[k], fill=s.ink, font=font(0.12 * R), anchor="mm")
            elif s.numerals == "cardinal" and k % 3 == 0:
                d.text((x, y), str(k or 12), fill=s.ink, font=font(0.17 * R), anchor="mm")
        if s.numerals == "none":  # a triangle marks 12 so a rotated face is still readable
            d.polygon([polar(cx, cy, 0, 0.84 * R), polar(cx, cy, -4, 0.72 * R),
                       polar(cx, cy, 4, 0.72 * R)], fill=s.ink)
        mid = tuple((a + b) // 2 for a, b in zip(s.ink, s.face))
        d.text((cx, cy + 0.36 * R), s.brand, fill=mid, font=font(0.06 * R), anchor="mm")
        _hand(d, cx, cy, s.hour_deg, g["hour_len"] * ss, 0.12 * R, 0.07 * R, 0.035 * R, s.ink)
        _hand(d, cx, cy, s.minute_deg, g["minute_len"] * ss, 0.12 * R, 0.045 * R, 0.025 * R,
              s.ink)
        d.ellipse([cx - 0.05 * R, cy - 0.05 * R, cx + 0.05 * R, cy + 0.05 * R], fill=s.ink)
        if s.second is not None:
            _hand(d, cx, cy, s.second_deg, g["second_len"] * ss, 0.15 * R, 0.014 * R,
                  0.01 * R, RED)
            d.ellipse([cx - 0.025 * R, cy - 0.025 * R, cx + 0.025 * R, cy + 0.025 * R], fill=RED)
        if s.rotation_deg:  # the whole clock is photographed rotated; answers are unchanged
            img = img.rotate(-s.rotation_deg, resample=Image.BICUBIC, center=(cx, cy),
                             fillcolor=s.background)
        img = img.resize((s.size_px, s.size_px), Image.LANCZOS)
        img = degrade(img, s.blur, s.jpeg_quality, s.noise_sd, seed=s.seed)
        rot = s.rotation_deg
        return Render(img, {**g, "hour_deg": (s.hour_deg + rot) % 360,
                            "minute_deg": (s.minute_deg + rot) % 360,
                            "second_deg": None if s.second is None else (s.second_deg + rot) % 360})

    # ---- questions -------------------------------------------------------------------------
    def families(self) -> list[Family]:
        fmt = "Finish with a line 'Answer: H:MM' (12-hour clock, no AM or PM)."
        return [
            Family("read_time", "read", "time",
                   lambda s: f"What time does the clock show, to the minute? {fmt}",
                   lambda s: _hhmm(s.hour * 60 + s.minute),
                   lambda s: 0.0 if MINUTE_STEP[s.level] == 5 else 1.0),
            Family("add_minutes", "time arithmetic", "time",
                   lambda s: f"What time will the clock show {s.add_minutes} minutes from now? "
                             f"{fmt}",
                   lambda s: _hhmm(s.hour * 60 + s.minute + s.add_minutes),
                   lambda s: 0.0 if MINUTE_STEP[s.level] == 5 else 1.0),
            Family("hand_angle", "spatial", "number_unit",
                   lambda s: "What is the smaller angle, in degrees, between the hour hand and "
                             "the minute hand? Finish with a line 'Answer: <number> degrees'.",
                   lambda s: (round(ang_err(s.hour_deg, s.minute_deg), 1), "deg"),
                   lambda s: 1.0 if MINUTE_STEP[s.level] == 5 else 6.0),
        ]

    # ---- gates -----------------------------------------------------------------------------
    def domain_checks(self, s: ClockSpec, r: Render) -> list[CheckResult]:
        a = self.geometry(s)  # fixed geometry; hand angles come from the spec, not the render
        rot = s.rotation_deg
        a.update(hour_deg=(s.hour_deg + rot) % 360, minute_deg=(s.minute_deg + rot) % 360,
                 second_deg=None if s.second is None else (s.second_deg + rot) % 360)
        cx, cy = a["center"]
        R = a["radius"]
        m = contrast_map(r.image, s.ink, s.face)
        # minute hand: the ring beyond the hour hand's tip and inside the numerals
        th, prof = ray_profile(m, cx, cy, a["hour_len"] + 0.05 * R, a["minute_len"] - 0.04 * R,
                               n_r=10)
        minute = peak_angle(th, prof, smooth_deg=3.0)
        excl = [(minute, 9.0)]
        second = None
        if s.second is not None:  # the second hand is the only red thing on the face
            arr = np.asarray(r.image.convert("RGB")).astype(np.float32)
            red = np.clip((arr[..., 0] - arr[..., 1]) / 120.0, 0, 1)
            th2, prof2 = ray_profile(red, cx, cy, 0.25 * R, 0.80 * R, n_r=20)
            second = peak_angle(th2, prof2, smooth_deg=1.5)
            excl.append((second, 5.0))
        th3, prof3 = ray_profile(m, cx, cy, 0.18 * R, a["hour_len"] - 0.06 * R, n_r=14)
        hour = peak_angle(th3, prof3, smooth_deg=6.0, exclude=excl)
        e_m, e_h = ang_err(minute, a["minute_deg"]), ang_err(hour, a["hour_deg"])
        checks = [
            CheckResult("minute_hand_recovered", e_m <= 1.5,  # a quarter of one minute
                        {"found_deg": minute, "spec_deg": a["minute_deg"], "err_deg": e_m}),
            CheckResult("hour_hand_recovered", e_h <= 2.5,  # five minutes of hour-hand travel
                        {"found_deg": hour, "spec_deg": a["hour_deg"], "err_deg": e_h}),
            CheckResult("hands_separated", ang_err(s.hour_deg, s.minute_deg) >= 14,
                        {"gap_deg": ang_err(s.hour_deg, s.minute_deg)}),
        ]
        if s.second is not None:
            e_s = ang_err(second, a["second_deg"])
            checks.append(CheckResult("second_hand_recovered", e_s <= 2.0,
                                      {"found_deg": second, "spec_deg": a["second_deg"],
                                       "err_deg": e_s}))
        return checks
