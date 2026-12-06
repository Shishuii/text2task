"""Themes, palettes and the CIEDE2000 colour check used to pick a verified palette subset.

RGB values are typed in, not imported. Dark2 is ColorBrewer (Apache-2.0): Colors from
www.ColorBrewer.org by Cynthia A. Brewer, Geography, Pennsylvania State University.
tab10 is the matplotlib default cycle; Okabe-Ito is a published colour-blind-safe palette
(its black is left out because black is the ring and dashed-line colour).
"""
from __future__ import annotations

import functools
import math

import numpy as np

THEMES = {
    "classic": dict(bg=(255, 255, 255), plot_bg=(255, 255, 255), grid=(200, 200, 200),
                    minor=(232, 232, 232), axis=(0, 0, 0), fg=(0, 0, 0), text=(0, 0, 0)),
    "minimal": dict(bg=(255, 255, 255), plot_bg=(255, 255, 255), grid=(218, 218, 218),
                    minor=(238, 238, 238), axis=None, fg=(60, 60, 60), text=(60, 60, 60)),
    "ggplot_like": dict(bg=(255, 255, 255), plot_bg=(234, 234, 240), grid=(255, 255, 255),
                        minor=(244, 244, 248), axis=None, fg=(51, 51, 51), text=(77, 77, 77)),
    "dark": dict(bg=(28, 28, 34), plot_bg=(28, 28, 34), grid=(78, 78, 90), minor=(48, 48, 58),
                 axis=(220, 220, 220), fg=(230, 230, 230), text=(230, 230, 230)),
}

PALETTES = {
    "tab10": [(31, 119, 180), (255, 127, 14), (44, 160, 44), (214, 39, 40), (148, 103, 189),
              (140, 86, 75), (227, 119, 194), (127, 127, 127), (188, 189, 34), (23, 190, 207)],
    "okabe_ito": [(230, 159, 0), (86, 180, 233), (0, 158, 115), (240, 228, 66), (0, 114, 178),
                  (213, 94, 0), (204, 121, 167)],
    "dark2": [(27, 158, 119), (217, 95, 2), (117, 112, 179), (231, 41, 138), (102, 166, 30),
              (230, 171, 2), (166, 118, 29), (102, 102, 102)],
}

MIN_DE = 25.0        # pairwise and against every theme colour (design: CIEDE2000 >= 25)
MAX_COVERAGE = 0.4   # a non-mark colour may look at most this much like a mark colour


def rgb_to_lab(rgb) -> tuple[float, float, float]:
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = m @ c / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    return float(116 * f[1] - 16), float(500 * (f[0] - f[1])), float(200 * (f[1] - f[2]))


def ciede2000_lab(lab1, lab2) -> float:
    """CIEDE2000 (Sharma, Wu and Dalal 2005), kL = kC = kH = 1."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2
    cb = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2
    g = 0.5 * (1 - math.sqrt(cb ** 7 / (cb ** 7 + 25 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if c1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if c2p else 0.0
    dl, dc = L2 - L1, c2p - c1p
    if c1p * c2p == 0:
        dh = 0.0
    else:
        dh = h2p - h1p
        dh = dh - 360 if dh > 180 else dh + 360 if dh < -180 else dh
    dH = 2 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh / 2))
    lb, cbp = (L1 + L2) / 2, (c1p + c2p) / 2
    if c1p * c2p == 0:
        hb = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hb = (h1p + h2p) / 2
    else:
        hb = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    t = (1 - 0.17 * math.cos(math.radians(hb - 30)) + 0.24 * math.cos(math.radians(2 * hb))
         + 0.32 * math.cos(math.radians(3 * hb + 6)) - 0.20 * math.cos(math.radians(4 * hb - 63)))
    dtheta = 30 * math.exp(-(((hb - 275) / 25) ** 2))
    rc = 2 * math.sqrt(cbp ** 7 / (cbp ** 7 + 25 ** 7))
    sl = 1 + 0.015 * (lb - 50) ** 2 / math.sqrt(20 + (lb - 50) ** 2)
    sc, sh = 1 + 0.045 * cbp, 1 + 0.015 * cbp * t
    rt = -math.sin(math.radians(2 * dtheta)) * rc
    return math.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dH / sh) ** 2 + rt * (dc / sc) * (dH / sh))


def ciede2000(rgb1, rgb2) -> float:
    return ciede2000_lab(rgb_to_lab(rgb1), rgb_to_lab(rgb2))


def coverage_of(x, mark, bg) -> float:
    """How much colour x looks like `mark` on background `bg` (the measurement's soft coverage)."""
    x, mark, bg = (np.asarray(v, float) for v in (x, mark, bg))
    return float(np.clip(1 - np.linalg.norm(x - mark) / np.linalg.norm(bg - mark), 0, 1))


@functools.lru_cache(maxsize=None)
def verified(palette: str, theme: str) -> tuple[tuple[int, int, int], ...]:
    """Palette colours, in order, that pass every check against the theme and each other."""
    th = THEMES[theme]
    others = [th["bg"], th["plot_bg"], th["grid"], th["minor"], th["fg"]]
    kept: list[tuple[int, int, int]] = []
    for c in PALETTES[palette]:
        if any(ciede2000(c, o) < MIN_DE for o in others + kept):
            continue
        # Gridlines and the fg colour sit under or next to marks, so they must not read as a mark.
        # Marks of different series never touch (halo, spacing), so no pairwise coverage rule.
        if any(coverage_of(o, c, th["plot_bg"]) > MAX_COVERAGE for o in others[2:]):
            continue
        kept.append(c)
    return tuple(kept)


@functools.lru_cache(maxsize=None)
def verified_pie(palette: str, theme: str) -> tuple[tuple[int, int, int], ...]:
    """Pie slices: no gridlines or ticks sit under a pie, so only the background, the text colour
    and the other slices matter (CIEDE2000 >= 25 to each). Adjacent slices touch, which the
    pairwise rule covers. Gives 5 to 6 colours per theme instead of 2 to 5."""
    th = THEMES[theme]
    kept: list[tuple[int, int, int]] = []
    for c in PALETTES[palette]:
        if any(ciede2000(c, o) < MIN_DE for o in [th["bg"], th["text"]] + kept):
            continue
        kept.append(c)
    return tuple(kept)
