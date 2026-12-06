"""Photo-variation grammar for photoreal chart variants. Every choice is nuisance: none of it may
change an answer, and the photo gate drops any image where it did. Deterministic per (scene, k)."""
from __future__ import annotations

import random

MEDIA = [  # (how the chart appears, where) ; {surface} or {room} filled below
    ("printed on a sheet of white office paper lying on {surface}", "surface"),
    ("printed on a glossy magazine page lying open on {surface}", "surface"),
    ("printed in a newspaper lying on {surface}", "surface"),
    ("printed on a slightly crumpled sheet of paper on {surface}", "surface"),
    ("printed on a page clipped to a clipboard on {surface}", "surface"),
    ("printed on a page of an open ring binder on {surface}", "surface"),
    ("shown on the screen of a laptop on {surface}", "surface"),
    ("shown on a tablet lying on {surface}", "surface"),
    ("shown on a smartphone lying on {surface}", "surface"),
    ("shown on a desktop computer monitor in {room}", "room"),
    ("projected onto a projector screen in {room}", "room"),
    ("shown on a large wall-mounted TV screen in {room}", "room"),
    ("printed on a poster pinned to a corkboard in {room}", "room"),
    ("printed on paper taped to a whiteboard in {room}", "room"),
    ("printed on a poster at a scientific poster session in {room}", "room"),
]
SURFACES = ["a wooden desk", "a white office desk", "a kitchen table", "a cafe table",
            "a glass table", "a conference table", "a granite counter", "a workbench",
            "a dark walnut table", "a desk covered with other papers"]
ROOMS = ["an open-plan office", "a meeting room", "a lecture hall", "a classroom",
         "a home office", "a hotel conference room", "a co-working space", "a control room",
         "a library reading room", "a hospital corridor"]
LIGHT = ["soft daylight from a window", "warm evening lamp light", "cool fluorescent office light",
         "dim indoor light", "bright afternoon sun with soft shadows", "overcast daylight",
         "mixed warm and cool light", "light from a camera flash"]
CAMERA = ["photographed straight on", "photographed slightly from the left",
          "photographed slightly from the right", "photographed from above at a slight angle",
          "photographed from a low angle", "photographed at a noticeable perspective angle"]
LOOK = ["a sharp smartphone photo", "a DSLR photo with shallow depth of field, chart in focus",
        "a slightly grainy phone photo", "a photo with mild vignetting",
        "a casual snapshot with mild JPEG compression"]
EXTRAS = ["", "A coffee mug stands next to it.", "A pen lies next to it.",
          "A pair of glasses lies next to it.", "Sticky notes are stuck around it.",
          "Plants are visible in the background.", "A keyboard is partly visible in the foreground."]

KEEP = ("The chart must stay exactly as in Picture 1: the same bars, lines, points, rings, dashed "
        "line and colours, every number and word unchanged, all of it fully visible, sharp and "
        "readable, nothing covering any part of it, and no added text, numbers or marks.")


def sample_variation(scene: str, k: int, refs: list[str], p_ref: float = 0.8) -> dict:
    rng = random.Random(f"{scene}|{k}")
    medium, where = rng.choice(MEDIA)
    medium = medium.format(surface=rng.choice(SURFACES), room=rng.choice(ROOMS))
    v = dict(medium=medium, light=rng.choice(LIGHT), camera=rng.choice(CAMERA),
             look=rng.choice(LOOK), extra=rng.choice(EXTRAS),
             ref=(rng.choice(refs) if refs and rng.random() < p_ref else None),
             seed=rng.randrange(2 ** 31))
    ref_line = ("Use Picture 2 only as a reference for photographic realism (lighting, lens, "
                "texture, noise), not for its content. " if v["ref"] else "")
    v["prompt"] = (f"Make a realistic photograph of the chart in Picture 1, {medium}. "
                   f"{v['light'].capitalize()}, {v['camera']}, {v['look']}. {v['extra']} "
                   f"{ref_line}{KEEP}").replace("  ", " ")
    return v
