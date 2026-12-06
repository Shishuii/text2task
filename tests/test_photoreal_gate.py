"""Photo gate and blank-page compositing for photoreal chart variants.

The gate decides whether a photo still carries its scene's answers, so it is tested both ways:
correct photos (procedural stand-ins for real ones) must pass, and photos with a moved mark, a
changed tick label, a swapped legend, an added value or a different scene must fail.
Thresholds and the measured separation are documented in src/vtf/photoreal/gate.py.
"""
import random

import cv2
import numpy as np
import pytest
from PIL import Image

from vtf.generators import registry as R
from vtf.generators.linchart import core as C
from vtf.photoreal.composite import composite, find_page, page_homography, page_shading
from vtf.photoreal.gate import photo_checks, simulate_photo
from vtf.photoreal.scenes import PAGE, blank_page, marker_centres
from vtf.photoreal.variations import sample_variation

GENS = ["chart_bar", "chart_line", "chart_scatter"]


def _scene(gen, i, level=1):
    g = R.get_generator(gen)
    s = g.sample_spec(400 + i, level)
    return s, g.render(s).image


def _failed(s, clean, photo):
    return {c.name for c in photo_checks(s, clean, photo)[0] if not c.passed}


@pytest.mark.parametrize("gen", GENS)
def test_correct_photos_pass(gen):
    for i in range(3):
        s, clean = _scene(gen, i, i)
        assert _failed(s, clean, simulate_photo(clean, i)) == set()


@pytest.mark.parametrize("gen", GENS)
def test_changed_tick_labels_fail(gen):
    s, clean = _scene(gen, 1)
    bad = C.render(s, {"swap_tick_labels": True}).image
    assert "photo_text" in _failed(s, clean, simulate_photo(bad, 1))


def test_bar_moved_by_three_quarters_of_tolerance_fails():
    s, clean = _scene("chart_bar", 2)
    v = [list(r) for r in s.values]
    v[0][1] += 0.75 * s.t
    bad = C.render(s.model_copy(update={"values": v})).image
    assert "photo_marks" in _failed(s, clean, simulate_photo(bad, 2))


@pytest.mark.parametrize("gen", ["chart_line", "chart_scatter"])
def test_point_moved_by_three_quarters_of_tolerance_fails(gen):
    s, clean = _scene(gen, 3)
    bad = C.render(s, {"mark_shift": (1, -0.75 * s.t * C.px_per_unit(s))}).image
    assert "photo_marks" in _failed(s, clean, simulate_photo(bad, 3))


def test_swapped_legend_colours_fail():
    for i in range(20):
        s, clean = _scene("chart_line", i)
        if len(s.series) > 1:
            break
    bad = C.render(s, {"swap_legend": True}).image
    assert _failed(s, clean, simulate_photo(bad, 4)) & {"photo_colours", "photo_marks"}


def test_added_value_label_fails():
    s, clean = _scene("chart_bar", 5)
    x0, y0, x1, y1 = C.plot_box(s.canvas)
    bad = C.render(s, {"plant_labels": [((x0 + x1) / 2, y0 + 30, "37.5", (30, 30, 30))]}).image
    assert "photo_nothing_added" in _failed(s, clean, simulate_photo(bad, 5))


def test_photo_of_another_scene_fails():
    s, clean = _scene("chart_scatter", 6)
    _, other = _scene("chart_scatter", 7)
    assert _failed(s, clean, simulate_photo(other, 6))


def _fake_scene(seed):
    """A 'photographed' blank page: perspective, smooth light, colour cast, on a dark surface."""
    rng = np.random.default_rng(seed)
    page = np.asarray(blank_page()).astype(np.float32)
    W, H = 1536, 1152
    dst = np.float32([[260, 170], [1290, 210], [1250, 990], [230, 960]]) + rng.uniform(-30, 30, (4, 2))
    M = cv2.getPerspectiveTransform(marker_centres(PAGE) * 0 + np.float32(
        [[0, 0], [PAGE[0], 0], [PAGE[0], PAGE[1]], [0, PAGE[1]]]), dst.astype(np.float32))
    bg = np.full((H, W, 3), (70, 55, 45), np.float32)
    out = cv2.warpPerspective(page, M, (W, H), dst=bg, borderMode=cv2.BORDER_TRANSPARENT)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    out *= (0.85 + 0.15 * xx / W)[..., None] * np.float32([1.0, 0.97, 0.92])
    out += rng.normal(0, 2, out.shape)
    return np.clip(out, 0, 255).astype(np.uint8), M


def test_page_found_from_markers():
    scene, M = _fake_scene(0)
    pts, info = find_page(scene)
    assert pts is not None, info
    want = cv2.perspectiveTransform(marker_centres(PAGE)[None], M)[0]
    assert np.abs(pts - want).max() < 1.0


def test_composited_chart_passes_gate_and_answers_are_untouched():
    scene, _ = _fake_scene(1)
    pts, _ = find_page(scene)
    H = page_homography(pts)
    clean_page, mask, info = page_shading(scene, H)
    assert info["busy_frac"] < 0.01
    for gen in GENS:
        s, chart = _scene(gen, 8)
        out = composite(scene, chart, H, clean_page, mask, random.Random(0), info["background"])
        assert _failed(s, chart, Image.fromarray(out)) == set()


def test_variations_are_deterministic_and_varied():
    a = [sample_variation("chart_bar-3", k, ["r1.jpg", "r2.jpg"]) for k in range(3)]
    b = [sample_variation("chart_bar-3", k, ["r1.jpg", "r2.jpg"]) for k in range(3)]
    assert a == b
    assert len({v["prompt"] for v in a}) == 3
    assert all("—" not in v["prompt"] for v in a)
