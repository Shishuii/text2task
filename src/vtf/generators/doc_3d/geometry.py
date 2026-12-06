"""Numpy model of the doc_3d scene: the deformed page mesh, pinhole camera, props and lights.

World units are millimetres. The flat page lies in the XY plane with its top edge at +Y and the
viewer side at +Z; texture coordinate (u, v) in mm runs right and down from the top-left corner.
Curl and folds bend the page about lines of constant v, so the surface is an extrusion along X of
a curve in the YZ plane, and every strip between two consecutive v grid lines is an exact plane.
That gives an exact per-pixel UV map by ray casting each pixel into its strip.

The same vertex grid and camera matrix are handed to Blender (blender_scene.py), so the analytic
UV map, the visibility precheck and the photo share one geometry. The design's float UV AOV from
Blender is replaced by this map; crop_identity on the photo is what verifies the registration, so
a mismatch drops a scene instead of producing a wrong answer.
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from pydantic import BaseModel

DESK_Z = -0.3


class Prop(BaseModel):
    center: tuple[float, float]
    half: tuple[float, float]
    height: float
    z0: float
    rot_deg: float
    color: tuple[float, float, float]


class Light(BaseModel):
    pos: tuple[float, float, float]      # mm
    power: float                         # relative intensity at 1 m (preview); W in Blender
    size: float                          # mm
    color: tuple[float, float, float]


class Scene(BaseModel):
    page_w: float
    page_h: float
    res: tuple[int, int]                 # image width, height
    bend_deg: float
    folds: list[tuple[float, float]]     # (v mm, angle deg)
    lens_mm: float
    cam_pos: tuple[float, float, float]
    cam_target: tuple[float, float, float]
    cam_roll: float
    lights: list[Light]
    ambient: float
    roughness: float
    clearcoat: float
    paper_tint: tuple[float, float, float]
    desk_color_a: tuple[float, float, float]
    desk_color_b: tuple[float, float, float]
    desk_grain: float
    props: list[Prop]
    blur: float
    jpeg_quality: int
    noise: float
    samples: int


# ---------------------------------------------------------------- page curve

def v_grid(s: Scene, step: float = 1.0) -> np.ndarray:
    vs = set(np.round(np.arange(0.0, s.page_h, step), 6).tolist()) | {round(s.page_h, 6)}
    vs |= {round(v, 6) for v, _ in s.folds}
    return np.array(sorted(vs))


def curve(s: Scene) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """v grid and the page cross-section Y(v), Z(v); arc length equals v (isometric)."""
    vs = v_grid(s)
    R = s.page_h / math.radians(s.bend_deg) if s.bend_deg > 0 else None
    mid = 0.5 * (vs[1:] + vs[:-1])
    th = (mid - s.page_h / 2) / R if R else np.zeros_like(mid)
    for vf, ang in s.folds:
        th = th + math.radians(ang) * (mid > vf)
    dv = np.diff(vs)
    Y = np.concatenate([[0.0], np.cumsum(-np.cos(th) * dv)])
    Z = np.concatenate([[0.0], np.cumsum(np.sin(th) * dv)])
    Yc, Zc = np.interp(s.page_h / 2, vs, Y), np.interp(s.page_h / 2, vs, Z)
    return vs, Y - Yc, Z - Z.min()


def world(s: Scene, u, v, cv=None) -> np.ndarray:
    vs, Y, Z = cv if cv is not None else curve(s)
    u, v = np.asarray(u, float), np.asarray(v, float)
    return np.stack([u - s.page_w / 2, np.interp(v, vs, Y), np.interp(v, vs, Z)], -1)


# ---------------------------------------------------------------- camera

def cam_axes(s: Scene) -> np.ndarray:
    """3x3 matrix whose ROWS are the camera x (right), y (up), z (back) axes in world."""
    C, T = np.array(s.cam_pos), np.array(s.cam_target)
    f = (T - C) / np.linalg.norm(T - C)
    x = np.cross(f, [0.0, 1.0, 0.0])
    x /= np.linalg.norm(x)
    y = np.cross(-f, x)
    r = math.radians(s.cam_roll)
    x, y = math.cos(r) * x + math.sin(r) * y, -math.sin(r) * x + math.cos(r) * y
    return np.stack([x, y, -f])


def focal_px(s: Scene) -> float:
    return s.lens_mm / 36.0 * max(s.res)       # Blender sensor_fit AUTO, 36 mm sensor


def project(s: Scene, P: np.ndarray, Rm=None) -> np.ndarray:
    """World points (..., 3) -> continuous image coords (..., 2); pixel i spans [i, i+1]."""
    Rm = cam_axes(s) if Rm is None else Rm
    d = (P - np.array(s.cam_pos)) @ Rm.T
    f, (W, H) = focal_px(s), s.res
    z = np.maximum(-d[..., 2], 1e-6)
    return np.stack([W / 2 + f * d[..., 0] / z, H / 2 - f * d[..., 1] / z], -1)


def rays(s: Scene, scale: float = 1.0) -> tuple[np.ndarray, int, int]:
    W, H = round(s.res[0] * scale), round(s.res[1] * scale)
    f = focal_px(s) * scale
    xs = (np.arange(W) + 0.5 - W / 2) / f
    ys = -(np.arange(H) + 0.5 - H / 2) / f
    X, Yy = np.meshgrid(xs, ys)
    dc = np.stack([X, Yy, -np.ones_like(X)], -1)
    return dc @ cam_axes(s), W, H


# ---------------------------------------------------------------- UV map

def _props_hit(s: Scene, D: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Nearest prop hit distance (inf if none) and prop index per ray."""
    C = np.array(s.cam_pos)
    best = np.full(D.shape[:-1], np.inf)
    idx = np.full(D.shape[:-1], -1)
    for k, p in enumerate(s.props):
        a = math.radians(p.rot_deg)
        R = np.array([[math.cos(a), math.sin(a), 0], [-math.sin(a), math.cos(a), 0], [0, 0, 1]])
        o = R @ (C - np.array([p.center[0], p.center[1], 0.0]))
        d = D @ R.T
        lo = np.array([-p.half[0], -p.half[1], p.z0])
        hi = np.array([p.half[0], p.half[1], p.z0 + p.height])
        with np.errstate(divide="ignore", invalid="ignore"):
            t1, t2 = (lo - o) / d, (hi - o) / d
        tn = np.nanmax(np.minimum(t1, t2), -1)
        tf = np.nanmin(np.maximum(t1, t2), -1)
        hit = (tf >= tn) & (tn > 0) & (tn < best)
        best[hit], idx[hit] = tn[hit], k
    return best, idx


def uv_map(s: Scene, scale: float = 1.0) -> dict:
    """Per pixel: page (u, v) in mm (NaN off the page or under a prop), a known mask (page pixels
    at least 1.5 px from a page border, prop edge or self-occlusion edge), strip normal, prop
    index and ray distance. Exact for the planar strips."""
    D, W, H = rays(s, scale)
    vs, Yc, Zc = curve(s)
    C = np.array(s.cam_pos)
    # rasterize strips far to near
    Rm = cam_axes(s)
    n = len(vs) - 1
    P0 = np.stack([np.full(n + 1, -s.page_w / 2), Yc, Zc], -1)
    P1 = P0 + [s.page_w, 0, 0]
    q0, q1 = project(s, P0, Rm) * scale, project(s, P1, Rm) * scale
    mids = 0.5 * (P0[:-1] + P1[1:])
    order = np.argsort(-np.linalg.norm(mids - C, axis=1))
    ids = np.full((H, W), -1, np.int32)
    for i in order:
        poly = np.array([q0[i], q1[i], q1[i + 1], q0[i + 1]]) - 0.5
        cv2.fillConvexPoly(ids, np.round(poly * 16).astype(np.int32), int(i), cv2.LINE_8, 4)
    on = ids >= 0
    ii = np.where(on, ids, 0)
    dv = np.diff(vs)
    evy, evz = (Yc[1:] - Yc[:-1]) / dv, (Zc[1:] - Zc[:-1]) / dv
    py, pz = Yc[:-1][ii] - C[1], Zc[:-1][ii] - C[2]
    Dx, Dy, Dz = D[..., 0], D[..., 1], D[..., 2]
    ey, ez = evy[ii], evz[ii]
    det = -Dy * ez + Dz * ey
    det = np.where(np.abs(det) < 1e-12, 1e-12, det)
    t = (-py * ez + ey * pz) / det
    b = (Dy * pz - Dz * py) / det
    u = C[0] + t * Dx + s.page_w / 2
    v = vs[:-1][ii] + b
    on &= (u >= 0) & (u <= s.page_w) & (v >= 0) & (v <= s.page_h) & (t > 0)
    tp, pid = _props_hit(s, D)
    prop = tp < np.where(on, t, np.inf)
    on &= ~prop
    u, v = np.where(on, u, np.nan), np.where(on, v, np.nan)
    # discontinuities: page border, prop edges, self-occlusion (v jumps > 3 mm between neighbours)
    vv = np.nan_to_num(v, nan=-1e6)
    jump = np.zeros_like(on)
    jump[:, 1:] |= np.abs(np.diff(vv, axis=1)) > 3
    jump[1:, :] |= np.abs(np.diff(vv, axis=0)) > 3
    known = on & ~jump
    r = max(1, round(1.5 * scale))
    known = cv2.erode(known.astype(np.uint8), np.ones((2 * r + 1, 2 * r + 1), np.uint8)) > 0
    normal = np.stack([np.zeros_like(ey), ez, -ey], -1)
    return {"u": u.astype(np.float32), "v": v.astype(np.float32), "known": known, "page": on,
            "normal": normal.astype(np.float32), "prop": np.where(prop, pid, -1),
            "t": np.where(on, t, np.where(prop, tp, np.nan)), "D": D}


def visible(s: Scene, uvm: dict, u: np.ndarray, v: np.ndarray, scale: float = 1.0,
            margin: float = 0.0) -> np.ndarray:
    """Is texture point (u, v) shown by a known pixel of uvm? margin: frame margin in px."""
    q = project(s, world(s, u, v)) * scale
    W, H = uvm["known"].shape[1], uvm["known"].shape[0]
    ok = (q[..., 0] >= margin * scale) & (q[..., 0] < W - margin * scale) \
        & (q[..., 1] >= margin * scale) & (q[..., 1] < H - margin * scale)
    c = np.clip(q[..., 0].astype(int), 0, W - 1)
    r = np.clip(q[..., 1].astype(int), 0, H - 1)
    du = np.abs(uvm["u"][r, c] - u)
    dv = np.abs(uvm["v"][r, c] - v)
    tol = 0.6 / scale
    return ok & uvm["known"][r, c] & (np.nan_to_num(du, nan=99) < tol) & (np.nan_to_num(dv, nan=99) < tol)


def mirror_angle(s: Scene, u: float, v: float) -> float:
    """Smallest angle (deg) between the camera ray mirrored at page point (u, v) and any lamp."""
    cvv = curve(s)
    P = world(s, u, v, cvv)
    e = 0.05
    Pa, Pb = world(s, u, v + e, cvv), world(s, u, v - e, cvv)
    tv = (Pa - Pb) / np.linalg.norm(Pa - Pb)
    n = np.cross([1.0, 0, 0], tv)
    n = (n if n[2] > 0 else -n) / np.linalg.norm(n)
    vw = np.array(s.cam_pos) - P
    vw /= np.linalg.norm(vw)
    r = 2 * n.dot(vw) * n - vw
    best = 180.0
    for L in s.lights:
        l = np.array(L.pos) - P
        l /= np.linalg.norm(l)
        best = min(best, math.degrees(math.acos(float(np.clip(r.dot(l), -1, 1)))))
    return best


# ---------------------------------------------------------------- lighting model

def light_terms(s: Scene, P: np.ndarray, N: np.ndarray, Vw: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Diffuse shading (..., 3) and specular highlight (...) at points P with normals N, viewed
    from direction Vw (unit, toward the camera). Shared by the preview and the precheck."""
    shade = np.full(P.shape[:-1] + (3,), s.ambient, np.float32)
    spec = np.zeros(P.shape[:-1], np.float32)
    shin = 2.0 / max(s.roughness, 0.05) ** 2
    # energy-normalised Blinn lobe: a sharp glossy highlight is brighter than the diffuse page,
    # which is what washes out print under mirror glare
    ks = (0.05 + 0.6 * s.clearcoat + 0.2 * (1 - s.roughness)) * (shin + 8) / 8
    for L in s.lights:
        l = np.array(L.pos) - P
        dist = np.linalg.norm(l, axis=-1, keepdims=True)
        l = l / dist
        fall = L.power * (1000.0 / dist[..., 0]) ** 2
        shade += (np.clip((N * l).sum(-1), 0, None) * fall)[..., None] * np.array(L.color)
        h = l + Vw
        h /= np.linalg.norm(h, axis=-1, keepdims=True)
        spec += ks * np.clip((N * h).sum(-1), 0, None) ** shin * fall
    return shade, spec


def page_light(s: Scene, u, v) -> tuple[np.ndarray, np.ndarray]:
    """Grey diffuse shading and highlight at page points (u, v), from light_terms."""
    cvv = curve(s)
    u, v = np.asarray(u, float), np.asarray(v, float)
    P = world(s, u, v, cvv)
    tv = world(s, u, v + 0.05, cvv) - world(s, u, v - 0.05, cvv)
    tv /= np.linalg.norm(tv, axis=-1, keepdims=True)
    N = np.stack([np.zeros_like(u), tv[..., 2], -tv[..., 1]], -1)
    Vw = np.array(s.cam_pos) - P
    Vw /= np.linalg.norm(Vw, axis=-1, keepdims=True)
    shade, spec = light_terms(s, P, N, Vw)
    return shade.mean(-1), spec


# ---------------------------------------------------------------- preview renderer (no Blender)

def preview(s: Scene, texture: np.ndarray, seed: int, uvm: dict | None = None) -> np.ndarray:
    """Numpy render of the scene: the texture through the exact UV map, Lambert plus a Blinn
    highlight per lamp, procedural desk and flat props, camera auto exposure. Used by the offline
    contract tests; it has no cast shadows or global illumination. Returns uint8 RGB."""
    uvm = uv_map(s) if uvm is None else uvm
    from vtf.generators.doc_3d.document import PPM
    on = uvm["page"]
    H, W = on.shape
    tex = cv2.GaussianBlur(texture.astype(np.float32), (0, 0), 0.5) / 255.0
    mx = np.nan_to_num(uvm["u"]) * PPM - 0.5
    my = np.nan_to_num(uvm["v"]) * PPM - 0.5
    alb = cv2.remap(tex, mx.astype(np.float32), my.astype(np.float32), cv2.INTER_LINEAR,
                    borderMode=cv2.BORDER_REPLICATE)
    C = np.array(s.cam_pos)
    D = uvm["D"]
    t = np.nan_to_num(uvm["t"], nan=0.0)
    # desk
    with np.errstate(divide="ignore", invalid="ignore"):
        td = (DESK_Z - C[2]) / D[..., 2]
    Pd = C + D * td[..., None]
    g = 0.5 + 0.5 * np.sin(Pd[..., 0] / s.desk_grain + 2.0 * np.sin(Pd[..., 1] / (7 * s.desk_grain)))
    desk = np.array(s.desk_color_a) * (1 - g[..., None]) + np.array(s.desk_color_b) * g[..., None]
    P = np.where(on[..., None], C + D * t[..., None], Pd)
    N = np.where(on[..., None], uvm["normal"], np.array([0.0, 0.0, 1.0], np.float32))
    Vw = -D / np.linalg.norm(D, axis=-1, keepdims=True)
    shade, spec = light_terms(s, P, N, Vw)
    base = np.where(on[..., None], alb[..., None] * np.array(s.paper_tint), desk)
    if s.props:
        pc = np.array([p.color for p in s.props] + [(0, 0, 0)])
        pr = uvm["prop"]
        base = np.where((pr >= 0)[..., None], pc[pr], base)
    img = base * shade + (spec * on)[..., None]
    # auto exposure: page white at about 0.86 of full scale
    ref = np.percentile(img[on].max(-1), 90) if on.any() else 1.0
    img = img * (0.86 / max(ref, 1e-6))
    img = np.clip(img, 0, 1) ** (1 / 1.15)
    out = (img * 255).astype(np.float32)
    return out
