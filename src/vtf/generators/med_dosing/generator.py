"""Medicine dosing instruments: oral syringe, dosing cup and dropper (design runs/20261206-204320).

Skills: read a dose at the correct reading edge (front stopper ring, or the bottom of the
meniscus), pick the right one of two printed scales (mL against tsp, tbsp or mg), know the
smallest division, do dose arithmetic and a dose decision, and name the nearest labelled mark.
Measurement benchmark only, not medical guidance: drug names and strengths are fictional.

Departures from design.json v0.2.0, written down as CLAUDE.md asks:
- Level 2 is the 2D renderer with the strongest nuisance (roll up to 30 degrees, finger p=0.5,
  batch and expiry text, blur 0.9, jpeg 60), not the Blender scene. G8 (photo edge) and the camera
  knob therefore do not apply yet; a Blender level can be added as a separate generator later.
- Scale tables were edited so the design's own balance and option rules can hold:
  cup [30, 10, 2] (only 3 labelled majors, so 4 MC options are impossible) became [50, 10, 2];
  cells where one minor value had 2 of 3 or 3 of 4 scales were rebalanced (no minor > 50%):
  syringe L2 [5, 1, 0.1] -> [5, 1, 0.25]; cup L1 [30, 5, 2.5], [50, 10, 2], [60, 10, 5]
  and L2 [30, 5, 1], [50, 10, 2], [60, 10, 2.5];
  dropper L0 [1, 0.2, 0.05], [2, 0.5, 0.1], [5, 1, 0.25]; L1 [1, 0.25, 0.05], [2, 0.5, 0.1],
  [3, 0.5, 0.25]; L2 [1, 0.2, 0.05], [3, 0.5, 0.1], [5, 1, 0.2].
- nearest_labelled_dose: the farther bracketing major is kept only when it is at least 2 minor
  farther than the nearest; otherwise distractors come from other printed majors. Every distractor
  is >= 2 minor farther than the answer (the design's margin), without rejecting near-midpoint
  readings, which would have pushed read_dose onto major marks.
- to_target and at_or_above_target put the target and the decision value on the minor grid so the
  prompt shows a printed-scale number; the margin (>= 2 minor) is as designed.
- The nuisance label never prints a strength: a second mg/mL figure would contradict the printed
  concentration that the mg scale is based on.
- Cup secondary scale: one column (tsp or tbsp, chosen per spec) on the left half of the front
  face; the right half stays clear so the meniscus wall rise (G3) can be measured.
- G7 compares each protected label's ink with the same text drawn alone (clean, level 0 style),
  not with a full second render.
"""
from __future__ import annotations

import math
import random
from functools import lru_cache
from typing import ClassVar

import numpy as np
from PIL import Image, ImageDraw
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.common import degrade, font

W, H, SS = 640, 800, 3
XC, CY = 320.0, 400.0
GRAD_PX = 440.0                       # syringe and dropper: printed length of the capacity
CUP_PX = 320.0                        # cup: height of the capacity line above the inner floor
INK = (30, 30, 34)
INK_L = 30.0
BAND = 4.0                            # dark meniscus band above the reading line (px)
RING = 5.0                            # stopper ring thickness (px)
WALL = (196, 206, 214)
CLEAR = (236, 240, 243)
ROD = (214, 218, 222)
STOP_BODY = (100, 100, 106)
STOP_RING = (34, 34, 38)

SCALES = {  # (capacity, major, minor) in mL, per instrument and level (see docstring)
    "oral_syringe": {0: [(5, 1, 0.2), (10, 2, 0.5), (3, 0.5, 0.1)],
                     1: [(3, 0.5, 0.1), (5, 1, 0.2), (10, 1, 0.5), (5, 1, 0.25)],
                     2: [(1, 0.2, 0.05), (3, 0.5, 0.1), (5, 1, 0.25), (10, 2, 0.2)]},
    "dosing_cup": {0: [(30, 5, 2.5), (60, 10, 5), (50, 10, 2)],
                   1: [(30, 5, 2.5), (50, 10, 2), (60, 10, 5)],
                   2: [(30, 5, 1), (50, 10, 2), (60, 10, 2.5)]},
    "dropper": {0: [(1, 0.2, 0.05), (2, 0.5, 0.1), (5, 1, 0.25)],
                1: [(1, 0.25, 0.05), (2, 0.5, 0.1), (3, 0.5, 0.25)],
                2: [(1, 0.2, 0.05), (3, 0.5, 0.1), (5, 1, 0.2)]},
}
INSTRUMENTS = list(SCALES)
NAMES = {"oral_syringe": "oral syringe", "dosing_cup": "dosing cup", "dropper": "oral dropper"}
EDGE = {"oral_syringe": "the edge of the plunger stopper nearest the tip",
        "dosing_cup": "the bottom of the meniscus (the centre of the liquid surface)",
        "dropper": "the bottom of the meniscus (the centre of the liquid surface)"}
SYRINGE_LEN_MM = {1: 58.0, 3: 48.0, 5: 55.0, 10: 60.0}   # graduated length of the capacity
DROPPER_R_MM = {1: 2.5, 2: 3.2, 3: 3.6, 5: 4.5}          # tube inner radius
CONC = [37, 48, 23, 41, 29, 53, 17, 34, 43, 31]          # fictional, not common real strengths
NICE = [0.5, 1, 2, 2.5, 5, 10, 20, 25, 50, 100]
LIQUIDS = [(236, 156, 184), (226, 170, 84), (212, 84, 84), (168, 112, 192)]
BACKGROUNDS = [(244, 244, 242), (226, 232, 238), (240, 232, 220), (222, 230, 222)]
SYL = ["ve", "lo", "rin", "ta", "mso", "pra", "dex", "ul", "no", "ka", "vi", "tor", "zen", "qua"]
BLOCKLIST = {"tylenol", "advil", "motrin", "calpol", "panadol", "nurofen", "benadryl",
             "zyrtec", "claritin", "amoxil", "tamiflu", "dexa", "valium", "xanax"}
SKIN = (224, 182, 150)


@lru_cache(maxsize=65536)
def _cup_h(cap: float, v: float) -> float:
    """Inverse of the frustum volume: liquid height (mm) above the inner floor for v mL."""
    r0 = 13.0 * (cap / 30.0) ** (1 / 3)
    lo, hi = 0.0, 200.0
    for _ in range(50):
        mid = (lo + hi) / 2
        r = r0 + 0.12 * mid
        if math.pi / 3 * mid * (r0 * r0 + r0 * r + r * r) / 1000.0 < v:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _darker(c, k=0.55):
    return tuple(int(x * k) for x in c)


def _lum(c) -> float:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


def drug_name(rng: random.Random) -> str:
    while True:
        n = "".join(rng.choice(SYL) for _ in range(rng.choice([2, 3]))).capitalize()
        if not any(b in n.lower() or n.lower() in b for b in BLOCKLIST):
            return n


class MedDosingSpec(BaseModel):
    seed: int
    level: int
    instrument: str
    capacity: float
    major_ml: float
    minor_ml: float
    volume_ml: float
    target_ml: float
    decision_ml: float
    mc_options: list[float]
    secondary_unit: str               # tsp, tbsp or mg
    secondary_factor: float           # secondary units per mL
    secondary_minor: float            # smallest printed division, in its own unit
    secondary_major: float
    mg_per_ml: float = 0.0
    drug: str = "Velorin"             # printed with the concentration; never changes an answer
    stopper_mm: float = 0.0           # syringe: sets the rear-ring (wrong edge) offset
    rise_mm: float = 0.0              # cup and dropper: meniscus wall rise (wrong edge offset)
    tick_mode: str = "physical"       # "even" only in the negative test (cup drawn evenly)
    # nuisance from here down
    roll_deg: float = 0.0
    label_text: str = ""
    finger_y: float | None = None
    liquid: tuple[int, int, int] = LIQUIDS[0]
    background: tuple[int, int, int] = BACKGROUNDS[0]
    clutter: list[tuple[float, float, float, int]] = []
    light_strength: float = 0.0
    light_angle: float = 0.0
    blur: float = 0.0
    jpeg_quality: int = 95
    noise_sd: float = 0.0

    # ---------- geometry, from semantic fields only ----------
    @property
    def ppm(self) -> float:           # px per mL along the axis (syringe, dropper)
        return GRAD_PX / self.capacity

    @property
    def px_per_mm(self) -> float:
        if self.instrument == "oral_syringe":
            return GRAD_PX / SYRINGE_LEN_MM[int(self.capacity)]
        if self.instrument == "dropper":
            r = DROPPER_R_MM[int(self.capacity)]
            return GRAD_PX / (self.capacity * 1000 / (math.pi * r * r))
        return CUP_PX / self.cup_h(self.capacity)

    # cup: frustum, inner floor at h = 0, radius r0 + k h (mm)
    @property
    def cup_r0(self) -> float:
        return 13.0 * (self.capacity / 30.0) ** (1 / 3)

    def cup_vol(self, h):
        r0, r = self.cup_r0, self.cup_r0 + 0.12 * np.asarray(h, float)
        return math.pi / 3 * np.asarray(h, float) * (r0 * r0 + r0 * r + r * r) / 1000.0

    def cup_h(self, v: float) -> float:
        return _cup_h(self.capacity, float(v))

    @property
    def stopper_ml(self) -> float:
        return self.stopper_mm * self.px_per_mm / self.ppm if self.instrument == "oral_syringe" else 0.0

    @property
    def extent_ml(self) -> float:     # printed graduations reach this far
        return self.capacity + self.stopper_ml

    def y_of(self, v: float) -> float:
        if self.instrument == "oral_syringe":
            return 130.0 + v * self.ppm
        if self.instrument == "dropper":
            return 620.0 - v * self.ppm
        return 600.0 - self.cup_h(v) * self.px_per_mm

    def tick_y(self, v: float) -> float:
        if self.tick_mode == "even" and self.instrument == "dosing_cup":
            return 600.0 - v / self.capacity * CUP_PX
        return self.y_of(v)

    def v_of(self, y: float) -> float:
        if self.instrument == "oral_syringe":
            return (y - 130.0) / self.ppm
        if self.instrument == "dropper":
            return (620.0 - y) / self.ppm
        return float(self.cup_vol(max((600.0 - y) / self.px_per_mm, 0.0)))

    def px_per_ml_at(self, v: float) -> float:
        e = 1e-3 * self.capacity
        return abs(self.y_of(v + e) - self.y_of(v - e)) / (2 * e)

    def half_width(self, y: float) -> float:
        if self.instrument == "oral_syringe":
            return 60.0
        if self.instrument == "dropper":
            return DROPPER_R_MM[int(self.capacity)] * self.px_per_mm
        h = (600.0 - y) / self.px_per_mm
        return (self.cup_r0 + 0.12 * max(h, 0.0)) * self.px_per_mm

    @property
    def rise_px(self) -> float:
        if self.instrument == "dropper":
            return min(self.rise_mm, DROPPER_R_MM[int(self.capacity)]) * self.px_per_mm
        return self.rise_mm * self.px_per_mm

    def wrong_offset_minor(self) -> float:
        if self.instrument == "oral_syringe":
            return self.stopper_ml / self.minor_ml
        return self.rise_px / (self.px_per_ml_at(self.volume_ml) * self.minor_ml)

    def ticks(self) -> list[tuple[float, int]]:
        """(mL value, kind) with kind 2 = labelled major, 1 = half major, 0 = minor."""
        per_major = round(self.major_ml / self.minor_ml)
        out = []
        for k in range(1, int(self.extent_ml / self.minor_ml + 1e-6) + 1):
            v = round(k * self.minor_ml, 6)
            kind = 2 if k % per_major == 0 else \
                1 if per_major % 2 == 0 and k % (per_major // 2) == 0 else 0
            if kind == 2 and v > self.capacity + 1e-9:
                kind = 1
            out.append((v, kind))
        return out

    def sec_ticks(self) -> list[tuple[float, int]]:
        """(mL position, kind) of the secondary scale; labels at its majors."""
        per = round(self.secondary_major / self.secondary_minor)
        out = []
        for k in range(1, 400):
            v = k * self.secondary_minor / self.secondary_factor
            if v > self.capacity + 1e-9:
                break
            out.append((v, 2 if k % per == 0 else 0))
        return out

    def tick_x0(self, y: float) -> float:   # inner left wall where the mL ticks start
        return XC - self.half_width(y) + (2.0 if self.instrument != "oral_syringe" else 0.0)

    def sec_x0(self, y: float) -> tuple[float, int]:  # start and direction of secondary ticks
        if self.instrument == "oral_syringe":
            return XC + 60.0, -1
        if self.instrument == "dosing_cup":
            return XC - self.half_width(y) + 30.0, 1
        return XC + self.half_width(y) + 6.0, 1

    def tick_len(self, kind: int) -> float:
        small = self.instrument == "dropper"
        return [8, 11, 14][kind] if small else [12, 16, 22][kind]

    def edge_band(self) -> tuple[float, float]:
        """Rows of the reading-edge feature (stopper, or meniscus band), excluded from tick gates."""
        y = self.y_of(self.volume_ml)
        if self.instrument == "oral_syringe":
            return y - 3, self.y_of(self.volume_ml + self.stopper_ml) + 3
        return y - self.rise_px - BAND - 4, y + 3

    # ---------- text placement (shared by render and gates) ----------
    def label_items(self) -> list[tuple[str, float, float, str, int, str]]:
        """(text, x, y, anchor, size, role) for every printed text."""
        items = []
        for v, kind in self.ticks():
            if kind == 2:
                y = self.tick_y(v)
                items.append((f"{v:g}", XC - self.half_width(y - 10) - (14 if self.instrument != "oral_syringe" else 12),
                              y, "rm", 15, f"major:{v:g}"))
        ytop = self.tick_y(self.capacity)
        head = 104.0 if self.instrument == "oral_syringe" else ytop - 26
        if self.instrument == "dosing_cup":   # left of the rim, clear of the rim line
            yrim = 600.0 - 1.1 * self.cup_h(self.capacity) * self.px_per_mm
            items.append(("mL", XC - self.half_width(yrim) - 18, yrim, "rm", 15, "unit"))
            head = ytop - 18
        else:
            items.append(("mL", XC - self.half_width(ytop) - 14, head, "rm", 15, "unit"))
        for v, kind in self.sec_ticks():
            if kind == 2:
                y = self.tick_y(v)
                x0, d = self.sec_x0(y)
                if self.instrument == "oral_syringe":
                    x, a = XC + 72.0, "lm"
                elif self.instrument == "dosing_cup":
                    x, a = x0 + 16.0, "lm"
                else:
                    x, a = x0 + 18.0, "lm"
                items.append((f"{v * self.secondary_factor:g}", x, y, a, 12 if self.instrument == "dosing_cup" else 13,
                              "sec"))
        x0, _ = self.sec_x0(ytop)
        sx = XC + 72.0 if self.instrument == "oral_syringe" else x0 + (0 if self.instrument == "dosing_cup" else 18)
        items.append((self.secondary_unit, sx, head, "lm", 13, "sec_unit"))
        if self.secondary_unit == "mg":
            items.append((f"{self.drug} {self.mg_per_ml:g} mg/mL", sx, head - 24, "lm", 13, "conc"))
        return items

    def protected_rows(self) -> tuple[float, float]:
        """Rows that must stay visible: reading edge +/- 2 minor and both bracketing labels."""
        v, mn, mj = self.volume_ml, self.minor_ml, self.major_ml
        lo_major = math.floor(v / mj + 1e-9) * mj
        hi_major = lo_major + mj
        ys = [self.y_of(max(v - 2 * mn, 0)), self.y_of(v + 2 * mn), self.tick_y(max(lo_major, mj)),
              self.tick_y(min(hi_major, self.capacity))]
        a, b = self.edge_band()
        return min(ys + [a]) - 12, max(ys + [b]) + 12

    def unit_rows(self) -> tuple[float, float]:
        ys = [it[2] for it in self.label_items() if it[5] in ("unit", "sec_unit", "conc")]
        return min(ys) - 14, max(ys) + 14

    FINGER_H: ClassVar[float] = 46.0

    def finger_box(self) -> tuple[float, float, float, float] | None:
        if self.finger_y is None:
            return None
        y0, y1 = self.finger_y - self.FINGER_H / 2, self.finger_y + self.FINGER_H / 2
        right = XC - max(self.half_width(y0), self.half_width(y1)) + \
            (10 if self.instrument == "dropper" else 26)
        return 20.0, y0, right, y1


def _finger_candidates(s: MedDosingSpec) -> list[float]:
    ys = [s.tick_y(v) for v, _ in s.ticks()]
    lo, hi = min(ys), max(ys)
    p0, p1 = s.protected_rows()
    u0, u1 = s.unit_rows()
    half = MedDosingSpec.FINGER_H / 2 + 3
    return [y for y in np.arange(lo, hi, 2.0)
            if (y + half < p0 or y - half > p1) and (y + half < u0 or y - half > u1)]


def resample_nuisance(s: MedDosingSpec, seed: int, level: int | None = None) -> MedDosingSpec:
    """Draw every nuisance field again from `seed`. Semantic fields stay fixed."""
    lv = s.level if level is None else level
    rng = random.Random(seed * 7919 + 13)
    upd: dict = {}
    upd["roll_deg"] = 0.0 if lv == 0 else rng.uniform(-20, 20) if lv == 1 else rng.uniform(-30, 30)
    if lv == 0:
        upd["label_text"] = ""
    else:
        t = f"{drug_name(rng)} oral solution"
        if lv == 2:
            t += f"\nLot {rng.randint(10, 99)}{rng.choice('ABCDEFGH')}{rng.randint(100, 999)}" \
                 f"\nEXP {rng.randint(1, 12):02d}/{rng.randint(27, 31)}"
        upd["label_text"] = t
    cands = _finger_candidates(s)
    p = [0.0, 0.3, 0.5][lv]
    upd["finger_y"] = float(rng.choice(cands)) if cands and rng.random() < p else None
    upd["liquid"] = LIQUIDS[0] if lv == 0 else rng.choice(LIQUIDS)
    upd["background"] = BACKGROUNDS[0] if lv == 0 else rng.choice(BACKGROUNDS)
    upd["clutter"] = [] if lv == 0 else [
        (rng.choice([rng.uniform(5, 95), rng.uniform(550, 635)]), rng.uniform(10, 790),
         rng.uniform(10, 40), rng.randrange(3)) for _ in range(rng.randint(2, 5))]
    upd["light_strength"] = 0.0 if lv == 0 else rng.uniform(0.0, 0.25)
    upd["light_angle"] = rng.uniform(0, 360)
    upd["blur"] = [0.0, 0.5, 0.9][lv]
    upd["jpeg_quality"] = [95, 80, 60][lv]
    upd["noise_sd"] = [0.0, 2.0, 3.5][lv]
    return s.model_copy(update=upd)


NUISANCE_OFF = dict(roll_deg=0.0, label_text="", finger_y=None, liquid=LIQUIDS[0],
                    background=BACKGROUNDS[0], clutter=[], light_strength=0.0, light_angle=0.0,
                    blur=0.0, jpeg_quality=95, noise_sd=0.0)


@lru_cache(maxsize=4096)
def _clean_ink(text: str, size: int, anchor: str, fx: float, fy: float) -> float:
    """Ink of `text` drawn alone the way render draws it (clean, level 0 style)."""
    pw, ph = 60 + 24 * len(text), 50
    img = Image.new("L", (pw * SS, ph * SS), 255)
    o = (SS - 1) / 2
    ImageDraw.Draw(img).text(((pw / 2 + fx) * SS + o, (ph / 2 + fy) * SS + o), text, fill=int(INK_L),
                             font=font(size * SS), anchor=anchor)
    a = np.asarray(img.resize((pw, ph), Image.LANCZOS), np.float32)
    return float(np.clip((255 - a) / (255 - INK_L), 0, 1).sum())


def _text_box(text, x, y, anchor, size, pad=3.0):
    b = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((x * SS, y * SS), text, font=font(size * SS),
                                                        anchor=anchor)
    return b[0] / SS - pad, b[1] / SS - pad, b[2] / SS + pad, b[3] / SS + pad


class MedDosingGenerator:
    name = "med_dosing"
    version = "0.2.0"
    meta = {
        "domain": "meter reading",
        "image": "flat 2D drawing, 640 x 800 px oral syringe, dosing cup or dropper",
        "description": "Medicine measuring instruments with an mL scale and a second printed "
                       "scale (tsp, tbsp or mg via a printed fictional concentration); read the "
                       "dose at the correct edge, read the second scale, state the smallest "
                       "division, compute the volume still needed, decide against a stated dose "
                       "and pick the nearest labelled mark. Not for dosing.",
        "tags": ["meter", "medical", "linear", "meniscus", "syringe", "2d"], "status": "verified",
        "requires": [], "contract_test": "tests/test_med_dosing_contract.py",
        "readout": "linear",
        "prior_work": [
            {"source": "measurebench_page", "title": "MeasureBench project page",
             "url": "https://flageval-baai.github.io/MeasureBenchPage/",
             "quote": "wrong minor-tick count or reading the wrong edge of the meniscus",
             "used_for": "a wrong reading edge (rear stopper ring or meniscus wall contact) "
                         "that is drawn and gated, and a minor-division question"},
            {"source": "measurebench", "title": "MeasureBench (CVPR 2026)",
             "url": "https://arxiv.org/abs/2510.26865",
             "quote": "Linear: Instruments with linear scales and no pointers",
             "used_for": "linear readout class; dosing instruments extend it with secondary "
                         "units and dose arithmetic"},
        ],
    }

    def knobs(self) -> list[Knob]:
        return [
            Knob("instrument", "semantic", [INSTRUMENTS] * 3),
            Knob("scale_set", "semantic", [{i: SCALES[i][k] for i in INSTRUMENTS} for k in (0, 1, 2)]),
            Knob("value_snap", "semantic", ["minor tick", "quarter minor", "continuous"]),
            Knob("secondary_unit", "semantic", ["tsp/tbsp or mg per instrument"] * 3),
            Knob("stopper_length_mm", "semantic", ["3 to 6"] * 3),
            Knob("roll_deg", "nuisance", [0, "uniform -20..20", "uniform -30..30"]),
            Knob("label_text", "nuisance", ["none", "fictional name", "name, batch, expiry"]),
            Knob("finger_occluder", "nuisance", ["none", "p=0.3", "p=0.5"]),
            Knob("liquid_colour", "nuisance", ["pink", "pink, amber, red, purple", "same"]),
            Knob("background", "nuisance", ["plain", "plain colours plus clutter", "same"]),
            Knob("lighting", "nuisance", ["flat", "linear gradient up to 25%", "same"]),
            Knob("blur", "nuisance", [0.0, 0.5, 0.9]),
            Knob("jpeg_quality", "nuisance", [95, 80, 60]),
        ]

    # ---------- sampling ----------
    def sample_spec(self, seed: int, level: int, instrument: str | None = None) -> MedDosingSpec:
        rng = random.Random(seed)
        inst = instrument or INSTRUMENTS[rng.randrange(3)]
        cap, mj, mn = rng.choice(SCALES[inst][level])
        sec = self._secondary(rng, inst, cap, mn)
        stopper = rng.uniform(3, 6) if inst == "oral_syringe" else 0.0
        rise = rng.uniform(1.5, 2.5) if inst == "dosing_cup" else rng.uniform(0.5, 1.5) if inst == "dropper" else 0.0
        snap = [mn, mn / 4, 0.0][level]
        majors = [round(k * mj, 6) for k in range(1, round(cap / mj) + 1)]
        for _ in range(200):
            v = rng.uniform(0.1 * cap, min(0.9 * cap, cap - 2 * mn))
            if snap:
                v = round(v / snap) * snap
            v = round(v, 4)
            if not 0.1 * cap - 1e-9 <= v <= min(0.9 * cap, cap - 2 * mn) + 1e-9:
                continue
            grid = [round(k * mn, 6) for k in range(1, round(cap / mn) + 1)]
            # to_target: on the minor grid, 2 minor .. 0.4 capacity above the reading
            ups = [g for g in grid if 2 * mn - 1e-9 <= g - v <= max(0.4 * cap, 2 * mn) + 1e-9]
            # at_or_above_target: 50/50 side, 2 minor .. 4 major away
            side = rng.random() < 0.5
            dec = [g for g in grid if 2 * mn - 1e-9 <= (g - v if side else v - g) <= 4 * mj + 1e-9]
            # nearest labelled dose: distractors >= 2 minor farther than the nearest major
            near = min(majors, key=lambda m: (abs(m - v), m))
            others = [m for m in majors if abs(m - v) >= abs(near - v) + 2 * mn - 1e-9]
            if ups and dec and len(others) >= 3:
                break
        else:
            raise RuntimeError(f"no feasible spec for seed {seed}")
        lo_b = math.floor(v / mj + 1e-9) * mj
        bracket = [m for m in others if abs(m - lo_b) < 1e-6 or abs(m - lo_b - mj) < 1e-6]
        rest = [m for m in others if m not in bracket]
        rng.shuffle(rest)
        opts = [near] + (bracket + rest)[:3]
        rng.shuffle(opts)
        s = MedDosingSpec(
            seed=seed, level=level, instrument=inst, capacity=cap, major_ml=mj, minor_ml=mn,
            volume_ml=v, target_ml=rng.choice(ups), decision_ml=rng.choice(dec), mc_options=opts,
            stopper_mm=stopper, rise_mm=rise, drug=drug_name(rng), **sec)
        return resample_nuisance(s, seed, level)

    @staticmethod
    def _secondary(rng, inst, cap, mn) -> dict:
        if inst == "dosing_cup":
            unit = rng.choice(["tsp", "tbsp"])
            f = 1 / 5 if unit == "tsp" else 1 / 15
            smin = 0.5 if unit == "tbsp" or cap <= 50 else 1.0
            return dict(secondary_unit=unit, secondary_factor=f, secondary_minor=smin,
                        secondary_major=2 * smin if smin == 0.5 else 2.0)
        if inst == "oral_syringe" and cap >= 5:
            smin = 0.25 if cap == 5 else 0.5
            return dict(secondary_unit="tsp", secondary_factor=1 / 5, secondary_minor=smin,
                        secondary_major=0.5 if cap == 5 else 1.0)
        c = float(rng.choice(CONC))
        px_per_ml = GRAD_PX / cap
        smin = next(n for n in NICE if n / c * px_per_ml >= 7 and n / c >= 0.5 * mn)
        smaj = smin * (4 if str(smin).startswith(("2.5", "25")) else 5)
        return dict(secondary_unit="mg", secondary_factor=c, secondary_minor=smin,
                    secondary_major=smaj, mg_per_ml=c)

    # ---------- drawing ----------
    def render(self, s: MedDosingSpec) -> Render:
        o = (SS - 1) / 2

        def P(x, y):
            return x * SS + o, y * SS + o

        img = Image.new("RGB", (W * SS, H * SS), s.background)
        d = ImageDraw.Draw(img)
        for cx, cy, r, kind in s.clutter:
            col = tuple(int(0.85 * c + 0.15 * k) for c, k in zip(s.background, (90, 120, 160)))
            box = [*P(cx - r, cy - r), *P(cx + r, cy + r)]
            (d.ellipse if kind == 0 else d.rectangle)(box, fill=col)
        getattr(self, f"_draw_{s.instrument}")(s, d, P)
        # printed scales
        for v, kind in s.ticks():
            y = s.tick_y(v)
            x0 = s.tick_x0(y)
            d.line([P(x0, y), P(x0 + s.tick_len(kind), y)], fill=INK, width=(2 if kind == 2 else 1) * SS)
        for v, kind in s.sec_ticks():
            y = s.tick_y(v)
            x0, dr = s.sec_x0(y)
            ln = (12 if kind else 8) if s.instrument != "oral_syringe" else (20 if kind else 13)
            d.line([P(x0, y), P(x0 + dr * ln, y)], fill=INK, width=(2 if kind else 1) * SS)
        for text, x, y, anchor, size, _ in s.label_items():
            d.text(P(x, y), text, fill=INK, font=font(size * SS), anchor=anchor)
        if s.label_text:
            d.rounded_rectangle([*P(450, 640), *P(630, 770)], radius=6 * SS, fill=(250, 250, 246),
                                outline=(150, 150, 150), width=SS)
            d.multiline_text(P(462, 652), s.label_text, fill=(60, 60, 70), font=font(14 * SS), spacing=6 * SS)
        fb = s.finger_box()
        if fb:
            x0, y0, x1, y1 = fb
            d.rounded_rectangle([*P(x0, y0), *P(x1, y1)], radius=int(22 * SS), fill=SKIN)
            d.rounded_rectangle([*P(x1 - 26, y0 + 8), *P(x1 - 4, y1 - 8)], radius=int(8 * SS),
                                fill=(238, 206, 186))
        img = img.resize((W, H), Image.LANCZOS)
        if s.roll_deg:
            img = img.rotate(s.roll_deg, Image.BICUBIC, center=(XC, CY), fillcolor=s.background)
        if s.light_strength > 0:
            a = np.asarray(img, np.float32)
            yy, xx = np.mgrid[0:H, 0:W]
            t = math.radians(s.light_angle)
            u = (xx - W / 2) * math.cos(t) + (yy - H / 2) * math.sin(t)
            g = 1 - s.light_strength * (u - u.min()) / (u.max() - u.min())
            img = Image.fromarray(np.clip(a * g[..., None], 0, 255).astype(np.uint8))
        img = degrade(img, s.blur, s.jpeg_quality, s.noise_sd, seed=s.seed)
        return Render(img, {"canvas": (W, H), "pivot": (XC, CY)})

    @staticmethod
    def _draw_oral_syringe(s, d, P):
        XL, XR = XC - 60, XC + 60
        y0, yb = 130.0, s.y_of(s.extent_ml) + 20
        d.rectangle([*P(XC - 9, 70), *P(XC + 9, y0 - 6)], fill=WALL)
        d.rectangle([*P(XL - 5, y0 - 6), *P(XR + 5, yb)], fill=WALL)
        d.rectangle([*P(XL, y0), *P(XR, yb)], fill=CLEAR)
        yv, yr = s.y_of(s.volume_ml), s.y_of(s.volume_ml + s.stopper_ml)
        d.rectangle([*P(XC - 14, yr), *P(XC + 14, 772)], fill=ROD)
        d.rectangle([*P(XC - 46, 772), *P(XC + 46, 784)], fill=ROD)
        d.rectangle([*P(XL - 42, yb), *P(XR + 42, yb + 10)], fill=WALL)
        d.rectangle([*P(XL, y0), *P(XR, yv)], fill=s.liquid)
        d.rectangle([*P(XL, yv), *P(XR, yr)], fill=STOP_BODY)
        d.rectangle([*P(XL, yv), *P(XR, yv + RING)], fill=STOP_RING)
        d.rectangle([*P(XL, yr - RING), *P(XR, yr)], fill=STOP_RING)

    @staticmethod
    def _meniscus(s, d, P, floor_pts):
        yv = s.y_of(s.volume_ml)
        hw = s.half_width(yv)
        xs = np.linspace(XC - hw, XC + hw, 160)
        u = np.abs(xs - XC) / hw
        curve = yv - s.rise_px * u ** 4
        d.polygon([*[P(*p) for p in floor_pts[:1]], *[P(x, y) for x, y in zip(xs, curve)],
                   *[P(*p) for p in floor_pts[1:]]], fill=s.liquid)
        band = [P(x, y - BAND) for x, y in zip(xs, curve)] + [P(x, y) for x, y in zip(xs[::-1], curve[::-1])]
        d.polygon(band, fill=_darker(s.liquid))

    def _draw_dosing_cup(self, s, d, P):
        yrim = 600.0 - 1.1 * s.cup_h(s.capacity) * s.px_per_mm
        hr, h0 = s.half_width(yrim), s.half_width(600.0)
        d.polygon([P(XC - hr - 5, yrim), P(XC + hr + 5, yrim), P(XC + h0 + 5, 616), P(XC - h0 - 5, 616)],
                  fill=WALL)
        d.polygon([P(XC - hr, yrim), P(XC + hr, yrim), P(XC + h0, 600), P(XC - h0, 600)], fill=CLEAR)
        yv = s.y_of(s.volume_ml)
        hv = s.half_width(yv)
        self._meniscus(s, d, P, [(XC - h0, 600), (XC + hv, yv - s.rise_px), (XC + h0, 600)])
        d.line([P(XC - hr - 5, yrim), P(XC + hr + 5, yrim)], fill=(170, 180, 188), width=2 * SS)

    def _draw_dropper(self, s, d, P):
        hw = s.half_width(400)
        ytop = s.y_of(s.capacity) - 30
        d.ellipse([*P(XC - hw - 16, 40), *P(XC + hw + 16, ytop + 10)], fill=(120, 70, 86))
        d.rectangle([*P(XC - hw - 4, ytop), *P(XC + hw + 4, 620)], fill=WALL)
        d.polygon([P(XC - hw - 4, 620), P(XC + hw + 4, 620), P(XC + 5, 700), P(XC - 5, 700)], fill=WALL)
        d.rectangle([*P(XC - hw, ytop), *P(XC + hw, 620)], fill=CLEAR)
        d.polygon([P(XC - hw, 620), P(XC + hw, 620), P(XC + 2, 696), P(XC - 2, 696)], fill=s.liquid)
        yv = s.y_of(s.volume_ml)
        self._meniscus(s, d, P, [(XC - hw, 621), (XC + hw, yv - s.rise_px), (XC + hw, 621)])

    # ---------- questions ----------
    def families(self) -> list[Family]:
        def nearest_letter(s):
            i = min(range(4), key=lambda k: abs(s.mc_options[k] - s.volume_ml))
            return "ABCD"[i]

        def sec_tol(s):
            return min(0.5 * s.secondary_minor, 0.5 * s.minor_ml * s.secondary_factor)

        return [
            Family("read_dose", "fine-grained scale reading at the correct edge", "number_unit",
                   lambda s: f"This is an {NAMES[s.instrument]}. Read the dose in mL at "
                             f"{EDGE[s.instrument]} on the mL scale. Finish with a line "
                             "'Answer: <number> mL'." if s.instrument == "oral_syringe" else
                   f"This is a {NAMES[s.instrument]}. Read the dose in mL at {EDGE[s.instrument]} "
                   "on the mL scale. Finish with a line 'Answer: <number> mL'.",
                   lambda s: (s.volume_ml, "mL"), lambda s: 0.5 * s.minor_ml),
            Family("read_secondary", "unit selection when several scales are printed", "number_unit",
                   lambda s: f"Using the {s.secondary_unit} scale printed on the "
                             f"{NAMES[s.instrument]}, what is the dose in {s.secondary_unit}? "
                             f"Read at {EDGE[s.instrument]}. Finish with a line "
                             f"'Answer: <number> {s.secondary_unit}'.",
                   lambda s: (round(s.volume_ml * s.secondary_factor, 4), s.secondary_unit), sec_tol),
            Family("minor_division", "tick-spacing inference from labelled majors", "number_unit",
                   lambda s: f"On the mL scale of this {NAMES[s.instrument]}, how many mL does one "
                             "smallest division represent? Finish with a line 'Answer: <number> mL'.",
                   lambda s: (s.minor_ml, "mL"), lambda s: 1e-6),
            Family("to_target", "dose arithmetic from a reading", "number_unit",
                   lambda s: f"The prescribed dose is {s.target_ml:g} mL. Reading the "
                             f"{NAMES[s.instrument]} at {EDGE[s.instrument]}, how many more mL must "
                             "be drawn up or poured to reach it? Finish with a line "
                             "'Answer: <number> mL'.",
                   lambda s: (round(s.target_ml - s.volume_ml, 4), "mL"), lambda s: 0.5 * s.minor_ml),
            Family("at_or_above_target", "dose decision against a stated target", "yes_no",
                   lambda s: f"Reading the {NAMES[s.instrument]} at {EDGE[s.instrument]}, is the "
                             f"measured dose at or above {s.decision_ml:g} mL? Finish with a line "
                             "'Answer: yes' or 'Answer: no'.",
                   lambda s: "yes" if s.volume_ml >= s.decision_ml else "no"),
            Family("nearest_labelled_dose", "nearest labelled dose", "label",
                   lambda s: "Which labelled mark on the mL scale is closest to the dose shown "
                             f"(read at {EDGE[s.instrument]})? "
                             + " ".join(f"{L}) {o:g} mL" for L, o in zip("ABCD", s.mc_options))
                             + ". Finish with a line 'Answer: <letter>'.",
                   nearest_letter),
        ]

    # ---------- gates ----------
    @staticmethod
    def _upright_lum(s, r) -> np.ndarray:
        img = r.image
        if s.roll_deg:
            img = img.rotate(-s.roll_deg, Image.BICUBIC, center=(XC, CY), fillcolor=s.background)
        return np.asarray(img.convert("L"), np.float32)

    @staticmethod
    def _column(L, x, y0, y1, w=2):
        xi = int(round(x))
        y0, y1 = max(int(y0), 1), min(int(y1), H - 2)
        return y0, L[y0:y1, xi - w:xi + w + 1].mean(axis=1)

    @staticmethod
    def _cross(p, j, thr, falling=True):
        """Sub-pixel position of the thr crossing between rows j and j+1."""
        a, b = p[j], p[j + 1]
        return j + (a - thr) / (a - b) if a != b else j + 0.5

    def _edge(self, s, L, x, y0, y1, kind):
        """kind 'first_fall': first strong light-to-dark step; 'last_rise': last strong dark-to-light."""
        top, p = self._column(L, x, y0, y1)
        g = np.diff(p)
        if len(g) < 8:
            return float("nan")
        if kind == "first_fall":
            j = int(np.argmax(-g > 0.5 * (-g).max()))
            hi, lo = p[max(j - 5, 0):j + 1].max(), p[j + 1:j + 6].min()
        else:
            idx = np.where(g > 0.5 * g.max())[0]
            j = int(idx[-1])
            lo, hi = p[max(j - 4, 0):j + 1].min(), p[j + 1:j + 6].max()
        thr = (hi + lo) / 2
        for k in range(max(j - 4, 0), min(j + 5, len(p) - 1)):
            if (p[k] - thr) * (p[k + 1] - thr) <= 0 and p[k] != p[k + 1]:
                if (kind == "first_fall") == (p[k] > p[k + 1]):
                    return top + self._cross(p, k, thr)
        return float("nan")

    def measure_reading(self, s: MedDosingSpec, L: np.ndarray) -> float:
        """G1 measurement: the reading edge at the centre column, in mL."""
        if s.instrument == "oral_syringe":
            y = self._edge(s, L, XC, 134, s.y_of(s.extent_ml) + 12, "first_fall")
        elif s.instrument == "dosing_cup":
            yrim = 600.0 - 1.1 * s.cup_h(s.capacity) * s.px_per_mm
            y = self._edge(s, L, XC, yrim + 6, 596, "first_fall") + BAND
        else:
            y = self._edge(s, L, XC, s.y_of(s.capacity) - 26, 616, "first_fall") + BAND
        return s.v_of(y) if np.isfinite(y) else float("nan")

    def _tick_rows(self, s, L, xfun, ticks, excl):
        """Detect tick rows in a strip whose columns at row y are xfun(y); returns (found, want)."""
        ys = [s.tick_y(v) for v, _ in ticks]
        ya, yb = sorted(ys)[:2], sorted(ys)[-2:]
        y0 = int(round(ya[0] - min(8.0, 0.45 * (ya[1] - ya[0]))))
        y1 = int(round(yb[1] + min(8.0, 0.45 * (yb[1] - yb[0])))) + 1
        prof = np.array([L[y, int(round(xfun(y)[0])):int(round(xfun(y)[1])) + 1].mean()
                         for y in range(y0, y1)])
        pad = np.pad(prof, 5, mode="edge")
        win = np.lib.stride_tricks.sliding_window_view(pad, 11)
        base = np.percentile(win, 80, axis=1)
        q = (base - prof) / np.maximum(base - INK_L * base / 240.0, 20.0)

        def bad(y):
            return any(a - 2 <= y <= b + 2 for a, b in excl)

        found = []
        for i in range(1, len(q) - 1):
            if q[i] >= 0.3 and q[i] >= q[i - 1] and q[i] > q[i + 1]:
                den = q[i - 1] - 2 * q[i] + q[i + 1]
                y = y0 + i + (0.5 * (q[i - 1] - q[i + 1]) / den if den < 0 else 0.0)
                if found and y - found[-1][0] < 2.5:
                    if q[i] > found[-1][1]:
                        found[-1] = (y, q[i])
                    continue
                found.append((y, q[i]))
        found = [(y, h) for y, h in found if not bad(y)]
        want = [(y, v) for y, (v, _) in zip(ys, ticks) if not bad(y)]
        return found, (want, excl)

    def _match(self, s, found, want_excl, spacing_ml, frac):
        """Every expected tick needs a detected row within `frac` of its local spacing, and no
        detected row may lack a tick. Rows within 4 px of an excluded band (occluder, edge
        feature) may go either way, because the band edge can split a blurred tick."""
        want, excl = want_excl

        def near_band(y):
            return any(a - 4 <= y <= b + 4 for a, b in excl)

        worst, missing, used = 0.0, 0, set()
        for yw, v in want:
            sp = s.px_per_ml_at(v) * spacing_ml
            j = min(range(len(found)), key=lambda k: abs(found[k][0] - yw), default=None)
            if j is None or abs(found[j][0] - yw) > 0.5 * sp:
                missing += not near_band(yw)
                continue
            used.add(j)
            worst = max(worst, abs(found[j][0] - yw) / sp)
        extra = sum(1 for k, (y, _) in enumerate(found) if k not in used and not near_band(y))
        ok = missing == 0 and extra == 0 and worst <= frac
        return ok, {"found": len(found), "want": len(want), "missing": missing, "extra": extra,
                    "worst_frac": round(worst, 3)}

    def _excl(self, s):
        ex = [s.edge_band()]
        fb = s.finger_box()
        if fb:
            ex.append((fb[1] - 3, fb[3] + 3))
        return ex

    def domain_checks(self, s: MedDosingSpec, r: Render) -> list[CheckResult]:
        L = self._upright_lum(s, r)
        out = []
        mpx = s.px_per_ml_at(s.volume_ml) * s.minor_ml
        # G1 reading edge
        found = self.measure_reading(s, L)
        err = abs(found - s.volume_ml) / s.minor_ml if np.isfinite(found) else float("inf")
        out.append(CheckResult("reading_edge_recovered", err <= 0.2,
                               {"found_ml": found, "spec_ml": s.volume_ml, "err_minor": err}))
        # G2 primary ticks
        ex = self._excl(s)
        if s.instrument == "dropper":
            strip = lambda y: (s.tick_x0(y) + 2, s.tick_x0(y) + 6)  # noqa: E731
        else:
            strip = lambda y: (s.tick_x0(y) + 3, s.tick_x0(y) + 9)  # noqa: E731
        f, w = self._tick_rows(s, L, strip, s.ticks(), ex)
        ok, det = self._match(s, f, w, s.minor_ml, 0.15)
        out.append(CheckResult("tick_positions", ok, det))
        # G10 contrast of ticks near the reading
        near = [h for y, h in f if abs(y - s.y_of(s.volume_ml)) <= 4 * mpx]
        # floor 0.25 of full ink contrast, set by me (the design names no value): level 2 ticks
        # measured >= 0.32 in tuning, and blur 4 fails it (test_negative_blur_erases_ticks)
        out.append(CheckResult("tick_contrast_after_degrade", len(near) >= 2 and min(near) >= 0.25,
                               {"n": len(near), "min": round(min(near), 3) if near else None}))
        # G6 secondary ticks
        sec = s.sec_ticks()

        def sstrip(y):
            x0, dr = s.sec_x0(y)
            return (x0 + dr * 3, x0 + dr * 6) if dr > 0 else (x0 - 9, x0 - 3)

        f2, w2 = self._tick_rows(s, L, sstrip, sec, ex)
        ok2, det2 = self._match(s, f2, w2, s.secondary_minor / s.secondary_factor, 0.15)
        out.append(CheckResult("secondary_scale_consistent", ok2, det2))
        # G3 wrong edge present (only when it is at least half a minor away)
        off = s.wrong_offset_minor()
        if off >= 0.5:
            if s.instrument == "oral_syringe":
                yr = self._edge(s, L, XC, s.y_of(s.volume_ml) + 2, s.y_of(s.extent_ml) + 18, "last_rise")
                meas = (s.v_of(yr) - s.volume_ml) / s.minor_ml if np.isfinite(yr) else float("inf")
            else:
                yv = s.y_of(s.volume_ml)
                u = 0.85
                xu = XC + u * s.half_width(yv)
                ye = self._edge(s, L, xu, yv - s.rise_px - 2 * mpx, yv + 2 * mpx, "first_fall") + BAND
                yc = self._edge(s, L, XC, yv - 2 * mpx, yv + 2 * mpx, "first_fall") + BAND
                meas = (yc - ye) / u ** 4 / mpx
            out.append(CheckResult("wrong_edge_present", abs(meas - off) <= 0.3,
                                   {"measured_minor": meas, "spec_minor": off}))
        # G7 label ink in protected boxes
        worst = 0.0
        p0, p1 = s.protected_rows()
        bg_l = _lum(s.background)
        for text, x, y, anchor, size, role in s.label_items():
            # the cup's secondary unit sits inside the cup next to scale ink: not a clean box
            if role == "sec" or (role.startswith("major") and not p0 <= y <= p1) or \
                    (role == "sec_unit" and s.instrument == "dosing_cup"):
                continue
            x0, y0, x1, y1 = _text_box(text, x, y, anchor, size)
            xi0, yi0, xi1, yi1 = int(x0), int(y0), int(math.ceil(x1)), int(math.ceil(y1))
            patch = L[yi0:yi1 + 1, xi0:xi1 + 1]
            ring = np.concatenate([L[yi0 - 2, xi0:xi1 + 1], L[yi1 + 2, xi0:xi1 + 1],
                                   L[yi0:yi1 + 1, xi0 - 2], L[yi0:yi1 + 1, xi1 + 2]])
            ref = float(np.median(ring))
            ink = float(np.clip((ref - patch) / (ref * (1 - INK_L / bg_l)), 0, 1).sum())
            want = _clean_ink(text, size, anchor, round(x % 1, 2), round(y % 1, 2))
            worst = max(worst, abs(ink / want - 1))
        out.append(CheckResult("label_ink", worst <= 0.2, {"worst_rel_dev": round(worst, 3)}))
        # S2 legibility and S3 occluder placement (spec geometry)
        mins = min(s.px_per_ml_at(v) * s.minor_ml for v, _ in s.ticks() if v <= s.capacity)
        out.append(CheckResult("ticks_legible", mins >= 5.0, {"min_minor_px": round(mins, 2)}))
        fb = s.finger_box()
        clear = True
        if fb:
            a, b = s.protected_rows()
            u0, u1 = s.unit_rows()
            clear = (fb[3] < a or fb[1] > b) and (fb[3] < u0 or fb[1] > u1) and fb[2] < XC - 6
        out.append(CheckResult("occluder_clear", clear, {"finger_y": s.finger_y}))
        return out
