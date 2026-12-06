"""Bar charts with a log10 value axis: spec -> image, questions, answers, domain checks.

Reading a log axis is a known weak spot for vision-language models: equal pixel steps mean equal
ratios, minor ticks are unevenly spaced, and labels skip whole decades. Every answer is computed
from the spec; every bar top is re-measured from pixels before a task is kept.

Tolerance is defined in log space. tol_dex is a quarter of the smallest reading-grid step at that
level, in decades:
  level 0 (values on the 1-2-5 ladder, no minor ticks): grid 1, 2, 5, 10 -> smallest step
          log10(2) = 0.301 dex -> tol_dex = 0.0753 (about 19%)
  level 1, 2 (minor ticks 2..9): smallest step log10(10/9) = 0.0458 dex -> tol_dex = 0.0114 (2.7%)
The scorer uses an absolute tolerance, so a reading of value v gets v * (10**tol_dex - 1), the
larger (upper) side of the dex band. A ratio of two readings gets the propagated 2 * tol_dex.

The chart is drawn at SS x resolution and box-downsampled, so bar tops land within 1/(2*SS) px of
their exact position and the bar gate can be held to half the answer tolerance.
"""
from __future__ import annotations

import io
import itertools
import math
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Family, Knob, Render

W, H = 1024, 768
LEFT, RIGHT, TOP, BOTTOM = 130, 40, 90, 110   # plot area margins in px
SS = 4                                         # supersampling factor

NAMES = ["Argon", "Boron", "Cobalt", "Copper", "Erbium", "Gold", "Helium", "Iodine", "Iron", "Lead",
         "Lithium", "Neon", "Nickel", "Osmium", "Radon", "Silver", "Sodium", "Sulfur", "Tin",
         "Xenon", "Zinc", "Carbon", "Oxygen", "Barium"]
QUANTITIES = [("Contaminant level", "ppm"), ("Activity", "Bq"), ("Bacterial load", "CFU/mL"),
              ("Concentration", "mg/L"), ("Count rate", "counts/s"), ("Dose rate", "uSv/h")]
PALETTE = [(52, 101, 164), (204, 85, 0), (46, 139, 87), (128, 64, 160), (200, 40, 60),
           (0, 128, 140)]

N_BARS = {0: (3, 4), 1: (5, 7), 2: (7, 10)}
N_DECADES = {0: (2, 3), 1: (3, 4), 2: (4, 6)}
DEC_LO = {0: (-1, 2), 1: (-1, 2), 2: (-2, 1)}
TOL_DEX = {0: math.log10(2) / 4, 1: math.log10(10 / 9) / 4, 2: math.log10(10 / 9) / 4}
BLUR = [0.0, 0.6, 1.0]
JPEG = [95, 80, 60]
MAX_ROT = [0.0, 0.0, 2.0]
GRID_STYLES = ["solid", "dashed", "dotted"]
LABEL_STYLES = ["plain", "power"]


class LogBarSpec(BaseModel):
    seed: int
    level: int
    quantity: str
    unit: str
    names: list[str]
    values: list[float]
    dec_lo: int
    dec_hi: int
    minor_ticks: bool
    tol_dex: float
    read_target: int
    ratio_pair: tuple[int, int]     # values[a] > values[b]
    gap_pair: tuple[int, int]       # values[a] > values[b], dex gap not near x.5
    threshold: float
    # nuisance
    label_style: str
    grid_style: str
    bar_color: tuple[int, int, int]
    font_scale: float
    rotation_deg: float
    blur: float
    jpeg_quality: int

    def dex(self, i: int) -> float:
        return math.log10(self.values[i])


# ---- geometry (low-res continuous coordinates, pixel i centred at i) ----------------------------

def _plot_box() -> tuple[float, float, float, float]:
    return LEFT, TOP, W - RIGHT, H - BOTTOM


def _y_of(s: LogBarSpec, v: float) -> float:
    x0, y0, x1, y1 = _plot_box()
    return y1 - (math.log10(v) - s.dec_lo) / (s.dec_hi - s.dec_lo) * (y1 - y0)


def _bar_x(s: LogBarSpec, i: int) -> tuple[float, float]:
    x0, _, x1, _ = _plot_box()
    slot = (x1 - x0) / len(s.values)
    c = x0 + (i + 0.5) * slot
    return c - 0.3 * slot, c + 0.3 * slot


def _affine(s: LogBarSpec) -> np.ndarray:
    """Flat chart -> image, in OpenCV pixel-centre coordinates."""
    return cv2.getRotationMatrix2D(((W - 1) / 2, (H - 1) / 2), s.rotation_deg, 1.0)


def _base_px(s: LogBarSpec) -> float:
    return 18 * s.font_scale


def _font(px: float) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=max(1, int(round(px))))


def _decade_label(k: int) -> str:
    if k >= 6:
        return f"{10 ** (k - 6)}M"
    if k >= 3:
        return f"{10 ** (k - 3)}k"
    return f"{10 ** k:g}" if k >= 0 else f"{10.0 ** k:.{-k}f}"


def fmt_num(v: float) -> str:
    """Plain decimal, never scientific notation."""
    if v >= 1 and abs(v - round(v)) < 1e-9:
        return f"{int(round(v)):,}"
    return f"{v:.6g}" if v < 1e5 else f"{v:,.0f}"


def _nice(v: float) -> float:
    return float(f"{v:.6g}")


class LogBarGenerator:
    name = "log_bar_chart"
    version = "0.1.0"
    meta = {
        "domain": "charts",
        "description": "Vertical bar charts with a log10 value axis: read a bar, ratio of two bars, "
                       "largest bar, count above a threshold, orders-of-magnitude gap.",
        "image": "1024x768 Pillow chart, supersampled; decade gridlines, minor log ticks at "
                 "level >= 1, rotation up to 2 deg at level 2",
        "tags": ["chart", "log-scale", "2d", "reading", "ratio", "counting"],
        "status": "verified",
        "requires": [],
        "contract_test": "tests/test_logbar_contract.py",
    }

    def knobs(self) -> list[Knob]:
        return [
            Knob("n_bars", "semantic", [N_BARS[k] for k in (0, 1, 2)]),
            Knob("n_decades", "semantic", [N_DECADES[k] for k in (0, 1, 2)]),
            Knob("value_grid", "semantic", ["1-2-5 ladder", "minor ticks 1..9", "continuous"]),
            Knob("minor_ticks", "semantic", [False, True, True]),
            Knob("label_style", "nuisance", LABEL_STYLES),
            Knob("grid_style", "nuisance", GRID_STYLES),
            Knob("bar_color", "nuisance", PALETTE),
            Knob("font_scale", "nuisance", [(0.9, 1.15)] * 3),
            Knob("rotation_deg", "nuisance", MAX_ROT),
            Knob("blur", "nuisance", BLUR),
            Knob("jpeg_quality", "nuisance", JPEG),
        ]

    # ---- sampling --------------------------------------------------------------------------------

    def sample_spec(self, seed: int, level: int) -> LogBarSpec:
        rng = random.Random(seed)
        n = rng.randint(*N_BARS[level])
        n_dec = rng.randint(*N_DECADES[level])
        dec_lo = rng.randint(*DEC_LO[level])
        dec_hi = dec_lo + n_dec
        tol = TOL_DEX[level]
        names = rng.sample(NAMES, n)
        quantity, unit = rng.choice(QUANTITIES)
        if level == 0:
            ladder = [_nice(d * 10.0 ** k) for k in range(dec_lo, dec_hi) for d in (1, 2, 5)]
        elif level == 1:
            ladder = [_nice(d * 10.0 ** k) for k in range(dec_lo, dec_hi) for d in range(1, 10)]
        else:
            ladder = None
        if ladder is not None:  # keep every bar visibly above the axis floor
            ladder = [v for v in ladder if math.log10(v) - dec_lo >= 0.15]
        thresholds = [_nice(d * 10.0 ** k) for k in range(dec_lo, dec_hi + 1) for d in (1, 2, 5)
                      if dec_lo < math.log10(d * 10.0 ** k) < dec_hi]
        guard_thr = max(3 * tol, 0.03)
        guard_gap = 2 * tol + 0.05
        for _ in range(2000):
            if ladder is not None:
                values = rng.sample(ladder, n)
            else:
                values = [_nice(10 ** rng.uniform(dec_lo + 0.12, dec_hi - 0.03)) for _ in range(n)]
            dx = [math.log10(v) for v in values]
            if min(abs(a - b) for a, b in itertools.combinations(dx, 2)) <= 2 * tol:
                continue  # bars must be distinguishable within tolerance
            thr = [t for t in thresholds if min(abs(math.log10(t) - d) for d in dx) > guard_thr]
            pairs = [(a, b) for a in range(n) for b in range(n) if values[a] > values[b]]
            gaps = [(a, b) for a, b in pairs
                    if abs((dx[a] - dx[b]) % 1 - 0.5) > guard_gap and dx[a] - dx[b] > 0.5]
            if thr and gaps:
                break
        else:
            raise RuntimeError(f"could not sample a valid log bar spec for seed {seed}")
        return LogBarSpec(
            seed=seed, level=level, quantity=quantity, unit=unit, names=names, values=values,
            dec_lo=dec_lo, dec_hi=dec_hi, minor_ticks=level >= 1, tol_dex=tol,
            read_target=rng.randrange(n), ratio_pair=rng.choice(pairs), gap_pair=rng.choice(gaps),
            threshold=rng.choice(thr),
            label_style=rng.choice(LABEL_STYLES), grid_style=rng.choice(GRID_STYLES),
            bar_color=rng.choice(PALETTE), font_scale=rng.uniform(0.9, 1.15),
            rotation_deg=rng.uniform(-MAX_ROT[level], MAX_ROT[level]),
            blur=BLUR[level], jpeg_quality=JPEG[level])

    # ---- rendering -------------------------------------------------------------------------------

    def render(self, s: LogBarSpec) -> Render:
        img = Image.new("RGB", (W * SS, H * SS), (255, 255, 255))
        d = ImageDraw.Draw(img)

        def P(v: float) -> float:  # low-res continuous coordinate -> high-res continuous
            return SS * (v + 0.5)

        def row(v: float) -> int:  # first high-res row/column at or after low-res edge v
            return int(round((v + 0.5) * SS))

        def hline(y: float, x0: float, x1: float, fill, style: str = "solid") -> None:
            yy = P(y)  # 1 low-res px line centred on y
            if style == "solid":
                d.line([(P(x0), yy), (P(x1), yy)], fill=fill, width=SS)
                return
            dash, gap = (8, 5) if style == "dashed" else (2, 4)
            x = x0
            while x < x1:
                d.line([(P(x), yy), (P(min(x + dash, x1)), yy)], fill=fill, width=SS)
                x += dash + gap

        x0, y0, x1, y1 = _plot_box()
        base = _base_px(s)
        f_tick, f_name = _font(base * SS), _font(base * SS)
        f_title, f_sup = _font(1.35 * base * SS), _font(0.65 * base * SS)

        # gridlines (behind the bars)
        for k in range(s.dec_lo, s.dec_hi + 1):
            hline(_y_of(s, 10.0 ** k), x0, x1, (190, 190, 190), s.grid_style)
            if s.minor_ticks and k < s.dec_hi:
                for m in range(2, 10):
                    hline(_y_of(s, m * 10.0 ** k), x0, x1, (232, 232, 232), "solid")
        # bars
        for i, v in enumerate(s.values):
            bx0, bx1 = _bar_x(s, i)
            d.rectangle([row(bx0), row(_y_of(s, v)), row(bx1) - 1, row(y1) - 1],
                        fill=tuple(s.bar_color))
        # axes, ticks, labels
        d.line([(P(x0), P(y0)), (P(x0), P(y1))], fill=(30, 30, 30), width=2 * SS)
        d.line([(P(x0), P(y1)), (P(x1), P(y1))], fill=(30, 30, 30), width=2 * SS)
        for k in range(s.dec_lo, s.dec_hi + 1):
            y = _y_of(s, 10.0 ** k)
            d.line([(P(x0 - 8), P(y)), (P(x0), P(y))], fill=(30, 30, 30), width=2 * SS)
            if s.label_style == "plain":
                d.text((P(x0 - 12), P(y)), _decade_label(k), fill=(20, 20, 20), font=f_tick,
                       anchor="rm")
            else:
                exp = str(k)
                d.text((P(x0 - 12), P(y - 0.35 * base)), exp, fill=(20, 20, 20), font=f_sup,
                       anchor="rm")
                ew = d.textlength(exp, font=f_sup)
                d.text((P(x0 - 13) - ew, P(y)), "10", fill=(20, 20, 20), font=f_tick, anchor="rm")
            if s.minor_ticks and k < s.dec_hi:
                for m in range(2, 10):
                    ym = _y_of(s, m * 10.0 ** k)
                    d.line([(P(x0 - 4), P(ym)), (P(x0), P(ym))], fill=(30, 30, 30), width=SS)
        for i, name in enumerate(s.names):
            bx0, bx1 = _bar_x(s, i)
            d.text((P((bx0 + bx1) / 2), P(y1 + 12)), name, fill=(20, 20, 20), font=f_name,
                   anchor="mt")
        d.text((P(W / 2), P(TOP / 2 - 5)), f"{s.quantity} by sample", fill=(15, 15, 15),
               font=f_title, anchor="mm")
        # rotated y-axis label
        lab = f"{s.quantity} ({s.unit}, log scale)"
        tw = int(d.textlength(lab, font=f_name)) + 4 * SS
        timg = Image.new("RGB", (tw, int(base * SS * 1.6)), (255, 255, 255))
        ImageDraw.Draw(timg).text((tw / 2, timg.height / 2), lab, fill=(20, 20, 20), font=f_name,
                                  anchor="mm")
        timg = timg.rotate(90, expand=True)
        img.paste(timg, (int(P(22)), int(P((y0 + y1) / 2)) - timg.height // 2))

        img = img.resize((W, H), Image.BOX)
        if s.rotation_deg:
            arr = cv2.warpAffine(np.asarray(img), _affine(s), (W, H), flags=cv2.INTER_LINEAR,
                                 borderValue=(255, 255, 255))
            img = Image.fromarray(arr)
        if s.blur > 0:
            img = img.filter(ImageFilter.GaussianBlur(s.blur))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=s.jpeg_quality)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
        return Render(img, {"affine": _affine(s).tolist(), "plot_box": _plot_box(),
                            "bar_x": [_bar_x(s, i) for i in range(len(s.values))],
                            "bar_top_y": [_y_of(s, v) for v in s.values]})

    # ---- questions -------------------------------------------------------------------------------

    def families(self) -> list[Family]:
        plain = " Write the number in plain decimal notation (for example 25000 or 0.03, not 2.5e4 or 25k)."
        return [
            Family("read_bar", "read a log axis", "number_unit",
                   lambda s: f"In this chart, what is the value of bar '{s.names[s.read_target]}'?"
                             f"{plain} Finish with a line 'Answer: <number> <unit>'.",
                   lambda s: (s.values[s.read_target], s.unit),
                   lambda s: s.values[s.read_target] * (10 ** s.tol_dex - 1)),
            Family("ratio", "ratio on a log axis", "number_unit",
                   lambda s: f"How many times larger is the value of bar '{s.names[s.ratio_pair[0]]}' "
                             f"than the value of bar '{s.names[s.ratio_pair[1]]}'?{plain} Finish "
                             "with a line 'Answer: <number>'.",
                   lambda s: (_nice(s.values[s.ratio_pair[0]] / s.values[s.ratio_pair[1]]), ""),
                   lambda s: (s.values[s.ratio_pair[0]] / s.values[s.ratio_pair[1]])
                   * (10 ** (2 * s.tol_dex) - 1)),
            Family("largest", "comparison", "label",
                   lambda s: "Which bar in this chart has the largest value? Finish with a line "
                             "'Answer: <bar name>'.",
                   lambda s: s.names[max(range(len(s.values)), key=lambda i: s.values[i])]),
            Family("count_above", "threshold counting on a log axis", "number_unit",
                   lambda s: f"How many bars have a value greater than {fmt_num(s.threshold)} "
                             f"{s.unit}? Finish with a line 'Answer: <number>'.",
                   lambda s: (sum(v > s.threshold for v in s.values), "")),
            Family("order_of_magnitude_gap", "orders of magnitude", "number_unit",
                   lambda s: f"Bar '{s.names[s.gap_pair[0]]}' is larger than bar "
                             f"'{s.names[s.gap_pair[1]]}'. By how many orders of magnitude (powers "
                             "of ten), rounded to the nearest whole number? Finish with a line "
                             "'Answer: <number>'.",
                   lambda s: (round(s.dex(s.gap_pair[0]) - s.dex(s.gap_pair[1])), "")),
        ]

    # ---- domain checks ---------------------------------------------------------------------------

    def measure_bars(self, s: LogBarSpec, img: Image.Image) -> list[dict]:
        """Re-measure each bar top from pixels: average 'bar colour' coverage over the bar's central
        columns, find the 0.5 crossing to sub-pixel precision, map it back through the axis."""
        arr = np.asarray(img).astype(np.float32)
        M = _affine(s)
        c = np.array(s.bar_color, np.float32)
        ref = float(np.linalg.norm(np.float32([255, 255, 255]) - c))
        x0, y0, x1, y1 = _plot_box()
        step = 0.25
        ys = np.arange(y0 - 15, y1 - 3, step, dtype=np.float32)
        out = []
        for i, v in enumerate(s.values):
            bx0, bx1 = _bar_x(s, i)
            w = bx1 - bx0
            xs = np.linspace(bx0 + 0.25 * w, bx1 - 0.25 * w, 15, dtype=np.float32)
            X, Y = np.meshgrid(xs, ys)  # (len(ys), len(xs))
            mx = (M[0, 0] * X + M[0, 1] * Y + M[0, 2]).astype(np.float32)
            my = (M[1, 0] * X + M[1, 1] * Y + M[1, 2]).astype(np.float32)
            samp = cv2.remap(arr, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            barness = np.clip(1 - np.linalg.norm(samp - c, axis=-1) / ref, 0, 1).mean(axis=1)
            hit = np.nonzero(barness >= 0.5)[0]
            if len(hit) == 0 or hit[0] == 0:
                out.append({"bar": i, "found": False})
                continue
            j = hit[0]
            p0, p1 = barness[j - 1], barness[j]
            y_top = float(ys[j - 1] + (0.5 - p0) / max(p1 - p0, 1e-6) * step)
            dex = s.dec_lo + (y1 - y_top) / (y1 - y0) * (s.dec_hi - s.dec_lo)
            out.append({"bar": i, "found": True, "y_top": y_top, "dex_measured": dex,
                        "err_dex": abs(dex - math.log10(v))})
        return out

    def domain_checks(self, s: LogBarSpec, r: Render) -> list[CheckResult]:
        bars = self.measure_bars(s, r.image)
        gate = 0.5 * s.tol_dex  # a perfect reader of the image stays inside the answer tolerance
        ok_bars = all(b["found"] and b["err_dex"] <= gate for b in bars)
        worst = max((b.get("err_dex", float("inf")) for b in bars), default=0.0)
        # legibility: font size and every name fits its slot
        base = _base_px(s)
        f = _font(base)
        dd = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        slot = (W - RIGHT - LEFT) / len(s.values)
        widest = max(dd.textlength(nm, font=f) for nm in s.names)
        px_per_dec = (H - BOTTOM - TOP) / (s.dec_hi - s.dec_lo)
        dx = [s.dex(i) for i in range(len(s.values))]
        heights = [_plot_box()[3] - _y_of(s, v) for v in s.values]
        thr_margin = min(abs(math.log10(s.threshold) - d) for d in dx)
        a, b = s.gap_pair
        gap_margin = abs((dx[a] - dx[b]) % 1 - 0.5)
        return [
            CheckResult("bars_recovered", ok_bars, {"gate_dex": gate, "worst_err_dex": worst,
                                                     "bars": bars}),
            CheckResult("labels_legible", base >= 12 and widest <= slot - 6
                        and px_per_dec >= 3 * base,
                        {"font_px": base, "widest_name_px": widest, "slot_px": slot,
                         "px_per_decade": px_per_dec}),
            CheckResult("bars_not_clipped", min(heights) >= 10 and max(dx) < s.dec_hi,
                        {"min_bar_px": min(heights), "max_dex": max(dx), "dec_hi": s.dec_hi}),
            CheckResult("bars_distinct",
                        min(abs(p - q) for p, q in itertools.combinations(dx, 2)) > 2 * s.tol_dex,
                        {"min_gap_dex": min(abs(p - q) for p, q in itertools.combinations(dx, 2))}),
            CheckResult("threshold_margin", thr_margin > max(3 * s.tol_dex, 0.03),
                        {"margin_dex": thr_margin}),
            CheckResult("gap_margin", gap_margin > 2 * s.tol_dex + 0.05,
                        {"distance_from_half_dex": gap_margin}),
        ]
