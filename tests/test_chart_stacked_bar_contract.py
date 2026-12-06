"""Contract test for chart_stacked_bar, modelled on tests/test_chart_bar_contract.py and
tests/test_gauge_contract.py. Design: runs/20261206-103925 (second wave, src/vtf/generators/linchart/wave2.py)."""
import collections
import hashlib

import pytest

from vtf.generators.linchart import core
from vtf.generators.linchart.palette import THEMES
from vtf.generators.linchart.wave2 import ChartStackedBarGenerator, seg_min
from vtf.harness.score import score

GEN = ChartStackedBarGenerator()


def _hash(img):
    return hashlib.sha256(img.tobytes()).hexdigest()


def _checks(s, r):
    return {c.name: c for c in GEN.domain_checks(s, r)}


def _failed(s, r):
    return [c.name for c in GEN.domain_checks(s, r) if not c.passed]


@pytest.mark.parametrize("level", [0, 1, 2])
def test_determinism(level):
    a, b = GEN.sample_spec(7, level), GEN.sample_spec(7, level)
    assert a == b
    assert _hash(GEN.render(a).image) == _hash(GEN.render(b).image)
    assert [f.program(a) for f in GEN.families()] == [f.program(b) for f in GEN.families()]


@pytest.mark.parametrize("level", [0, 1, 2])
def test_domain_checks_pass_rate(level):
    fails = collections.Counter()
    for i in range(200):
        s = GEN.sample_spec(i, level)
        fails.update(_failed(s, GEN.render(s)))
        if i % 2:
            sw = GEN.with_nuisance(s, 1 + i % 3)
            fails.update("sweep:" + f for f in _failed(sw, GEN.render(sw)))
    assert sum(fails.values()) / 300 <= 0.01, dict(fails)


def test_has_families_and_checks():
    s = GEN.sample_spec(0, 0)
    assert GEN.families() and GEN.domain_checks(s, GEN.render(s))


def test_nuisance_does_not_change_answers():
    for i in range(6):
        s = GEN.sample_spec(i, 2)
        for k in (1, 2, 3):
            n = GEN.with_nuisance(s, k)
            for fam in GEN.families():
                assert fam.program(s) == fam.program(n)
                assert fam.template(s) == fam.template(n)
                assert fam.tolerance(s) == fam.tolerance(n)
            assert not _failed(n, GEN.render(n)), (i, k)


def test_check_catches_different_scene():
    s = GEN.sample_spec(11, 1)
    assert "mark_geometry" in _failed(s, GEN.render(GEN.sample_spec(12, 1)))


@pytest.mark.parametrize("which", ["bottom", "top"])
def test_check_catches_boundary_shifted_by_075t(which):
    for seed in (21, 22, 23):
        s = GEN.sample_spec(seed, 1)
        k = 0 if which == "bottom" else len(s.series) - 1
        bad = GEN.render(s, perturb={"segment_shift": (k, 1, 0.75 * s.t)})
        assert not _checks(s, bad)["mark_geometry"].passed


def test_per_gate_negatives():
    s = GEN.sample_spec(23, 1)
    assert not _failed(s, GEN.render(s))
    assert not _checks(s, GEN.render(s, perturb={"tick_shift_px": 0.5}))["tick_positions"].passed
    assert not _checks(s, GEN.render(s, perturb={"swap_tick_labels": True}))["tick_labels"].passed
    assert not _checks(s, GEN.render(s, perturb={"swap_legend": True}))["legend_consistency"].passed
    x0, y0, x1, y1 = core.plot_box(s.canvas)
    caught = 0
    for colour in (THEMES[s.theme]["text"], core.colors(s)[0]):
        for xy in [((x0 + x1) / 2, y0 + 25), (x0 + 40, y0 + 40), (x1 - 40, y0 + 40)]:
            if core.mark_mask(s)[int(xy[1]), int(xy[0])]:
                continue
            r = GEN.render(s, perturb={"plant_labels": [(xy[0], xy[1], "42.5", colour)]})
            assert not _checks(s, r)["no_value_labels"].passed
            caught += 1
            break
    assert caught == 2


def test_legend_order_matches_stack_order():
    for i in range(40):
        s = GEN.sample_spec(i, 1)
        sw = core.legend_swatches(s)
        if s.orientation == "vertical":   # right legend: top swatch = top segment
            assert s.legend_position == "right_outside"
            assert all(sw[k][1] > sw[k + 1][1] for k in range(len(sw) - 1))
        else:                             # top legend: left to right = stack order
            assert s.legend_position == "top_outside"
            assert all(sw[k][0] < sw[k + 1][0] for k in range(len(sw) - 1))


def test_segments_are_large_enough():
    for level in (0, 1, 2):
        for i in range(40):
            s = GEN.sample_spec(i, level)
            worst = s.model_copy(update={"canvas": (880, 660)})
            smin = min(v for row in s.values for v in row)
            assert smin >= seg_min(s.model_dump(), s.orientation) - 1e-9
            assert smin * core.px_per_unit(worst) >= 10 - 1e-6 and smin >= 4 * s.t - 1e-9
            assert max(core.cum(s, len(s.series) - 1, j) for j in range(len(s.categories))) <= s.hi + 1e-9


@pytest.mark.parametrize("level", [0, 1, 2])
def test_answer_balance(level):
    specs = [GEN.sample_spec(i, level) for i in range(160)]
    fams = {f.name: f for f in GEN.families()}
    assert sum(fams["compare_pair"].program(s) == "yes" for s in specs) == 80
    assert sum(s.q["extremum"]["kind"] == "max" for s in specs) == 80
    assert sum(s.q["segment"]["series"] > 0 for s in specs) == 80   # non-bottom segment in half
    pos = [s.categories.index(fams["extremum"].program(s)) / len(s.categories) for s in specs]
    thirds = collections.Counter(min(int(p * 3), 2) for p in pos)
    assert min(thirds.values()) >= 160 * 0.18, thirds


def test_level1_reads_mostly_off_major():
    fam = next(f for f in GEN.families() if f.name == "read_value")
    on = 0
    for i in range(200):
        s = GEN.sample_spec(i, 1)
        q = (fam.program(s)[0] - s.lo) / s.major
        on += abs(q - round(q)) < 1e-6
    assert on / 200 <= 0.4


def test_templates_name_the_scope():
    s = GEN.sample_spec(3, 1)
    texts = {f.name: f.template(s) for f in GEN.families()}
    assert "total" in texts["read_value"].lower()
    assert "segment" in texts["read_segment"].lower()
    assert "total" in texts["compare_pair"].lower() or "whole" in texts["compare_pair"].lower()
    assert "total" in texts["extremum"].lower() and "total" in texts["arithmetic"].lower()


def test_paraphrases_share_one_program():
    s = GEN.sample_spec(5, 2)
    for fam in GEN.families():
        for p in range(4):
            t = s.model_copy(update={"para": {k: p for k in s.para}})
            assert fam.program(t) == fam.program(s) and fam.tolerance(t) == fam.tolerance(s)
            assert "Answer:" in fam.template(t)


def test_scorer_on_answers():
    s = GEN.sample_spec(4, 1)
    fam = next(f for f in GEN.families() if f.name == "read_segment")
    v, u = fam.program(s)
    task = {"answer_type": "number_unit", "answer": [v, u], "tolerance": fam.tolerance(s)}
    assert fam.tolerance(s) == 2 * s.t
    assert score(task, f"Answer: {v + 1.8 * s.t:.6f} {u}")["correct"]
    assert not score(task, f"Answer: {v + 2.3 * s.t:.6f} {u}")["correct"]
