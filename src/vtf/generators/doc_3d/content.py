"""doc_3d spec: fictional document content (semantic) and capture settings (nuisance).

Content comes from its own RNG stream and nuisance from another, so a font, camera or lamp change
can never alter content. Money is held as decimal strings and computed with Decimal.
"""
from __future__ import annotations

import random
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel

CHARSET = "ACDEFHJKMNPRTUVWXY34679"   # no O/0, I/l/1, S/5, B/8, G/6, Z/2
PREFIX = {"invoice": "INV", "receipt": "RCP", "form": "FRM"}
ITEMS = ["Copper elbow", "Brass hinge", "Steel bracket", "Oak shelf", "Desk lamp", "Paper ream",
         "Ink cartridge", "Cable tie pack", "Wall anchor", "Garden hose", "Paint roller",
         "Masking tape", "Drill bit set", "Socket wrench", "Safety gloves", "Work boots",
         "Coffee beans", "Green tea tin", "Olive oil", "Rice sack", "Bread loaf", "Honey jar",
         "Notebook", "Stapler", "Hole punch", "Marker set", "Whiteboard", "Floor mat",
         "Door handle", "Light bulb", "Extension cord", "Battery pack", "Water filter",
         "Hand soap", "Towel set", "Mop bucket", "Glass vase", "Picture frame", "Clay pot",
         "Seed tray", "Rain jacket", "Wool scarf", "Field guide", "Tool belt", "Spray bottle",
         "Wire spool", "Pipe clamp", "Rubber seal"]
SYL = ["bra", "vel", "mor", "tan", "quil", "dor", "sen", "lux", "rav", "pel", "nor", "kest",
       "fen", "ald", "bri", "cor", "dav", "esk", "gor", "hal", "mir", "tov", "zan", "wen"]
SUFFIX = ["Supply", "Trading", "Works", "Goods", "Depot", "Partners", "Outfitters", "Stores"]
BLOCKLIST = ["amazon", "apple", "google", "oracle", "tesla", "nike", "sony", "target", "costco",
             "walmart", "ikea", "intel", "shell", "bosch", "canon", "dell", "lego"]
TAX_RATES = ["0.05", "0.06", "0.07", "0.075", "0.08", "0.1"]
GROUPS = {  # (title, option pool); option labels are unique inside each document type
    "invoice": [("Payment method", ["Bank transfer", "Card", "Cheque", "Cash"])],
    "receipt": [("Paid by", ["Cash", "Card", "Voucher", "Mobile pay"])],
    "form": [("Delivery", ["Standard", "Express", "Collect", "Overnight"]),
             ("Priority", ["Low", "Normal", "High", "Urgent"]),
             ("Approved", ["Yes", "No", "Pending", "Deferred"])],
}
N_ROWS = [(3, 5), (3, 8), (6, 12)]
N_OPTIONS = [(2, 3), (3, 4), (3, 4)]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
CENT = Decimal("0.01")


class Item(BaseModel):
    name: str
    qty: int
    unit_price: str  # Decimal string, 2 places


class Group(BaseModel):
    title: str
    options: list[str]
    ticked: int        # single-choice: exactly one ticked option


class Content(BaseModel):
    doc_type: str
    doc_no: str
    issuer: str
    bill_to: str        # invoice only, "" otherwise
    date: str           # ISO YYYY-MM-DD
    items: list[Item]
    tax_rate: str
    groups: list[Group]


class Targets(BaseModel):
    text_field: str                 # doc_no | issuer | date
    lookup_item: int
    lookup_col: str                 # qty | unit_price
    subset: list[int]
    diff: tuple[int, int]           # Amount(a) > Amount(b)
    check_group: int
    check_option: int
    choice_group: int


def money(x: Decimal) -> str:
    return f"${x:,.2f}"


def amount(it: Item) -> Decimal:
    return (Decimal(it.unit_price) * it.qty).quantize(CENT)


def subtotal(c: Content) -> Decimal:
    return sum((amount(i) for i in c.items), Decimal("0.00"))


def tax(c: Content) -> Decimal:
    return (subtotal(c) * Decimal(c.tax_rate)).quantize(CENT, rounding=ROUND_HALF_UP)


def total(c: Content) -> Decimal:
    return subtotal(c) + tax(c)


def printed_money(c: Content) -> set[Decimal]:
    return ({amount(i) for i in c.items} | {Decimal(i.unit_price) for i in c.items}
            | {subtotal(c), tax(c), total(c)})


def edit_distance(a: str, b: str) -> int:
    a, b = a.lower(), b.lower()
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _company(rng: random.Random, avoid: str = "") -> str:
    while True:
        stem = "".join(rng.choice(SYL) for _ in range(rng.randint(2, 3))).capitalize()
        name = f"{stem} {rng.choice(SUFFIX)}"
        if name != avoid and not any(b in name.lower() for b in BLOCKLIST):
            return name


def _items(rng: random.Random, n: int) -> list[Item]:
    names: list[str] = []
    for cand in rng.sample(ITEMS, len(ITEMS)):
        if all(edit_distance(cand, o) >= 4 for o in names):
            names.append(cand)
        if len(names) == n:
            break
    items: list[Item] = []
    seen: set[Decimal] = set()
    for nm in names:
        while True:
            it = Item(name=nm, qty=rng.randint(1, 40),
                      unit_price=str(Decimal(rng.randint(100, 25000)) / 100))
            it.unit_price = f"{Decimal(it.unit_price):.2f}"
            if amount(it) not in seen:
                seen.add(amount(it))
                items.append(it)
                break
    return items


def sample_content(rng: random.Random, level: int, doc_type: str) -> tuple[Content, Targets]:
    while True:
        n = rng.randint(*N_ROWS[level])
        issuer = _company(rng)
        y, m, d = rng.randint(2023, 2026), rng.randint(1, 12), rng.randint(1, 28)
        pools = GROUPS[doc_type]
        if doc_type == "form":
            pools = pools[:rng.randint(2, 3)]
        groups = []
        for title, pool in pools:
            k = rng.randint(*N_OPTIONS[level])
            chosen = set(rng.sample(pool, k))
            opts = [o for o in pool if o in chosen]  # subset in canonical order
            groups.append(Group(title=title, options=opts, ticked=rng.randrange(k)))
        c = Content(doc_type=doc_type,
                    doc_no=f"{PREFIX[doc_type]}-" + "".join(rng.choice(CHARSET) for _ in range(6)),
                    issuer=issuer, bill_to=_company(rng, issuer) if doc_type == "invoice" else "",
                    date=f"{y:04d}-{m:02d}-{d:02d}", items=_items(rng, n),
                    tax_rate=rng.choice(TAX_RATES), groups=groups)
        printed = printed_money(c)
        subset = None
        for _ in range(30):
            k = rng.randint(2, min(3, n - 1))
            idx = sorted(rng.sample(range(n), k))
            if sum((amount(c.items[i]) for i in idx), Decimal(0)) not in printed:
                subset = idx
                break
        if subset is None:
            continue
        a, b = rng.sample(range(n), 2)
        if amount(c.items[a]) < amount(c.items[b]):
            a, b = b, a
        g = rng.randrange(len(groups))
        if rng.random() < 0.5:
            opt = groups[g].ticked
        else:
            opt = rng.choice([i for i in range(len(groups[g].options)) if i != groups[g].ticked])
        t = Targets(text_field=rng.choice(["doc_no", "issuer", "date"]),
                    lookup_item=rng.randrange(n), lookup_col=rng.choice(["qty", "unit_price"]),
                    subset=subset, diff=(a, b), check_group=g, check_option=opt,
                    choice_group=rng.randrange(len(groups)))
        return c, t


def format_date(iso: str, fmt: str) -> str:
    y, m, d = (int(p) for p in iso.split("-"))
    if fmt == "D Mon YYYY":
        return f"{d} {MONTHS[m - 1][:3]} {y}"
    if fmt == "Month D, YYYY":
        return f"{MONTHS[m - 1]} {d}, {y}"
    return iso
