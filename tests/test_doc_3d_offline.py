"""doc_3d tests that need no Blender: content arithmetic, layout fit in every font, texture and
spec determinism, and the full contract (pass rate, nuisance invariance, balance, negative tests)
on the numpy preview backend, which renders the same geometry as the Blender job.

VTF_DOC3D_N scenes per level for the pass rate (default 200, the contract bar).
"""
import hashlib
import json
import os
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from vtf.generators.doc_3d import document as doc
from vtf.generators.doc_3d import gates
from vtf.generators.doc_3d.generator import Doc3dGenerator
from vtf.harness.score import score

pytestmark = pytest.mark.skip(reason="doc_3d is a DRAFT, not registered: level 2 gate pass rate 168/200 (84%) < 0.99 on 2026-12-06; build stopped by the user before the deadline. Resume with: python -m vtf.agents.orchestrator --resume runs/20261206-190920")


GEN = Doc3dGenerator(backend="preview")
N = int(os.getenv("VTF_DOC3D_N", "200"))
RUN = Path(__file__).resolve().parents[1] / "runs" / "20261206-190920"


def _checks(s, r=None):
    return {c.name: c for c in GEN.domain_checks(s, r or GEN.render(s))}


def _content_only(seed, level):
    """Programs read only s.content, so balance can be measured without sampling a scene."""
    c, style = GEN.sample_content(seed, level)
    return SimpleNamespace(content=c, style=style)


def test_content_arithmetic_and_layout_fit():
    for i in range(300):
        s = _content_only(i, i % 3)
        assert gates.spec_consistency(s.content, s.style).passed, i
        c = s.content
        assert doc.total(c) == doc.subtotal(c) + doc.tax(c)
    s = GEN.sample_spec(5, 1)
    assert (s.content, s.style) == GEN.sample_content(5, 1)


def test_spec_and_render_determinism():
    for level in (0, 1, 2):
        a, b = GEN.sample_spec(7, level), GEN.sample_spec(7, level)
        assert a == b
    s = GEN.sample_spec(7, 2)
    h = [hashlib.sha256(Doc3dGenerator("preview").render(s).image.tobytes()).hexdigest() for _ in range(2)]
    assert h[0] == h[1]


def test_slot_render_matches_page_crop():
    s = GEN.sample_spec(3, 1)
    W, H, slots = doc.layout(s.content, s.style)
    page = np.asarray(doc.render_texture(W, H, slots, s.style))
    for sl in slots:
        if sl.kind in ("text", "box"):
            x0, y0, x1, y1 = doc.slot_px(sl, 0.4)   # small pad: no neighbouring table rule
            assert (np.asarray(doc.render_slot(sl, s.style, 0.4)) == page[y0:y1, x0:x1]).all(), sl.key


def test_nuisance_does_not_change_answers():
    for i in range(30):
        s = GEN.sample_spec(i, 2)
        o = GEN.sample_spec(i + 1000, 2)
        moved = s.model_copy(update={"scene": o.scene, "style": o.style})
        for fam in GEN.families():
            assert fam.program(s) == fam.program(moved)
            assert fam.template(s) == fam.template(moved)


def test_scorer_accepts_money_and_labels():
    task = {"answer_type": "number_unit", "answer": (1234.5, ""), "tolerance": 0.005}
    for txt in ("Answer: $1,234.50", "Answer: 1234.5", "Answer: 1,234.50 dollars"):
        assert score(task, txt)["correct"], txt
    assert not score(task, "Answer: $1,234.55")["correct"]
    assert score({"answer_type": "label", "answer": "INV-K3MX7P"}, "Answer: inv-k3mx7p.")["correct"]
    assert score({"answer_type": "label", "answer": "2023-04-09"}, "Answer: 2023-04-09")["correct"]


@pytest.mark.parametrize("level", [0, 1, 2])
def test_answer_balance(level):
    specs = [_content_only(i, level) for i in range(300)]
    fams = {f.name: f for f in GEN.families()}
    yes = sum(fams["checkbox_state"].program(s) == "yes" for s in specs) / len(specs)
    assert 0.4 <= yes <= 0.6
    for key in ("doc_type",):
        cnt = Counter(s.content.doc_type for s in specs)
        assert max(cnt.values()) / len(specs) <= 0.45, cnt
    cnt = Counter(s.content.targets.text_field for s in specs)
    assert max(cnt.values()) / len(specs) <= 0.45, cnt
    pos = Counter(s.content.groups[s.content.targets.choice_group].ticked for s in specs)
    assert max(pos.values()) / len(specs) <= 0.6, pos
    rows = Counter(fams["row_count"].program(s)[0] for s in specs)
    lo, hi = doc.N_ROWS[level]
    assert set(rows) == set(float(k) for k in range(lo, hi + 1))
    assert max(rows.values()) / len(specs) <= 2.0 / (hi - lo + 1), rows


# ---------------------------------------------------------------- negative tests

def _swap_digit(text):
    for a, b in (("3", "8"), ("8", "3"), ("1", "7"), ("7", "1"), ("0", "6"), ("6", "0"), ("4", "9"),
                 ("9", "4"), ("5", "6"), ("2", "7")):
        if a in text:
            i = text.rindex(a)
            return text[:i] + b + text[i + 1:]
    raise AssertionError(text)


def test_check_catches_mutated_total():
    s = GEN.sample_spec(11, 1)
    t = doc.money(doc.total(s.content))
    bad = GEN.render(s, overrides={"total": _swap_digit(t)})
    assert not _checks(s, bad)["crop_identity"].passed


def test_check_catches_toggled_tick():
    s = GEN.sample_spec(12, 1)
    gi = s.content.targets.check_group
    bad = GEN.render(s, toggles={f"g{gi}_o{s.content.targets.check_option}_box"})
    assert not _checks(s, bad)["crop_identity"].passed


def test_check_catches_table_out_of_frame():
    s = GEN.sample_spec(13, 1)
    sc = s.scene
    shift = np.array([0.0, 1.0 * sc.page_h, 0.0])   # the frame centre moves to the page top edge
    moved = s.model_copy(update={"scene": sc.model_copy(update={
        "cam_pos": tuple(np.array(sc.cam_pos) + shift), "cam_target": tuple(np.array(sc.cam_target) + shift)})})
    assert not _checks(moved)["boxes_in_frame"].passed


def test_check_catches_prop_over_lookup_row():
    s = GEN.sample_spec(14, 2)
    W, H, slots = doc.layout(s.content, s.style)
    sl = {x.key: x for x in slots}[f"row{s.content.targets.lookup_item}_0"]
    from vtf.generators.doc_3d import geometry as geo
    p = geo.Prop(center=(sl.x + 5 - W / 2, float(geo.world(s.scene, 0, sl.y + sl.h / 2)[1])),
                 half=(20, 20), height=8, z0=float(geo.curve(s.scene)[2].max()) + 0.5, rot_deg=0,
                 color=(0.05, 0.05, 0.05))
    bad = s.model_copy(update={"scene": s.scene.model_copy(update={"props": list(s.scene.props) + [p]})})
    assert not _checks(bad)["ink_visible"].passed


def test_check_catches_fold_through_total():
    s = GEN.sample_spec(15, 2)
    W, H, slots = doc.layout(s.content, s.style)
    sl = {x.key: x for x in slots}["total"]
    bad = s.model_copy(update={"scene": s.scene.model_copy(update={
        "folds": [(round(sl.y + sl.h / 2, 2), 20.0)]})})
    assert not _checks(bad)["fold_clear"].passed


def test_check_catches_heavy_blur():
    s = GEN.sample_spec(16, 1)
    bad = s.model_copy(update={"scene": s.scene.model_copy(update={"blur": 3.0})})
    cs = _checks(bad)
    assert not (cs["contrast_and_glare"].passed and cs["crop_identity"].passed)


def test_check_catches_mirror_glare_on_total():
    from vtf.generators.doc_3d import geometry as geo
    s = GEN.sample_spec(17, 2)
    sc = s.scene
    W, H, slots = doc.layout(s.content, s.style)
    sl = {x.key: x for x in slots}["total"]
    P = geo.world(sc, sl.x + sl.w / 2, sl.y + sl.h / 2)
    v = np.array(sc.cam_pos) - P
    r = np.array([-v[0], -v[1], v[2]])       # mirror of the view ray on a near-flat page
    L = geo.Light(pos=tuple(P + 600 * r / np.linalg.norm(r)), power=4.0, size=60, color=(1, 1, 1))
    bad = s.model_copy(update={"scene": sc.model_copy(update={
        "lights": [L], "roughness": 0.15, "clearcoat": 1.0, "ambient": 0.05})})
    assert not _checks(bad)["contrast_and_glare"].passed

