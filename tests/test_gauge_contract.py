import hashlib

import pytest

from vtf.generators.gauge.generator import GaugeGenerator
from vtf.harness.score import score

GEN = GaugeGenerator()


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
    s = GEN.sample_spec(3, 2)
    noisy = s.model_copy(update={"blur": 0.0, "jpeg_quality": 95})
    for fam in GEN.families():
        assert fam.program(s) == fam.program(noisy)


def test_scorer():
    task = {"answer_type": "number_unit", "answer": (11.25, "bar"), "tolerance": 0.25}
    assert score(task, "The needle is past 11.\nAnswer: 11.4 bar")["correct"]
    assert not score(task, "Answer: 11.6 bar")["correct"]
    assert not score(task, "Answer: 11.25 psi")["correct"]
    assert score({"answer_type": "yes_no", "answer": "no"}, "Answer: No")["correct"]


def test_check_catches_wrong_needle():
    s = GEN.sample_spec(11, 1)
    wrong = s.model_copy(update={"value": s.value + 2 * s.major_step if s.value + 2 * s.major_step <= s.vmax else s.value - 2 * s.major_step})
    bad_render = GEN.render(wrong)
    bad_render.aux["needle_deg"] = s.angle_for(s.value)  # the spec claims the original value
    assert not GEN.domain_checks(s, bad_render)[0].passed


@pytest.mark.parametrize("level", [0, 1, 2])
def test_in_band_answers_are_balanced(level):
    fam = next(f for f in GEN.families() if f.name == "in_band")
    yes = sum(fam.program(GEN.sample_spec(i, level)) == "yes" for i in range(400))
    assert 0.4 <= yes / 400 <= 0.6
