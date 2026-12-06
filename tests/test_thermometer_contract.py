"""Contract tests for the dual-scale thermometer, modelled on tests/test_gauge_contract.py."""
import collections
import hashlib

import pytest

from vtf.generators.thermometer.generator import ThermometerGenerator, c_to_f

GEN = ThermometerGenerator()
FAMS = {f.name: f for f in GEN.families()}
NUISANCE_OFF = dict(liquid=(200, 30, 35), plate=(248, 246, 240), background=(190, 196, 200),
                    tilt_deg=0.0, highlight=False, blur=0.0, jpeg_quality=95, noise_sd=0.0)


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


def test_check_catches_wrong_column():
    s = GEN.sample_spec(11, 1)
    bad = GEN.render(s.model_copy(update={"value_c": s.value_c + s.c_minor}))
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["column_recovered"].passed


def test_check_catches_wrong_tilt():
    s = GEN.sample_spec(12, 2).model_copy(update={"tilt_deg": 3.0})
    bad = GEN.render(s.model_copy(update={"tilt_deg": -3.0}))  # photographed the other way
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["column_recovered"].passed


# Not tested: a relabelled scale (numbers shifted by one major step, column unchanged). The gates
# measure geometry, not text, so only an OCR gate could catch it; numeral legibility is guaranteed
# by construction (fixed font size, ticks >= 4 px apart). Same limitation as DATASET_CARD.md.


@pytest.mark.parametrize("level", [0, 1, 2])
def test_threshold_answers_are_balanced(level):
    c = collections.Counter(FAMS["above_threshold"].program(GEN.sample_spec(i, level))
                            for i in range(400))
    assert abs(c["yes"] / 400 - 0.5) <= 0.08


def test_fahrenheit_is_the_exact_conversion():
    for i in range(50):
        s = GEN.sample_spec(i, 2)
        assert abs(FAMS["read_fahrenheit"].program(s)[0] - c_to_f(s.value_c)) < 1e-3
        assert FAMS["read_fahrenheit"].tolerance(s) == 0.5 * s.f_minor
