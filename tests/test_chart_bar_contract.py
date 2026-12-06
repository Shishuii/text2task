"""Contract tests for the linear-axis chart generators (chart_bar, chart_line, chart_scatter),
modelled on tests/test_gauge_contract.py. Design: runs/20261206-103925/design.json."""
import collections
import hashlib

import pytest

from vtf.generators.linchart import core
from vtf.generators.linchart.generators import (ChartBarGenerator, ChartLineGenerator,
                                                ChartScatterGenerator)
from vtf.generators.linchart.palette import PALETTES, THEMES, ciede2000, ciede2000_lab, verified
from vtf.harness.score import score

GENS = [ChartBarGenerator(), ChartLineGenerator(), ChartScatterGenerator()]
IDS = [g.name for g in GENS]


def _hash(img):
    return hashlib.sha256(img.tobytes()).hexdigest()


def _checks(gen, s, r):
    return {c.name: c for c in gen.domain_checks(s, r)}


def _failed(gen, s, r):
    return [c.name for c in gen.domain_checks(s, r) if not c.passed]


@pytest.mark.parametrize("gen", GENS, ids=IDS)
@pytest.mark.parametrize("level", [0, 1, 2])
def test_determinism(gen, level):
    a, b = gen.sample_spec(7, level), gen.sample_spec(7, level)
    assert a == b
    assert _hash(gen.render(a).image) == _hash(gen.render(b).image)
    assert [f.program(a) for f in gen.families()] == [f.program(b) for f in gen.families()]


@pytest.mark.parametrize("gen", GENS, ids=IDS)
@pytest.mark.parametrize("level", [0, 1, 2])
def test_domain_checks_pass_rate(gen, level):
    fails = collections.Counter()
    for i in range(200):
        s = gen.sample_spec(i, level)
        fails.update(_failed(gen, s, gen.render(s)))
        if i % 2:  # half the scenes also under a swept nuisance draw
            sw = gen.with_nuisance(s, 1 + i % 3)
            fails.update("sweep:" + f for f in _failed(gen, sw, gen.render(sw)))
    n_bad = sum(fails.values())
    assert n_bad / 300 <= 0.01, dict(fails)


@pytest.mark.parametrize("gen", GENS, ids=IDS)
def test_has_families_and_checks(gen):
    s = gen.sample_spec(0, 0)
    assert gen.families() and gen.domain_checks(s, gen.render(s))


@pytest.mark.parametrize("gen", GENS, ids=IDS)
def test_nuisance_does_not_change_answers(gen):
    for i in range(6):
        s = gen.sample_spec(i, 2)
        for k in (1, 2, 3):
            n = gen.with_nuisance(s, k)
            for fam in gen.families():
                assert fam.program(s) == fam.program(n)
                assert fam.template(s) == fam.template(n)
                assert fam.tolerance(s) == fam.tolerance(n)
            assert not _failed(gen, n, gen.render(n)), (i, k)


@pytest.mark.parametrize("gen", GENS, ids=IDS)
def test_check_catches_different_scene(gen):
    s = gen.sample_spec(11, 1)
    other = gen.render(gen.sample_spec(12, 1))
    assert "mark_geometry" in _failed(gen, s, other)


def test_check_catches_bar_shifted_by_075t():
    gen = GENS[0]
    s = gen.sample_spec(21, 1)
    vals = list(s.values[0])
    vals[0] += 0.75 * s.t if vals[0] + s.t <= s.hi else -0.75 * s.t
    bad = gen.render(s.model_copy(update={"values": [vals]}))
    assert not _checks(gen, s, bad)["mark_geometry"].passed


@pytest.mark.parametrize("gen", GENS[1:], ids=IDS[1:])
def test_check_catches_marker_shifted_by_075t(gen):
    s = gen.sample_spec(22, 1)
    dy = 0.75 * s.t * core.px_per_unit(s)
    bad = gen.render(s, perturb={"mark_shift": (0, dy)})
    assert not _checks(gen, s, bad)["mark_geometry"].passed


@pytest.mark.parametrize("gen", GENS, ids=IDS)
def test_per_gate_negatives(gen):
    s = gen.sample_spec(23, 1)
    assert not _failed(gen, s, gen.render(s))
    c = _checks(gen, s, gen.render(s, perturb={"tick_shift_px": 0.5}))
    assert not c["tick_positions"].passed
    c = _checks(gen, s, gen.render(s, perturb={"swap_tick_labels": True}))
    assert not c["tick_labels"].passed
    # a value label planted in the plot, in the text colour and in a series colour
    x0, y0, x1, y1 = core.plot_box(s.canvas)
    for colour in (THEMES[s.theme]["text"], core.colors(s)[0]):
        for xy in [((x0 + x1) / 2, y0 + 25), (x0 + 40, (y0 + y1) / 2), (x1 - 40, y1 - 30)]:
            r = gen.render(s, perturb={"plant_labels": [(xy[0], xy[1], "42.5", colour)]})
            if not core.mark_mask(s)[int(xy[1]), int(xy[0])]:
                assert not _checks(gen, s, r)["no_value_labels"].passed
                break


def test_dark_theme_value_label_is_caught():
    gen = GENS[0]
    s = gen.with_nuisance(gen.sample_spec(24, 1), 1).model_copy(update={"theme": "dark"})
    assert not _failed(gen, s, gen.render(s))
    x0, y0, x1, _ = core.plot_box(s.canvas)
    r = gen.render(s, perturb={"plant_labels": [((x0 + x1) / 2, y0 + 20, "17", (230, 230, 230))]})
    assert not _checks(gen, s, r)["no_value_labels"].passed or core.mark_mask(s)[int(y0 + 20),
                                                                                int((x0 + x1) / 2)]


@pytest.mark.parametrize("gen", GENS[1:], ids=IDS[1:])
def test_swapped_legend_colours_fail(gen):
    for i in range(40):
        s = gen.sample_spec(i, 1)
        if len(s.series) > 1:
            break
    c = _checks(gen, s, gen.render(s, perturb={"swap_legend": True}))
    assert not c["legend_consistency"].passed


def test_second_ring_fails():
    gen = GENS[2]
    s = gen.sample_spec(25, 1)
    other = (s.ring + 1) % len(s.pts)
    c = _checks(gen, s, gen.render(s, perturb={"extra_rings": [other]}))
    assert not c["target_visibility"].passed


# ---- answer balance (by construction, asserted exactly where the design says so) ----------------

@pytest.mark.parametrize("gen", GENS, ids=IDS)
@pytest.mark.parametrize("level", [0, 1, 2])
def test_answer_balance(gen, level):
    specs = [gen.sample_spec(i, level) for i in range(160)]
    fams = {f.name: f for f in gen.families()}
    for name in ("compare_pair", "trend"):
        if name in fams:
            assert sum(fams[name].program(s) == "yes" for s in specs) == 80, name
    assert sum(s.q["extremum"]["kind"] == "max" for s in specs) == 80
    if gen.kind != "scatter":
        pos = collections.Counter(s.categories.index(fams["extremum"].program(s)) / len(s.categories)
                                  for s in specs)
        thirds = collections.Counter(min(int(p * 3), 2) for p in pos.elements())
        assert min(thirds.values()) >= 160 * 0.18, thirds
    else:
        grp = collections.Counter(s.series.index(fams["extremum"].program(s)) for s in specs)
        assert max(grp.values()) / 160 <= 0.65
    if "count_above" in fams:
        counts = collections.Counter(fams["count_above"].program(s)[0] for s in specs)
        assert len(counts) >= 3 and max(counts.values()) / 160 <= 0.4


@pytest.mark.parametrize("gen", GENS, ids=IDS)
def test_level1_reads_mostly_off_major(gen):
    fam = next(f for f in gen.families() if f.name == "read_value")
    specs = [gen.sample_spec(i, 1) for i in range(200)]
    on = 0
    for s in specs:
        v = fam.program(s)[0]
        q = (v - s.lo) / s.major
        on += abs(q - round(q)) < 1e-6
    assert on / 200 <= 0.4


@pytest.mark.parametrize("gen", GENS, ids=IDS)
def test_paraphrases_share_one_program(gen):
    s = gen.sample_spec(5, 2)
    for fam in gen.families():
        texts = set()
        for p in range(4):
            t = s.model_copy(update={"para": {k: p for k in s.para}})
            texts.add(fam.template(t))
            assert fam.program(t) == fam.program(s) and fam.tolerance(t) == fam.tolerance(s)
        assert all("Answer:" in x for x in texts)


@pytest.mark.parametrize("gen", GENS, ids=IDS)
def test_tolerances_follow_the_design(gen):
    for level in (0, 1, 2):
        s = gen.sample_spec(9, level)
        r = s.major / 2 if level == 0 else s.major / s.minor_div
        assert abs(s.r - r) < 1e-9
        assert abs(s.t - (0.25 if level < 2 else 0.5) * r) < 1e-9
        ppu = core.px_per_unit(gen.with_nuisance(s, 1))
        assert s.r * ppu >= 10 - 1e-9 and s.t * ppu >= 2.5 - 1e-9


def test_no_digits_in_titles_and_labels_are_safe():
    for gen in GENS:
        for i in range(30):
            s = gen.sample_spec(i, 2)
            title = core._title(s)
            assert not any(ch.isdigit() for ch in title + s.quantity + s.x_title)
            for name in s.series:
                assert not name.lower().startswith(("bar ", "tag ", "gauge "))


def test_ciede2000_reference_pairs():
    # Sharma, Wu and Dalal (2005) test data, pairs 1 and 7
    assert abs(ciede2000_lab((50, 2.6772, -79.7751), (50, 0, -82.7485)) - 2.0425) < 1e-3
    assert abs(ciede2000_lab((50, 0, 0), (50, -1, 2)) - 2.3669) < 1e-3
    assert ciede2000((0, 0, 0), (0, 0, 0)) == 0


def test_verified_palettes_have_enough_colours():
    for theme in THEMES:
        assert max(len(verified(p, theme)) for p in PALETTES) >= 4, theme
        for p in PALETTES:
            cols = verified(p, theme)
            for i, a in enumerate(cols):
                assert ciede2000(a, THEMES[theme]["plot_bg"]) >= 25
                assert all(ciede2000(a, b) >= 25 for b in cols[i + 1:])


def test_scorer_on_chart_answers():
    gen = GENS[0]
    s = gen.sample_spec(4, 1)
    fam = next(f for f in gen.families() if f.name == "read_value")
    v, u = fam.program(s)
    task = {"answer_type": "number_unit", "answer": [v, u], "tolerance": fam.tolerance(s)}
    assert score(task, f"Answer: {v + 0.9 * s.t:.6f} {u}")["correct"]
    assert not score(task, f"Answer: {v + 1.2 * s.t:.6f} {u}")["correct"]
    lab = next(f for f in gen.families() if f.name == "extremum").program(s)
    assert score({"answer_type": "label", "answer": lab}, f"Answer: {lab}")["correct"]
