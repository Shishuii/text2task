"""Page layout and texture, both pure functions of the spec.

layout(content, date_text) gives every text and checkbox box in texture px at 300 dpi. Boxes are
sized for the widest of all five fonts, so the layout (and the fit check) cannot depend on the
font knob. paint() draws the page, a crop of it, or a crop with one token changed (the mutants used
by the crop_identity gate). Gates call these again; they never read boxes from render aux.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .content import Content, amount, money, subtotal, tax, total

DPI = 300
MM = DPI / 25.4                       # texels per mm
BODY = 46                             # 11 pt at 300 dpi
CAP = 0.72                            # cap height / em, used for the text height gate
LINE = 74
BOX = 40                              # checkbox side, 3.4 mm
FONT_DIRS = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/truetype/liberation2",
             "/usr/share/fonts/truetype/liberation", "/usr/share/fonts/TTF",
             "/usr/share/fonts/dejavu", "/usr/share/fonts/liberation"]
FONT_FILES = {"DejaVu Sans": "DejaVuSans.ttf", "DejaVu Serif": "DejaVuSerif.ttf",
              "Liberation Sans": "LiberationSans-Regular.ttf",
              "Liberation Serif": "LiberationSerif-Regular.ttf",
              "Liberation Mono": "LiberationMono-Regular.ttf"}
PAGE = {"invoice": (2550, 3300), "form": (2550, 3300), "receipt": (1417, None)}
MARGIN = {"invoice": 200, "form": 200, "receipt": 60}
LABELS = {"invoice": ("Invoice No.:", "From:", "INVOICE"),
          "receipt": ("Receipt No.:", None, "RECEIPT"),
          "form": ("Form No.:", "Requesting organisation:", "ORDER REQUEST FORM")}
COLS = [("Item", 440, "l"), ("Qty", 120, "r"), ("Unit price", 300, "r"), ("Amount", 330, "r")]
GAP = 30


@lru_cache(maxsize=None)
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for d in FONT_DIRS:
        p = Path(d) / FONT_FILES[name]
        if p.exists():
            return ImageFont.truetype(str(p), size)
    raise FileNotFoundError(f"font {name} not found in {FONT_DIRS}")


@lru_cache(maxsize=4096)
def max_width(text: str, size: int) -> int:
    return int(np.ceil(max(font(f, size).getlength(text) for f in FONT_FILES)))


@dataclass(frozen=True)
class El:
    key: str
    kind: str          # text | box | rule
    text: str
    x0: int
    y0: int            # top of the line box
    x1: int
    y1: int
    size: int = BODY
    align: str = "l"
    col_w: int = 0     # width available to the text (fit check)


def layout(c: Content, date_text: str) -> tuple[tuple[int, int], dict[str, El]]:
    W, H = PAGE[c.doc_type]
    M = MARGIN[c.doc_type]
    els: dict[str, El] = {}

    def text(key, s, x, y, size=BODY, align="l", col_w=None):
        w = max_width(s, size)
        cw = col_w if col_w is not None else W - M - x
        x0, x1 = (x, x + w) if align == "l" else (x + cw - w, x + cw)
        els[key] = El(key, "text", s, x0, y, x1, y + int(size * 1.6), size, align, cw)

    no_label, issuer_label, title = LABELS[c.doc_type]
    y = M
    text("title", title, M, y, 70)
    y += 150
    lab_w = 680 if c.doc_type == "form" else 360
    if issuer_label is None:                       # receipt: store name printed alone
        text("issuer.value", c.issuer, M, y, 60)
        y += 120
    else:
        text("issuer.label", issuer_label, M, y, col_w=lab_w)
        text("issuer.value", c.issuer, M + lab_w, y)
        y += LINE
    if c.bill_to:
        text("bill_to.label", "Bill to:", M, y, col_w=lab_w)
        text("bill_to.value", c.bill_to, M + lab_w, y)
        y += LINE
    text("doc_no.label", no_label, M, y, col_w=lab_w)
    text("doc_no.value", c.doc_no, M + lab_w, y)
    y += LINE
    text("date.label", "Date:", M, y, col_w=lab_w)
    text("date.value", date_text, M + lab_w, y)
    y += LINE + 60
    xs, x = [], M
    for _, w, _ in COLS:
        xs.append(x)
        x += w + GAP
    for (name, w, al), cx in zip(COLS, xs):
        text(f"head.{name}", name, cx, y, align=al, col_w=w)
    y += LINE
    els["rule.head"] = El("rule.head", "rule", "", M, y - 12, xs[-1] + COLS[-1][1], y - 8)
    for i, it in enumerate(c.items):
        vals = [it.name, str(it.qty), money(Decimal(it.unit_price)), money(amount(it))]
        for (nm, w, al), cx, v, k in zip(COLS, xs, vals, ["name", "qty", "price", "amount"]):
            text(f"row{i}.{k}", v, cx, y, align=al, col_w=w)
        y += LINE
    els["rule.foot"] = El("rule.foot", "rule", "", M, y + 4, xs[-1] + COLS[-1][1], y + 8)
    y += 24
    rate = f"{float(c.tax_rate) * 100:g}%"
    for key, lab, val in [("subtotal", "Subtotal", subtotal(c)), ("tax", f"Tax ({rate})", tax(c)),
                          ("total", "Total", total(c))]:
        text(f"{key}.label", lab, xs[2] - 200, y, align="r", col_w=COLS[2][1] + 200)
        text(f"{key}.value", money(val), xs[3], y, align="r", col_w=COLS[3][1])
        y += LINE
    y += 60
    for j, g in enumerate(c.groups):
        text(f"g{j}.title", f"{g.title}:", M, y)
        y += LINE
        x = M
        for k, opt in enumerate(g.options):
            lw = max_width(opt, BODY)
            if x + BOX + 20 + lw > W - M:              # wrap to the next line
                x, y = M, y + LINE
            by = y + (int(BODY * 1.6) - BOX) // 2
            els[f"g{j}.o{k}.box"] = El(f"g{j}.o{k}.box", "box", "", x, by, x + BOX, by + BOX)
            text(f"g{j}.o{k}.label", opt, x + BOX + 20, y, col_w=lw)
            x += BOX + 20 + lw + 120                   # label gap 20 <= half of 120
        y += LINE + 30
    if H is None:
        H = y + M
    return (W, H), els


def option_keys(c: Content, g: int) -> list[str]:
    return [f"g{g}.o{k}.box" for k in range(len(c.groups[g].options))]


def paint(c: Content, date_text: str, font_name: str, tick: str,
          overrides: dict | None = None, rect: tuple[int, int, int, int] | None = None):
    """Grey page texture (255 paper, ink dark). overrides: {key: text} or {"tick:<g>": index}.
    rect=(x0, y0, x1, y1) paints only that crop. Returns (array uint8, ink boxes)."""
    overrides = overrides or {}
    (W, H), els = layout(c, date_text)
    ox, oy, x1, y1 = rect or (0, 0, W, H)
    img = Image.new("L", (x1 - ox, y1 - oy), 255)
    d = ImageDraw.Draw(img)
    ink: dict[str, tuple[int, int, int, int]] = {}
    ticked = {j: g.ticked for j, g in enumerate(c.groups)}
    for k, v in overrides.items():
        if k.startswith("tick:"):
            ticked[int(k[5:])] = v
    for e in els.values():
        if rect and (e.x1 < ox or e.x0 > x1 or e.y1 < oy or e.y0 > y1):
            continue
        if e.kind == "rule":
            d.rectangle([e.x0 - ox, e.y0 - oy, e.x1 - ox, e.y1 - oy], fill=40)
            continue
        if e.kind == "box":
            d.rectangle([e.x0 - ox, e.y0 - oy, e.x1 - ox - 1, e.y1 - oy - 1], outline=25, width=4)
            j, k = int(e.key[1:e.key.index(".")]), int(e.key.split(".")[1][1:])
            if ticked[j] == k:
                a, b, s = e.x0 - ox, e.y0 - oy, BOX
                if tick == "x":
                    d.line([a + 8, b + 8, a + s - 9, b + s - 9], fill=20, width=6)
                    d.line([a + 8, b + s - 9, a + s - 9, b + 8], fill=20, width=6)
                else:
                    d.line([a + 7, b + s // 2, a + s // 2 - 3, b + s - 9, a + s - 6, b + 6],
                           fill=20, width=6, joint="curve")
            ink[e.key] = (e.x0, e.y0, e.x1, e.y1)
            continue
        s = overrides.get(e.key, e.text)
        f = font(font_name, e.size)
        base = e.y0 + int(e.size * 1.15)
        ax = e.x0 if e.align == "l" else e.x1
        anchor = "ls" if e.align == "l" else "rs"
        d.text((ax - ox, base - oy), s, fill=20, font=f, anchor=anchor)
        bx = d.textbbox((ax, base), s, font=f, anchor=anchor)
        ink[e.key] = (bx[0] - 1, bx[1] - 1, bx[2] + 1, bx[3] + 1)
    return np.asarray(img), ink
