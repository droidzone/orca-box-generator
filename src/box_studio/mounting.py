"""Wall mounting and label holders: parameters shared by the UI and geometry.

Pure Python. ``params["mounting"]`` exists only when a design uses it, so
presets and older designs keep their geometry keys. Like the typography
objects it is owned by the controller, not by schema.py.

Wall mounting works with one slotted back on the box or cabinet. The slots
have the Multiconnect profile used on Multiboard walls, and the parts for the
other walls (French cleat, honeycomb wall, screw plate) hang in the same slots.
"""

from __future__ import annotations

import copy
import math
from typing import Any

WALL_TYPES = ("none", "multiboard", "honeycomb", "french_cleat", "screw_plate", "screw_holes")
WALL_FACES = ("back", "left", "right")
LABEL_TYPES = ("none", "slide_in", "clip_on")
LABEL_FACES = ("front", "back", "left", "right")
MAX_LABELS = 16

DEFAULT_MOUNTING: dict[str, Any] = {
    "wall": {
        "type": "none",
        "face": "back",
        "slots": 0,  # 0 = as many as fit
        "slot_clearance": 0.15,
        "cleat_thickness": 8.0,
        "screw_diameter": 4.0,
        "screw_head_diameter": 8.0,
        "screw_count": 2,
    },
    "labels": {
        "type": "none",
        "face": "front",
        "width": 0.0,  # 0 = automatic
        "height": 12.0,
        "card_thickness": 1.0,
        "cards": True,
        "texts": [],
        "text_depth": 0.4,
    },
}

# Multiconnect slot profile (mm): radius at each depth, measured from the slot
# floor towards the opening. Slots sit 25 mm apart on a Multiboard.
SLOT_WIDE = 10.0
SLOT_NARROW = 7.5
SLOT_STRAIGHT = 1.21
SLOT_FLARE = 2.5
SLOT_DEPTH = 4.15
SLOT_FLOOR = 1.35  # material between the slot and the box wall (total 5.5 mm)
PAD_THICKNESS = SLOT_DEPTH + SLOT_FLOOR
SLOT_TOP_MARGIN = 13.0  # slot arc centre below the pad's top edge
SLOT_MIN_RUN = 10.0  # straight slot below the arc centre
SLOT_PITCH = {"multiboard": 25.0, "honeycomb": 40.88, "french_cleat": 25.0, "screw_plate": 25.0}
PLATE_THICKNESS = 4.0

# Honeycomb Storage Wall cell: 20 mm across flats, flat side up, 8 mm deep,
# widening to 22 mm at about 5-6 mm; rows 23.6 mm apart.
HEX_PLUG_FLATS = 19.7
HEX_PLUG_LENGTH = 7.5
HEX_ROW_PITCH = 23.6

LABEL_WALL = 1.2
LABEL_LIP = 1.4  # how far the lips cover the label's edges
LABEL_LIP_THICKNESS = 1.0
LABEL_PLAY = 0.3


def _limit(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        out = float(value) if not isinstance(value, bool) else default
    except (TypeError, ValueError):
        out = default
    if not math.isfinite(out):
        out = default
    return round(min(hi, max(lo, out)), 3)


def normalize_mounting(raw: Any) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    out = copy.deepcopy(DEFAULT_MOUNTING)
    wall = source.get("wall") if isinstance(source.get("wall"), dict) else {}
    labels = source.get("labels") if isinstance(source.get("labels"), dict) else {}
    w, l = out["wall"], out["labels"]
    if wall.get("type") in WALL_TYPES:
        w["type"] = wall["type"]
    if wall.get("face") in WALL_FACES:
        w["face"] = wall["face"]
    w["slots"] = int(_limit(wall.get("slots"), 0, 0, 12))
    w["screw_count"] = int(_limit(wall.get("screw_count"), 2, 1, 6))
    for key, lo, hi in (("slot_clearance", 0.0, 0.5), ("cleat_thickness", 5.0, 20.0),
                        ("screw_diameter", 2.5, 6.5), ("screw_head_diameter", 4.0, 14.0)):
        w[key] = _limit(wall.get(key), DEFAULT_MOUNTING["wall"][key], lo, hi)
    w["screw_head_diameter"] = max(w["screw_head_diameter"], w["screw_diameter"] + 1.0)
    if labels.get("type") in LABEL_TYPES:
        l["type"] = labels["type"]
    if labels.get("face") in LABEL_FACES:
        l["face"] = labels["face"]
    for key, lo, hi in (("width", 0.0, 200.0), ("height", 6.0, 60.0),
                        ("card_thickness", 0.2, 3.0), ("text_depth", 0.2, 1.0)):
        l[key] = _limit(labels.get(key), DEFAULT_MOUNTING["labels"][key], lo, hi)
    l["cards"] = labels.get("cards") is not False
    texts = labels.get("texts") if isinstance(labels.get("texts"), list) else []
    l["texts"] = [" ".join(str(t).split())[:40] if isinstance(t, str) else "" for t in texts[:MAX_LABELS]]
    while l["texts"] and not l["texts"][-1]:
        l["texts"].pop()
    return out


def wall_active(m: Any) -> bool:
    return isinstance(m, dict) and m.get("wall", {}).get("type", "none") != "none"


def labels_active(m: Any) -> bool:
    return isinstance(m, dict) and m.get("labels", {}).get("type", "none") != "none"


def mounting_active(p: dict[str, Any]) -> bool:
    return wall_active(p.get("mounting")) or labels_active(p.get("mounting"))


def mounting_part_key(p: dict[str, Any], part: str) -> dict[str, Any] | None:
    """The settings that change this printed part itself, or None.

    Label texts and card options only shape the separate cards, so typing a
    label never rebuilds a drawer.
    """
    m = p.get("mounting")
    cabinet = isinstance(p.get("drawer_system"), dict) and p["drawer_system"].get("enabled") is True
    key: dict[str, Any] = {}
    if wall_active(m) and part == ("drawer_cabinet" if cabinet else "base"):
        key["wall"] = {**m["wall"], "face": "back"} if cabinet else m["wall"]
    if labels_active(m) and m["labels"]["type"] == "slide_in":
        holder = part.startswith("drawer_") and part.endswith("_body") if cabinet else part == "base"
        if holder:
            key["labels"] = {k: m["labels"][k] for k in ("type", "face", "width", "height", "card_thickness")}
            if cabinet:
                key["labels"]["face"] = "front"
    return key or None
