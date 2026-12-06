"""Contract test for chart_pie, modelled on tests/test_chart_bar_contract.py and
tests/test_gauge_contract.py. Design: runs/20261206-103925 (second wave, src/vtf/generators/linchart/wave2.py)."""
import collections
import hashlib

import pytest

from vtf.generators.linchart import core
from vtf.generators.linchart.palette import THEMES, ciede2000, verified_pie
from vtf.generators.linchart.wave2 import PIE_MIN, ChartPieGenerator
from vtf.harness.score import score

GEN = ChartPieGenerator()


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
    assert "pie_geometry" in _failed(s, GEN.render(GEN.sample_spec(12, 1)))


def test_rotated_pie_fails():
    for seed in (21, 22, 23):
        s = GEN.sample_spec(seed, 1)
        assert not _checks(s, GEN.render(s, perturb={"pie_rotate_pp": 3.0}))["pie_geometry"].passed


def test_slice_off_by_075t_fails():
    for seed in (21, 22, 23):
        s = GEN.sample_spec(seed, 1)
        v = list(s.values[0])
        v[0] += 0.75 * s.t
        v[1] -= 0.75 * s.t
        bad = GEN.render(s.model_copy(update={"values": [v]}))
        assert not _checks(s, bad)["pie_geometry"].passed


def test_per_gate_negatives():
    s = GEN.sample_spec(23, 1)
    assert not _failed(s, GEN.render(s))
    assert not _checks(s, GEN.render(s, perturb={"swap_legend": True}))["legend_consistency"].passed
    cx, cy, R = core.pie_geom(s)
    x0, y0, _, _ = core.plot_box(s.canvas)
    for xy, colour in [((cx + 0.5 * R, cy), THEMES[s.theme]["text"]),
                       ((cx, cy - 0.5 * R), (255, 255, 255)),
                       ((x0 + 30, y0 + 20), core.colors(s)[0])]:
        r = GEN.render(s, perturb={"plant_labels": [(xy[0], xy[1], "42%", colour)]})
        assert not _checks(s, r)["no_value_labels"].passed, (xy, colour)


def test_dark_theme_label_is_caught():
    s = GEN.with_nuisance(GEN.sample_spec(24, 1), 1).model_copy(update={"theme": "dark",
                                                                        "palette": "tab10"})
    assert not _failed(s, GEN.render(s))
    cx, cy, R = core.pie_geom(s)
    r = GEN.render(s, perturb={"plant_labels": [(cx - 0.4 * R, cy + 0.3 * R, "17%", (230, 230, 230))]})
    assert not _checks(s, r)["no_value_labels"].passed


def test_legend_text_catches_wrong_name():
    s = GEN.sample_spec(25, 1)
    names = list(s.series)
    names[1] = "Oak" if names[1] != "Oak" else "Elm"
    assert not _checks(s, GEN.render(s.model_copy(update={"series": names})))["legend_text"].passed


def test_pie_palettes_are_distinct():
    for theme in THEMES:
        for p in ("tab10", "okabe_ito", "dark2"):
            cols = verified_pie(p, theme)
            for i, a in enumerate(cols):
                assert ciede2000(a, THEMES[theme]["bg"]) >= 25
                assert all(ciede2000(a, b) >= 25 for b in cols[i + 1:])
    for i in range(30):   # every sweep draw has enough colours for its slices
        s = GEN.sample_spec(i, 2)
        for k in (1, 2, 3):
            n = GEN.with_nuisance(s, k)
            assert len(core.colors(n)) == len(n.series)


@pytest.mark.parametrize("level", [0, 1, 2])
def test_answer_balance(level):
    specs = [GEN.sample_spec(i, level) for i in range(160)]
    fams = {f.name: f for f in GEN.families()}
    assert sum(fams["compare_pair"].program(s) == "yes" for s in specs) == 80
    assert sum(s.q["extremum"]["kind"] == "max" for s in specs) == 80
    pos = collections.Counter(s.series.index(fams["extremum"].program(s)) / len(s.series)
                              for s in specs)
    thirds = collections.Counter(min(int(p * 3), 2) for p in pos.elements())
    assert min(thirds.values()) >= 160 * 0.18, thirds
    shares = [v for s in specs for v in s.values[0]]
    assert sum(v % 5 == 0 for v in shares) / len(shares) <= 0.3     # review issue 20
    assert min(shares) >= PIE_MIN and all(abs(sum(s.values[0]) - 100) < 1e-9 for s in specs)
    asked = collections.Counter(fams["pie_share"].program(s)[0] for s in specs)
    assert max(asked.values()) / 160 <= 0.1                          # no dominant answer


def test_paraphrases_share_one_program():
    s = GEN.sample_spec(5, 2)
    for fam in GEN.families():
        for p in range(4):
            t = s.model_copy(update={"para": {k: p for k in s.para}})
            assert fam.program(t) == fam.program(s) and fam.tolerance(t) == fam.tolerance(s)
            assert "Answer:" in fam.template(t)


def test_tolerance_and_percent_unit():
    for level, t in ((0, 2.0), (1, 1.5), (2, 1.5)):
        s = GEN.sample_spec(3, level)
        fam = next(f for f in GEN.families() if f.name == "pie_share")
        v, u = fam.program(s)
        assert u == "%" and fam.tolerance(s) == t and "%" in fam.template(s)
        task = {"answer_type": "number_unit", "answer": [v, u], "tolerance": t}
        assert score(task, f"Answer: {v + 0.9 * t:g}%")["correct"]
        assert not score(task, f"Answer: {v + 1.2 * t:g}%")["correct"]
        assert not score(task, f"Answer: {v:g} percent")["correct"]
