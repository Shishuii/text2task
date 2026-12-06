"""Contract tests for the log-axis bar chart generator, modelled on tests/test_gauge_contract.py."""
import collections
import hashlib
import math

import pytest

from vtf.generators.logbar.generator import LogBarGenerator
from vtf.harness.score import score

GEN = LogBarGenerator()
FAMS = {f.name: f for f in GEN.families()}
NUISANCE_OFF = dict(label_style="plain", grid_style="solid", bar_color=(52, 101, 164),
                    font_scale=1.0, rotation_deg=0.0, blur=0.0, jpeg_quality=95)


def _hash(img):
    return hashlib.sha256(img.tobytes()).hexdigest()


@pytest.mark.parametrize("level", [0, 1, 2])
def test_determinism(level):
    a, b = GEN.sample_spec(7, level), GEN.sample_spec(7, level)
    assert a == b
    assert _hash(GEN.render(a).image) == _hash(GEN.render(b).image)


@pytest.mark.parametrize("level", [0, 1, 2])
def test_domain_checks_pass_rate(level):
    results = [all(c.passed for c in GEN.domain_checks(s, GEN.render(s)))
               for s in (GEN.sample_spec(i, level) for i in range(200))]
    assert sum(results) / len(results) >= 0.99


def test_nuisance_does_not_change_answers():
    for i in range(20):
        s = GEN.sample_spec(i, 2)
        clean = s.model_copy(update=NUISANCE_OFF)
        for fam in GEN.families():
            assert fam.program(s) == fam.program(clean)
            assert fam.template(s) == fam.template(clean)
            assert fam.tolerance(s) == fam.tolerance(clean)
        assert all(c.passed for c in GEN.domain_checks(clean, GEN.render(clean)))


def test_check_catches_wrong_bar():
    s = GEN.sample_spec(11, 1)
    values = list(s.values)
    values[0] = values[0] * 10 ** 0.1  # 0.1 dex, about 9x the level-1 tolerance
    bad = GEN.render(s.model_copy(update={"values": values}))
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}  # the spec claims the original value
    assert not checks["bars_recovered"].passed


def test_check_catches_wrong_axis():
    s = GEN.sample_spec(12, 2)
    shifted = GEN.render(s.model_copy(update={"dec_lo": s.dec_lo - 1}))  # axis relabelled
    checks = {c.name: c for c in GEN.domain_checks(s, shifted)}
    assert not checks["bars_recovered"].passed


@pytest.mark.parametrize("level", [0, 1, 2])
def test_largest_position_is_not_biased(level):
    pos = collections.Counter()
    for i in range(400):
        s = GEN.sample_spec(i, level)
        pos[s.names.index(FAMS["largest"].program(s))] += 1
    assert max(pos.values()) / 400 <= 0.45  # expected about 1/n_bars (0.1 to 0.33)


@pytest.mark.parametrize("level", [0, 1, 2])
def test_count_answers_are_spread(level):
    counts = collections.Counter(FAMS["count_above"].program(GEN.sample_spec(i, level))[0]
                                 for i in range(400))
    assert len(counts) >= 3 and max(counts.values()) / 400 <= 0.5


@pytest.mark.parametrize("level", [1, 2])
def test_magnitude_gap_answers_are_spread(level):
    gaps = collections.Counter(FAMS["order_of_magnitude_gap"].program(GEN.sample_spec(i, level))[0]
                               for i in range(400))
    assert len(gaps) >= 2 and max(gaps.values()) / 400 <= 0.75


def test_reading_tolerance_is_in_log_space():
    for level, step in [(0, math.log10(2)), (1, math.log10(10 / 9)), (2, math.log10(10 / 9))]:
        s = GEN.sample_spec(3, level)
        assert math.isclose(s.tol_dex, step / 4)
        v = s.values[s.read_target]
        assert math.isclose(FAMS["read_bar"].tolerance(s), v * (10 ** s.tol_dex - 1))


def test_answers_are_consistent_with_values():
    for i in range(100):
        s = GEN.sample_spec(i, 2)
        a, b = s.gap_pair
        gap = math.log10(s.values[a] / s.values[b])
        assert FAMS["order_of_magnitude_gap"].program(s)[0] == round(gap) >= 1
        a, b = s.ratio_pair
        assert s.values[a] > s.values[b]
        assert FAMS["count_above"].program(s)[0] == sum(v > s.threshold for v in s.values)


def test_scorer_on_log_bar_answers():
    s = GEN.sample_spec(4, 1)
    task = {"answer_type": "number_unit", "answer": list(FAMS["read_bar"].program(s)),
            "tolerance": FAMS["read_bar"].tolerance(s)}
    v = s.values[s.read_target]
    assert score(task, f"Answer: {v * 1.02:.6g} {s.unit}")["correct"]       # +0.009 dex
    assert not score(task, f"Answer: {v * 1.06:.6g} {s.unit}")["correct"]   # +0.025 dex
    assert score({"answer_type": "label", "answer": "Cobalt"}, "Answer: bar Cobalt")["correct"]
    assert score({"answer_type": "label", "answer": "Cobalt"}, "Answer: 'Cobalt'")["correct"]
    assert score({"answer_type": "number_unit", "answer": [12000.0, ""], "tolerance": 300},
                 "Answer: 12,100")["correct"]
