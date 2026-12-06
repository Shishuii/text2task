"""Contract tests for med_dosing, modelled on tests/test_gauge_contract.py and the design's
contract_test section (runs/20261206-204320/design.json)."""
import collections
import hashlib
import math

import pytest

from vtf.generators.med_dosing.generator import (INSTRUMENTS, NUISANCE_OFF, MedDosingGenerator,
                                                 resample_nuisance)
from vtf.harness.score import score

GEN = MedDosingGenerator()
FAMS = {f.name: f for f in GEN.families()}
N_PASS = 100


def _hash(img):
    return hashlib.sha256(img.tobytes()).hexdigest()


def _checks(s, r=None):
    return {c.name: c for c in GEN.domain_checks(s, r or GEN.render(s))}


def _answers(s):
    return [(f.template(s), f.program(s), f.tolerance(s)) for f in GEN.families()]


@pytest.mark.parametrize("inst", INSTRUMENTS)
@pytest.mark.parametrize("level", [0, 1, 2])
def test_determinism(inst, level):
    a, b = GEN.sample_spec(7, level, inst), GEN.sample_spec(7, level, inst)
    assert a == b
    assert _hash(GEN.render(a).image) == _hash(GEN.render(b).image)
    assert _answers(a) == _answers(b)


@pytest.mark.parametrize("inst", INSTRUMENTS)
@pytest.mark.parametrize("level", [0, 1, 2])
def test_domain_checks_pass_rate(inst, level):
    fails = collections.Counter()
    examples = {}
    ok = 0
    for i in range(N_PASS):
        s = GEN.sample_spec(i, level, inst)
        cs = GEN.domain_checks(s, GEN.render(s))
        bad = [c for c in cs if not c.passed]
        ok += not bad
        for c in bad:
            fails[c.name] += 1
            examples.setdefault(c.name, (i, c.detail))
    assert ok / N_PASS >= 0.99, (dict(fails), examples)


def test_sampler_mixes_instruments():
    c = collections.Counter(GEN.sample_spec(i, 1).instrument for i in range(300))
    assert set(c) == set(INSTRUMENTS) and min(c.values()) >= 70


@pytest.mark.parametrize("inst", INSTRUMENTS)
def test_nuisance_does_not_change_answers_or_evidence(inst):
    for i in range(12):
        s = GEN.sample_spec(i, 2, inst)
        clean = s.model_copy(update=NUISANCE_OFF)
        other = resample_nuisance(s, 1000 + i)
        assert _answers(s) == _answers(clean) == _answers(other)
        cs = _checks(clean)
        assert all(c.passed for c in cs.values()), {k: c.detail for k, c in cs.items() if not c.passed}
        g = [_checks(x)["reading_edge_recovered"].detail["found_ml"] for x in (s, other, clean)]
        spread = (max(g) - min(g)) / s.minor_ml
        assert spread < 0.1, (i, g, s.minor_ml)


def test_negative_stopper_one_minor_off():
    for i in range(5):
        s = GEN.sample_spec(i, 1, "oral_syringe")
        bad = GEN.render(s.model_copy(update={"volume_ml": s.volume_ml + s.minor_ml}))
        assert not _checks(s, bad)["reading_edge_recovered"].passed


def test_negative_cup_even_spacing():
    for i in range(5):
        s = GEN.sample_spec(i, 1, "dosing_cup")
        bad = GEN.render(s.model_copy(update={"tick_mode": "even"}))
        assert not _checks(s, bad)["tick_positions"].passed


def test_negative_occluder_over_reading_edge():
    for inst in INSTRUMENTS:
        s = GEN.sample_spec(3, 1, inst)
        bad = s.model_copy(update={"finger_y": s.y_of(s.volume_ml)})
        assert not _checks(bad)["occluder_clear"].passed


def test_negative_blur_erases_ticks():
    for inst in INSTRUMENTS:
        s = GEN.sample_spec(4, 1, inst).model_copy(update={"blur": 4.0})
        assert not _checks(s)["tick_contrast_after_degrade"].passed


def test_negative_meniscus_flat():
    """G3: a cup drawn without the wall rise must fail wrong_edge_present."""
    s = GEN.sample_spec(5, 1, "dosing_cup")
    assert s.wrong_offset_minor() >= 0.5
    bad = GEN.render(s.model_copy(update={"rise_mm": 0.0}))
    assert not _checks(s, bad)["wrong_edge_present"].passed


@pytest.mark.parametrize("level", [0, 1, 2])
def test_answer_balance(level):
    specs = [GEN.sample_spec(i, level) for i in range(600)]
    yes = sum(FAMS["at_or_above_target"].program(s) == "yes" for s in specs) / len(specs)
    assert 0.4 <= yes <= 0.6
    letters = collections.Counter(FAMS["nearest_labelled_dose"].program(s) for s in specs)
    exp = len(specs) / 4
    chi2 = sum((letters[L] - exp) ** 2 / exp for L in "ABCD")
    assert chi2 < 11.34, letters                       # p > 0.01 at 3 degrees of freedom
    on_major = sum(abs(s.volume_ml / s.major_ml - round(s.volume_ml / s.major_ml)) < 1e-6
                   for s in specs) / len(specs)
    assert on_major < 0.4
    for inst in INSTRUMENTS:
        minors = collections.Counter(s.minor_ml for s in specs if s.instrument == inst)
        assert max(minors.values()) / sum(minors.values()) <= 0.5 + 0.06, (inst, minors)


def test_sampler_margins():
    for level in (0, 1, 2):
        for i in range(200):
            s = GEN.sample_spec(i, level)
            mn = s.minor_ml
            assert 0.1 * s.capacity - 1e-9 <= s.volume_ml <= 0.9 * s.capacity + 1e-9
            assert s.target_ml - s.volume_ml >= 2 * mn - 1e-9
            assert abs(s.decision_ml - s.volume_ml) >= 2 * mn - 1e-9
            d = sorted(abs(o - s.volume_ml) for o in s.mc_options)
            assert d[1] - d[0] >= 2 * mn - 1e-9 and len(set(s.mc_options)) == 4
            assert s.capacity / mn >= 12


def test_reference_answers_score_correct():
    for i in range(30):
        s = GEN.sample_spec(i, 2)
        for f in GEN.families():
            ans = f.program(s)
            task = {"answer_type": f.answer_type, "answer": ans, "tolerance": f.tolerance(s)}
            text = f"Answer: {ans[0]:g} {ans[1]}" if f.answer_type == "number_unit" else f"Answer: {ans}"
            assert score(task, text)["correct"], (f.name, ans)


def test_wrong_edge_reading_misses_tolerance_for_syringe():
    """Reading the rear stopper ring is the trap: it must fall outside the read_dose tolerance."""
    for i in range(30):
        s = GEN.sample_spec(i, 1, "oral_syringe")
        assert s.stopper_ml > FAMS["read_dose"].tolerance(s)
        assert math.isfinite(s.wrong_offset_minor())
