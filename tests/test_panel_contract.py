"""Contract tests for the gauge panel generator, modelled on tests/test_gauge_contract.py."""
import collections
import hashlib

import pytest

from vtf.generators.panel.generator import ABSTAIN, PanelGenerator
from vtf.harness.score import score

GEN = PanelGenerator()
FAMS = {f.name: f for f in GEN.families()}
NUISANCE_OFF = dict(tilt_max=0.0, glare=[], light=1.0, noise=0.0, blur=0.0, jpeg_quality=95,
                    panel_color=(112, 120, 128))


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
        # and the clean image still passes the same checks
        assert all(c.passed for c in GEN.domain_checks(clean, GEN.render(clean)))


def _visible_spec(seed=11, level=1):
    s = GEN.sample_spec(seed, level)
    return s, s.visible[0]


def test_check_catches_wrong_needle():
    s, k = _visible_spec()
    g = s.gauges[k]
    shift = 2 * g.major_step if g.value + 2 * g.major_step <= g.vmax else -2 * g.major_step
    gauges = list(s.gauges)
    gauges[k] = g.model_copy(update={"value": g.value + shift})
    bad = GEN.render(s.model_copy(update={"gauges": gauges}))
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}  # the spec claims the original value
    assert not checks["needles_recovered"].passed


def test_check_catches_missing_occluder():
    s = next(sp for sp in (GEN.sample_spec(i, 1) for i in range(50)) if sp.occluded is not None)
    no_tag = GEN.render(s.model_copy(update={"occluded": None}))  # needle drawn, tag left off
    checks = {c.name: c for c in GEN.domain_checks(s, no_tag)}
    assert not checks["occluded_needle_hidden"].passed


@pytest.mark.parametrize("level", [0, 1, 2])
def test_abstain_answers_are_balanced(level):
    fam = FAMS["read_or_abstain"]
    n = sum(fam.program(GEN.sample_spec(i, level)) == ABSTAIN for i in range(400))
    assert 0.4 <= n / 400 <= 0.6


@pytest.mark.parametrize("level", [0, 1, 2])
def test_highest_gauge_position_is_not_biased(level):
    """The winner of compare_highest should not favour a grid position. Expected share per position
    is about 1/n_visible (1/3 to 1/2), so 0.6 flags a real bias without flaking."""
    pos = collections.Counter()
    for i in range(400):
        s = GEN.sample_spec(i, level)
        label = FAMS["compare_highest"].program(s)
        pos[next(k for k, g in enumerate(s.gauges) if g.label == label)] += 1
    assert max(pos.values()) / 400 <= 0.6


@pytest.mark.parametrize("level", [0, 1, 2])
def test_count_answers_are_spread(level):
    counts = collections.Counter(FAMS["count_out_of_band"].program(GEN.sample_spec(i, level))[0]
                                 for i in range(400))
    assert len(counts) >= 3 and max(counts.values()) / 400 <= 0.5


def test_spatial_relation_is_true():
    for i in range(100):
        s = GEN.sample_spec(i, 2)
        ref, tgt, rel = s.spatial
        dr, dc = tgt // s.cols - ref // s.cols, tgt % s.cols - ref % s.cols
        assert {"below": (1, 0), "above": (-1, 0), "to the right of": (0, 1),
                "to the left of": (0, -1)}[rel] == (dr, dc)
        assert tgt != s.occluded


def test_scorer_labels_and_abstention():
    lab = {"answer_type": "label", "answer": "PI-482"}
    assert score(lab, "Answer: PI-482")["correct"]
    assert score(lab, "Answer: gauge pi-482.")["correct"]
    assert not score(lab, "Answer: PI-428")["correct"]
    ab = {"answer_type": "number_unit", "answer": ABSTAIN, "tolerance": 0.0}
    assert score(ab, "The needle is covered by a tag.\nAnswer: cannot be determined")["correct"]
    assert not score(ab, "Answer: 40 psi")["correct"]
    num = {"answer_type": "number_unit", "answer": [40.0, "psi"], "tolerance": 1.0}
    r = score(num, "Answer: cannot be determined")
    assert not r["correct"] and r["abstained"]
    assert score({"answer_type": "number_unit", "answer": [2, ""], "tolerance": 0.0},
                 "Answer: 2")["correct"]
