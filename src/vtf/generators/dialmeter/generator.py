"""Multi-dial electricity meter generator: a row of small clock-style dials, one digit each.

Reading rule (the hard part): each pointer shows the digit it has most recently passed; a pointer
that looks exactly on a digit has passed it only if the dial to its right has passed zero.
Adjacent dials turn in opposite directions. Design follows the dial meters of UFPR-ADMR and
MeasureBench's composite electricity meter; quotes are in `meta`.
"""
from __future__ import annotations

import random

from PIL import Image, ImageDraw
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.common import (ang_err, contrast_map, degrade, font, peak_angle, polar,
                                   ray_profile)

N_DIALS = {0: 3, 1: 4, 2: 5}
FRAC_GUARD = {0: 0.15, 1: 0.08, 2: 0.0}  # pointer fraction past its digit kept in [g, 1-g]
ALTERNATE = {0: False, 1: True, 2: True}
DIAL_R = 72                               # px at output size
PITCH = 190


class DialMeterSpec(BaseModel):
    seed: int
    level: int
    digits: list[int]           # most significant first
    sub: float                  # how far the last pointer has moved past its digit (0..1)
    directions: list[str]       # "cw" or "ccw" per dial
    previous: int               # earlier reading, for the usage question
    target: int                 # dial index asked about in read_dial
    face: tuple[int, int, int] = (250, 248, 240)    # nuisance from here down
    ink: tuple[int, int, int] = (20, 20, 22)
    pointer: tuple[int, int, int] = (15, 15, 15)
    plate: tuple[int, int, int] = (60, 64, 70)
    serial: str = "No. 4729183"
    blur: float = 0.0
    jpeg_quality: int = 95
    noise_sd: float = 0.0

    @property
    def n(self) -> int:
        return len(self.digits)

    @property
    def reading(self) -> int:
        return int("".join(map(str, self.digits)))

    def pointer_values(self) -> list[float]:
        """Continuous pointer position of every dial, in digits (0..10)."""
        v = [0.0] * self.n
        v[-1] = self.digits[-1] + self.sub
        for i in range(self.n - 2, -1, -1):
            v[i] = self.digits[i] + v[i + 1] / 10
        return v

    def pointer_deg(self, i: int) -> float:
        v = self.pointer_values()[i] * 36
        return v % 360 if self.directions[i] == "cw" else (-v) % 360

    def multiplier(self, i: int) -> int:
        return 10 ** (self.n - 1 - i)


class DialMeterGenerator:
    name = "dial_meter"
    version = "0.1.0"
    meta = {
        "domain": "meter reading",
        "image": "flat 2D drawing, a row of 3 to 5 small dials on a meter plate",
        "description": "Clock-style electricity meter with one digit per dial and alternating "
                       "directions; read the meter, read one dial by the passed-digit rule, and "
                       "compute usage since an earlier reading.",
        "tags": ["meter", "electricity", "dial", "composite", "2d"], "status": "verified",
        "requires": [], "contract_test": "tests/test_dialmeter_contract.py",
        "readout": "composite",
        "prior_work": [
            {"source": "ufpr_admr", "title": "Image-based Automatic Dial Meter Reading in "
             "Unconstrained Scenarios (UFPR-ADMR)", "url": "https://arxiv.org/abs/2005.03106",
             "quote": "as there are clockwise and counterclockwise dials",
             "used_for": "alternating dial directions from level 1"},
            {"source": "measurebench", "title": "MeasureBench (CVPR 2026)",
             "url": "https://arxiv.org/abs/2510.26865",
             "quote": "Composite: Instruments combining multiple readout designs",
             "used_for": "composite meter class; electricity meters are in its synthetic set"},
        ],
    }

    def knobs(self) -> list[Knob]:
        return [
            Knob("n_dials", "semantic", [N_DIALS[k] for k in (0, 1, 2)]),
            Knob("alternating_directions", "semantic", [ALTERNATE[k] for k in (0, 1, 2)]),
            Knob("near_digit_guard", "semantic", [FRAC_GUARD[k] for k in (0, 1, 2)]),
            Knob("colours", "nuisance", ["cream face, black pointers", "+ white, dark red",
                                         "+ grey face"]),
            Knob("blur", "nuisance", [0.0, 0.5, 0.9]),
            Knob("jpeg_quality", "nuisance", [95, 80, 60]),
        ]

    def sample_spec(self, seed: int, level: int) -> DialMeterSpec:
        rng = random.Random(seed)
        n = N_DIALS[level]
        g = FRAC_GUARD[level]
        if ALTERNATE[level]:
            first = rng.choice(["cw", "ccw"])
            other = "ccw" if first == "cw" else "cw"
            dirs = [first if i % 2 == 0 else other for i in range(n)]
        else:
            dirs = ["cw"] * n
        for _ in range(1000):
            digits = [rng.randint(0, 9) for _ in range(n)]
            if digits[0] == 0 and rng.random() < 0.7:
                digits[0] = rng.randint(1, 9)
            s = DialMeterSpec(seed=seed, level=level, digits=digits,
                              sub=round(rng.uniform(0.1, 0.9), 3), directions=dirs,
                              previous=0, target=0)
            fr = [v % 1 for v in s.pointer_values()]
            if all(g <= f <= 1 - g for f in fr) and s.reading >= 20:
                break
        used = rng.randint(5, max(6, min(s.reading - 1, 3000)))
        palettes = [((250, 248, 240), (20, 20, 22), (15, 15, 15)),
                    ((255, 255, 255), (25, 25, 30), (130, 20, 20)),
                    ((232, 234, 236), (20, 20, 22), (15, 15, 15))]
        face, ink, ptr = palettes[rng.randint(0, level)]
        return s.model_copy(update=dict(
            previous=s.reading - used, target=rng.randrange(n), face=face, ink=ink, pointer=ptr,
            plate=rng.choice([(60, 64, 70), (40, 50, 45), (90, 80, 70), (35, 40, 60)]),
            serial=f"No. {rng.randint(1000000, 9999999)}",
            blur=[0.0, 0.5, 0.9][level], jpeg_quality=[95, 80, 60][level],
            noise_sd=[0.0, 2.0, 3.5][level]))

    def layout(self, s: DialMeterSpec) -> dict:
        W = PITCH * s.n + 120
        H = 400
        x0 = (W - PITCH * (s.n - 1)) / 2
        return {"size": (W, H), "centers": [(x0 + i * PITCH, 210.0) for i in range(s.n)],
                "radius": float(DIAL_R)}

    def render(self, s: DialMeterSpec) -> Render:
        ss = 3
        L = self.layout(s)
        W, H = L["size"]
        r = DIAL_R * ss
        img = Image.new("RGB", (W * ss, H * ss), s.plate)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([20 * ss, 20 * ss, (W - 20) * ss, (H - 20) * ss], radius=18 * ss,
                            fill=s.face)
        d.text((W * ss / 2, 52 * ss), "ELECTRICITY METER", fill=s.ink, font=font(20 * ss),
               anchor="mm")
        d.text((W * ss / 2, 82 * ss), "kWh", fill=s.ink, font=font(18 * ss), anchor="mm")
        d.text((W * ss / 2, (H - 48) * ss), f"230 V  50 Hz  10(40) A   {s.serial}", fill=s.ink,
               font=font(14 * ss), anchor="mm")
        for i, (x, y) in enumerate(L["centers"]):
            off = (ss - 1) / 2  # pixel-centre offset so the output centre is exactly (x, y)
            cx, cy = x * ss + off, y * ss + off
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=s.ink, width=2 * ss)
            sign = 1 if s.directions[i] == "cw" else -1
            for k in range(10):
                th = sign * k * 36
                d.line([polar(cx, cy, th, 0.90 * r), polar(cx, cy, th, r)], fill=s.ink,
                       width=2 * ss)
                d.text(polar(cx, cy, th, 0.74 * r), str(k), fill=s.ink, font=font(0.24 * r),
                       anchor="mm")
            d.text((cx, cy - r - 16 * ss), f"x{s.multiplier(i)}", fill=s.ink,
                   font=font(15 * ss), anchor="mm")
            th = s.pointer_deg(i)  # tapered pointer with a short tail
            p = [polar(cx, cy, th, 0.62 * r), polar(cx, cy, th + 90, 0.07 * r),
                 polar(cx, cy, th + 180, 0.16 * r), polar(cx, cy, th - 90, 0.07 * r)]
            d.polygon(p, fill=s.pointer)
            d.ellipse([cx - 0.1 * r, cy - 0.1 * r, cx + 0.1 * r, cy + 0.1 * r], fill=s.pointer)
        img = img.resize((W, H), Image.LANCZOS)
        img = degrade(img, s.blur, s.jpeg_quality, s.noise_sd, seed=s.seed)
        return Render(img, {**L, "pointer_deg": [s.pointer_deg(i) for i in range(s.n)]})

    def families(self) -> list[Family]:
        return [
            Family("read_meter", "read", "number_unit",
                   lambda s: "What is the reading of this electricity meter, in kWh? Finish with "
                             "a line 'Answer: <number> kWh'.",
                   lambda s: (float(s.reading), "kWh"), lambda s: 0.0),
            Family("read_dial", "rule application", "number_unit",
                   lambda s: f"Which digit does the dial marked x{s.multiplier(s.target)} show? "
                             "A pointer shows the last digit it has passed. Finish with a line "
                             "'Answer: <digit>'.",
                   lambda s: (float(s.digits[s.target]), ""), lambda s: 0.0),
            Family("usage_since", "arithmetic", "number_unit",
                   lambda s: f"The previous reading of this meter was {s.previous} kWh. How many "
                             "kWh have been used since then? Finish with a line "
                             "'Answer: <number> kWh'.",
                   lambda s: (float(s.reading - s.previous), "kWh"), lambda s: 0.0),
        ]

    def domain_checks(self, s: DialMeterSpec, r: Render) -> list[CheckResult]:
        m = contrast_map(r.image, s.pointer, s.face)
        want = [s.pointer_deg(i) for i in range(s.n)]  # from the spec, never from the render
        errs, found = [], []
        for i, (cx, cy) in enumerate(r.aux["centers"]):
            R = r.aux["radius"]
            th, prof = ray_profile(m, cx, cy, 0.2 * R, 0.5 * R, n_r=14)
            a = peak_angle(th, prof, smooth_deg=6.0)
            found.append(a)
            errs.append(ang_err(a, want[i]))
        worst = max(errs)
        return [
            CheckResult("pointers_recovered", worst <= 2.0,  # an eighteenth of one digit
                        {"err_deg": worst, "found_deg": found,
                         "spec_deg": want}),
            CheckResult("usage_positive", s.reading > s.previous >= 0,
                        {"reading": s.reading, "previous": s.previous}),
        ]
