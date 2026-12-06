"""Document content, layout and texture for doc_3d (design modules content.py, layout.py and
texture.py of runs/20261206-190920/design.json, kept in one file).

Content comes from a semantic RNG stream; the font, tick style and date format are nuisance and
come from the scene stream, so they can never change an answer. layout() is a pure function of
the content: every slot position is fixed in millimetres and sized for the widest font
(Liberation Mono), so changing the font never moves a slot or makes text overflow.
"""
from __future__ import annotations

import random
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel

DPI = 150
PPM = DPI / 25.4                       # texture px per mm
BODY_PT, TITLE_PT = 11, 18
CAP_MM = 0.72 * BODY_PT * 25.4 / 72    # cap height of body text, about 2.8 mm
ROW_MM = 7.5
BOX_MM = 5.0                           # checkbox square
FONT_DIR = Path("/usr/share/fonts/truetype")
FONTS = {
    "DejaVu Sans": ("dejavu/DejaVuSans.ttf", "dejavu/DejaVuSans-Bold.ttf"),
    "DejaVu Serif": ("dejavu/DejaVuSerif.ttf", "dejavu/DejaVuSerif-Bold.ttf"),
    "Liberation Sans": ("liberation/LiberationSans-Regular.ttf", "liberation/LiberationSans-Bold.ttf"),
    "Liberation Serif": ("liberation/LiberationSerif-Regular.ttf", "liberation/LiberationSerif-Bold.ttf"),
    "Liberation Mono": ("liberation/LiberationMono-Regular.ttf", "liberation/LiberationMono-Bold.ttf"),
}
ID_CHARS = "ACDEFHJKMNPRTUVWXY34679"   # no O/0, I/l/1, S/5, B/8, G/6, Z/2
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
SYL = ["ka", "lo", "ver", "mi", "dra", "sen", "tal", "qu", "ro", "bel", "nor", "vi", "zan",
       "pe", "mar", "lu", "fen", "tor", "ga", "shi", "el", "dor", "ny", "cas"]
SUFFIX = ["Supply", "Trading", "Works", "Goods", "Partners", "Studio", "Depot", "Labs"]
BLOCKLIST = {"kaloo", "vermi", "mira", "lumar", "tesla", "sony", "dell", "nokia", "volvo",
             "zara", "lego", "ikea", "bosch", "canon"}
ITEMS = ["Copper wire", "Desk lamp", "Paper ream", "Ink cartridge", "Stapler", "Wall clock",
         "Cable ties", "Hand soap", "Glass jar", "Tea towel", "Notebook", "Push pins",
         "Floor mat", "Dish rack", "Rain jacket", "Tape roll", "Hex keys", "Seed packet",
         "Flower pot", "Water filter", "Bike pump", "Coat hook", "Door wedge", "Paint brush",
         "Garden hose", "Wool socks", "Bread knife", "Oven mitt", "Pillow case", "Tool belt",
         "Lunch box", "Phone stand", "Wax candle", "Sponge pack", "Map pins", "Chalk set"]
POOLS = {"Payment method": ["Bank transfer", "Card", "Cheque", "Cash"],
         "Paid by": ["Cash", "Debit card", "Voucher", "Mobile pay"],
         "Delivery": ["Standard", "Express", "Pickup", "Courier"],
         "Priority": ["Low", "Normal", "High", "Urgent"],
         "Approved": ["Yes", "No"]}
N_ROWS = [(3, 5), (3, 8), (6, 12)]
N_OPTS = [(2, 3), (3, 4), (3, 4)]
DOC_TITLE = {"invoice": "INVOICE", "form": "ORDER REQUEST FORM"}
NO_LABEL = {"invoice": "Invoice No.", "receipt": "Receipt No.", "form": "Form No."}
ISSUER_Q = {"invoice": "name of the company issuing the invoice", "receipt": "store name",
            "form": "requesting organisation"}


class Item(BaseModel):
    name: str
    qty: int
    unit: str          # Decimal as string, e.g. "12.50"


class Group(BaseModel):
    label: str
    options: list[str]
    ticked: int        # index of the single ticked option


class Targets(BaseModel):
    text_field: str              # doc_no | issuer | date
    lookup_item: int
    lookup_col: str              # qty | unit
    subset: list[int]
    diff: tuple[int, int]        # Amount(a) > Amount(b)
    check_group: int
    check_option: int
    choice_group: int


class Content(BaseModel):
    doc_type: str
    issuer: str
    bill_to: str
    doc_no: str
    date: str                    # YYYY-MM-DD
    items: list[Item]
    tax_rate: str                # percent, e.g. "7.25"; "0" for forms
    groups: list[Group]
    targets: Targets


class Style(BaseModel):            # nuisance: never feeds an answer
    font: str
    tick: str                    # x | check
    date_format: str


def money(d: Decimal) -> str:
    return f"${d:,.2f}"


def amount(it: Item) -> Decimal:
    return it.qty * Decimal(it.unit)


def subtotal(c: Content) -> Decimal:
    return sum((amount(i) for i in c.items), Decimal("0"))


def tax(c: Content) -> Decimal:
    return (subtotal(c) * Decimal(c.tax_rate) / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)


def total(c: Content) -> Decimal:
    return subtotal(c) + tax(c)


def printed_money(c: Content) -> set[Decimal]:
    vals = {amount(i) for i in c.items} | {Decimal(i.unit) for i in c.items} | {total(c)}
    return vals | ({subtotal(c), tax(c)} if c.doc_type != "form" else set())


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _company(rng: random.Random, avoid: set[str]) -> str:
    while True:
        stem = "".join(rng.choice(SYL) for _ in range(rng.randint(2, 3)))
        if len(stem) < 5 or len(stem) > 9 or stem in BLOCKLIST or any(b in stem for b in BLOCKLIST):
            continue
        name = f"{stem.capitalize()} {rng.choice(SUFFIX)}"
        if name not in avoid:
            return name


def format_date(iso: str, fmt: str) -> str:
    y, m, d = (int(x) for x in iso.split("-"))
    if fmt == "YYYY-MM-DD":
        return iso
    if fmt == "D Mon YYYY":
        return f"{d} {MONTHS[m - 1][:3]} {y}"
    return f"{MONTHS[m - 1]} {d}, {y}"


def sample_content(rng: random.Random, level: int) -> Content:
    doc_type = rng.choice(["invoice", "receipt", "form"])
    n = rng.randint(*N_ROWS[level])
    names: list[str] = []
    for nm in rng.sample(ITEMS, len(ITEMS)):
        if all(edit_distance(nm.lower(), o.lower()) >= 4 for o in names):
            names.append(nm)
        if len(names) == n:
            break
    items: list[Item] = []
    seen: set[Decimal] = set()
    for nm in names:
        while True:
            it = Item(name=nm, qty=rng.randint(1, 40),
                      unit=f"{Decimal(rng.randint(100, 9999)) / 100:.2f}")
            if amount(it) not in seen and Decimal(it.unit) not in seen:
                seen |= {amount(it), Decimal(it.unit)}
                items.append(it)
                break
    issuer = _company(rng, set())
    bill_to = _company(rng, {issuer})
    prefix = {"invoice": "INV-", "receipt": "R-", "form": "F-"}[doc_type]
    doc_no = prefix + "".join(rng.choice(ID_CHARS) for _ in range(6))
    date = f"{rng.randint(2019, 2025)}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
    tax_rate = "0" if doc_type == "form" else f"{rng.randint(20, 40) * Decimal('0.25'):.2f}"
    labels = {"invoice": ["Payment method"], "receipt": ["Paid by"],
              "form": ["Delivery", "Priority", "Approved"][:rng.randint(2, 3)]}[doc_type]
    lo, hi = N_OPTS[level]
    groups = []
    for lab in labels:
        pool = POOLS[lab]
        k = min(len(pool), rng.randint(lo, hi))
        chosen = set(rng.sample(pool, k))
        opts = [o for o in pool if o in chosen]
        groups.append(Group(label=lab, options=opts, ticked=rng.randrange(len(opts))))
    # targets (semantic stream, so balance is decided before any nuisance)
    cg = rng.randrange(len(groups))
    g = groups[cg]
    if rng.random() < 0.5:
        co = g.ticked
    else:
        co = rng.choice([i for i in range(len(g.options)) if i != g.ticked])
    c = Content(doc_type=doc_type, issuer=issuer, bill_to=bill_to, doc_no=doc_no, date=date,
                items=items, tax_rate=tax_rate, groups=groups,
                targets=Targets(text_field=rng.choice(["doc_no", "issuer", "date"]),
                                lookup_item=rng.randrange(n), lookup_col=rng.choice(["qty", "unit"]),
                                subset=[], diff=(0, 1), check_group=cg, check_option=co,
                                choice_group=rng.randrange(len(groups))))
    printed = printed_money(c)
    for _ in range(100):
        k = rng.randint(2, min(3, n - 1))
        sub = sorted(rng.sample(range(n), k))
        if sum(amount(items[i]) for i in sub) not in printed:
            break
    a, b = rng.sample(range(n), 2)
    if amount(items[a]) < amount(items[b]):
        a, b = b, a
    c.targets.subset, c.targets.diff = sub, (a, b)
    return c


# ---------------------------------------------------------------- layout (pure, mm)

class Slot(BaseModel):
    key: str
    kind: str          # text | box
    text: str = ""
    x: float           # mm, left edge of the slot
    y: float           # mm, top edge
    w: float
    h: float
    align: str = "l"
    pt: float = BODY_PT
    bold: bool = False
    ticked: bool = False


@lru_cache(maxsize=None)
def font(name: str, pt: float, bold: bool) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / FONTS[name][int(bold)]), round(pt / 72 * DPI))


def text_mm(text: str, pt: float, bold: bool, fnt: str | None = None) -> float:
    """Width in mm in font fnt, or in the widest of all fonts when fnt is None."""
    names = [fnt] if fnt else list(FONTS)
    return max(font(n, pt, bold).getlength(text) for n in names) / PPM


def page_size_mm(c: Content) -> tuple[float, float]:
    return {"invoice": (210.0, 297.0), "form": (215.9, 279.4)}.get(c.doc_type, (118.0, 0.0))


def layout(c: Content, style: Style) -> tuple[float, float, list[Slot]]:
    """Page width, height (mm) and every slot. style only changes the TEXT of the date slot
    (format), never a position: positions depend on the content alone."""
    W, H = page_size_mm(c)
    receipt = c.doc_type == "receipt"
    m = 8.0 if receipt else 18.0
    s: list[Slot] = []
    y = m
    lh = 1.6 * CAP_MM + 2.5          # header line height

    def text(key, t, x, y, w, align="l", pt=BODY_PT, bold=False):
        s.append(Slot(key=key, kind="text", text=t, x=x, y=y, w=w, h=pt / 72 * 25.4 * 1.25,
                      align=align, pt=pt, bold=bold))

    inner = W - 2 * m
    if receipt:
        text("issuer", c.issuer, m, y, inner, pt=TITLE_PT, bold=True)
    else:
        text("title", DOC_TITLE[c.doc_type], m, y, inner, pt=TITLE_PT, bold=True)
    y += 13
    rows =[("doc_no", NO_LABEL[c.doc_type] + ":", c.doc_no),
            ("date", "Date:", format_date(c.date, style.date_format))]
    if c.doc_type == "invoice":
        rows = [("issuer", "From:", c.issuer), ("bill_to", "Bill to:", c.bill_to)] + rows
    if c.doc_type == "form":
        rows += [("issuer", "Requesting organisation:", c.issuer)]
    lab_w = max(text_mm(lab, BODY_PT, True) for _, lab, _ in rows) + 4.0
    for key, lab, val in rows:
        text(key + "_label", lab, m, y, lab_w - 2, bold=True)
        text(key, val, m + lab_w, y, inner - lab_w)
        y += lh
    y += 5
    # item table: Item | Qty | Unit price | Amount, widths for the widest font
    wq, wu, wa = 12.0, 26.0, 27.0
    wi = inner - wq - wu - wa
    xs = [m, m + wi, m + wi + wq, m + wi + wq + wu]
    ws = [wi, wq, wu, wa]
    for j, (hd, al) in enumerate([("Item", "l"), ("Qty", "r"), ("Unit price", "r"), ("Amount", "r")]):
        text(f"head_{j}", hd, xs[j], y, ws[j] - (2 if j < 3 else 0), al, bold=True)
    y += ROW_MM
    s.append(Slot(key="rule_top", kind="rule", x=m, y=y - 2.0, w=inner, h=0.3))
    for i, it in enumerate(c.items):
        vals = [it.name, str(it.qty), money(Decimal(it.unit)), money(amount(it))]
        for j, v in enumerate(vals):
            text(f"row{i}_{j}", v, xs[j], y, ws[j] - (2 if j < 3 else 0), "l" if j == 0 else "r")
        y += ROW_MM
    s.append(Slot(key="rule_bot", kind="rule", x=m, y=y - 2.0, w=inner, h=0.3))
    lines = [("total", "Total", total(c))]
    if c.doc_type != "form":
        lines = [("subtotal", "Subtotal", subtotal(c)),
                 ("tax", f"Tax ({Decimal(c.tax_rate).normalize():f}%)", tax(c))] + lines
    for key, lab, val in lines:
        text(key + "_label", lab, xs[1], y, wq + wu - 2, "r", bold=key == "total")
        text(key, money(val), xs[3], y, wa, "r", bold=key == "total")
        y += ROW_MM
    y += 5
    for gi, g in enumerate(c.groups):
        text(f"g{gi}_label", g.label + ":", m, y, inner, bold=True)
        y += ROW_MM
        x = m
        for oi, opt in enumerate(g.options):
            ow = text_mm(opt, BODY_PT, False)        # widest font
            if receipt:
                x = m
            s.append(Slot(key=f"g{gi}_o{oi}_box", kind="box", x=x, y=y, w=BOX_MM, h=BOX_MM,
                          ticked=oi == g.ticked))
            text(f"g{gi}_o{oi}", opt, x + BOX_MM + 1.5, y + 0.2, ow + 1)
            if receipt:
                y += ROW_MM
            else:
                x += BOX_MM + 1.5 + ow + 9.0
        if not receipt:
            y += ROW_MM
        y += 3
    if receipt:
        H = y + m
    return W, H, s


# ---------------------------------------------------------------- texture (PIL, exact)

def tex_size(W: float, H: float) -> tuple[int, int]:
    return round(W * PPM), round(H * PPM)


def slot_px(sl: Slot, pad: float = 0.0) -> tuple[int, int, int, int]:
    """Integer texel rectangle (x0, y0, x1, y1) of a slot plus a pad in mm."""
    p = round(pad * PPM)
    return (round(sl.x * PPM) - p, round(sl.y * PPM) - p,
            round((sl.x + sl.w) * PPM) + p, round((sl.y + sl.h) * PPM) + p)


def draw_slot(d: ImageDraw.ImageDraw, sl: Slot, style: Style, ox: int = 0, oy: int = 0,
              text: str | None = None, ticked: bool | None = None) -> None:
    X, Y = round(sl.x * PPM) - ox, round(sl.y * PPM) - oy
    if sl.kind == "rule":
        d.rectangle([X, Y, X + sl.w * PPM, Y + sl.h * PPM], fill=40)
        return
    if sl.kind == "box":
        S = round(sl.w * PPM)
        d.rectangle([X, Y, X + S, Y + S], outline=20, width=max(2, round(0.35 * PPM)))
        if sl.ticked if ticked is None else ticked:
            w = max(3, round(0.55 * PPM))
            p = 0.22 * S
            if style.tick == "x":
                d.line([X + p, Y + p, X + S - p, Y + S - p], fill=15, width=w)
                d.line([X + p, Y + S - p, X + S - p, Y + p], fill=15, width=w)
            else:
                d.line([(X + p, Y + 0.55 * S), (X + 0.42 * S, Y + S - p), (X + S - p, Y + p)],
                       fill=15, width=w, joint="curve")
        return
    t = sl.text if text is None else text
    f = font(style.font, sl.pt, sl.bold)
    if sl.align == "r":
        X += round(sl.w * PPM - f.getlength(t))
    d.text((X, Y), t, fill=20, font=f)


def render_texture(W: float, H: float, slots: list[Slot], style: Style,
                   overrides: dict[str, str] | None = None,
                   toggles: set[str] | None = None) -> Image.Image:
    """Grey page texture. overrides/toggles exist only for the negative tests (tampered pages)."""
    img = Image.new("L", tex_size(W, H), 250)
    d = ImageDraw.Draw(img)
    overrides, toggles = overrides or {}, toggles or set()
    for sl in slots:
        draw_slot(d, sl, style, text=overrides.get(sl.key),
                  ticked=(not sl.ticked) if sl.key in toggles else None)
    return img


def render_slot(sl: Slot, style: Style, pad: float, text: str | None = None,
                ticked: bool | None = None) -> Image.Image:
    """One slot alone on a pad-mm margin; identical to the crop of the full page texture
    because slots never overlap."""
    x0, y0, x1, y1 = slot_px(sl, pad)
    img = Image.new("L", (x1 - x0, y1 - y0), 250)
    draw_slot(ImageDraw.Draw(img), sl, style, x0, y0, text, ticked)
    return img
