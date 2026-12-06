"""Contract tests for the multi-dial electricity meter, modelled on tests/test_gauge_contract.py."""
import collections
import hashlib

import pytest

from vtf.generators.dialmeter.generator import DialMeterGenerator

GEN = DialMeterGenerator()
FAMS = {f.name: f for f in GEN.families()}
NUISANCE_OFF = dict(face=(250, 248, 240), ink=(20, 20, 22), pointer=(15, 15, 15),
                    plate=(60, 64, 70), serial="No. 1234567", blur=0.0, jpeg_quality=95,
                    noise_sd=0.0)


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


def test_check_catches_wrong_digit():
    s = GEN.sample_spec(11, 1)
    digits = list(s.digits)
    digits[1] = (digits[1] + 1) % 10
    bad = GEN.render(s.model_copy(update={"digits": digits}))
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["pointers_recovered"].passed


def test_check_catches_reversed_dial():
    s = GEN.sample_spec(12, 2)
    dirs = list(s.directions)
    dirs[2] = "cw" if dirs[2] == "ccw" else "ccw"  # numbers drawn the other way round
    bad = GEN.render(s.model_copy(update={"directions": dirs}))
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["pointers_recovered"].passed


def test_pointer_positions_follow_the_meter_rule():
    """Each pointer has passed exactly its digit; a dial looks just past a digit only when the
    dial to its right has just passed zero."""
    for lv in (0, 1, 2):
        for i in range(100):
            s = GEN.sample_spec(i, lv)
            v = s.pointer_values()
            assert [int(x) for x in v] == s.digits
            for k in range(s.n - 1):
                assert abs((v[k] % 1) - v[k + 1] / 10) < 1e-9


@pytest.mark.parametrize("level", [1, 2])
def test_directions_alternate(level):
    for i in range(50):
        d = GEN.sample_spec(i, level).directions
        assert all(a != b for a, b in zip(d, d[1:]))


@pytest.mark.parametrize("level", [0, 1, 2])
def test_dial_answers_and_targets_are_spread(level):
    """The asked-about digit must not be guessable. (At level 0 the near-digit guard keeps the
    last dial off 0 and 9, so raw last digits are not uniform; the answers asked still are.)"""
    specs = [GEN.sample_spec(i, level) for i in range(500)]
    ans = collections.Counter(FAMS["read_dial"].program(s)[0] for s in specs)
    tgt = collections.Counter(s.target for s in specs)
    assert len(ans) == 10 and max(ans.values()) / 500 <= 0.2
    assert max(tgt.values()) / 500 <= 0.5


def test_level_two_has_near_digit_pointers():
    """The hard cases (a pointer within 0.05 digit of a mark) must actually occur at level 2."""
    near = sum(any(min(x % 1, 1 - x % 1) < 0.05 for x in GEN.sample_spec(i, 2).pointer_values())
               for i in range(200))
    assert near >= 40


def test_usage_is_reading_minus_previous():
    for i in range(50):
        s = GEN.sample_spec(i, 2)
        assert FAMS["usage_since"].program(s)[0] == s.reading - s.previous > 0
