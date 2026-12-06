"""Contract test for chart_grouped_bar, modelled on tests/test_chart_bar_contract.py and
tests/test_gauge_contract.py. Design: runs/20261206-103925 (second wave, src/vtf/generators/linchart/wave2.py)."""
import collections
import hashlib

import pytest

from vtf.generators.linchart import core
from vtf.generators.linchart.palette import THEMES
from vtf.generators.linchart.wave2 import ChartGroupedBarGenerator
from vtf.harness.score import score

GEN = ChartGroupedBarGenerator()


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


def test_check_catches_bar_shifted_by_075t():
    for seed in (21, 22, 23):
        s = GEN.sample_spec(seed, 1)
        vals = [list(r) for r in s.values]
        k = len(vals) - 1                     # the last series, middle category
        j = len(vals[0]) // 2
        vals[k][j] += 0.75 * s.t if vals[k][j] + s.t <= s.hi else -0.75 * s.t
        bad = GEN.render(s.model_copy(update={"values": vals}))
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
        for xy in [((x0 + x1) / 2, y0 + 25), (x0 + 40, (y0 + y1) / 2), (x1 - 40, y0 + 40)]:
            if core.mark_mask(s)[int(xy[1]), int(xy[0])]:
                continue
            r = GEN.render(s, perturb={"plant_labels": [(xy[0], xy[1], "42.5", colour)]})
            assert not _checks(s, r)["no_value_labels"].passed
            caught += 1
            break
    assert caught == 2


def test_legend_text_catches_wrong_name():
    s = GEN.sample_spec(24, 1)
    names = list(s.series)
    names[0] = "Oak" if names[0] != "Oak" else "Elm"
    bad = GEN.render(s.model_copy(update={"series": names}))
    assert not _checks(s, bad)["legend_text"].passed


@pytest.mark.parametrize("level", [0, 1, 2])
def test_answer_balance(level):
    specs = [GEN.sample_spec(i, level) for i in range(160)]
    fams = {f.name: f for f in GEN.families()}
    assert sum(fams["compare_pair"].program(s) == "yes" for s in specs) == 80
    assert sum(s.q["extremum"]["kind"] == "max" for s in specs) == 80
    assert sum(s.q["extremum"]["scope"] == "category" for s in specs) == 80
    assert sum(s.q["compare"]["scope"] == "series" for s in specs) == 80
    cat = collections.Counter(s.series.index(fams["extremum"].program(s)) for s in specs
                              if s.q["extremum"]["scope"] == "category")
    assert max(cat.values()) / 80 <= 0.65, cat
    pos = [s.categories.index(fams["extremum"].program(s)) / len(s.categories) for s in specs
           if s.q["extremum"]["scope"] == "series"]
    thirds = collections.Counter(min(int(p * 3), 2) for p in pos)
    assert min(thirds.values()) >= 80 * 0.18, thirds


def test_level1_reads_mostly_off_major():
    fam = next(f for f in GEN.families() if f.name == "read_value")
    on = 0
    for i in range(200):
        s = GEN.sample_spec(i, 1)
        q = (fam.program(s)[0] - s.lo) / s.major
        on += abs(q - round(q)) < 1e-6
    assert on / 200 <= 0.4


def test_paraphrases_share_one_program():
    s = GEN.sample_spec(5, 2)
    for fam in GEN.families():
        for p in range(4):
            t = s.model_copy(update={"para": {k: p for k in s.para}})
            assert fam.program(t) == fam.program(s) and fam.tolerance(t) == fam.tolerance(s)
            assert "Answer:" in fam.template(t)


def test_tolerances_and_bar_width():
    for level in (0, 1, 2):
        for i in range(20):
            s = GEN.sample_spec(i, level)
            assert abs(s.t - (0.25 if level < 2 else 0.5) * s.r) < 1e-9
            worst = s.model_copy(update={"canvas": (880, 660), "mark_weight": "thin"})
            assert 2 * core.sub_half(worst) >= 6.0
            assert s.r * core.px_per_unit(worst) >= 10 - 1e-9


def test_scorer_on_answers():
    s = GEN.sample_spec(4, 1)
    fam = next(f for f in GEN.families() if f.name == "read_value")
    v, u = fam.program(s)
    task = {"answer_type": "number_unit", "answer": [v, u], "tolerance": fam.tolerance(s)}
    assert score(task, f"Answer: {v + 0.9 * s.t:.6f} {u}")["correct"]
    assert not score(task, f"Answer: {v + 1.2 * s.t:.6f} {u}")["correct"]
