"""Contract tests for the photoreal 3D gauge (needs Blender; skipped without it).

Pass rate runs through the parallel build harness: VTF_3D_N scenes per level (default 200, the
contract bar) on VTF_TEST_WORKERS processes (default 4).
"""
import hashlib
import json
import os

import numpy as np
import pytest

from vtf.generators.gauge3d.generator import Gauge3DGenerator, blender_available
from vtf.harness.build import build

pytestmark = pytest.mark.skipif(not blender_available(), reason="Blender not available")
GEN = Gauge3DGenerator()
N = int(os.getenv("VTF_3D_N", "200"))
WORKERS = int(os.getenv("VTF_TEST_WORKERS", "4"))


def test_spec_determinism():
    for level in (0, 1, 2):
        assert GEN.sample_spec(7, level) == GEN.sample_spec(7, level)


def test_render_determinism():
    s = GEN.sample_spec(7, 1)
    a, b = GEN.render(s).image, GEN.render(s).image
    assert hashlib.sha256(a.tobytes()).hexdigest() == hashlib.sha256(b.tobytes()).hexdigest()


@pytest.mark.parametrize("level", [0, 1, 2])
def test_domain_checks_pass_rate(level, tmp_path):
    stats = build(GEN, N, 0, level, tmp_path, workers=WORKERS, keep_rejected=True)
    print(json.dumps(stats))
    assert stats["kept"] / N >= 0.99, stats


def test_nuisance_does_not_change_answers():
    for i in range(30):
        s = GEN.sample_spec(i, 2)
        other = GEN.sample_spec(i + 1000, 2).scene          # a completely different scene
        moved = s.model_copy(update={"scene": other, "jpeg_quality": 95})
        for fam in GEN.families():
            assert fam.program(s) == fam.program(moved)
            assert fam.template(s) == fam.template(moved)


def test_check_catches_wrong_needle():
    s = GEN.sample_spec(11, 1)
    g = s.gauge
    shift = 2 * g.major_step if g.value + 2 * g.major_step <= g.vmax else -2 * g.major_step
    bad = GEN.render(s.model_copy(update={"gauge": g.model_copy(update={"value": g.value + shift})}))
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}  # the spec claims the original value
    assert not checks["needle_recovered"].passed


def test_needle_error_is_small_on_clean_renders():
    errs = []
    for i in range(6):
        s = GEN.sample_spec(i, 0)
        errs.append(GEN.domain_checks(s, GEN.render(s))[0].detail["err_deg"])
    assert float(np.max(errs)) < 0.5, errs


@pytest.mark.parametrize("level", [0, 1, 2])
def test_in_band_answers_are_balanced(level):
    fam = next(f for f in GEN.families() if f.name == "in_band")
    yes = sum(fam.program(GEN.sample_spec(i, level)) == "yes" for i in range(400))
    assert 0.4 <= yes / 400 <= 0.6
