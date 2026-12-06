"""Shared helpers for 2D generators: degradations and classical measurement of drawn indicators.

Every helper is deterministic. Measurement helpers read the final (degraded) image, never the
drawing code, so a gate built on them checks what a model actually sees.
"""
from __future__ import annotations

import io
import math

import numpy as np
from PIL import Image, ImageFilter, ImageFont

# One font everywhere: Aileron, bundled with Pillow and released into the public domain (CC0).
def font(size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=max(6, int(round(size))))


def degrade(img: Image.Image, blur: float = 0.0, jpeg_quality: int = 95,
            noise_sd: float = 0.0, seed: int = 0) -> Image.Image:
    """Nuisance only: Gaussian blur, additive noise, JPEG round trip. Never changes an answer."""
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    if noise_sd > 0:
        a = np.asarray(img).astype(np.float32)
        a += np.random.default_rng(seed).normal(0, noise_sd, a.shape)
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=jpeg_quality)
    return Image.open(io.BytesIO(buf.getvalue())).convert("RGB")


def contrast_map(img: Image.Image, fg: tuple, bg: tuple) -> np.ndarray:
    """Per pixel, how far it has moved from colour `bg` towards colour `fg` (0 = bg, 1 = fg)."""
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    f, b = np.asarray(fg, np.float32), np.asarray(bg, np.float32)
    d = f - b
    return np.clip(((a - b) @ d) / float(d @ d), 0.0, 1.5)


def polar(cx: float, cy: float, theta_deg: float, r: float) -> tuple[float, float]:
    """Point at angle theta (degrees clockwise from 12 o'clock) and radius r."""
    t = math.radians(theta_deg)
    return cx + r * math.sin(t), cy - r * math.cos(t)


def ray_profile(m: np.ndarray, cx: float, cy: float, r0: float, r1: float,
                step_deg: float = 0.25, n_r: int = 24) -> tuple[np.ndarray, np.ndarray]:
    """Mean of map `m` along rays from (cx, cy) between radii r0 and r1, for every angle."""
    thetas = np.arange(0.0, 360.0, step_deg)
    radii = np.linspace(r0, r1, n_r)
    t = np.radians(thetas)[:, None]
    xs = np.clip((cx + radii[None, :] * np.sin(t)).round().astype(int), 0, m.shape[1] - 1)
    ys = np.clip((cy - radii[None, :] * np.cos(t)).round().astype(int), 0, m.shape[0] - 1)
    return thetas, m[ys, xs].mean(axis=1)


def peak_angle(thetas: np.ndarray, prof: np.ndarray, smooth_deg: float,
               exclude: list[tuple[float, float]] = ()) -> float:
    """Angle of the widest strong peak: box-smooth (circular), mask excluded arcs, take the
    argmax, then refine with the centroid of the raw profile above half the peak height."""
    step = thetas[1] - thetas[0]
    k = max(1, int(round(smooth_deg / step)))
    padded = np.concatenate([prof[-k:], prof, prof[:k]])
    sm = np.convolve(padded, np.ones(k) / k, mode="same")[k:-k]
    for centre, half in exclude:
        sm[np.abs((thetas - centre + 180) % 360 - 180) <= half] = -1
    i = int(sm.argmax())
    c = thetas[i]
    w = np.abs((thetas - c + 180) % 360 - 180) <= smooth_deg
    p = np.where(w, prof, 0.0)
    p = np.where(p >= 0.5 * p.max(), p, 0.0)
    rel = (thetas - c + 180) % 360 - 180
    return float((c + (rel * p).sum() / max(p.sum(), 1e-9)) % 360)


def ang_err(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)
