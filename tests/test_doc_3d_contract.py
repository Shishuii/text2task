"""Contract tests for doc_3d on the Blender backend (needs Blender 4.2; skipped without it).
Modelled on tests/test_gauge_contract.py and tests/test_gauge3d_contract.py. The same contract on
the numpy preview backend, which runs anywhere, is in test_doc_3d_offline.py and
test_doc_3d_passrate.py.

Pass rate runs through the parallel build harness: VTF_3D_N scenes per level (default 200, the
contract bar) on VTF_TEST_WORKERS processes (default 4). Image bytes are only compared on one
machine with VTF_BLENDER_THREADS=1 (design: determinism).
"""
import hashlib
import json
import os
from types import SimpleNamespace

import pytest

from vtf.generators.doc_3d import document as doc
from vtf.generators.doc_3d.generator import Doc3dGenerator, blender_available
from vtf.harness.build import build

pytestmark = pytest.mark.skipif(not blender_available(), reason="Blender not available")
GEN = Doc3dGenerator(backend="blender")
N = int(os.getenv("VTF_3D_N", "200"))
WORKERS = int(os.getenv("VTF_TEST_WORKERS", "4"))


def test_spec_determinism():
    for level in (0, 1, 2):
        assert GEN.sample_spec(7, level) == GEN.sample_spec(7, level)


@pytest.mark.skipif(os.getenv("VTF_BLENDER_THREADS") != "1", reason="needs VTF_BLENDER_THREADS=1")
def test_render_determinism():
    s = GEN.sample_spec(7, 1)
    a, b = Doc3dGenerator("blender").render(s).image, Doc3dGenerator("blender").render(s).image
    assert hashlib.sha256(a.tobytes()).hexdigest() == hashlib.sha256(b.tobytes()).hexdigest()


@pytest.mark.parametrize("level", [0, 1, 2])
def test_domain_checks_pass_rate(level, tmp_path):
    stats = build(GEN, N, 0, level, tmp_path, workers=WORKERS, keep_rejected=True)
    print(json.dumps(stats))
    assert stats["kept"] / N >= 0.99, stats


def test_nuisance_does_not_change_answers():
    for i in range(30):
        s = GEN.sample_spec(i, 2)
        o = GEN.sample_spec(i + 1000, 2)
        moved = s.model_copy(update={"scene": o.scene, "style": o.style})
        for fam in GEN.families():
            assert fam.program(s) == fam.program(moved)
            assert fam.template(s) == fam.template(moved)


def test_check_catches_mutated_total():
    s = GEN.sample_spec(11, 1)
    t = doc.money(doc.total(s.content))
    i = max(t.rfind(ch) for ch in "0123456789")
    swapped = t[:i] + {"3": "8", "8": "3", "1": "7", "7": "1", "0": "6", "6": "0", "4": "9",
                       "9": "4", "5": "6", "2": "7"}[t[i]] + t[i + 1:]
    bad = GEN.render(s, overrides={"total": swapped})
    checks = {c.name: c for c in GEN.domain_checks(s, bad)}   # the spec claims the original total
    assert not checks["crop_identity"].passed


def test_check_catches_toggled_tick():
    s = GEN.sample_spec(12, 1)
    gi = s.content.targets.check_group
    bad = GEN.render(s, toggles={f"g{gi}_o{s.content.targets.check_option}_box"})
    assert not {c.name: c for c in GEN.domain_checks(s, bad)}["crop_identity"].passed


@pytest.mark.parametrize("level", [0, 1, 2])
def test_checkbox_answers_are_balanced(level):
    fam = next(f for f in GEN.families() if f.name == "checkbox_state")
    yes = sum(fam.program(SimpleNamespace(content=GEN.sample_content(i, level)[0])) == "yes"
              for i in range(400))   # programs read only s.content
    assert 0.4 <= yes / 400 <= 0.6
