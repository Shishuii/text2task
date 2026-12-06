"""Linear-axis charts: spec, geometry, renderer, measurement and gates shared by every chart type.

Geometry rule: one affine per axis, computed from the spec axis range and the fixed plot box of the
spec's canvas, used by both the renderer and the gates. Low-res continuous coordinates put pixel i
at i (it spans [i - 0.5, i + 0.5]); drawn at SS x, a centre c goes to c*SS + (SS-1)/2 and an edge e
to the first high-res row round((e + 0.5)*SS). Render.aux carries only the fixed plot box.
"""
from __future__ import annotations

import io
import math
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from pydantic import BaseModel

from vtf.core.contract import CheckResult, Render
from vtf.generators.common import font
from vtf.generators.linchart.palette import THEMES, verified, verified_pie

SS = 4
CANVASES = [(1024, 768), (960, 720), (880, 660)]
LEFT, RIGHT, TOP, BOTTOM = 110, 190, 90, 90
FIXED_NUISANCE = dict(theme="classic", palette="tab10", font_scale=1.0, mark_weight="normal",
                      canvas=(1024, 768), jpeg_quality=None, blur=0.0)
WEIGHTS = {"thin": dict(R=4, lw=1.5, bar=0.5), "normal": dict(R=5, lw=2.0, bar=0.6),
           "bold": dict(R=6, lw=3.0, bar=0.7)}
HALO = 2
R_MAX = 6                         # worst-case marker radius (bold)
RING_GAP = 4                      # ring radius = R + HALO + RING_GAP
TICK_NCC = 0.9                    # tick_labels gate threshold
NVL_DIST, NVL_MAX = 45.0, 12      # no_value_labels: colour distance and allowed stray pixels


class ChartSpec(BaseModel):
    seed: int
    level: int
    kind: str                       # bar | line | scatter | grouped | stacked | pie
    quantity: str
    unit: str
    cat_word: str = ""
    x_title: str = ""
    orientation: str = "vertical"
    gridlines: str
    legend_position: str
    lo: float
    major: float
    minor_div: int
    n_int: int
    r: float
    t: float
    minor_ticks: bool
    categories: list[str] = []
    series: list[str] = []
    values: list[list[float]] = []  # [series][category] for bar and line
    x_major: float = 0.0
    x_n_int: int = 0
    pts: list[tuple[float, float, int]] = []  # scatter (x, y, group)
    ring: int = -1
    threshold: float | None = None
    start_angle: float = 0.0        # pie: degrees clockwise from 12 o'clock
    q: dict[str, Any] = {}
    para: dict[str, int] = {}
    # nuisance
    theme: str = "classic"
    palette: str = "tab10"
    font_scale: float = 1.0
    mark_weight: str = "normal"
    canvas: tuple[int, int] = (1024, 768)
    jpeg_quality: int | None = None
    blur: float = 0.0

    @property
    def hi(self) -> float:
        return self.lo + self.n_int * self.major

    @property
    def x_hi(self) -> float:
        return self.x_n_int * self.x_major


# ---- geometry ------------------------------------------------------------------------------------

def plot_box(canvas) -> tuple[float, float, float, float]:
    w, h = canvas
    return float(LEFT), float(TOP), float(w - RIGHT), float(h - BOTTOM)


def value_axis_len(canvas, orientation: str) -> float:
    x0, y0, x1, y1 = plot_box(canvas)
    return (x1 - x0) if orientation == "horizontal" else (y1 - y0)


def min_value_axis_len(orientation: str) -> float:
    return min(value_axis_len(c, orientation) for c in CANVASES)


def min_x_axis_len() -> float:
    return min(value_axis_len(c, "horizontal") for c in CANVASES)


def vpos(s: ChartSpec, v: float) -> float:
    """Value -> px along the value axis (y for vertical charts, x for horizontal bars)."""
    x0, y0, x1, y1 = plot_box(s.canvas)
    f = (v - s.lo) / (s.hi - s.lo)
    return x0 + f * (x1 - x0) if s.orientation == "horizontal" else y1 - f * (y1 - y0)


def xpos(s: ChartSpec, x: float) -> float:
    x0, _, x1, _ = plot_box(s.canvas)
    return x0 + x / s.x_hi * (x1 - x0)


def px_per_unit(s: ChartSpec) -> float:
    return value_axis_len(s.canvas, s.orientation) / (s.hi - s.lo)


def cat_center(s: ChartSpec, i: int) -> float:
    x0, y0, x1, y1 = plot_box(s.canvas)
    if s.orientation == "horizontal":
        return y0 + (i + 0.5) * (y1 - y0) / len(s.categories)
    return x0 + (i + 0.5) * (x1 - x0) / len(s.categories)


def bar_half(s: ChartSpec) -> float:
    x0, y0, x1, y1 = plot_box(s.canvas)
    span = (y1 - y0) if s.orientation == "horizontal" else (x1 - x0)
    return 0.5 * WEIGHTS[s.mark_weight]["bar"] * span / len(s.categories)


def sub_half(s: ChartSpec) -> float:
    """Grouped bars: half width of one series' bar inside a category slot."""
    return bar_half(s) / len(s.series)


def sub_center(s: ChartSpec, k: int, j: int) -> float:
    """Grouped bars: series k of category j, left to right (vertical) or top to bottom."""
    return cat_center(s, j) - bar_half(s) + (2 * k + 1) * sub_half(s)


def cum(s: ChartSpec, k: int, j: int) -> float:
    """Stacked bars: value at the top of segment k (series 0 at the bottom) in category j."""
    return s.lo + sum(s.values[i][j] for i in range(k + 1))


def pie_geom(s: ChartSpec) -> tuple[float, float, float]:
    x0, y0, x1, y1 = plot_box(s.canvas)
    return (x0 + x1) / 2, (y0 + y1) / 2, 0.5 * min(x1 - x0, y1 - y0) - 12


def pie_bounds(s: ChartSpec, rotate: float = 0.0) -> list[float]:
    """Clockwise angle (degrees from 12 o'clock) of the start of every slice, plus the end."""
    out, c = [], 0.0
    for v in s.values[0]:
        out.append(s.start_angle + rotate + 3.6 * c)
        c += v
    return out + [s.start_angle + rotate + 360.0]


def marker_xy(s: ChartSpec) -> list[tuple[tuple, float, float]]:
    """(key, x, y) for every point mark: line vertices or scatter points."""
    if s.kind == "line":
        return [((k, j), cat_center(s, j), vpos(s, v)) for k, row in enumerate(s.values)
                for j, v in enumerate(row)]
    if s.kind == "scatter":
        return [((i,), xpos(s, x), vpos(s, y)) for i, (x, y, _) in enumerate(s.pts)]
    return []


def decimals(v: float) -> int:
    for d in range(7):
        if abs(round(v, d) - v) < 1e-9:
            return d
    return 6


def fmt(v: float, d: int | None = None) -> str:
    return f"{v:,.{decimals(v) if d is None else d}f}"


def tick_decimals(s: ChartSpec) -> int:
    return max(decimals(s.lo + k * s.major) for k in range(s.n_int + 1))


def colors(s: ChartSpec) -> list[tuple[int, int, int]]:
    n = len(s.series) if s.kind != "bar" else 1
    if s.kind == "pie":
        return list(verified_pie(s.palette, s.theme)[:n])
    return list(verified(s.palette, s.theme)[:n])


def ring_radius(s: ChartSpec) -> float:
    return WEIGHTS[s.mark_weight]["R"] + HALO + RING_GAP


# ---- text layout (single source for render, tick_labels and text_layout) --------------------------

def base_px(s: ChartSpec) -> float:
    return 16 * s.font_scale


def text_items(s: ChartSpec, perturb: dict | None = None) -> list[dict]:
    x0, y0, x1, y1 = plot_box(s.canvas)
    w, h = s.canvas
    b = base_px(s)
    items = [dict(role="title", text=_title(s), x=w / 2, y=30, anchor="mm", size=1.3 * b)]
    if s.kind == "pie":
        for name, (sx, sy) in zip(s.series, legend_swatches(s)):
            items.append(dict(role="legend", text=name, x=sx + 13, y=sy, anchor="lm", size=b))
        return items
    td = tick_decimals(s)
    vt = [s.lo + k * s.major for k in range(s.n_int + 1)]
    labels = [fmt(v, td) for v in vt]
    if perturb and perturb.get("swap_tick_labels"):
        labels[1], labels[2] = labels[2], labels[1]
    for v, lab in zip(vt, labels):
        if s.orientation == "horizontal":
            items.append(dict(role="vtick", text=lab, x=vpos(s, v), y=y1 + 10, anchor="mt", size=b))
        else:
            items.append(dict(role="vtick", text=lab, x=x0 - 10, y=vpos(s, v), anchor="rm", size=b))
    for i, c in enumerate(s.categories):
        if s.orientation == "horizontal":
            items.append(dict(role="cat", text=c, x=x0 - 10, y=cat_center(s, i), anchor="rm", size=b))
        else:
            items.append(dict(role="cat", text=c, x=cat_center(s, i), y=y1 + 10, anchor="mt", size=b))
    if s.kind == "scatter":
        for k in range(s.x_n_int + 1):
            xv = k * s.x_major
            items.append(dict(role="xtick", text=fmt(xv), x=xpos(s, xv), y=y1 + 10, anchor="mt",
                              size=b))
        items.append(dict(role="axis_title", text=s.x_title, x=(x0 + x1) / 2, y=y1 + 48,
                          anchor="mt", size=b))
    vt_title = f"{s.quantity} ({s.unit})" if s.unit else s.quantity
    if s.orientation == "horizontal":
        items.append(dict(role="axis_title", text=vt_title, x=(x0 + x1) / 2, y=y1 + 48,
                          anchor="mt", size=b))
    if s.threshold is not None:
        if s.orientation == "horizontal":
            items.append(dict(role="thr", text=fmt(s.threshold), x=vpos(s, s.threshold), y=y0 - 6,
                              anchor="mb", size=b))
        else:
            items.append(dict(role="thr", text=fmt(s.threshold), x=x1 + 6, y=vpos(s, s.threshold),
                              anchor="lm", size=b))
    for name, (sx, sy) in zip(s.series, legend_swatches(s)):
        items.append(dict(role="legend", text=name, x=sx + 13, y=sy, anchor="lm", size=b))
    return items


def _title(s: ChartSpec) -> str:
    if s.kind == "scatter":
        return f"{s.quantity} against {s.x_title.split(' (')[0].lower()}"
    if s.kind == "pie":
        return f"Share of {s.quantity.lower()} by {s.cat_word}"
    return f"{s.quantity} by {s.cat_word}"


def legend_swatches(s: ChartSpec) -> list[tuple[float, float]]:
    """Centre of each legend swatch (7 px half-size). Bars (one series) have no legend."""
    if s.kind == "bar":
        return []
    x0, y0, x1, y1 = plot_box(s.canvas)
    if s.legend_position == "right_outside":
        rows = range(len(s.series))
        if s.kind == "stacked" and s.orientation == "vertical":
            rows = [len(s.series) - 1 - i for i in rows]   # top of legend = top of stack
        return [(x1 + 88, y0 + 14 + 28 * i) for i in rows]
    f = font(base_px(s) * SS)
    out, x = [], x0 + 7
    for name in s.series:
        out.append((x, y0 - 30))
        x += 13 + f.getlength(name) / SS + 26
    return out


def text_bbox(it: dict) -> tuple[float, float, float, float]:
    f = font(it["size"] * SS)
    l, t, r, b = f.getbbox(it["text"], anchor=it["anchor"])
    qx, qy = it["x"] * SS + (SS - 1) / 2, it["y"] * SS + (SS - 1) / 2
    return ((qx + l) / SS, (qy + t) / SS, (qx + r) / SS, (qy + b) / SS)


# ---- rendering -----------------------------------------------------------------------------------

def Q(v: float) -> float:
    return v * SS + (SS - 1) / 2


def E(v: float) -> int:
    return int(round((v + 0.5) * SS))


def render(s: ChartSpec, perturb: dict | None = None) -> Render:
    perturb = perturb or {}
    if s.kind == "pie":
        return render_pie(s, perturb)
    th = THEMES[s.theme]
    w, h = s.canvas
    img = Image.new("RGB", (w * SS, h * SS), th["bg"])
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = plot_box(s.canvas)
    wt = WEIGHTS[s.mark_weight]
    cols = colors(s)
    horiz = s.orientation == "horizontal"

    def band(a: float, b: float, lo: float, hi: float, fill, along_x: bool) -> None:
        """Filled rectangle between edges a..b across the line lo..hi."""
        if along_x:   # horizontal stripe: rows a..b, columns lo..hi
            d.rectangle([E(lo), E(a), E(hi) - 1, E(b) - 1], fill=fill)
        else:         # vertical stripe: columns a..b, rows lo..hi
            d.rectangle([E(a), E(lo), E(b) - 1, E(hi) - 1], fill=fill)

    d.rectangle([E(x0), E(y0), E(x1) - 1, E(y1) - 1], fill=th["plot_bg"])
    # gridlines along the value axis (and x axis for scatter)
    if s.gridlines != "none":
        if s.gridlines == "major_and_minor" and s.minor_ticks:
            for k in range(s.n_int * s.minor_div + 1):
                p = vpos(s, s.lo + k * s.major / s.minor_div)
                band(p - 0.5, p + 0.5, x0 if not horiz else y0, x1 if not horiz else y1,
                     th["minor"], not horiz)
        for k in range(s.n_int + 1):
            p = vpos(s, s.lo + k * s.major)
            band(p - 0.5, p + 0.5, x0 if not horiz else y0, x1 if not horiz else y1, th["grid"],
                 not horiz)
        if s.kind == "scatter":
            for k in range(s.x_n_int + 1):
                p = xpos(s, k * s.x_major)
                band(p - 0.5, p + 0.5, y0, y1, th["grid"], False)
    # dashed threshold line, behind the marks
    if s.threshold is not None:
        p = vpos(s, s.threshold)
        a, b = (y0, y1) if horiz else (x0, x1)
        u = a
        while u < b:
            band(p - 1, p + 1, u, min(u + 8, b), th["fg"], not horiz)
            u += 13
    # marks
    if s.kind == "bar":
        for j, v in enumerate(s.values[0]):
            c, hb = cat_center(s, j), bar_half(s)
            if horiz:
                band(c - hb, c + hb, x0, vpos(s, v), cols[0], True)
            else:
                band(c - hb, c + hb, vpos(s, v), y1, cols[0], False)
    if s.kind == "grouped":
        sh = sub_half(s)
        for k, row in enumerate(s.values):
            for j, v in enumerate(row):
                cc = sub_center(s, k, j)
                if horiz:
                    band(cc - sh, cc + sh, x0, vpos(s, v), cols[k], True)
                else:
                    band(cc - sh, cc + sh, vpos(s, v), y1, cols[k], False)
    if s.kind == "stacked":
        hb = bar_half(s)
        bump = perturb.get("segment_shift")   # (k, j, value delta) for negative tests
        for j in range(len(s.categories)):
            c = cat_center(s, j)
            for k in range(len(s.series)):
                a, b = cum(s, k - 1, j) if k else s.lo, cum(s, k, j)
                if bump and bump[1] == j and bump[0] <= k:
                    b += bump[2]
                    a += bump[2] if bump[0] < k else 0.0
                if horiz:
                    band(c - hb, c + hb, vpos(s, a), vpos(s, b), cols[k], True)
                else:
                    band(c - hb, c + hb, vpos(s, b), vpos(s, a), cols[k], False)
    pts = marker_xy(s)
    if s.kind == "line":
        for k, row in enumerate(s.values):
            xy = [(Q(cat_center(s, j)), Q(vpos(s, v))) for j, v in enumerate(row)]
            d.line(xy, fill=cols[k], width=int(round(wt["lw"] * SS)), joint="curve")
    shift = perturb.get("mark_shift")   # (index into pts, dy px) for negative tests
    for i, (key, cx, cy) in enumerate(pts):
        if shift and shift[0] == i:
            cy += shift[1]
        col = cols[key[0]] if s.kind == "line" else cols[s.pts[key[0]][2]]
        for rad, fill in ((wt["R"] + HALO, th["plot_bg"]), (wt["R"], col)):
            d.ellipse([Q(cx) - rad * SS, Q(cy) - rad * SS, Q(cx) + rad * SS, Q(cy) + rad * SS],
                      fill=fill)
    rings = ([s.ring] if s.ring >= 0 else []) + list(perturb.get("extra_rings", []))
    for i in rings:
        _, cx, cy = pts[i]
        rr = ring_radius(s)
        d.ellipse([Q(cx) - rr * SS, Q(cy) - rr * SS, Q(cx) + rr * SS, Q(cy) + rr * SS],
                  outline=th["fg"], width=2 * SS)
    # axes and ticks
    if th["axis"] is not None:
        band(x0 - 0.5, x0 + 0.5, y0, y1 + 0.5, th["axis"], False)
        band(y1 - 0.5, y1 + 0.5, x0 - 0.5, x1, th["axis"], True)
    tshift = perturb.get("tick_shift_px", 0.0)
    if s.minor_ticks:
        for k in range(s.n_int * s.minor_div + 1):
            _tick(s, band, vpos(s, s.lo + k * s.major / s.minor_div), 3, th["fg"])
    for k in range(s.n_int + 1):
        _tick(s, band, vpos(s, s.lo + k * s.major) + (tshift if k == 1 else 0.0), 6, th["fg"])
    if s.kind == "scatter":
        for k in range(s.x_n_int + 1):
            p = xpos(s, k * s.x_major)
            band(p - 0.5, p + 0.5, y1, y1 + 6, th["fg"], False)
    elif not horiz:
        for j in range(len(s.categories)):
            p = cat_center(s, j)
            band(p - 0.5, p + 0.5, y1, y1 + 4, th["fg"], False)
    # legend swatches
    sw = legend_swatches(s)
    lcols = list(cols)
    if perturb.get("swap_legend") and len(lcols) > 1:
        lcols[0], lcols[1] = lcols[1], lcols[0]
    for (sx, sy), c in zip(sw, lcols):
        d.rectangle([E(sx - 7), E(sy - 7), E(sx + 7) - 1, E(sy + 7) - 1], fill=c)
    # text
    for it in text_items(s, perturb):
        d.text((Q(it["x"]), Q(it["y"])), it["text"], fill=th["text"], font=font(it["size"] * SS),
               anchor=it["anchor"])
    if not horiz:   # rotated value-axis title
        lab = f"{s.quantity} ({s.unit})" if s.unit else s.quantity
        f = font(base_px(s) * SS)
        tw = int(f.getlength(lab)) + 4 * SS
        timg = Image.new("RGB", (tw, int(base_px(s) * SS * 1.5)), th["bg"])
        ImageDraw.Draw(timg).text((tw / 2, timg.height / 2), lab, fill=th["text"], font=f,
                                  anchor="mm")
        timg = timg.rotate(90, expand=True)
        img.paste(timg, (E(8), E((y0 + y1) / 2) - timg.height // 2))
    for planted in perturb.get("plant_labels", []):   # (x, y, text, colour) negative tests only
        d.text((Q(planted[0]), Q(planted[1])), planted[2], fill=tuple(planted[3]),
               font=font(base_px(s) * SS), anchor="mm")

    img = img.resize((w, h), Image.BOX)
    if s.blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(s.blur))
    if s.jpeg_quality is not None:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=s.jpeg_quality)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    return Render(img, {"plot_box": plot_box(s.canvas)})


def _tick(s: ChartSpec, band, p: float, length: float, fill) -> None:
    x0, _, _, y1 = plot_box(s.canvas)
    if s.orientation == "horizontal":
        band(p - 0.5, p + 0.5, y1, y1 + length, fill, False)
    else:
        band(p - 0.5, p + 0.5, x0 - length, x0, fill, True)


# ---- measurement ---------------------------------------------------------------------------------

def _cov(arr: np.ndarray, c, bg) -> np.ndarray:
    c, bg = np.asarray(c, np.float32), np.asarray(bg, np.float32)
    return np.clip(1 - np.linalg.norm(arr - c, axis=-1) / np.linalg.norm(bg - c), 0, 1)


def _first_crossing(coords: np.ndarray, prof: np.ndarray) -> float | None:
    hit = np.nonzero(prof >= 0.5)[0]
    if len(hit) == 0 or hit[0] == 0:
        return None
    j = hit[0]
    p0, p1 = prof[j - 1], prof[j]
    return float(coords[j - 1] + (0.5 - p0) / max(p1 - p0, 1e-6) * (coords[j] - coords[j - 1]))


def measure_marks(s: ChartSpec, img: Image.Image) -> dict:
    """Measured value of every mark, keyed like s.values / s.pts, plus px errors."""
    arr = np.asarray(img).astype(np.float32)
    th = THEMES[s.theme]
    cols = colors(s)
    x0, y0, x1, y1 = plot_box(s.canvas)
    ppu = px_per_unit(s)
    out: dict = {}
    if s.kind == "bar":
        cov = _cov(arr, cols[0], th["plot_bg"])
        for j, v in enumerate(s.values[0]):
            c, hb = cat_center(s, j), bar_half(s)
            across = np.arange(int(math.ceil(c - 0.5 * hb)), int(math.floor(c + 0.5 * hb)) + 1)
            if s.orientation == "horizontal":
                xs = np.arange(int(x1) + 3, int(x0) + 1, -1)          # right to left
                prof = cov[np.ix_(across, xs)].mean(axis=0)
                e = _first_crossing(-xs.astype(float), prof)
                pos = None if e is None else -e
                val = None if pos is None else s.lo + (pos - x0) / ppu
            else:
                ys = np.arange(int(y0) - 3, int(y1))                 # top to bottom
                prof = cov[np.ix_(ys, across)].mean(axis=1)
                pos = _first_crossing(ys.astype(float), prof)
                val = None if pos is None else s.lo + (y1 - pos) / ppu
            out[(0, j)] = val
        return out
    if s.kind == "grouped":
        sh = sub_half(s)
        start, end = (x1 + 3, x0) if s.orientation == "horizontal" else (y0 - 3, y1)
        for k in range(len(s.series)):
            for j in range(len(s.categories)):
                out[(k, j)] = _edge_value(s, arr, sub_center(s, k, j), sh, start, end, cols[k],
                                          th["plot_bg"])
        return out
    if s.kind == "stacked":
        hb, S = bar_half(s), len(s.series)
        sgn = 1 if s.orientation == "horizontal" else -1   # px direction of larger values
        for j in range(len(s.categories)):
            for k in range(S):
                p = vpos(s, cum(s, k, j))
                inner = 0.5 * s.values[k][j] * ppu
                if k < S - 1:
                    outer, c_out = 0.5 * s.values[k + 1][j] * ppu, cols[k + 1]
                else:
                    outer, c_out = abs(vpos(s, s.hi) - p) + 3, th["plot_bg"]
                out[(k, j)] = _edge_value(s, arr, cat_center(s, j), hb, p + sgn * outer,
                                          p - sgn * inner, cols[k], c_out)
        return out
    R = WEIGHTS[s.mark_weight]["R"]
    yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]]
    for key, cx, cy in marker_xy(s):
        col = cols[key[0]] if s.kind == "line" else cols[s.pts[key[0]][2]]
        mx, my = cx, cy
        for _ in range(3):
            ya, yb = int(my - R - 3), int(my + R + 4)
            xa, xb = int(mx - R - 3), int(mx + R + 4)
            win = arr[ya:yb, xa:xb]
            wcov = np.clip((_cov(win, col, th["plot_bg"]) - 0.2) / 0.8, 0, 1)
            gx, gy = xx[ya:yb, xa:xb], yy[ya:yb, xa:xb]
            wcov = wcov * (np.hypot(gx - mx, gy - my) <= R + 1.5)
            m = wcov.sum()
            if m < 1:
                mx = my = None
                break
            mx, my = float((wcov * gx).sum() / m), float((wcov * gy).sum() / m)
        val = None if my is None else s.lo + (y1 - my) / ppu
        out[key] = val
        out[("px",) + key] = (None if mx is None else (mx - cx, my - cy))
    return out


def _proj(arr: np.ndarray, c_in, c_out) -> np.ndarray:
    """Fraction of colour c_in in a blend of c_out and c_in (projection, clipped to 0..1)."""
    a, c = np.asarray(c_out, np.float32), np.asarray(c_in, np.float32)
    v = c - a
    return np.clip(((arr - a) @ v) / float(v @ v), 0, 1)


def _edge_value(s: ChartSpec, arr: np.ndarray, cen: float, half: float, start: float, end: float,
                c_in, c_out) -> float | None:
    """Value at the edge where colour c_out (outside, larger values) gives way to c_in, scanning a
    profile along the value axis from px `start` to px `end`, averaged over the central half of the
    mark's width (as the single-series bar measurement)."""
    x0, y0, x1, y1 = plot_box(s.canvas)
    across = np.arange(int(math.ceil(cen - 0.5 * half)), int(math.floor(cen + 0.5 * half)) + 1)
    if len(across) == 0:
        across = np.array([int(round(cen))])
    step = 1 if end >= start else -1
    a, b = int(math.floor(start)) if step > 0 else int(math.ceil(start)), int(round(end))
    lim = arr.shape[1] - 1 if s.orientation == "horizontal" else arr.shape[0] - 1
    coords = np.clip(np.arange(a, b + step, step), 0, lim)
    if s.orientation == "horizontal":
        prof = _proj(arr[np.ix_(across, coords)].mean(axis=0), c_in, c_out)
    else:
        prof = _proj(arr[np.ix_(coords, across)].mean(axis=1), c_in, c_out)
    e = _first_crossing((coords * step).astype(float), prof)
    if e is None:
        return None
    pos = e * step
    ppu = px_per_unit(s)
    return s.lo + (pos - x0) / ppu if s.orientation == "horizontal" else s.lo + (y1 - pos) / ppu


def _spec_value(s: ChartSpec, key: tuple) -> float:
    if s.kind == "stacked":
        return cum(s, key[0], key[1])
    return s.pts[key[0]][1] if s.kind == "scatter" else s.values[key[0]][key[1]]


def gate_mark_geometry(s: ChartSpec, meas: dict) -> CheckResult:
    errs, xerr = [], 0.0
    for key, v in meas.items():
        if key[0] == "px":
            if v is not None and s.kind == "scatter":
                xerr = max(xerr, abs(v[0]))
            continue
        errs.append(float("inf") if v is None else abs(v - _spec_value(s, key)))
    worst = max(errs) if errs else 0.0
    return CheckResult("mark_geometry", worst <= 0.5 * s.t and xerr <= 1.5,
                       {"worst_err": worst, "gate": 0.5 * s.t, "worst_x_err_px": xerr})


def gate_tick_positions(s: ChartSpec, img: Image.Image) -> CheckResult:
    arr = np.asarray(img).astype(np.float32)
    th = THEMES[s.theme]
    cov = _cov(arr, th["fg"], th["bg"])
    x0, _, _, y1 = plot_box(s.canvas)
    worst = 0.0
    for k in range(s.n_int + 1):
        p = vpos(s, s.lo + k * s.major)
        idx = np.arange(int(round(p)) - 3, int(round(p)) + 4)
        if s.orientation == "horizontal":
            prof = cov[int(y1) + 4:int(y1) + 6][:, idx].mean(axis=0)
        else:
            prof = cov[idx][:, int(x0) - 5:int(x0) - 3].mean(axis=1)
        wgt = np.clip(prof - 0.05, 0, None)
        if wgt.sum() < 0.3:
            worst = float("inf")
            break
        worst = max(worst, abs(float((wgt * idx).sum() / wgt.sum()) - p))
    return CheckResult("tick_positions", worst <= 0.25, {"worst_err_px": worst})


def _patch(s: ChartSpec, it: dict, box) -> np.ndarray:
    cx0, cy0, cx1, cy1 = box
    th = THEMES[s.theme]
    im = Image.new("RGB", ((cx1 - cx0) * SS, (cy1 - cy0) * SS), th["bg"])
    ImageDraw.Draw(im).text((Q(it["x"]) - cx0 * SS, Q(it["y"]) - cy0 * SS), it["text"],
                            fill=th["text"], font=font(it["size"] * SS), anchor=it["anchor"])
    im = im.resize((cx1 - cx0, cy1 - cy0), Image.BOX)
    if s.blur > 0:
        im = im.filter(ImageFilter.GaussianBlur(s.blur))
    return np.asarray(im.convert("L")).astype(np.float32)


def gate_tick_labels(s: ChartSpec, img: Image.Image) -> CheckResult:
    """Re-render each tick and category label from the spec and correlate it with the image."""
    gray = np.asarray(img.convert("L")).astype(np.float32)
    worst = 1.0
    for it in text_items(s):
        if it["role"] not in ("vtick", "cat", "xtick"):
            continue
        l, t, r, b = text_bbox(it)
        box = (int(math.floor(l)) - 2, int(math.floor(t)) - 2, int(math.ceil(r)) + 2,
               int(math.ceil(b)) + 2)
        ref = _patch(s, it, box)
        got = gray[box[1]:box[3], box[0]:box[2]]
        if got.shape != ref.shape:
            return CheckResult("tick_labels", False, {"error": "label outside canvas"})
        a, c = ref - ref.mean(), got - got.mean()
        ncc = float((a * c).sum() / max(math.sqrt((a * a).sum() * (c * c).sum()), 1e-6))
        worst = min(worst, ncc)
    return CheckResult("tick_labels", worst >= TICK_NCC, {"min_ncc": worst, "gate": TICK_NCC})


def mark_mask(s: ChartSpec) -> np.ndarray:
    """Where marks, the ring and the dashed line may legitimately change colours (dilated 3 px)."""
    w, h = s.canvas
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    x0, y0, x1, y1 = plot_box(s.canvas)
    wt = WEIGHTS[s.mark_weight]
    if s.kind == "bar":
        for j, v in enumerate(s.values[0]):
            c, hb = cat_center(s, j), bar_half(s)
            if s.orientation == "horizontal":
                d.rectangle([x0 - 3, c - hb - 3, vpos(s, v) + 3, c + hb + 3], fill=255)
            else:
                d.rectangle([c - hb - 3, vpos(s, v) - 3, c + hb + 3, y1 + 3], fill=255)
    if s.kind == "grouped":
        sh = sub_half(s)
        for k, row in enumerate(s.values):
            for j, v in enumerate(row):
                cc = sub_center(s, k, j)
                if s.orientation == "horizontal":
                    d.rectangle([x0 - 3, cc - sh - 3, vpos(s, v) + 3, cc + sh + 3], fill=255)
                else:
                    d.rectangle([cc - sh - 3, vpos(s, v) - 3, cc + sh + 3, y1 + 3], fill=255)
    if s.kind == "stacked":
        hb = bar_half(s)
        for j in range(len(s.categories)):
            c, v = cat_center(s, j), cum(s, len(s.series) - 1, j)
            if s.orientation == "horizontal":
                d.rectangle([x0 - 3, c - hb - 3, vpos(s, v) + 3, c + hb + 3], fill=255)
            else:
                d.rectangle([c - hb - 3, vpos(s, v) - 3, c + hb + 3, y1 + 3], fill=255)
    if s.kind == "line":
        for row in s.values:
            d.line([(cat_center(s, j), vpos(s, v)) for j, v in enumerate(row)], fill=255,
                   width=int(wt["lw"] + 7))
    for _, cx, cy in marker_xy(s):
        rr = wt["R"] + HALO + 3
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=255)
    if s.ring >= 0:
        _, cx, cy = marker_xy(s)[s.ring]
        rr = ring_radius(s) + 4
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=255)
    if s.threshold is not None:
        p = vpos(s, s.threshold)
        if s.orientation == "horizontal":
            d.rectangle([p - 4, y0, p + 4, y1], fill=255)
        else:
            d.rectangle([x0, p - 4, x1, p + 4], fill=255)
    return np.asarray(m) > 0


def gate_no_value_labels(s: ChartSpec, img: Image.Image) -> CheckResult:
    """Outside the mark mask, the plot box may only show background and gridline colours (and
    blends of them). A value label, in any colour, leaves a cluster of other pixels."""
    th = THEMES[s.theme]
    x0, y0, x1, y1 = (int(v) for v in plot_box(s.canvas))
    arr = np.asarray(img).astype(np.float32)[y0 + 3:y1 - 2, x0 + 3:x1 - 2]
    free = ~mark_mask(s)[y0 + 3:y1 - 2, x0 + 3:x1 - 2]
    allowed = [np.asarray(c, np.float32) for c in (th["plot_bg"], th["grid"], th["minor"])]
    dist = np.full(arr.shape[:2], np.inf, np.float32)
    for i in range(len(allowed)):
        for j in range(i, len(allowed)):
            a, b = allowed[i], allowed[j]
            ab = b - a
            den = float(ab @ ab)
            tt = np.clip(((arr - a) @ ab) / den, 0, 1)[..., None] if den else 0.0
            dist = np.minimum(dist, np.linalg.norm(arr - (a + tt * ab), axis=-1))
    bad = int(((dist > NVL_DIST) & free).sum())
    return CheckResult("no_value_labels", bad <= NVL_MAX, {"stray_px": bad, "gate": NVL_MAX})


def gate_legend(s: ChartSpec, img: Image.Image) -> CheckResult:
    arr = np.asarray(img).astype(np.float32)
    worst = 0.0
    for (sx, sy), c in zip(legend_swatches(s), colors(s)):
        patch = arr[int(round(sy)) - 3:int(round(sy)) + 4, int(round(sx)) - 3:int(round(sx)) + 4]
        worst = max(worst, float(np.linalg.norm(patch.reshape(-1, 3).mean(0) - np.asarray(c))))
    n_needed = len(s.series) if s.kind != "bar" else 0
    ok = worst <= 30 and len(legend_swatches(s)) == n_needed and len(colors(s)) == max(1, n_needed)
    return CheckResult("legend_consistency", ok, {"worst_swatch_dist": worst})


def gate_ring(s: ChartSpec, img: Image.Image) -> CheckResult:
    """Scatter only: the ring is around the target point and nowhere else."""
    th = THEMES[s.theme]
    arr = np.asarray(img).astype(np.float32)
    cov = _cov(arr, th["fg"], th["plot_bg"])
    rr = ring_radius(s) - 1   # PIL draws the 2 px outline inward from the bbox: radius rr-2..rr
    ang = np.linspace(0, 2 * math.pi, 72, endpoint=False)
    frac = []
    for _, cx, cy in marker_xy(s):
        xs = np.clip(np.round(cx + rr * np.cos(ang)).astype(int), 0, arr.shape[1] - 1)
        ys = np.clip(np.round(cy + rr * np.sin(ang)).astype(int), 0, arr.shape[0] - 1)
        frac.append(float((cov[ys, xs] >= 0.4).mean()))
    others = [f for i, f in enumerate(frac) if i != s.ring]
    ok = frac[s.ring] >= 0.7 and max(others, default=0) <= 0.35
    return CheckResult("target_visibility", ok, {"ring_frac": frac[s.ring],
                                                 "max_other_frac": max(others, default=0)})


def gate_text_layout(s: ChartSpec) -> CheckResult:
    w, h = s.canvas
    boxes = [(it["role"], text_bbox(it)) for it in text_items(s)]
    boxes += [("swatch", (sx - 7, sy - 7, sx + 7, sy + 7)) for sx, sy in legend_swatches(s)]
    inside = all(b[0] >= 2 and b[1] >= 2 and b[2] <= w - 2 and b[3] <= h - 2 for _, b in boxes)
    overlap = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i][1], boxes[j][1]
            if a[0] < b[2] + 2 and b[0] < a[2] + 2 and a[1] < b[3] + 1 and b[1] < a[3] + 1:
                overlap.append((boxes[i][0], boxes[j][0]))
    names = s.categories + s.series
    ok = inside and not overlap and len(set(names)) == len(names)
    return CheckResult("text_layout", ok, {"inside": inside, "overlaps": overlap[:5]})


def gate_px_floor(s: ChartSpec) -> CheckResult:
    ppu = px_per_unit(s)
    return CheckResult("px_floor", s.r * ppu >= 10 - 1e-9 and s.t * ppu >= 2.5 - 1e-9,
                       {"r_px": s.r * ppu, "t_px": s.t * ppu})


def common_checks(s: ChartSpec, r: Render) -> tuple[list[CheckResult], dict]:
    meas = measure_marks(s, r.image)
    checks = [gate_mark_geometry(s, meas), gate_tick_positions(s, r.image),
              gate_tick_labels(s, r.image), gate_no_value_labels(s, r.image),
              gate_legend(s, r.image), gate_px_floor(s), gate_text_layout(s)]
    return checks, meas


def gate_legend_text(s: ChartSpec, img: Image.Image) -> CheckResult:
    """Legend names re-rendered from the spec and correlated with the image (grouped, stacked, pie:
    the legend is how a series or slice is named in the question)."""
    gray = np.asarray(img.convert("L")).astype(np.float32)
    worst = 1.0
    for it in text_items(s):
        if it["role"] != "legend":
            continue
        l, t, r, b = text_bbox(it)
        box = (int(math.floor(l)) - 2, int(math.floor(t)) - 2, int(math.ceil(r)) + 2,
               int(math.ceil(b)) + 2)
        ref = _patch(s, it, box)
        got = gray[box[1]:box[3], box[0]:box[2]]
        if got.shape != ref.shape:
            return CheckResult("legend_text", False, {"error": "legend outside canvas"})
        a, c = ref - ref.mean(), got - got.mean()
        worst = min(worst, float((a * c).sum() / max(math.sqrt((a * a).sum() * (c * c).sum()), 1e-6)))
    return CheckResult("legend_text", worst >= TICK_NCC, {"min_ncc": worst, "gate": TICK_NCC})


# ---- pie -----------------------------------------------------------------------------------------

def render_pie(s: ChartSpec, perturb: dict) -> Render:
    """Slices are painted per supersampled pixel from its angle (no polygon seams), clockwise from
    s.start_angle; the legend lists slices in spec order."""
    th = THEMES[s.theme]
    w, h = s.canvas
    img = Image.new("RGB", (w * SS, h * SS), th["bg"])
    cols = colors(s)
    cx, cy, R = pie_geom(s)
    bounds = pie_bounds(s, perturb.get("pie_rotate_pp", 0.0) * 3.6)
    arr = np.asarray(img).copy()
    ya, yb = int(Q(cy) - R * SS) - 2, int(Q(cy) + R * SS) + 3
    xa, xb = int(Q(cx) - R * SS) - 2, int(Q(cx) + R * SS) + 3
    yy, xx = np.mgrid[ya:yb, xa:xb].astype(np.float64)
    dx, dy = xx - Q(cx), yy - Q(cy)
    inside = np.hypot(dx, dy) <= R * SS
    ang = (np.degrees(np.arctan2(dx, -dy)) - bounds[0]) % 360.0
    rel = np.asarray(bounds[1:-1]) - bounds[0]
    idx = np.searchsorted(rel, ang, side="right")
    lut = np.asarray(cols, np.uint8)
    sub = arr[ya:yb, xa:xb]
    sub[inside] = lut[idx[inside]]
    img = Image.fromarray(arr)
    d = ImageDraw.Draw(img)
    lcols = list(cols)
    if perturb.get("swap_legend") and len(lcols) > 1:
        lcols[0], lcols[1] = lcols[1], lcols[0]
    for (sx, sy), c in zip(legend_swatches(s), lcols):
        d.rectangle([E(sx - 7), E(sy - 7), E(sx + 7) - 1, E(sy + 7) - 1], fill=c)
    for it in text_items(s, perturb):
        d.text((Q(it["x"]), Q(it["y"])), it["text"], fill=th["text"], font=font(it["size"] * SS),
               anchor=it["anchor"])
    for planted in perturb.get("plant_labels", []):
        d.text((Q(planted[0]), Q(planted[1])), planted[2], fill=tuple(planted[3]),
               font=font(base_px(s) * SS), anchor="mm")
    img = img.resize((w, h), Image.BOX)
    if s.blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(s.blur))
    if s.jpeg_quality is not None:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=s.jpeg_quality)
        img = Image.open(io.BytesIO(buf.getvalue())).convert("RGB")
    return Render(img, {"plot_box": plot_box(s.canvas)})


def _bilinear(arr: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    x0, y0 = np.floor(xs).astype(int), np.floor(ys).astype(int)
    fx, fy = (xs - x0)[:, None], (ys - y0)[:, None]
    a, b = arr[y0, x0], arr[y0, x0 + 1]
    c, d = arr[y0 + 1, x0], arr[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def measure_pie(s: ChartSpec, img: Image.Image) -> dict:
    """Boundary angles on a ring at 0.7 R, each found as the 0.5 crossing of the projection
    between the two slice colours, searched within half of the narrower neighbouring slice."""
    arr = np.asarray(img).astype(np.float32)
    cols = colors(s)
    cx, cy, R = pie_geom(s)
    rho = 0.7 * R
    b = pie_bounds(s)
    n = len(s.values[0])
    meas = []
    for i in range(n):   # boundary i: end of slice i-1, start of slice i
        prev, nxt = (i - 1) % n, i
        wdw = 0.5 * 3.6 * min(s.values[0][prev], s.values[0][nxt])
        th_ = np.arange(b[i] - wdw, b[i] + wdw + 1e-9, 0.05)
        xs, ys = cx + rho * np.sin(np.radians(th_)), cy - rho * np.cos(np.radians(th_))
        prof = _proj(_bilinear(arr, xs, ys), cols[nxt], cols[prev])
        meas.append(_first_crossing(th_, prof))
    if any(m is None for m in meas):
        return {"shares": None, "colour_dist": None, "boundary_err_pp": None}
    bnd_err = max(abs(m - bb) / 3.6 for m, bb in zip(meas, b))   # absolute position (start angle)
    meas.append(meas[0] + 360.0)
    shares = [(meas[i + 1] - meas[i]) / 3.6 for i in range(n)]
    dist = 0.0
    for i in range(n):   # slice colour at mid-angle, on three radii
        mid = math.radians((b[i] + b[i + 1]) / 2)
        for f in (0.45, 0.7, 0.9):
            px = _bilinear(arr, np.array([cx + f * R * math.sin(mid)]),
                           np.array([cy - f * R * math.cos(mid)]))[0]
            dist = max(dist, float(np.linalg.norm(px - np.asarray(cols[i], np.float32))))
    return {"shares": shares, "colour_dist": dist, "boundary_err_pp": bnd_err}


def gate_pie_geometry(s: ChartSpec, meas: dict) -> CheckResult:
    if meas["shares"] is None:
        return CheckResult("pie_geometry", False, {"error": "slice boundary not found"})
    worst = max(abs(a - b) for a, b in zip(meas["shares"], s.values[0]))
    ok = worst <= 0.5 * s.t and meas["boundary_err_pp"] <= 0.5 * s.t and meas["colour_dist"] <= 30
    return CheckResult("pie_geometry", ok, {"worst_err_pp": worst, "gate_pp": 0.5 * s.t,
                                            "boundary_err_pp": meas["boundary_err_pp"],
                                            "worst_colour_dist": meas["colour_dist"]})


def gate_pie_no_value_labels(s: ChartSpec, img: Image.Image) -> CheckResult:
    """Plot box only, with the same 3 px allowance around mark edges as the bar mask: outside the
    disk only the background; inside, away from slice boundaries, only that slice's colour. A label
    in any colour inside a wedge or next to the pie leaves a cluster of other pixels."""
    th = THEMES[s.theme]
    cols = np.asarray(colors(s), np.float32)
    bg = np.asarray(th["bg"], np.float32)
    x0, y0, x1, y1 = (int(v) for v in plot_box(s.canvas))
    arr = np.asarray(img).astype(np.float32)[y0:y1, x0:x1]
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float64)
    cx, cy, R = pie_geom(s)
    dx, dy = xx - cx, yy - cy
    rho = np.hypot(dx, dy)
    bounds = pie_bounds(s)
    phi = np.degrees(np.arctan2(dx, -dy))
    near = np.zeros(rho.shape, bool)
    for th_b in bounds[:-1]:
        dl = np.radians(phi - th_b)
        near |= (np.abs(rho * np.sin(dl)) <= 3) & (np.cos(dl) > 0)
    idx = np.searchsorted(np.asarray(bounds[1:-1]) - bounds[0], (phi - bounds[0]) % 360.0,
                          side="right")
    d_in = np.linalg.norm(arr - cols[idx], axis=-1)
    d_out = np.linalg.norm(arr - bg, axis=-1)
    dist = np.where(rho > R + 3, d_out, np.where(rho < R - 3, d_in, 0.0))
    dist[near & (rho <= R + 3)] = 0.0
    bad = int((dist > NVL_DIST).sum())
    return CheckResult("no_value_labels", bad <= NVL_MAX, {"stray_px": bad, "gate": NVL_MAX})


def pie_checks(s: ChartSpec, r: Render) -> tuple[list[CheckResult], dict]:
    meas = measure_pie(s, r.image)
    checks = [gate_pie_geometry(s, meas), gate_pie_no_value_labels(s, r.image),
              gate_legend(s, r.image), gate_legend_text(s, r.image), gate_text_layout(s)]
    return checks, meas
