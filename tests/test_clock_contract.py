"""Contract tests for the analog clock generator, modelled on tests/test_gauge_contract.py."""
import collections
import hashlib

import pytest

from vtf.generators.clock.generator import LIGHT, ClockGenerator
from vtf.harness.score import score

GEN = ClockGenerator()
FAMS = {f.name: f for f in GEN.families()}
NUISANCE_OFF = dict(numerals="arabic", hand_style="classic", face=LIGHT[0], ink=LIGHT[1],
                    rotation_deg=0.0, blur=0.0, jpeg_quality=95, noise_sd=0.0)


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


def test_check_catches_wrong_hour_hand():
    s = GEN.sample_spec(11, 1)
    bad = GEN.render(s.model_copy(update={"hour": s.hour % 12 + 1}))  # hour hand one hour on
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["hour_hand_recovered"].passed


def test_check_catches_wrong_minute_hand():
    s = GEN.sample_spec(12, 2)
    bad = GEN.render(s.model_copy(update={"minute": (s.minute + 2) % 60}))
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["minute_hand_recovered"].passed


def test_check_catches_unrotated_drawing():
    s = GEN.sample_spec(5, 2)
    s = s.model_copy(update={"rotation_deg": 15.0})
    bad = GEN.render(s.model_copy(update={"rotation_deg": 0.0}))  # spec claims a rotated face
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["minute_hand_recovered"].passed


@pytest.mark.parametrize("level", [0, 1, 2])
def test_hours_and_minutes_are_spread(level):
    hours = collections.Counter(GEN.sample_spec(i, level).hour for i in range(600))
    quarters = collections.Counter(GEN.sample_spec(i, level).minute // 15 for i in range(600))
    assert len(hours) == 12 and max(hours.values()) / 600 <= 0.15
    assert max(quarters.values()) / 600 <= 0.35


def test_time_arithmetic_wraps_on_a_twelve_hour_dial():
    s = GEN.sample_spec(0, 1).model_copy(update={"hour": 11, "minute": 50, "add_minutes": 25})
    assert FAMS["read_time"].program(s) == "11:50"
    assert FAMS["add_minutes"].program(s) == "12:15"
    s = s.model_copy(update={"hour": 12, "minute": 5, "add_minutes": 70})
    assert FAMS["add_minutes"].program(s) == "1:15"


def test_hand_angle_matches_the_classic_formula():
    for i in range(50):
        s = GEN.sample_spec(i, 0)  # no second hand at level 0
        raw = abs(30 * (s.hour % 12) - 5.5 * s.minute) % 360
        assert FAMS["hand_angle"].program(s)[0] == round(min(raw, 360 - raw), 1)


def test_scorer_on_clock_answers():
    task = {"answer_type": "time", "answer": "12:05", "tolerance": 1.0}
    assert score(task, "The hands show five past twelve.\nAnswer: 12:05")["correct"]
    assert score(task, "Answer: 12:06 PM")["correct"]
    assert score(task, "Answer: 0:04")["correct"]          # wraps across 12
    assert not score(task, "Answer: 1:05")["correct"]
    assert score(task, "Answer: about noon")["format_error"]
    angle = {"answer_type": "number_unit", "answer": [152.5, "deg"], "tolerance": 6.0}
    assert score(angle, "Answer: 150°")["correct"]
    assert score(angle, "Answer: 156 degrees")["correct"]
