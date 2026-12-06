"""doc_3d gates. Every gate compares the photo with the SPEC: slots come from layout(spec), expected
pixels from the texture rendered from the spec, and the texel to pixel map from geometry.py run on
the spec. aux carries only the UV map (geometry), never values echoed back by the renderer.
"""
from __future__ import annotations

from decimal import Decimal

import cv2
import numpy as np

from vtf.core.contract import CheckResult
from vtf.generators.doc_3d import document as doc
from vtf.generators.doc_3d import geometry as geo

# crop_identity thresholds, set from runs/20261206-190920/calibration.json (preview backend,
# seeds 10000 to 10016 per level, disjoint from the contract seeds 0 to 199). First calibration
# pass: ncc_min per scene 0.94 to 0.997; delta_min 0.05 to 0.16 at L0/L1 and 0.018 to 0.12 at L2,
# the low end in scenes with cap height < 9 px that min_text_height rejects anyway. A photo that
# shows a mutant gives a NEGATIVE delta (the mutant explains it better), so any positive margin
# separates; DELTA = 0.012 keeps a margin for noise below the lowest true value observed.
# These must be refitted on Blender renders before the pilot (design threshold_setting).
TAU = 0.90        # min tile-weighted correlation of the photo crop with the blurred clean slot
DELTA = 0.002     # min margin of the true slot over every answer-changing mutant, in the diff region
# DELTA history (CLAUDE.md: write down every threshold change): 0.012 was fitted when mutants were
# taken at the first and last confusable position only. That set missed a tampered middle digit,
# so mutants now cover every position; single-letter swaps in company names (l/t, r/n) then give
# true-image margins of 0.005 to 0.009 at L0 (passrate_l0.json, 13 of 200 scenes). Tampered
# photos give negative margins (test_check_catches_mutated_total, _toggled_tick), so the gate
# still separates at 0.002; it now asks "is the truth the best explanation", not "by how much".
SIGMAS = (0.5, 0.9, 1.4, 2.0)   # blur (texels) tried for the clean slot; the photo is coarser
MIN_CONTRAST = 35.0
MAX_SATURATED = 0.02
MIN_CAP_PX, MIN_TICK_PX = 10.0, 12.0
FOLD_CLEAR_MM = 1.5
CONFUSE = {"1": "7", "7": "1", "3": "8", "8": "3", "0": "6", "6": "0", "5": "6", "4": "9",
           "9": "4", "2": "7", "A": "4", "C": "E", "E": "F", "F": "E", "H": "N", "M": "N",
           "N": "M", "P": "R", "R": "P", "U": "V", "V": "U", "K": "X", "X": "K", "T": "Y",
           "Y": "T", "J": "U", "D": "P", "W": "V", "a": "o", "o": "a", "e": "c", "c": "e",
           "n": "m", "m": "n", "r": "n", "l": "t", "t": "l", "i": "l", "u": "v", "v": "u",
           "s": "e", "k": "h", "g": "q", "d": "b", "b": "d", "h": "k", "y": "v", "p": "q", "q": "p"}


def mutants(text: str) -> list[str]:
    """Answer-changing variants: one confusable character swapped, at EVERY position where a
    swap exists (a first/last-only set missed a tampered middle digit in the negative test)."""
    return [text[:i] + CONFUSE[ch] + text[i + 1:] for i, ch in enumerate(text) if ch in CONFUSE]


def queried(c: doc.Content) -> dict[str, bool]:
    """Queried slot keys -> whether the slot carries an answer token (gets mutants)."""
    t = c.targets
    q: dict[str, bool] = {t.text_field: True, t.text_field + "_label": False,
                          "total": True, "total_label": False}
    q[f"row{t.lookup_item}_0"] = False
    q[f"row{t.lookup_item}_{1 if t.lookup_col == 'qty' else 2}"] = True
    for i in list(t.subset) + list(t.diff):
        q[f"row{i}_0"] = False
        q[f"row{i}_3"] = True
    for i in range(len(c.items)):
        q.setdefault(f"row{i}_0", False)
    for gi in {t.check_group, t.choice_group}:
        q[f"g{gi}_label"] = False
        for oi in range(len(c.groups[gi].options)):
            q[f"g{gi}_o{oi}_box"] = True
            q[f"g{gi}_o{oi}"] = False
    return q


def spec_consistency(c: doc.Content, style: doc.Style) -> CheckResult:
    errs = []
    names = [i.name for i in c.items]
    if any(doc.edit_distance(a.lower(), b.lower()) < 4 for k, a in enumerate(names) for b in names[k + 1:]):
        errs.append("item names too close")
    amts = [doc.amount(i) for i in c.items]
    if len(set(amts)) != len(amts):
        errs.append("amounts not distinct")
    tot = doc.total(c)
    if tot != doc.subtotal(c) + doc.tax(c) or doc.subtotal(c) != sum(amts, Decimal(0)):
        errs.append("arithmetic")
    labels = [o for g in c.groups for o in g.options]
    if len(set(labels)) != len(labels):
        errs.append("option labels not unique")
    if any(not 0 <= g.ticked < len(g.options) for g in c.groups):
        errs.append("tick index")
    if sum(amts[i] for i in c.targets.subset) in doc.printed_money(c):
        errs.append("subset sum equals a printed value")
    a, b = c.targets.diff
    if not amts[a] > amts[b]:
        errs.append("difference order")
    W, H, slots = doc.layout(c, style)
    for fnt in doc.FONTS:                       # nothing overflows its slot in ANY font
        for sl in slots:
            if sl.kind == "text" and doc.text_mm(sl.text, sl.pt, sl.bold, fnt) > sl.w + 1e-6:
                errs.append(f"overflow {sl.key} in {fnt}")
                break
    if max(sl.y + sl.h for sl in slots) > H - 6:
        errs.append("content runs off the page")
    return CheckResult("spec_consistency", not errs, {"errors": errs[:5]})


def _slot_points(sl: doc.Slot, n: int = 5) -> tuple[np.ndarray, np.ndarray]:
    us, vs = np.meshgrid(np.linspace(sl.x, sl.x + sl.w, n), np.linspace(sl.y, sl.y + sl.h, 3))
    return us.ravel(), vs.ravel()


def rectify(s: geo.Scene, photo: np.ndarray, rect: tuple[int, int, int, int]) -> np.ndarray:
    """Photo resampled onto the texel grid of rect (texel centres), float32, same channels."""
    x0, y0, x1, y1 = rect
    us = (np.arange(x0, x1) + 0.5) / doc.PPM
    vs = (np.arange(y0, y1) + 0.5) / doc.PPM
    U, V = np.meshgrid(us, vs)
    q = geo.project(s, geo.world(s, U, V)) - 0.5
    return cv2.remap(photo, q[..., 0].astype(np.float32), q[..., 1].astype(np.float32),
                     cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _corr(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    d = np.sqrt((a * a).sum() * (b * b).sum())
    return float((a * b).sum() / d) if d > 1e-9 else 0.0


def tile_corr(photo: np.ndarray, clean: np.ndarray, tile: int = 32) -> float:
    """Correlation in 32-texel-wide tiles (absorbs a separate gain and offset per tile, i.e.
    shading and shadow edges), weighted by the clean tile's variance."""
    num = den = 0.0
    for x in range(0, clean.shape[1], tile):
        c = clean[:, x:x + tile]
        w = float(c.var())
        if w < 4.0:
            continue
        num += w * _corr(photo[:, x:x + tile], c)
        den += w
    return num / den if den else 0.0


def check_all(s, r) -> list[CheckResult]:
    """s: Doc3dSpec, r: Render with aux['uv'] (dict from geometry.uv_map at full resolution)."""
    c, style, sc = s.content, s.style, s.scene
    out = [spec_consistency(c, style)]
    W, H, slots = doc.layout(c, style)
    by_key = {sl.key: sl for sl in slots}
    q = {k: m for k, m in queried(c).items() if k in by_key}
    img = np.asarray(r.image).astype(np.float32)
    uvm = r.aux["uv"]
    Hh, Ww = img.shape[:2]
    page_frac = float(uvm["page"].mean())
    out.append(CheckResult("render_ok", (Ww, Hh) == tuple(sc.res) and 0.3 <= page_frac <= 0.95,
                           {"size": [Ww, Hh], "page_frac": page_frac}))
    corners = geo.project(sc, geo.world(sc, [0, W, W, 0], [0, 0, H, H]))
    m = 8
    cin = bool(((corners[:, 0] >= m) & (corners[:, 0] <= Ww - m) & (corners[:, 1] >= m)
                & (corners[:, 1] <= Hh - m)).all())
    out.append(CheckResult("page_corners_in_frame", cin or s.level == 2, {"corners": corners.tolist()}))
    # boxes in frame (4 px margin) and ink visibility
    tex = np.asarray(doc.render_texture(W, H, slots, style), np.float32)  # from the spec, not aux
    bad_frame, bad_vis, cap_px, tick_px = [], [], [], []
    for k in q:
        sl = by_key[k]
        us, vs = _slot_points(sl)
        p = geo.project(sc, geo.world(sc, us, vs))
        if not ((p[:, 0] >= 4) & (p[:, 0] <= Ww - 4) & (p[:, 1] >= 4) & (p[:, 1] <= Hh - 4)).all():
            bad_frame.append(k)
        x0, y0, x1, y1 = doc.slot_px(sl)
        ys, xs = np.nonzero(tex[y0:y1, x0:x1] < 128)
        if len(xs):
            uu, vv = (xs[::2] + x0 + 0.5) / doc.PPM, (ys[::2] + y0 + 0.5) / doc.PPM
            if not geo.visible(sc, uvm, uu, vv).all():
                bad_vis.append(k)
        # projected heights from the local Jacobian along v (cap height) and u
        cx, cy = sl.x + sl.w / 2, sl.y + 0.3 * sl.h
        for ux in (sl.x + 0.5, cx, sl.x + sl.w - 0.5):
            hh = doc.BOX_MM if sl.kind == "box" else doc.CAP_MM
            a = geo.project(sc, geo.world(sc, [ux, ux, ux + hh], [cy, cy + hh, cy]))
            dv, du = np.linalg.norm(a[1] - a[0]), np.linalg.norm(a[2] - a[0])
            (tick_px if sl.kind == "box" else cap_px).append(min(dv, du) if sl.kind == "box" else dv)
    out.append(CheckResult("boxes_in_frame", not bad_frame, {"failed": bad_frame}))
    out.append(CheckResult("ink_visible", not bad_vis, {"failed": bad_vis}))
    near = [k for k in q for vf, _ in sc.folds
            if by_key[k].y - FOLD_CLEAR_MM < vf < by_key[k].y + by_key[k].h + FOLD_CLEAR_MM]
    out.append(CheckResult("fold_clear", not near, {"failed": near}))
    mc, mt = min(cap_px, default=99.0), min(tick_px, default=99.0)
    out.append(CheckResult("min_text_height", mc >= MIN_CAP_PX and mt >= MIN_TICK_PX,
                           {"min_cap_px": mc, "min_tick_px": mt}))
    if bad_frame:  # rectifying out-of-frame slots is meaningless
        out += [CheckResult("contrast_and_glare", False, {"skipped": "out of frame"}),
                CheckResult("crop_identity", False, {"skipped": "out of frame"})]
        return out
    # contrast and glare per character cell, crop identity per answer slot
    gray = img @ np.array([0.299, 0.587, 0.114], np.float32)
    low_c, glare, ident_fail, ncc_min, delta_min = [], [], [], 1.0, 1.0
    for k, mut in q.items():
        sl = by_key[k]
        rect = doc.slot_px(sl)
        x0, y0, x1, y1 = rect
        clean = tex[y0:y1, x0:x1]
        rgb = rectify(sc, img, rect)
        g = rgb @ np.array([0.299, 0.587, 0.114], np.float32)
        ink = clean < 100
        paper = (clean > 240) & ~(cv2.dilate(ink.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        cw = max(8, round(0.9 * doc.CAP_MM * doc.PPM))
        for x in range(0, clean.shape[1], cw):
            ik = ink[:, x:x + cw]
            if ik.sum() < 5:
                continue
            pp = paper[:, max(0, x - cw):x + 2 * cw]
            if pp.sum() < 10:
                continue
            con = float(g[:, max(0, x - cw):x + 2 * cw][pp].mean() - g[:, x:x + cw][ik].mean())
            sat = float((rgb[:, x:x + cw].max(-1) >= 250).mean())
            if con < MIN_CONTRAST:
                low_c.append((k, round(con, 1)))
            if sat > MAX_SATURATED:
                glare.append((k, round(sat, 3)))
        if not mut:
            continue
        # crop identity on a 1 mm padded crop
        pad = 1.0
        prect = doc.slot_px(sl, pad)
        px0, py0, px1, py1 = prect
        pclean = tex[py0:py1, px0:px1]
        pg = rectify(sc, gray, prect)
        # mutant page crop = page crop + (slot alone with the mutant - slot alone), so neighbours
        # inside the pad (table rules) stay identical and only the answer token differs
        alone = np.asarray(doc.render_slot(sl, style, pad), np.float32)
        if sl.kind == "box":
            alts = [doc.render_slot(sl, style, pad, ticked=not sl.ticked)]
        else:
            alts = [doc.render_slot(sl, style, pad, text=t) for t in mutants(sl.text)]
        muts = [np.clip(pclean + np.asarray(a, np.float32) - alone, 0, 255) for a in alts]
        blurred = {sg: cv2.GaussianBlur(pclean, (0, 0), sg) for sg in SIGMAS}
        ncc, sg = max((tile_corr(pg, b), sg) for sg, b in blurred.items())
        ncc_min = min(ncc_min, ncc)
        d_slot = 1.0
        for mimg in muts:
            diff = np.abs(mimg - pclean) > 30
            if not diff.any():
                continue
            xs = np.nonzero(diff.any(0))[0]
            a, b = max(0, xs.min() - 4), xs.max() + 5
            mb = cv2.GaussianBlur(mimg, (0, 0), sg)
            d = _corr(pg[:, a:b], blurred[sg][:, a:b]) - _corr(pg[:, a:b], mb[:, a:b])
            d_slot = min(d_slot, d)
        delta_min = min(delta_min, d_slot)
        if ncc < TAU or d_slot < DELTA:
            ident_fail.append(k)
    out.append(CheckResult("contrast_and_glare", not low_c and not glare,
                           {"low_contrast": low_c[:5], "glare": glare[:5]}))
    out.append(CheckResult("crop_identity", not ident_fail,
                           {"failed": ident_fail, "ncc_min": ncc_min, "delta_min": delta_min}))
    return out
