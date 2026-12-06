"""Contract tests for the measuring cylinder, modelled on tests/test_gauge_contract.py."""
import collections
import hashlib

import pytest

from vtf.generators.cylinder.generator import CylinderGenerator

GEN = CylinderGenerator()
FAMS = {f.name: f for f in GEN.families()}
NUISANCE_OFF = dict(liquid=(150, 190, 225), background=(236, 238, 236), blur=0.0,
                    jpeg_quality=95, noise_sd=0.0)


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


def test_check_catches_wrong_level():
    s = GEN.sample_spec(11, 1)
    bad = GEN.render(s.model_copy(update={"volume": s.volume + s.minor}))
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["meniscus_bottom_recovered"].passed


def test_check_catches_flat_meniscus():
    s = GEN.sample_spec(12, 2)
    bad = GEN.render(s.model_copy(update={"meniscus_minor": 0.0}))  # no climb at the glass
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}
    assert not checks["meniscus_shape"].passed


@pytest.mark.parametrize("level", [1, 2])
def test_meniscus_edge_reading_is_wrong(level):
    """Reading where the liquid meets the glass must miss the tolerance: that is the trap."""
    for i in range(30):
        s = GEN.sample_spec(i, level)
        assert s.meniscus_minor * s.minor > FAMS["read_volume"].tolerance(s)


@pytest.mark.parametrize("level", [0, 1, 2])
def test_volumes_are_spread(level):
    deciles = collections.Counter(int(10 * (s.volume / s.capacity))
                                  for s in (GEN.sample_spec(i, level) for i in range(400)))
    assert len(deciles) >= 7 and max(deciles.values()) / 400 <= 0.25


def test_to_mark_answer_is_positive_and_consistent():
    for i in range(60):
        s = GEN.sample_spec(i, 2)
        v = FAMS["to_mark"].program(s)[0]
        assert v > 0 and abs(v - (s.target_mark - s.volume)) < 1e-6
