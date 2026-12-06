"""Second wave of the linear chart design (runs/20261206-103925): grouped bars, stacked bars, pie.

Same rules as generators.py: constructive sampling with balance by construction (yes/no by seed % 2,
max/min by seed // 2 % 2, scope by seed // 4 % 2), margins evaluated at the worst-case nuisance,
answers only from Family.program(spec). Fixes from review.md applied here:
  [18] stacked: every question names its scope (TOTAL or one segment); arithmetic uses totals only;
       every segment >= max(4t, 10 px); legend top = stack top (vertical stacks, right legend) and
       legend left to right = stack order (horizontal stacks, top legend).
  [19] grouped extremum has two tagged scopes ("within a category, which series" and "for a series,
       which category"), balanced by seed, with the runner-up gap checked on spec and measured bars.
  [20] pie: legend only (no text in wedges), random slice order and start angle, clockwise, shares
       on a 1 pp grid, every slice >= 5 %, "%" named in the template.
Departures from design.json, with reasons:
  - Grouped bars use 5 to 8 categories at level 2 (design: 6 to 10). With 10 categories x 4 series
    a bar is 6 px wide on the smallest canvas with thin marks, too narrow for a fair reading task.
  - Pie slices: 3 to 4 (level 0), 4 to 5 (level 1), 5 to 6 (level 2) (design: up to 7). No verified
    palette has 7 colours at CIEDE2000 >= 25 from the background, the text and each other; review
    issue 20 also asks for at most 6.
"""
from __future__ import annotations

import random

from vtf.core.contract import CheckResult, Family, Knob, Render
from vtf.generators.linchart import core
from vtf.generators.linchart.core import ChartSpec
from vtf.generators.linchart.generators import (BLUR, CANVAS_LEVELS, FIN_LABEL, FIN_YN, FONT_SCALES,
                                                JPEG, LEGEND, N_CAT, NAMES, PRIOR_WORK, QUANT,
                                                ChartBarGenerator, _ChartBase, _para, _yes,
                                                arith_family, compare_family, extreme_index,
                                                finish_num, grid_value, margins, ordered_categories,
                                                pick_arith,
                                                pick_compare, pick_read, px2v, read_family,
                                                runner_up_gap, sample_nuisance)
from vtf.generators.linchart.palette import PALETTES, THEMES, verified_pie

N_CAT_GROUPED = {0: (3, 5), 1: (4, 6), 2: (5, 8)}
N_SERIES = {0: (2, 2), 1: (2, 3), 2: (2, 4)}
N_SLICES = {0: (3, 4), 1: (4, 5), 2: (5, 6)}
PIE_T = {0: 2.0, 1: 1.5, 2: 1.5}       # tolerance in percentage points (design)
PIE_MIN = 5                            # smallest slice, % (18 degrees of arc)
PIE_WORDS = ["site", "team", "group"]

PIE_PRIOR = {"source": "figureqa", "title": "FigureQA", "url": "https://arxiv.org/abs/1710.07300",
             "quote": "The images are synthetic, scientific-style figures from five classes: line "
                      "plots, dot-line plots, vertical and horizontal bar graphs, and pie charts.",
             "used_for": "Pie charts are not new: FigureQA already has them. Borrowed chart type; "
                         "ours adds spec-computed percentage answers with a measured pie gate."}

_BASE_META = {k: v for k, v in ChartBarGenerator.meta.items() if k != "known_limits"}
_LIMITS = ["Font: every chart uses Pillow's bundled Aileron font (library-wide); the font knob has "
           "one level.",
           "Headline builds use the fixed nuisance; sweeps come from with_nuisance(spec, k).",
           "Built without the orchestrator's Claude review stage (user request, 2026-12-06): the "
           "design and review of run 20261206-103925 were followed directly."]


def _bar_knobs(gen) -> list[Knob]:
    ks = _ChartBase.knobs(gen)
    ks.insert(1, Knob("orientation", "semantic", ["vertical", "horizontal"]))
    return ks


# ---- grouped bars --------------------------------------------------------------------------------

def grouped_extremum_family() -> Family:
    def template(s):
        e = s.q["extremum"]
        word = "highest" if e["kind"] == "max" else "lowest"
        long_ = "longest" if e["kind"] == "max" else "shortest"
        if e["scope"] == "category":
            cat = s.categories[e["idx"]]
            opts = [f"In {cat}, which series has the {word} {s.quantity.lower()}?",
                    f"Which series (legend name) has the {long_} bar in {cat}?"]
        else:
            ser = s.series[e["idx"]]
            opts = [f"For {ser}, which {s.cat_word} has the {word} {s.quantity.lower()}?",
                    f"In which {s.cat_word} is the {ser} bar {long_}?"]
        return _para(s, "extremum", opts) + FIN_LABEL

    def program(s):
        e = s.q["extremum"]
        if e["scope"] == "category":
            col = [row[e["idx"]] for row in s.values]
            return s.series[extreme_index(col, e["kind"])]
        return s.categories[extreme_index(s.values[e["idx"]], e["kind"])]

    return Family("extremum", "extrema", "label", template, program)


class ChartGroupedBarGenerator(_ChartBase):
    name = "chart_grouped_bar"
    kind = "grouped"
    n_templates = {"read_value": 3, "compare_pair": 2, "extremum": 2}
    meta = dict(_BASE_META, description=(
        "Grouped bar charts with 2 to 4 series side by side per year or month (vertical or "
        "horizontal): read one bar, compare two bars, which series is highest in a category or "
        "which category is highest for a series, arithmetic."),
        tags=["chart", "bar", "grouped", "linear-axis", "2d", "reading", "comparison"],
        contract_test="tests/test_chart_grouped_bar_contract.py", known_limits=_LIMITS
        + ["Level 2 uses 5 to 8 categories (design: 6 to 10) so bars stay at least 8 px wide."])

    def knobs(self):
        return _bar_knobs(self)

    def families(self) -> list[Family]:
        return [read_family("grouped"), compare_family(), grouped_extremum_family(),
                arith_family()]

    def _attempt(self, seed, level, rng):
        orientation = rng.choice(["vertical", "horizontal"])
        quantity, unit, ax, grid, legend, para = self._semantic_common(seed, level, rng, orientation)
        m = margins(ax, orientation)
        n, S = rng.randint(*N_CAT_GROUPED[level]), rng.randint(*N_SERIES[level])
        cats, cat_word = ordered_categories(rng, n)
        hi = ax["lo"] + ax["n_int"] * ax["major"]
        vals = [[grid_value(rng, level, ax, ax["lo"] + ax["r"], hi) for _ in range(n)]
                for _ in range(S)]
        if any(v is None for row in vals for v in row):
            return None
        kind = "max" if (seed // 2) % 2 == 0 else "min"
        scope = "category" if (seed // 4) % 2 == 0 else "series"
        if scope == "category":
            idx, p = rng.randrange(n), rng.randrange(S)
            e = extreme_index([vals[k][idx] for k in range(S)], kind)
            vals[p][idx], vals[e][idx] = vals[e][idx], vals[p][idx]
            gap = runner_up_gap([vals[k][idx] for k in range(S)], kind)
        else:
            idx, p = rng.randrange(S), rng.randrange(n)
            e = extreme_index(vals[idx], kind)
            vals[idx][p], vals[idx][e] = vals[idx][e], vals[idx][p]
            gap = runner_up_gap(vals[idx], kind)
        if gap < m["ext"]:
            return None
        cscope = "series" if (seed // 8) % 2 == 0 else "category"
        if cscope == "series":       # two categories of one series
            k = rng.randrange(S)
            vd = {(k, j): vals[k][j] for j in range(n)}
        else:                        # two series in one category
            j = rng.randrange(n)
            vd = {(k, j): vals[k][j] for k in range(S)}
        cmp_ = pick_compare(rng, vd, list(vd), m["cmp"], seed % 2 == 0)
        if cmp_ is None:
            return None
        cmp_["scope"] = cscope
        keys = [(k, j) for k in range(S) for j in range(n)]
        q = dict(read=pick_read(rng, level, keys, lambda kk: vals[kk[0]][kk[1]], ax), compare=cmp_,
                 extremum=dict(kind=kind, scope=scope, idx=idx), arith=pick_arith(rng, level, S, n))
        return ChartSpec(seed=seed, level=level, kind="grouped", quantity=quantity, unit=unit,
                         cat_word=cat_word, orientation=orientation, gridlines=grid,
                         legend_position=legend, categories=cats, series=rng.sample(NAMES, S),
                         values=vals, q=q, para=para, **ax, **core.FIXED_NUISANCE)

    def _margins(self, s, val, slack=0.0):
        m = margins(s.model_dump(), s.orientation)
        S, n = len(s.series), len(s.categories)
        rows = [[val((k, j)) for j in range(n)] for k in range(S)]
        c, e = s.q["compare"], s.q["extremum"]
        ext = [rows[k][e["idx"]] for k in range(S)] if e["scope"] == "category" else rows[e["idx"]]
        d = dict(compare=abs(val(tuple(c["a"])) - val(tuple(c["b"]))) >= m["cmp"] * 0.999 - slack,
                 extremum=runner_up_gap(ext, e["kind"]) >= m["ext"] * 0.999 - slack)
        return all(d.values()), d

    def domain_checks(self, s, r):
        return super().domain_checks(s, r) + [core.gate_legend_text(s, r.image)]

    def _visibility(self, s, r):
        w = 2 * core.sub_half(s)
        return CheckResult("target_visibility", w >= 6.0, {"bar_width_px": w, "gate": 6.0})


# ---- stacked bars --------------------------------------------------------------------------------

def _totals(s: ChartSpec) -> list[float]:
    return [core.cum(s, len(s.series) - 1, j) for j in range(len(s.categories))]


def stacked_families() -> list[Family]:
    def read_t(s):
        cat = s.categories[s.q["read"]]
        opts = [f"What is the total {s.quantity.lower()} of {cat} (all segments together)?",
                f"Read the total height of the stacked bar for {cat}.",
                f"According to the chart, what is the total for {cat}, summing every segment?"]
        if s.orientation == "horizontal":
            opts[1] = f"Read the total length of the stacked bar for {cat}."
        return _para(s, "read_value", opts) + finish_num(s)

    def read_p(s):
        return round(_totals(s)[s.q["read"]], 9), s.unit

    def seg_t(s):
        g = s.q["segment"]
        ser, cat = s.series[g["series"]], s.categories[g["cat"]]
        opts = [f"How large is the {ser} segment of the {cat} bar?",
                f"What is the value of the {ser} segment alone in {cat} (not the total)?"]
        return _para(s, "read_segment", opts) + finish_num(s)

    def seg_p(s):
        g = s.q["segment"]
        return s.values[g["series"]][g["cat"]], s.unit

    def cmp_t(s):
        c = s.q["compare"]
        a, b = s.categories[c["a"]], s.categories[c["b"]]
        opts = [f"Is the total of {a} {c['op']} than the total of {b}?",
                f"Comparing whole stacked bars, is {a} {c['op']} than {b}?"]
        return _para(s, "compare_pair", opts) + FIN_YN

    def cmp_p(s):
        c, tot = s.q["compare"], _totals(s)
        return _yes(tot[c["a"]] > tot[c["b"]] if c["op"] == "greater" else tot[c["a"]] < tot[c["b"]])

    def ext_t(s):
        word = "highest" if s.q["extremum"]["kind"] == "max" else "lowest"
        opts = [f"Which {s.cat_word} has the {word} total {s.quantity.lower()}?",
                f"Counting all segments together, which {s.cat_word} has the {word} total?"]
        return _para(s, "extremum", opts) + FIN_LABEL

    def ext_p(s):
        return s.categories[extreme_index(_totals(s), s.q["extremum"]["kind"])]

    def ari_t(s):
        a, tot_word = s.q["arith"], "total"
        nm = [s.categories[i] for i in a["idx"]] + ["", ""]
        txt = {"diff": f"What is the difference between the totals of {nm[0]} and {nm[1]} "
                       "(larger minus smaller)?",
               "sum": f"What is the sum of the totals of {nm[0]} and {nm[1]}?",
               "range": f"What is the range (maximum minus minimum) of the {tot_word}s across all "
                        f"{s.cat_word}s shown?",
               "sum3": f"What is the sum of the totals of {nm[0]}, {nm[1]} and {nm[2]}?",
               "mean": f"What is the mean of the {tot_word}s across all {s.cat_word}s shown?"}
        return txt[a["variant"]] + finish_num(s)

    def ari_p(s):
        a, tot = s.q["arith"], _totals(s)
        v = [tot[i] for i in a["idx"]]
        out = {"diff": abs(v[0] - v[1]) if len(v) > 1 else 0.0, "sum": sum(v[:2]),
               "range": max(tot) - min(tot), "sum3": sum(v), "mean": sum(tot) / len(tot)}
        return round(out[a["variant"]], 9), s.unit

    def ari_tol(s):
        return {"diff": 2, "sum": 2, "range": 2, "sum3": 3, "mean": 1}[s.q["arith"]["variant"]] * s.t

    return [Family("read_value", "value_retrieval_from_axis", "number_unit", read_t, read_p,
                   lambda s: s.t),
            Family("read_segment", "value_retrieval_from_axis", "number_unit", seg_t, seg_p,
                   lambda s: 2 * s.t),
            Family("compare_pair", "comparison", "yes_no", cmp_t, cmp_p),
            Family("extremum", "extrema", "label", ext_t, ext_p),
            Family("arithmetic", "arithmetic_over_read_values", "number_unit", ari_t, ari_p,
                   ari_tol)]


def seg_min(ax: dict, orientation: str) -> float:
    return max(4 * ax["t"], px2v(ax, 10, orientation))


class ChartStackedBarGenerator(_ChartBase):
    name = "chart_stacked_bar"
    kind = "stacked"
    n_templates = {"read_value": 3, "read_segment": 2, "compare_pair": 2, "extremum": 2}
    meta = dict(_BASE_META, description=(
        "Stacked bar charts with 2 to 4 segments per year or month (vertical or horizontal): read a "
        "total, read one segment, compare two totals, highest or lowest total, arithmetic on "
        "totals."),
        tags=["chart", "bar", "stacked", "linear-axis", "2d", "reading", "comparison"],
        contract_test="tests/test_chart_stacked_bar_contract.py", known_limits=_LIMITS
        + ["Legend position follows orientation (right legend for vertical stacks, top legend for "
           "horizontal ones) so the legend order can match the stack order."])

    def knobs(self):
        return _bar_knobs(self)

    def families(self) -> list[Family]:
        return stacked_families()

    def _attempt(self, seed, level, rng):
        orientation = rng.choice(["vertical", "horizontal"])
        quantity, unit, ax, grid, _, para = self._semantic_common(seed, level, rng, orientation)
        legend = "right_outside" if orientation == "vertical" else "top_outside"
        m = margins(ax, orientation)
        n, S = rng.randint(*N_CAT[level]), rng.randint(*N_SERIES[level])
        cats, cat_word = ordered_categories(rng, n)
        span = ax["n_int"] * ax["major"]
        smin = seg_min(ax, orientation)
        if smin > span / S:
            return None
        vals = [[grid_value(rng, level, ax, ax["lo"] + smin, ax["lo"] + span / S) for _ in range(n)]
                for _ in range(S)]
        if any(v is None for row in vals for v in row):
            return None
        vals = [[round(v - ax["lo"], 9) for v in row] for row in vals]   # lo is 0 for bars
        tot = lambda: [sum(vals[k][j] for k in range(S)) for j in range(n)]
        kind = "max" if (seed // 2) % 2 == 0 else "min"
        p, e = rng.randrange(n), extreme_index(tot(), kind)
        for k in range(S):
            vals[k][p], vals[k][e] = vals[k][e], vals[k][p]
        if runner_up_gap(tot(), kind) < m["ext"]:
            return None
        td = dict(enumerate(tot()))
        cmp_ = pick_compare(rng, td, list(td), m["cmp"], seed % 2 == 0)
        if cmp_ is None:
            return None
        nonbottom = (seed // 4) % 2 == 0
        seg = dict(series=rng.randrange(1, S) if nonbottom else 0, cat=rng.randrange(n))
        q = dict(read=pick_read(rng, level, list(range(n)), td.get, ax), segment=seg,
                 compare=cmp_, extremum=dict(kind=kind), arith=pick_arith(rng, level, 1, n))
        return ChartSpec(seed=seed, level=level, kind="stacked", quantity=quantity, unit=unit,
                         cat_word=cat_word, orientation=orientation, gridlines=grid,
                         legend_position=legend, categories=cats, series=rng.sample(NAMES, S),
                         values=vals, q=q, para=para, **ax, **core.FIXED_NUISANCE)

    def _margins(self, s, val, slack=0.0):
        m = margins(s.model_dump(), s.orientation)
        S, n = len(s.series), len(s.categories)
        tot = [val((S - 1, j)) for j in range(n)]
        segs = [val((k, j)) - (val((k - 1, j)) if k else s.lo) for k in range(S) for j in range(n)]
        c = s.q["compare"]
        d = dict(compare=abs(tot[c["a"]] - tot[c["b"]]) >= m["cmp"] * 0.999 - slack,
                 extremum=runner_up_gap(tot, s.q["extremum"]["kind"]) >= m["ext"] * 0.999 - slack,
                 segments=min(segs) >= seg_min(s.model_dump(), s.orientation) * 0.999 - slack)
        return all(d.values()), d

    def domain_checks(self, s, r):
        return super().domain_checks(s, r) + [core.gate_legend_text(s, r.image)]

    def _visibility(self, s, r):
        px = min(v for row in s.values for v in row) * core.px_per_unit(s)
        return CheckResult("target_visibility", px >= 10 - 1e-6, {"min_segment_px": px, "gate": 10})


# ---- pie -----------------------------------------------------------------------------------------

def pie_families() -> list[Family]:
    fin = " Answer with a number followed by %. Finish with a line 'Answer: <number> %'."

    def share_t(s):
        name = s.series[s.q["read"]]
        opts = [f"What percentage of the whole is {name}?",
                f"What share of the total {s.quantity.lower()} comes from {name}?"]
        return _para(s, "pie_share", opts) + fin

    def cmp_t(s):
        c = s.q["compare"]
        a, b = s.series[c["a"]], s.series[c["b"]]
        size = "larger" if c["op"] == "greater" else "smaller"
        opts = [f"Is the share of {a} {c['op']} than the share of {b}?",
                f"Is the {a} slice {size} than the {b} slice?"]
        return _para(s, "compare_pair", opts) + FIN_YN

    def cmp_p(s):
        c, v = s.q["compare"], s.values[0]
        return _yes(v[c["a"]] > v[c["b"]] if c["op"] == "greater" else v[c["a"]] < v[c["b"]])

    def ext_t(s):
        word = "largest" if s.q["extremum"]["kind"] == "max" else "smallest"
        opts = [f"Which {s.cat_word} has the {word} share?",
                f"Which slice of the pie is the {word}? Give its legend name."]
        return _para(s, "extremum", opts) + FIN_LABEL

    def ext_p(s):
        return s.series[extreme_index(s.values[0], s.q["extremum"]["kind"])]

    return [Family("pie_share", "proportion_reading_pie", "number_unit", share_t,
                   lambda s: (s.values[0][s.q["read"]], "%"), lambda s: s.t),
            Family("compare_pair", "comparison", "yes_no", cmp_t, cmp_p),
            Family("extremum", "extrema", "label", ext_t, ext_p)]


class ChartPieGenerator(_ChartBase):
    name = "chart_pie"
    kind = "pie"
    n_templates = {"pie_share": 2, "compare_pair": 2, "extremum": 2}
    meta = dict(_BASE_META, description=(
        "Pie charts with 3 to 6 slices named by a legend: read a slice's percentage, compare two "
        "slices, largest or smallest slice."),
        image="880x660 to 1024x768 Pillow chart, slices painted per 4x supersampled pixel, BOX "
              "downsampled",
        tags=["chart", "pie", "2d", "proportion", "comparison"],
        contract_test="tests/test_chart_pie_contract.py", prior_work=PRIOR_WORK + [PIE_PRIOR],
        gate_thresholds={"pie_geometry": "0.5 t_pp", "no_value_labels_stray_px": core.NVL_MAX,
                         "legend_text_ncc": core.TICK_NCC},
        known_limits=_LIMITS + ["At most 6 slices: no verified palette has 7 colours that are "
                                "CIEDE2000 >= 25 apart (design asked for up to 7)."])

    def knobs(self) -> list[Knob]:
        return [Knob("level_difficulty", "semantic", ["0", "1", "2"]),
                Knob("legend_position", "semantic", LEGEND),
                Knob("theme", "nuisance", list(THEMES)),
                Knob("palette", "nuisance", list(PALETTES)),
                Knob("font", "nuisance", ["Aileron (Pillow default)"]),
                Knob("font_scale", "nuisance", FONT_SCALES),
                Knob("canvas_size", "nuisance", CANVAS_LEVELS),
                Knob("jpeg_quality", "nuisance", JPEG),
                Knob("blur_sigma", "nuisance", BLUR)]

    def families(self) -> list[Family]:
        return pie_families()

    def with_nuisance(self, s: ChartSpec, k: int) -> ChartSpec:
        nz = sample_nuisance(s.seed, k, 1)
        if k:   # theme and palette drawn together from the pairs with enough slice colours
            rng = random.Random(f"{s.seed}-pie-nuisance-{k}")
            pairs = [(t, p) for t in sorted(THEMES) for p in sorted(PALETTES)
                     if len(verified_pie(p, t)) >= len(s.series)]
            nz["theme"], nz["palette"] = rng.choice(pairs)
        return s.model_copy(update=nz)

    def _attempt(self, seed, level, rng):
        quantity, _ = rng.choice(QUANT)
        n, t = rng.randint(*N_SLICES[level]), PIE_T[level]
        cuts = sorted(rng.sample(range(PIE_MIN, 100 - PIE_MIN + 1), n - 1))
        shares = [float(b - a) for a, b in zip([0] + cuts, cuts + [100])]
        if min(shares) < PIE_MIN:
            return None
        kind = "max" if (seed // 2) % 2 == 0 else "min"
        p, e = rng.randrange(n), extreme_index(shares, kind)
        shares[p], shares[e] = shares[e], shares[p]
        if runner_up_gap(shares, kind) < 3 * t:
            return None
        sd = dict(enumerate(shares))
        cmp_ = pick_compare(rng, sd, list(sd), 3 * t, seed % 2 == 0)
        if cmp_ is None:
            return None
        prng = random.Random(f"{seed}-para")
        para = {f: prng.randrange(m) for f, m in self.n_templates.items()}
        q = dict(read=rng.randrange(n), compare=cmp_, extremum=dict(kind=kind))
        return ChartSpec(seed=seed, level=level, kind="pie", quantity=quantity, unit="%",
                         cat_word=rng.choice(PIE_WORDS), gridlines="none",
                         legend_position=rng.choice(LEGEND), lo=0.0, major=25.0, minor_div=5,
                         n_int=4, r=1.0, t=t, minor_ticks=False, series=rng.sample(NAMES, n),
                         values=[shares], start_angle=round(rng.uniform(0, 360), 2), q=q,
                         para=para, **core.FIXED_NUISANCE)

    def _margins(self, s, shares, slack=0.0):
        c, kind = s.q["compare"], s.q["extremum"]["kind"]
        d = dict(compare=abs(shares[c["a"]] - shares[c["b"]]) >= 3 * s.t * 0.999 - slack,
                 extremum=runner_up_gap(shares, kind) >= 3 * s.t * 0.999 - slack,
                 min_slice=min(shares) >= PIE_MIN * 0.999 - slack)
        return all(d.values()), d

    def domain_checks(self, s: ChartSpec, r: Render) -> list[CheckResult]:
        checks, meas = core.pie_checks(s, r)
        spec_ok, spec_d = self._margins(s, s.values[0])
        if meas["shares"] is None:
            meas_ok, meas_d = False, {"error": "slice boundary not found"}
        else:
            meas_ok, meas_d = self._margins(s, meas["shares"], s.t)
        checks.append(CheckResult("decidability_margins", spec_ok and meas_ok,
                                  {"spec": spec_d, "measured": meas_d}))
        return checks
