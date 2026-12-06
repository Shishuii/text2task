"""Blank-page scenes for photoreal charts.

The edit model is asked to photograph a BLANK page (white, four magenta corner markers) in a
realistic setting. The chart is then put on the page by code (composite.py): perspective from the
markers, lighting from the blank page itself. The pilot showed why: asked to photograph the chart
directly, the model redrew bars, added lines and changed labels in 20 of 20 images, so no answer
could be trusted. A blank page has nothing to get wrong.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

PAGE = (1024, 768)          # every chart canvas is 4:3 and is scaled onto this page
MARK = 30                   # marker side, px on the page
MAGENTA = (255, 0, 255)


def marker_centres(page=PAGE) -> np.ndarray:
    w, h, m = page[0], page[1], MARK / 2
    return np.float32([[m, m], [w - m, m], [w - m, h - m], [m, h - m]])   # TL, TR, BR, BL


def blank_page(page=PAGE) -> Image.Image:
    a = np.full((page[1], page[0], 3), 255, np.uint8)
    for x, y in marker_centres(page):
        a[int(y - MARK / 2):int(y + MARK / 2), int(x - MARK / 2):int(x + MARK / 2)] = MAGENTA
    return Image.fromarray(a)


def scene_prompt(v: dict) -> str:
    """v from variations.sample_variation; the medium phrase says where the page is."""
    ref = ("Use Picture 2 only as a reference for photographic realism (lighting, lens, texture, "
           "noise), not for its content. " if v.get("ref") else "")
    return (f"Make a realistic close-up photograph of the page in Picture 1, "
            f"{v['medium'].replace('the chart', 'the page')}. The page fills most of the frame. "
            f"{v['light'].capitalize()}, {v['camera']}, {v['look'].replace('chart', 'page')}. "
            f"{v['extra']} {ref}"
            "The page must stay completely blank and white except for the four small magenta "
            "squares in its corners, which must stay visible. Nothing lies on or covers the page, "
            "no text, no drawings, no reflections of objects on it.").replace("  ", " ")
