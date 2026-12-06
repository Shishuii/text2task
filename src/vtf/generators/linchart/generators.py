"""Chart generators on a linear value axis: bar, line, scatter (first wave of runs/20261206-103925).

Sampling is constructive: question targets and answers are chosen first (yes/no and max/min
alternate by seed within every generator x level cell, extremum position and count target are
uniform), then values that meet every margin are drawn, retrying inside sample_spec. Every margin
is evaluated at the worst-case nuisance (smallest canvas, bold marks), so a nuisance draw can never
break a semantic constraint. Answers come only from Family.program(spec).
"""
from __future__ import annotations

import itertools
import math
import random

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.linchart import core
from vtf.generators.linchart.core import ChartSpec, fmt
from vtf.generators.linchart.palette import PALETTES, THEMES, verified

PAIRS = [(1, 2), (1, 4), (1, 5), (2, 4), (2, 5), (2.5, 5), (5, 2), (5, 5)]
QUANT = [("Harvest", "t"), ("Rainfall", "mm"), ("Distance", "km"), ("Energy use", "MWh"),
         ("Shipments", "kg"), ("Downtime", "h"), ("Water use", "L"), ("Visitors", "")]
X_TITLES = ["Temperature (C)", "Speed (km/h)", "Age (years)", "Price (EUR)", "Depth (m)"]
NAMES = ["Alder", "Birch", "Cedar", "Maple", "Rowan", "Willow", "Hazel", "Aspen", "Larch", "Spruce"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
N_CAT = {0: (3, 5), 1: (4, 7), 2: (6, 10)}
N_PTS = {0: (8, 12), 1: (12, 20), 2: (15, 25)}
N_LINE_SERIES = {0: (1, 2), 1: (1, 3), 2: (2, 4)}
N_GROUPS = {0: (2, 2), 1: (2, 3), 2: (2, 4)}
GRIDLINES = ["major_and_minor", "major_only", "none"]
LEGEND = ["right_outside", "top_outside"]
CANVAS_LEVELS = [list(c) for c in core.CANVASES]
JPEG = [None, 90, 75]
BLUR = [0.0, 0.3, 0.5]
FONT_SCALES = [0.9, 1.0, 1.15]


def finish_num(s: ChartSpec) -> str:
    u = f" {s.unit}" if s.unit else ""
    return f" Finish with a line 'Answer: <number>{' <unit>' if s.unit else ''}'" + \
        (f" using the unit {s.unit}." if u else ".")


FIN_YN = " Answer yes or no. Finish with a line 'Answer: yes' or 'Answer: no'."
FIN_LABEL = " Answer with the name exactly as printed. Finish with a line 'Answer: <name>'."
FIN_COUNT = " Finish with a line 'Answer: <number>'."


# ---- shared sampling helpers ---------------------------------------------------------------------

def sample_axis(rng: random.Random, level: int, kind: str, orientation: str) -> dict:
    L = core.min_value_axis_len(orientation)
    while True:
        mant, div = rng.choice(PAIRS)
        k = rng.randint(-1, 3)
        major = round(mant * 10 ** k, 9)
        n_int = rng.randint(3, 7)
        r = round(major / 2 if level == 0 else major / div, 9)
        t = round((0.25 if level < 2 else 0.5) * r, 12)
        lo = 0.0
        if level == 2 and kind in ("line", "scatter") and rng.random() < 0.5:
            lo = round(major * rng.randint(1, 3), 9)
        ppu = L / (n_int * major)
        if r * ppu >= 10 and t * ppu >= 2.5:
            return dict(lo=lo, major=major, minor_div=div if level else 2, n_int=n_int, r=r, t=t,
                        minor_ticks=level >= 1)


def px2v(ax: dict, px: float, orientation: str = "vertical") -> float:
    return px * ax["n_int"] * ax["major"] / core.min_value_axis_len(orientation)


def grid_value(rng: random.Random, level: int, ax: dict, a: float, b: float) -> float | None:
    """A value in [a, b] on the level's value grid (continuous at level 2, step r/100)."""
    step = ax["r"] if level < 2 else ax["r"] / 100
    k0 = math.ceil((a - ax["lo"]) / step - 1e-9)
    k1 = math.floor((b - ax["lo"]) / step + 1e-9)
    if k0 > k1:
        return None
    return round(ax["lo"] + rng.randint(k0, k1) * step, 9)


def on_major(v: float, ax: dict) -> bool:
    q = (v - ax["lo"]) / ax["major"]
    return abs(q - round(q)) < 1e-6


def ordered_categories(rng: random.Random, n: int) -> tuple[list[str], str]:
    if rng.random() < 0.5:
        y = rng.randint(2004, 2016)
        return [str(y + i) for i in range(n)], "year"
    m = rng.randint(0, 12 - n)
    return MONTHS[m:m + n], "month"


def margins(ax: dict, orientation: str = "vertical") -> dict:
    t, r = ax["t"], ax["r"]
    L = core.min_value_axis_len(orientation)
    return dict(cmp=max(3 * t, px2v(ax, max(12, 0.03 * L), orientation)),
                ext=max(3 * t, px2v(ax, 12, orientation)),
                trend=max(4 * t, 2 * r, px2v(ax, 12, orientation)),
                rise=max(4 * t, px2v(ax, 12, orientation)),
                cnt=max(2 * t, px2v(ax, 8, orientation)),
                cnt_marker=max(px2v(ax, core.R_MAX, orientation) + 2 * t, px2v(ax, 8, orientation)),
                sep=max(3 * t, px2v(ax, 2 * (core.R_MAX + core.HALO) + 2, orientation)))


def sample_nuisance(seed: int, k: int, n_colors: int) -> dict:
    """k = 0 is the fixed headline nuisance; k >= 1 are paired sweep draws."""
    if k == 0:
        return dict(core.FIXED_NUISANCE)
    rng = random.Random(f"{seed}-nuisance-{k}")
    theme = rng.choice(sorted(THEMES))
    pal = rng.choice([p for p in sorted(PALETTES) if len(verified(p, theme)) >= n_colors])
    return dict(theme=theme, palette=pal, font_scale=rng.choice(FONT_SCALES),
                mark_weight=rng.choice(list(core.WEIGHTS)), canvas=tuple(rng.choice(core.CANVASES)),
                jpeg_quality=rng.choice(JPEG), blur=rng.choice(BLUR))


def extreme_index(vals: list[float], kind: str) -> int:
    return max(range(len(vals)), key=lambda i: vals[i] if kind == "max" else -vals[i])


def runner_up_gap(vals: list[float], kind: str) -> float:
    srt = sorted(vals, reverse=(kind == "max"))
    return abs(srt[0] - srt[1]) if len(srt) > 1 else float("inf")


def pick_compare(rng, vals: dict, keys: list, m: float, want_yes: bool):
    pairs = [(a, b) for a, b in itertools.combinations(keys, 2) if abs(vals[a] - vals[b]) >= m]
    if not pairs:
        return None
    a, b = rng.choice(pairs)
    op = rng.choice(["greater", "less"])
    ans = vals[a] > vals[b] if op == "greater" else vals[a] < vals[b]
    if ans != want_yes:
        a, b = b, a
    return dict(a=a, b=b, op=op)


def pick_trend(rng, row: list[float], m: float, want_yes: bool):
    pairs = [(a, b) for a, b in itertools.combinations(range(len(row)), 2)
             if abs(row[b] - row[a]) >= m]
    if not pairs:
        return None
    a, b = rng.choice(pairs)
    direction = rng.choice(["increase", "decrease"])
    ans = row[b] > row[a] if direction == "increase" else row[b] < row[a]
    if ans != want_yes:
        direction = "decrease" if direction == "increase" else "increase"
    return dict(a=a, b=b, dir=direction)


def pick_read(rng, level: int, keys: list, val, ax: dict):
    for _ in range(20):
        k = rng.choice(keys)
        if level == 1 and on_major(val(k), ax) and rng.random() < 0.6:
            continue  # keep level-1 reads mostly between major ticks
        return k
    return rng.choice(keys)


ARITH = {0: ["diff", "sum", "range"], 1: ["diff", "sum", "range"],
         2: ["diff", "sum", "range", "sum3", "mean"]}


def pick_arith(rng, level: int, n_series: int, n: int) -> dict:
    variant = rng.choice(ARITH[level])
    s = rng.randrange(n_series)
    idx = rng.sample(range(n), 3 if variant == "sum3" else 2)
    return dict(variant=variant, series=s, idx=idx)


# ---- families ------------------------------------------------------------------------------------

def _yes(b: bool) -> str:
    return "yes" if b else "no"


def _para(s: ChartSpec, fam: str, options: list[str]) -> str:
    return options[s.para.get(fam, 0) % len(options)]


def _who(s: ChartSpec, key) -> str:
    """Name of one value: a category for single-series bars, '<series> at <x>' for lines."""
    k, j = key
    if s.kind == "bar":
        return s.categories[j]
    if s.kind == "grouped":
        return f"{s.series[k]} in {s.categories[j]}"
    return f"{s.series[k]} at {s.categories[j]}"


def _val(s: ChartSpec, key) -> float:
    return s.values[key[0]][key[1]]


def _arith_answer(s: ChartSpec) -> tuple[float, str]:
    a = s.q["arith"]
    row = s.values[a["series"]]
    v = [row[i] for i in a["idx"]]
    out = {"diff": abs(v[0] - v[1]) if len(v) > 1 else 0.0, "sum": sum(v[:2]),
           "range": max(row) - min(row), "sum3": sum(v), "mean": sum(row) / len(row)}[a["variant"]]
    return round(out, 9), s.unit


def _arith_tol(s: ChartSpec) -> float:
    return {"diff": 2, "sum": 2, "range": 2, "sum3": 3, "mean": 1}[s.q["arith"]["variant"]] * s.t


def _arith_text(s: ChartSpec) -> str:
    a = s.q["arith"]
    names = [_who(s, (a["series"], i)) for i in a["idx"]] + ["", ""]  # dict below is eager
    ser = s.series[a["series"]] if s.kind in ("line", "grouped") else s.quantity.lower()
    txt = {"diff": f"What is the difference between the values of {names[0]} and {names[1]} "
                   "(larger minus smaller)?",
           "sum": f"What is the sum of the values of {names[0]} and {names[1]}?",
           "range": f"What is the range (maximum minus minimum) of {ser} across all "
                    f"{s.cat_word}s shown?",
           "sum3": f"What is the sum of the values of {names[0]}, {names[1]} and {names[2]}?",
           "mean": f"What is the mean of {ser} across all {s.cat_word}s shown?"}[a["variant"]]
    return txt + finish_num(s)


def read_family(s_kind: str) -> Family:
    def template(s):
        if s.kind == "scatter":
            opts = ["What is the y value of the point surrounded by a ring?",
                    "Read the {q} of the ringed point from the vertical axis."]
        else:
            opts = ["What is the value of {w}?", "Read the {q} for {w} from the chart.",
                    "According to the chart, how much is {w}?"]
        w = "" if s.kind == "scatter" else _who(s, s.q["read"])
        return _para(s, "read_value", opts).format(w=w, q=s.quantity.lower()) + finish_num(s)

    def program(s):
        return (s.pts[s.ring][1] if s.kind == "scatter" else _val(s, s.q["read"])), s.unit

    return Family("read_value", "value_retrieval_from_axis", "number_unit", template, program,
                  lambda s: s.t)


def compare_family() -> Family:
    def template(s):
        c = s.q["compare"]
        if s.kind == "scatter":
            return (f"Is the y value of the point surrounded by a ring {c['op']} than "
                    f"{fmt(c['b'], core.tick_decimals(s))}?" + FIN_YN)
        a, b = _who(s, c["a"]), _who(s, c["b"])
        opts = [f"Is the value of {a} {c['op']} than the value of {b}?",
                f"Compared with {b}, is {a} {c['op']}?"]
        return _para(s, "compare_pair", opts) + FIN_YN

    def program(s):
        c = s.q["compare"]
        va = s.pts[s.ring][1] if s.kind == "scatter" else _val(s, c["a"])
        vb = c["b"] if s.kind == "scatter" else _val(s, c["b"])
        return _yes(va > vb if c["op"] == "greater" else va < vb)

    return Family("compare_pair", "comparison", "yes_no", template, program)


def extremum_family() -> Family:
    def template(s):
        e = s.q["extremum"]
        word = "highest" if e["kind"] == "max" else "lowest"
        if s.kind == "bar":
            opts = [f"Which {s.cat_word} has the {word} {s.quantity.lower()}?",
                    f"In which {s.cat_word} is the bar {'longest' if e['kind'] == 'max' else 'shortest'}?"]
        elif s.kind == "line":
            opts = [f"At which {s.cat_word} is {s.series[e['series']]} {word}?",
                    f"In which {s.cat_word} does {s.series[e['series']]} reach its {word} value?"]
        else:
            opts = [f"Which group (legend name) contains the {word} point in the chart?"]
        return _para(s, "extremum", opts) + FIN_LABEL

    def program(s):
        e = s.q["extremum"]
        if s.kind == "scatter":
            ys = [p[1] for p in s.pts]
            return s.series[s.pts[extreme_index(ys, e["kind"])][2]]
        return s.categories[extreme_index(s.values[e.get("series", 0)], e["kind"])]

    return Family("extremum", "extrema", "label", template, program)


def trend_family() -> Family:
    def template(s):
        tr = s.q["trend"]
        who = s.series[tr["series"]] if s.kind == "line" else s.quantity.lower()
        a, b = s.categories[tr["a"]], s.categories[tr["b"]]
        opts = [f"Does {who} {tr['dir']} from {a} to {b}?",
                f"Between {a} and {b}, does {who} {tr['dir']}?"]
        return _para(s, "trend", opts) + FIN_YN

    def program(s):
        tr = s.q["trend"]
        row = s.values[tr["series"]]
        return _yes(row[tr["b"]] > row[tr["a"]] if tr["dir"] == "increase"
                    else row[tr["b"]] < row[tr["a"]])

    return Family("trend", "trend", "yes_no", template, program)


def rise_family() -> Family:
    def template(s):
        name = s.series[s.q["rise_series"]]
        opts = [f"The largest rise of {name} between consecutive points ends at which "
                f"{s.cat_word}?",
                f"Between two neighbouring {s.cat_word}s, where does {name} rise the most? Give the "
                f"later {s.cat_word}."]
        return _para(s, "largest_rise", opts) + FIN_LABEL

    def program(s):
        row = s.values[s.q["rise_series"]]
        j = max(range(1, len(row)), key=lambda i: row[i] - row[i - 1])
        return s.categories[j]

    return Family("largest_rise", "trend", "label", template, program)


def arith_family() -> Family:
    return Family("arithmetic", "arithmetic_over_read_values", "number_unit", _arith_text,
                  _arith_answer, _arith_tol)


def count_family() -> Family:
    def template(s):
        what = "points" if s.kind == "scatter" else "bars"
        opts = [f"How many {what} lie above the dashed line?",
                f"Count the {what} whose value is greater than the dashed line."]
        if s.kind == "bar" and s.orientation == "horizontal":
            opts = ["How many bars extend past the dashed line?",
                    "Count the bars whose value is greater than the dashed line."]
        return _para(s, "count_above", opts) + FIN_COUNT

    def program(s):
        vals = [p[1] for p in s.pts] if s.kind == "scatter" else s.values[0]
        return sum(v > s.threshold for v in vals), ""

    return Family("count_above", "counting", "number_unit", template, program)


# ---- generators ----------------------------------------------------------------------------------

PRIOR_WORK = [  # sources saved with fetch_source in runs/20261206-103925, copied to docs/sources
    {"source": "figureqa", "title": "FigureQA", "url": "https://arxiv.org/abs/1710.07300",
     "quote": "We formulate our reasoning task by generating questions from 15 templates",
     "used_for": "Borrowed approach: synthetic, template questions backed by the plotted data."},
    {"source": "plotqa", "title": "PlotQA", "url": "https://arxiv.org/abs/1909.00997",
     "quote": "Existing synthetic datasets (FigureQA, DVQA) for reasoning over plots do not "
              "contain variability in data labels, real-valued data, or complex reasoning "
              "questions.",
     "used_for": "Real-valued answers; ours are random synthetic data with tick-derived tolerances."},
    {"source": "dvqa", "title": "DVQA", "url": "https://arxiv.org/abs/1801.08163",
     "quote": "we present DVQA, a dataset that tests many aspects of bar chart understanding in "
              "a question answering framework.",
     "used_for": "Bar chart question answering; ideas only, licence unknown."},
    {"source": "chartqa", "title": "ChartQA", "url": "https://arxiv.org/abs/2203.10244",
     "quote": "people often ask a variety of complex reasoning questions that involve several "
              "logical and arithmetic operations",
     "used_for": "Arithmetic family exists in prior work; our difference is spec-computed answers."},
    {"source": "charxiv", "title": "CharXiv", "url": "https://arxiv.org/abs/2406.18521",
     "quote": "existing datasets often focus on oversimplified and homogeneous charts with "
              "template-based questions, leading to an over-optimistic measure of progress.",
     "used_for": "Known limit: this criticism applies to this template-based generator."},
]


class _ChartBase:
    version = "0.1.0"
    kind = ""
    n_templates = {"read_value": 3, "compare_pair": 2, "extremum": 2, "trend": 2,
                   "largest_rise": 2, "count_above": 2}

    def knobs(self) -> list[Knob]:
        ks = [Knob("level_difficulty", "semantic", ["0", "1", "2"]),
              Knob("gridlines", "semantic", GRIDLINES),
              Knob("legend_position", "semantic", LEGEND),
              Knob("theme", "nuisance", list(THEMES)),
              Knob("palette", "nuisance", list(PALETTES)),
              Knob("font", "nuisance", ["Aileron (Pillow default)"]),
              Knob("font_scale", "nuisance", FONT_SCALES),
              Knob("mark_weight", "nuisance", list(core.WEIGHTS)),
              Knob("canvas_size", "nuisance", CANVAS_LEVELS),
              Knob("jpeg_quality", "nuisance", JPEG),
              Knob("blur_sigma", "nuisance", BLUR)]
        if self.kind == "bar":
            ks.insert(1, Knob("orientation", "semantic", ["vertical", "horizontal"]))
        return ks

    def render(self, s: ChartSpec, perturb: dict | None = None) -> Render:
        return core.render(s, perturb)

    def with_nuisance(self, s: ChartSpec, k: int) -> ChartSpec:
        """Same semantic scene under nuisance draw k (0 = fixed headline nuisance)."""
        return s.model_copy(update=sample_nuisance(s.seed, k, max(1, len(s.series))))

    def _semantic_common(self, seed: int, level: int, rng: random.Random, orientation: str):
        quantity, unit = rng.choice(QUANT)
        ax = sample_axis(rng, level, self.kind, orientation)
        grid = "major_only" if level == 0 else rng.choice(GRIDLINES)
        legend = rng.choice(LEGEND)
        prng = random.Random(f"{seed}-para")
        para = {f: prng.randrange(n) for f, n in self.n_templates.items()}
        return quantity, unit, ax, grid, legend, para

    def sample_spec(self, seed: int, level: int) -> ChartSpec:
        rng = random.Random(seed)
        for _ in range(500):
            s = self._attempt(seed, level, rng)
            if s is not None:
                return s
        raise RuntimeError(f"{self.name}: no valid spec for seed {seed} level {level}")

    def domain_checks(self, s: ChartSpec, r: Render) -> list[CheckResult]:
        checks, meas = core.common_checks(s, r)
        spec_ok, spec_d = self._margins(s, lambda key: core._spec_value(s, key))
        if any(v is None for k, v in meas.items() if k[0] != "px"):
            meas_ok, meas_d = False, {"error": "mark not found"}
        else:
            meas_ok, meas_d = self._margins(s, lambda key: meas[key], s.t)
        checks.append(CheckResult("decidability_margins", spec_ok and meas_ok,
                                  {"spec": spec_d, "measured": meas_d}))
        checks.append(self._visibility(s, r))
        return checks

    def _visibility(self, s: ChartSpec, r: Render) -> CheckResult:
        return CheckResult("target_visibility", True, {"note": "no ringed or overlapping target"})


class ChartBarGenerator(_ChartBase):
    name = "chart_bar"
    kind = "bar"
    meta = {
        "domain": "charts",
        "description": "Single-series bar charts on a linear axis (vertical or horizontal, ordered "
                       "year or month categories): read a bar, compare two bars, largest or "
                       "smallest, trend between two categories, arithmetic, count above a dashed "
                       "line.",
        "image": "880x660 to 1024x768 Pillow chart, 4x supersampled, BOX downsampled",
        "tags": ["chart", "bar", "linear-axis", "2d", "reading", "comparison", "counting"],
        "status": "verified", "requires": [], "contract_test": "tests/test_chart_bar_contract.py",
        "design": "runs/20261206-103925/design.json",
        "dataset_licence": "CC BY 4.0",
        "notices": ["Dark2 colours from www.ColorBrewer.org by Cynthia A. Brewer, Geography, "
                    "Pennsylvania State University (Apache-2.0)."],
        "known_limits": [
            "Font: DejaVu was not reachable from the build sandbox, so every chart uses Pillow's "
            "bundled Aileron font (the library-wide font); the font knob has one level.",
            "Grouped, stacked and pie charts are separate generators (chart_grouped_bar, "
            "chart_stacked_bar, chart_pie in linchart/wave2.py).",
            "no_value_labels uses a spec mark mask: a label drawn on top of a mark is not caught.",
            "tick_labels checks value-axis, category and scatter x tick labels, not the legend.",
            "Headline builds use the fixed nuisance; sweeps come from with_nuisance(spec, k)."],
        "prior_work": PRIOR_WORK,
        "gate_thresholds": {"mark_geometry": "0.5 t", "tick_positions_px": 0.25,
                            "tick_labels_ncc": core.TICK_NCC, "no_value_labels_stray_px": core.NVL_MAX},
    }

    def families(self) -> list[Family]:
        return [read_family("bar"), compare_family(), extremum_family(), trend_family(),
                arith_family(), count_family()]

    def _attempt(self, seed, level, rng):
        orientation = rng.choice(["vertical", "horizontal"])
        quantity, unit, ax, grid, legend, para = self._semantic_common(seed, level, rng, orientation)
        m = margins(ax, orientation)
        n = rng.randint(*N_CAT[level])
        cats, cat_word = ordered_categories(rng, n)
        hi = ax["lo"] + ax["n_int"] * ax["major"]
        c = rng.randint(1, n - 1)
        T = grid_value(rng, 0, ax, ax["lo"] + 2 * ax["r"], hi - 2 * ax["r"])
        if T is None:
            return None
        vals = [grid_value(rng, level, ax, T + m["cnt"], hi) for _ in range(c)] + \
               [grid_value(rng, level, ax, ax["lo"] + ax["r"], T - m["cnt"]) for _ in range(n - c)]
        if any(v is None for v in vals):
            return None
        rng.shuffle(vals)
        kind = "max" if (seed // 2) % 2 == 0 else "min"
        p, e = rng.randrange(n), extreme_index(vals, kind)
        vals[p], vals[e] = vals[e], vals[p]
        if runner_up_gap(vals, kind) < m["ext"]:
            return None
        vd = {(0, j): v for j, v in enumerate(vals)}
        cmp_ = pick_compare(rng, vd, list(vd), m["cmp"], seed % 2 == 0)
        tr = pick_trend(rng, vals, m["trend"], (seed // 4) % 2 == 0)
        if cmp_ is None or tr is None:
            return None
        tr["series"] = 0
        q = dict(read=pick_read(rng, level, list(vd), vd.get, ax), compare=cmp_,
                 extremum=dict(kind=kind, series=0), trend=tr,
                 arith=pick_arith(rng, level, 1, n))
        return ChartSpec(seed=seed, level=level, kind="bar", quantity=quantity, unit=unit,
                         cat_word=cat_word, orientation=orientation, gridlines=grid,
                         legend_position=legend, categories=cats, series=[], values=[vals],
                         threshold=T, q=q, para=para, **ax, **core.FIXED_NUISANCE)

    def _margins(self, s, val, slack=0.0):
        m = margins(s.model_dump(), s.orientation)
        row = [val((0, j)) for j in range(len(s.categories))]
        c, tr = s.q["compare"], s.q["trend"]
        d = dict(compare=abs(val(tuple(c["a"])) - val(tuple(c["b"]))) >= m["cmp"] * 0.999 - slack,
                 extremum=runner_up_gap(row, s.q["extremum"]["kind"]) >= m["ext"] * 0.999 - slack,
                 trend=abs(row[tr["b"]] - row[tr["a"]]) >= m["trend"] * 0.999 - slack,
                 count=min(abs(v - s.threshold) for v in row) >= m["cnt"] * 0.999 - slack)
        return all(d.values()), d


class ChartLineGenerator(_ChartBase):
    name = "chart_line"
    kind = "line"
    meta = dict(ChartBarGenerator.meta, description=(
        "Line charts with 1 to 4 series and a marker at every vertex over ordered years or months: "
        "read a vertex, compare two x labels, highest or lowest x label, trend, largest rise, "
        "arithmetic."), tags=["chart", "line", "linear-axis", "2d", "reading", "trend"])

    def families(self) -> list[Family]:
        return [read_family("line"), compare_family(), extremum_family(), trend_family(),
                rise_family(), arith_family()]

    def _attempt(self, seed, level, rng):
        quantity, unit, ax, grid, legend, para = self._semantic_common(seed, level, rng, "vertical")
        m = margins(ax)
        n = rng.randint(*N_CAT[level])
        S = rng.randint(*N_LINE_SERIES[level])
        cats, cat_word = ordered_categories(rng, n)
        hi = ax["lo"] + ax["n_int"] * ax["major"]
        edge = px2v(ax, core.R_MAX + core.HALO + 4)
        cols = []
        for _ in range(n):
            for _ in range(50):
                col = [grid_value(rng, level, ax, ax["lo"] + edge, hi - edge) for _ in range(S)]
                if all(abs(a - b) >= m["sep"] for a, b in itertools.combinations(col, 2)):
                    break
            else:
                return None
            cols.append(col)
        vals = [[cols[j][k] for j in range(n)] for k in range(S)]
        kind = "max" if (seed // 2) % 2 == 0 else "min"
        se, p = rng.randrange(S), rng.randrange(n)
        e = extreme_index(vals[se], kind)
        vals[se][p], vals[se][e] = vals[se][e], vals[se][p]
        for j in (p, e):
            if any(abs(vals[a][j] - vals[b][j]) < m["sep"]
                   for a, b in itertools.combinations(range(S), 2)):
                return None
        if runner_up_gap(vals[se], kind) < m["ext"]:
            return None
        sr = rng.randrange(S)
        diffs = sorted((vals[sr][j] - vals[sr][j - 1] for j in range(1, n)), reverse=True)
        if diffs[0] <= 0 or (len(diffs) > 1 and diffs[0] - diffs[1] < m["rise"]):
            return None
        sc, st = rng.randrange(S), rng.randrange(S)
        vd = {(sc, j): vals[sc][j] for j in range(n)}
        cmp_ = pick_compare(rng, vd, list(vd), m["cmp"], seed % 2 == 0)
        tr = pick_trend(rng, vals[st], m["trend"], (seed // 4) % 2 == 0)
        if cmp_ is None or tr is None:
            return None
        tr["series"] = st
        keys = [(k, j) for k in range(S) for j in range(n)]
        q = dict(read=pick_read(rng, level, keys, lambda kk: vals[kk[0]][kk[1]], ax),
                 compare=cmp_, extremum=dict(kind=kind, series=se), trend=tr, rise_series=sr,
                 arith=pick_arith(rng, level, S, n))
        return ChartSpec(seed=seed, level=level, kind="line", quantity=quantity, unit=unit,
                         cat_word=cat_word, gridlines=grid, legend_position=legend,
                         categories=cats, series=rng.sample(NAMES, S), values=vals, q=q,
                         para=para, **ax, **core.FIXED_NUISANCE)

    def _margins(self, s, val, slack=0.0):
        m = margins(s.model_dump())
        S, n = len(s.series), len(s.categories)
        rows = [[val((k, j)) for j in range(n)] for k in range(S)]
        c, tr, e = s.q["compare"], s.q["trend"], s.q["extremum"]
        rr = rows[s.q["rise_series"]]
        diffs = sorted((rr[j] - rr[j - 1] for j in range(1, n)), reverse=True)
        d = dict(compare=abs(val(tuple(c["a"])) - val(tuple(c["b"]))) >= m["cmp"] * 0.999 - slack,
                 extremum=runner_up_gap(rows[e["series"]], e["kind"]) >= m["ext"] * 0.999 - slack,
                 trend=abs(rows[tr["series"]][tr["b"]] - rows[tr["series"]][tr["a"]])
                 >= m["trend"] * 0.999 - slack,
                 largest_rise=diffs[0] > 0 and (len(diffs) < 2
                                                or diffs[0] - diffs[1] >= m["rise"] * 0.999 - slack))
        return all(d.values()), d

    def _visibility(self, s, r):
        m = margins(s.model_dump())
        gaps = [abs(a - b) for j in range(len(s.categories))
                for a, b in itertools.combinations([row[j] for row in s.values], 2)]
        ok = not gaps or min(gaps) >= m["sep"] * 0.999
        return CheckResult("target_visibility", ok, {"min_series_gap": min(gaps, default=None),
                                                     "gate": m["sep"]})


class ChartScatterGenerator(_ChartBase):
    name = "chart_scatter"
    kind = "scatter"
    meta = dict(ChartBarGenerator.meta, description=(
        "Scatter plots with 2 to 4 colour groups, one ringed point and a dashed threshold: read "
        "the ringed point, compare it with a printed tick value, which group holds the highest or "
        "lowest point, count points above the line."),
        tags=["chart", "scatter", "linear-axis", "2d", "reading", "counting"])

    def families(self) -> list[Family]:
        return [read_family("scatter"), compare_family(), extremum_family(), count_family()]

    def _attempt(self, seed, level, rng):
        quantity, unit, ax, grid, legend, para = self._semantic_common(seed, level, rng, "vertical")
        m = margins(ax)
        hi = ax["lo"] + ax["n_int"] * ax["major"]
        x_major = rng.choice([1, 2, 5, 10, 20, 50])
        x_n = rng.randint(4, 7)
        xppu = core.min_x_axis_len() / (x_n * x_major)
        yppu = core.min_value_axis_len("vertical") / (hi - ax["lo"])
        N = rng.randint(*N_PTS[level])
        G = rng.randint(*N_GROUPS[level])
        c = rng.randint(max(1, N - 15), min(15, N - 1))
        edge = core.R_MAX + core.HALO + core.RING_GAP + 4   # px, keeps rings inside the plot
        T = grid_value(rng, 0, ax, ax["lo"] + edge / yppu + m["cnt_marker"] + ax["r"],
                       hi - edge / yppu - m["cnt_marker"] - ax["r"])
        if T is None:
            return None
        min_d = 2.5 * 2 * core.R_MAX
        pts = []
        for i in range(N):
            above = i < c
            a, b = (T + m["cnt_marker"], hi - edge / yppu) if above else \
                (ax["lo"] + edge / yppu, T - m["cnt_marker"])
            for _ in range(200):
                y = grid_value(rng, level, ax, a, b)
                if y is None:
                    return None
                x = round(rng.uniform(edge / xppu, x_n * x_major - edge / xppu), 3)
                if all(math.hypot((x - px) * xppu, (y - py) * yppu) >= min_d for px, py in pts):
                    pts.append((x, y))
                    break
            else:
                return None
        rng.shuffle(pts)
        ys = [p[1] for p in pts]
        kind = "max" if (seed // 2) % 2 == 0 else "min"
        gt = rng.randrange(G)
        e = extreme_index(ys, kind)
        groups = [rng.randrange(G) for _ in range(N)]
        groups[e] = gt
        if any(groups.count(g) < 2 for g in range(G)):
            return None
        best_other = [y for y, g in zip(ys, groups) if g != gt]
        if not best_other or abs((max if kind == "max" else min)(best_other) - ys[e]) < m["ext"]:
            return None
        ring = pick_read(rng, level, list(range(N)), lambda i: ys[i], ax)
        want = seed % 2 == 0
        op = rng.choice(["greater", "less"])
        # Interior ticks only: no point lies below the axis floor or above its top, so comparing
        # with either end ("greater than 0?") is answerable without the image (pilot finding).
        ticks = [round(ax["lo"] + k * ax["major"], 9) for k in range(1, ax["n_int"])]
        ok_ticks = [v for v in ticks if abs(ys[ring] - v) >= m["cmp"]
                    and ((ys[ring] > v if op == "greater" else ys[ring] < v) == want)]
        if not ok_ticks:
            op = "less" if op == "greater" else "greater"
            ok_ticks = [v for v in ticks if abs(ys[ring] - v) >= m["cmp"]
                        and ((ys[ring] > v if op == "greater" else ys[ring] < v) == want)]
        if not ok_ticks:
            return None
        q = dict(compare=dict(b=rng.choice(ok_ticks), op=op), extremum=dict(kind=kind))
        return ChartSpec(seed=seed, level=level, kind="scatter", quantity=quantity, unit=unit,
                         x_title=rng.choice(X_TITLES), gridlines=grid, legend_position=legend,
                         series=rng.sample(NAMES, G), x_major=x_major, x_n_int=x_n,
                         pts=[(x, y, g) for (x, y), g in zip(pts, groups)], ring=ring,
                         threshold=T, q=q, para=para, **ax, **core.FIXED_NUISANCE)

    def _margins(self, s, val, slack=0.0):
        m = margins(s.model_dump())
        ys = [val((i,)) for i in range(len(s.pts))]
        kind = s.q["extremum"]["kind"]
        e = extreme_index(ys, kind)
        other = [y for y, p in zip(ys, s.pts) if p[2] != s.pts[e][2]]
        d = dict(compare=abs(ys[s.ring] - s.q["compare"]["b"]) >= m["cmp"] * 0.999 - slack,
                 extremum=abs((max if kind == "max" else min)(other) - ys[e]) >= m["ext"] * 0.999 - slack,
                 count=min(abs(y - s.threshold) for y in ys) >= m["cnt_marker"] * 0.999 - slack,
                 count_sides=sum(y > s.threshold for y in ys) <= 15
                 and sum(y < s.threshold for y in ys) <= 15)
        return all(d.values()), d

    def _visibility(self, s, r):
        ring = core.gate_ring(s, r.image)
        xppu = core.min_x_axis_len() / s.x_hi
        yppu = core.min_value_axis_len("vertical") / (s.hi - s.lo)
        dmin = min(math.hypot((a[0] - b[0]) * xppu, (a[1] - b[1]) * yppu)
                   for a, b in itertools.combinations(s.pts, 2))
        ok = ring.passed and dmin >= 2.5 * 2 * core.R_MAX - 1e-6
        return CheckResult("target_visibility", ok, dict(ring.detail, min_spacing_px=dmin))
