"""Kitchen and bathroom parts: bag clips, spice racks, soap dish, toothbrush and razor holders.

Every part prints without supports in the orientation it is built in.  Sizes come from
the user's own jars, soap and brushes; the defaults are only common starting points.
"""

from __future__ import annotations

import math
from typing import Any, Callable

import numpy as np

from .parts_core import fp_item, fp_msg, fp_pose
from .parts_hardware import SCREWS
from .parts_solid import FpPiece, FpSolid, fp_arc, fp_move, fp_rounded, fp_strip

KITCHEN_FAMILY = "Kitchen & bathroom"
_TOUGH = {"spiral_mode": "0", "wall_loops": "4"}
_LYING = fp_pose(rx=90)  # drawn in XY and printed lying down, stood up


def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _count(key, label, default, lo, hi, **kw):
    return {"key": key, "label": label, "type": "integer", "default": default, "min": lo, "max": hi, **kw}


def _choice(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": options, **kw}


def _toggle(key, label, default, **kw):
    return {"key": key, "label": label, "type": "toggle", "default": default, **kw}


def _size(*values, label="Overall size"):
    return label, " × ".join(f"{v:.1f}".rstrip("0").rstrip(".") for v in values) + " mm"


def _screw_through(s, axis, center, size, lo, hi, head_at):
    """Countersunk screw hole; the head sits at ``head_at`` ("lo" or "hi")."""
    hole, head = SCREWS[size]
    depth = (head - hole) / 2
    s.cut(s.cylinder(axis, center, hole / 2, lo - 1, hi + 1))
    if head_at == "hi":
        s.cut(s.cone(axis, center, hole / 2, head / 2 + 0.3, hi - depth, hi + 0.3))
    else:
        s.cut(s.cone(axis, center, head / 2 + 0.3, hole / 2, lo - 0.3, lo + depth))


def _screw_plate_error(size, thickness):
    hole, head = SCREWS[size]
    if (head - hole) / 2 > thickness - 0.8:
        return [fp_msg("The plate is too thin for this countersunk head. Use at least {n} mm.",
                       n=math.ceil(((head - hole) / 2 + 0.8) * 2) / 2)]
    return []


_SCREW = _choice("screw", "Screw size", "4", [[k, f"{k} mm"] for k in SCREWS], group="Mounting", literal_options=True)
_COPIES = _count("quantity", "Copies", 1, 1, 24, group="Quantity")


# Bag clip -----------------------------------------------------------------------
_CLIP_ANGLE = 13.0   # how far the one-piece clip stands open as printed, degrees
_CLIP_RING = 7.0     # radius of the spring, middle of the band
_CLIP_BARB = 0.9     # how far the catch reaches over the closed arm
_CLIP_PLAY = 0.4     # between arm and catch
_CLIP_DROP = 10.0    # depth of the springy loop that carries the catch


def _slide_layout(p):
    r = p["rod"] / 2
    bore = r + p["film"]
    half = bore + p["wall"]
    slot = p["rod"] * p["opening"] / 200
    axis = p["wall"] + bore
    lip = axis + math.sqrt(bore * bore - slot * slot)
    flare = min(p["wall"] * 0.5, half - slot - 0.6)
    return {"r": r, "bore": bore, "half": half, "slot": slot, "axis": axis, "lip": lip, "flare": flare, "top": lip + flare}


def _bag_check(p):
    errors, warnings = [], []
    if p["kind"] == "slide":
        L = _slide_layout(p)
        # Pulling the bag must not be able to drag rod and film out through the slot.
        if 2 * L["slot"] < 1.5 + 2 * p["film"]:
            errors.append("The slot is too narrow for the bag. Use a wider opening or a thicker rod.")
        if p["length"] > 250:
            warnings.append(fp_msg("This part is {n} mm long. Check that it fits your printer, turned diagonally if needed.",
                                   n=round(p["length"] + 13)))
        facts = [_size(p["length"], 2 * L["half"], L["top"]), _size(2 * L["slot"], label="Slot width")]
    else:
        lower, _ = _hinged_shapes(p, _CLIP_ANGLE)
        reach = p["length"] + _CLIP_RING
        if reach * math.sin(math.radians(_CLIP_ANGLE)) < 2 * p["arm"] + 9:
            errors.append(fp_msg("The clip is too short for arms this thick. Make it at least {n} mm long.",
                                 n=math.ceil((2 * p["arm"] + 9) / math.sin(math.radians(_CLIP_ANGLE)) - _CLIP_RING)))
        if reach > 250:
            warnings.append(fp_msg("This part is {n} mm long. Check that it fits your printer, turned diagonally if needed.",
                                   n=round(reach + 12)))
        bend = 2 * math.pi - math.radians(_CLIP_ANGLE)
        strain = p["arm"] * math.radians(_CLIP_ANGLE) / (2 * _CLIP_RING * bend) * 100
        if strain > 1.0:
            warnings.append("Thick arms make the spring stiff. Print this clip in PETG so it does not snap.")
        facts = [_size(p["length"], label="Usable length")]
    warnings.append("Keep it on the outside of the bag: printed layers trap food and are hard to clean.")
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _hinged_shapes(p, angle):
    """(lower arm with spring and catch, upper arm) with the arms ``angle`` degrees apart."""
    s, T, g, R = FpSolid, p["arm"], p["gap"], _CLIP_RING
    X = R + p["length"]
    inner, outer = g / 2, g / 2 + T
    ring = [s.prism("z", fp_strip(fp_arc(0, 0, R, angle / 2 + 8, 360 - angle / 2 - 8), T, round_ends=False), 0, p["depth"])]
    # Lower arm, loop and catch, drawn closed.
    c, wall = _CLIP_PLAY, 1.6
    post0, post1 = X + c, X + c + wall
    leg1 = post0 - 1.6
    leg0 = leg1 - 2.4
    deep = -outer - _CLIP_DROP
    over = outer + 0.3
    tip = c + _CLIP_BARB
    boxes = [
        s.box(R - T * 0.3, leg1, -outer, -inner, 0, p["depth"]),
        s.box(leg0, leg1, deep, -inner - T / 2, 0, p["depth"]),
        s.box(leg0, post1, deep - 2.0, deep, 0, p["depth"]),
        s.box(post0, post1, deep - 1.0, over + 3.4, 0, p["depth"]),
        # Catch with a ramp above, then a tab to push it open.
        s.prism("z", [(post0 + 0.5, over), (post0 + 0.5, over + 3.4), (post0, over + 3.4), (post0 - tip, over + 0.6),
                      (post0 - tip, over)], 0, p["depth"]),
        s.prism("z", [(post0, over + 1.6), (post1, over + 1.6), (post1 + 4.0, over + 5.6), (post1 + 2.4, over + 5.6),
                      (post0, over + 3.4)], 0, p["depth"]),
    ]
    down = fp_pose(rz=-angle / 2)
    lower = ring + [fp_move(b, down) for b in boxes]
    ramp = min(1.2, T * 0.45)
    arm = s.prism("z", [(R - T * 0.3, inner), (X - ramp, inner), (X, inner + ramp), (X, outer), (R - T * 0.3, outer)], 0, p["depth"])
    return lower, [fp_move(arm, fp_pose(rz=angle / 2))]


def bag_clip_pieces(p, angle):
    """Lower and upper half of the one-piece clip as separate meshes, for fit checks."""
    return [FpSolid().add(*half).mesh() for half in _hinged_shapes(p, angle)]


def _bag_build(p):
    if p["kind"] == "hinged":
        lower, upper = _hinged_shapes(p, _CLIP_ANGLE)
        return [fp_item("Bag clip", FpSolid().add(*lower, *upper).mesh("bag_clip"), count=p["quantity"])]
    L, length = _slide_layout(p), p["length"]
    r, bore, half, slot, axis = (L[k] for k in ("r", "bore", "half", "slot", "axis"))
    edge = math.degrees(math.acos(slot / bore))
    inside = fp_arc(0, axis, bore, edge, -180 - edge)  # clockwise from the right lip to the left one
    corner = min(half * 0.5, p["wall"] * 1.2)
    # 45 degree lower corners print cleanly on their own.
    profile = [(-half + corner, 0), (half - corner, 0), (half, corner), (half, L["top"]), (slot + L["flare"], L["top"]),
               *inside, (-slot - L["flare"], L["top"]), (-half, L["top"]), (-half, corner)]
    sleeve = FpSolid()
    sleeve.add(sleeve.prism("x", profile, 0, length))
    low = r * 0.7  # flat underside of the rod
    rod = FpSolid()
    rod.add(rod.cylinder("x", (0, low), r, -2, length + 4), rod.cone("x", (0, low), r, r * 0.65, length + 4, length + 8))
    rod.add(rod.bevelled("x", [(-half, 0), (half, 0), (half, low + half * 0.8), (-half, low + half * 0.8)], -5, -1, 0.6, 0))
    rod.cut(rod.box(-10, length + 20, -half - 5, half + 5, -r - 5, 0))
    return [fp_item("Clip sleeve", sleeve.mesh("bag_sleeve"), count=p["quantity"], assembled=np.eye(4)),
            fp_item("Clip rod", rod.mesh("bag_rod"), count=p["quantity"], assembled=fp_pose(move=(0, 0, axis - low)),
                    color="#8aa0b8", motion={"type": "slide", "axis": [-1, 0, 0], "range": [0, length], "start": 0.35})]


BAG_CLIP = {
    "id": "bag_clip", "family": KITCHEN_FAMILY, "name": "Bag clip",
    "hint": "Closes chip, coffee and freezer bags: a sleeve that slides over a rod, or a one-piece clip.",
    "icon": '<path d="M12 18h24l4 24H8zM6 10h36v8H6zM10 14h28"/>',
    "fields": [
        _choice("kind", "Clip type", "slide", [["slide", "Sleeve and rod"], ["hinged", "One piece with a catch"]]),
        _num("length", "Usable length", 150, 50, 400, hint="A little more than the width of the folded bag."),
        _num("rod", "Rod diameter", 8, 5, 16, 0.5, show_if={"kind": "slide"}),
        _num("film", "Room for the bag", 0.4, 0.1, 1.5, 0.05, show_if={"kind": "slide"},
             hint="Space around the rod. Smaller seals tighter; thick coffee bags need more."),
        _num("opening", "Opening", 65, 40, 80, 1, "%", show_if={"kind": "slide"},
             hint="Width of the slot as a share of the rod."),
        _num("wall", "Wall thickness", 2, 1.2, 5, 0.1, show_if={"kind": "slide"}),
        _num("arm", "Arm thickness", 3, 1.6, 6, 0.1, show_if={"kind": "hinged"}),
        _num("depth", "Clip depth", 10, 5, 30, show_if={"kind": "hinged"}),
        _num("gap", "Gap when closed", 0.3, 0.1, 2, 0.1, show_if={"kind": "hinged"}),
        _COPIES,
    ],
    "presets": [
        {"name": "Snack bag", "params": {}},
        {"name": "Coffee bag", "params": {"length": 110, "rod": 9, "film": 0.7}},
        {"name": "One-piece clip", "params": {"kind": "hinged", "length": 100}},
    ],
    "check": _bag_check, "build": _bag_build, "slicer": _TOUGH,
}


# Spice racks --------------------------------------------------------------------
def _rack_layout(p):
    inside = p["count"] * p["jar"] + (p["count"] + 1) * p["gap"]
    deep = p["jar"] + 2 * p["gap"]
    return {"inside": inside, "deep": deep, "width": inside + 2 * p["wall"], "depth": deep + 2 * p["wall"],
            "centers": [-inside / 2 + p["gap"] + p["jar"] / 2 + i * (p["jar"] + p["gap"]) for i in range(p["count"])]}


def _long_warning(width):
    return [fp_msg("This part is {n} mm long. Check that it fits your printer, turned diagonally if needed.", n=round(width))]


def _rack_check(p):
    L = _rack_layout(p)
    head = SCREWS[p["screw"]][1]
    errors = _screw_plate_error(p["screw"], p["wall"])
    if p["back"] < p["rail"]:
        errors.append("The back must be at least as high as the front rail.")
    if p["back"] < p["floor"] + head + 8:
        errors.append(fp_msg("The back must be at least {n} mm high for these screws.", n=math.ceil(p["floor"] + head + 8)))
    if p["rail"] < p["floor"] + 4:
        errors.append("The front rail is too low for this floor thickness.")
    if p["seats"] and p["floor"] < 2.4:
        errors.append(fp_msg("Seats for the jars need a floor of at least {n} mm.", n=2.4))
    if L["width"] < p["screws"] * (head + 6) + 4:
        errors.append("The screws do not fit side by side. Use fewer screws or a longer rack.")
    warnings = ["Test the part with a small load before you rely on it."]
    if L["width"] > 250:
        warnings += _long_warning(L["width"])
    return {"errors": errors, "warnings": warnings, "facts": [_size(L["width"], L["depth"], p["back"])]}


def _rack_build(p):
    L = _rack_layout(p)
    W, D, w, f = L["width"] / 2, L["depth"], p["wall"], p["floor"]
    s = FpSolid()  # the wall is at y = 0, the front at y = -D
    s.add(s.box(-W, W, -D, 0, 0, f), s.box(-W, W, -w, 0, 0, p["back"]), s.box(-W, W, -D, -D + w, 0, p["rail"]))
    side = [(-D, 0), (0, 0), (0, p["back"]), (-w, p["back"]), (-D + w, p["rail"]), (-D, p["rail"])]
    s.add(s.prism("x", side, -W, -W + w), s.prism("x", side, W - w, W))
    if p["seats"]:
        for x in L["centers"]:
            s.cut(s.cylinder("z", (x, -D / 2), (p["jar"] + min(1.0, p["gap"] * 0.6)) / 2, f - 1.0, f + 1))
    head = SCREWS[p["screw"]][1]
    edge = W - w - head / 2 - 3
    for x in ([0.0] if p["screws"] == 1 else np.linspace(-edge, edge, p["screws"]).tolist()):
        _screw_through(s, "y", (x, p["back"] - head / 2 - 4), p["screw"], -w, 0, "lo")
    jars = _jar_items(p, [(x, -D / 2, f + 0.02) for x in L["centers"]])
    return [fp_item("Spice rack", s.mesh("spice_rack"), count=p["quantity"], assembled=np.eye(4)), *jars]


def _jar_items(p, places):
    s = FpSolid()
    r, h = p["jar"] / 2 - 0.05, p["jar_height"]
    s.add(s.cylinder("z", (0, 0), r, 0, h * 0.8), s.cylinder("z", (0, 0), r * 0.9, h * 0.8, h))
    return [fp_item("Jars", s.mesh("jar"), assembled=[fp_pose(move=at) for at in places], reference=True)]


_JAR_FIELDS = [
    _num("jar", "Jar width or diameter", 48, 20, 120, 0.5, hint="Measure your widest jar, at its lid too.", group="Jars"),
    _num("jar_height", "Jar height", 105, 30, 250, group="Jars", hint="Only used in the preview."),
    _num("gap", "Space between jars", 3, 1, 30, 0.5, group="Jars"),
]

SPICE_RACK = {
    "id": "spice_rack", "family": KITCHEN_FAMILY, "name": "Wall spice rack",
    "hint": "A shelf with a front rail that screws to the wall or inside a cupboard door.",
    "icon": '<path d="M6 8h4v32h32v-10h-4v6H10M14 14h9v20h-9zM27 14h9v16h-9z"/>',
    "fields": [
        *_JAR_FIELDS[:1], _count("count", "Jars in a row", 4, 1, 10, group="Jars"), *_JAR_FIELDS[1:],
        _toggle("seats", "Round seats for the jars", True, group="Jars"),
        _num("back", "Back height", 60, 20, 200, group="Rack size"),
        _num("rail", "Front rail height", 28, 8, 120, group="Rack size"),
        _num("wall", "Wall thickness", 3.2, 1.6, 8, 0.2, group="Rack size"),
        _num("floor", "Floor thickness", 3, 1.6, 8, 0.2, group="Rack size"),
        _SCREW, _count("screws", "Number of screws", 2, 1, 6, group="Mounting"), _COPIES,
    ],
    "check": _rack_check, "build": _rack_build, "slicer": _TOUGH,
}


def _steps_layout(p):
    T = p["wall"]
    deep = p["jar"] + p["gap"] + T
    return {"deep": deep, "width": p["count"] * (p["jar"] + p["gap"]) + p["gap"], "depth": p["rows"] * deep + T,
            "tops": [p["base"] + i * p["rise"] for i in range(p["rows"])]}


def _steps_check(p):
    L = _steps_layout(p)
    errors, warnings = [], []
    if p["base"] < p["wall"] + 2:
        errors.append(fp_msg("The first step must be at least {n} mm high.", n=round(p["wall"] + 2, 1)))
    if p["rise"] and p["rise"] < p["wall"] + 2:
        errors.append(fp_msg("Each step must rise at least {n} mm.", n=round(p["wall"] + 2, 1)))
    if L["width"] > 220:
        warnings.append(fp_msg("It prints standing on its end, {n} mm tall. For a long shelf, print two shorter stands side by side.",
                               n=round(L["width"])))
    elif L["width"] > 2.5 * min(L["depth"], L["tops"][-1]):
        warnings.append("It prints standing on a small end. Use a brim so it does not tip over.")
    return {"errors": errors, "warnings": warnings, "facts": [_size(L["width"], L["depth"], L["tops"][-1] + p["lip"])]}


def _steps_build(p):
    L, T, W = _steps_layout(p), p["wall"], _steps_layout(p)["width"]
    s = FpSolid()  # side view in XY: X from front to back, Y up, Z along the shelf
    last = p["rows"] * L["deep"]
    for i, top in enumerate(L["tops"]):
        x = i * L["deep"]
        s.add(s.box(x, x + L["deep"] + T, top - T, top, 0, W), s.box(x, x + T, 0, top + p["lip"], 0, W))
    s.add(s.box(last, last + T, 0, L["tops"][-1] + p["lip"], 0, W))
    # Drawn from the side: turn it upright and let the front face the viewer.
    stand = np.array([[0, 0, 1, -W / 2], [1, 0, 0, -L["depth"] / 2], [0, 1, 0, 0], [0, 0, 0, 1]], dtype=float)
    places = [(-W / 2 + p["gap"] + p["jar"] / 2 + k * (p["jar"] + p["gap"]),
               -L["depth"] / 2 + i * L["deep"] + T + (p["gap"] + p["jar"]) / 2, top + 0.02)
              for i, top in enumerate(L["tops"]) for k in range(p["count"])]
    return [fp_item("Spice steps", s.mesh("spice_steps"), count=p["quantity"], assembled=stand), *_jar_items(p, places)]


SPICE_STEPS = {
    "id": "spice_steps", "family": KITCHEN_FAMILY, "name": "Stepped spice stand",
    "hint": "Stairs for a cupboard, so the jars at the back stay visible.",
    "icon": '<path d="M6 42V32h12V22h12V12h12v30M6 42h36"/>',
    "fields": [
        *_JAR_FIELDS[:1], _count("count", "Jars in a row", 4, 1, 10, group="Jars"),
        *_JAR_FIELDS[1:],
        _count("rows", "Steps", 3, 1, 6, group="Steps"),
        _num("base", "Height of the first step", 15, 4, 150, group="Steps"),
        _num("rise", "Rise of each step", 30, 4, 120, group="Steps"),
        _num("lip", "Lip height", 5, 1, 40, group="Steps"),
        _num("wall", "Wall thickness", 3, 1.6, 8, 0.2, group="Steps"), _COPIES,
    ],
    "check": _steps_check, "build": _steps_build, "slicer": _TOUGH,
}


# Soap dish ----------------------------------------------------------------------
_DISH_FLOOR = 2.6
_TRAY_PLAY = 1.5
_RIB_WIDTH = 2.4
_SLOT_PITCH = 9.0


def _tilted(points, bottom: Callable[[float], float], top: float) -> list[FpPiece]:
    """Vertical prism over a convex outline whose underside slopes along y."""
    n = len(points)
    low, high = [(x, y, bottom(y)) for x, y in points], [(x, y, top) for x, y in points]
    return [FpPiece([low[::-1], high] + [[low[i], low[(i + 1) % n], high[(i + 1) % n], high[i]] for i in range(n)])]


def _dish_outline(p, half_x, half_y, inset):
    """Counter-clockwise outline and its half depth as a function of x."""
    a, b = half_x - inset, half_y - inset
    if p["shape"] == "oval":
        pts = [(a * math.cos(t), b * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 97)[:-1]]
        return pts, lambda x: b * math.sqrt(max(0.0, 1 - (x / a) ** 2))
    r = min(max(min(half_x, half_y) * 0.35 - inset, 0.5), a - 0.1, b - 0.1)

    def reach(x):
        d = max(0.0, abs(x) - (a - r))
        return b - r + math.sqrt(max(0.0, r * r - d * d))
    return fp_rounded([(-a, -b), (a, -b), (a, b), (-a, b)], r), reach


def _dish_layout(p):
    grow = 1.18 if p["shape"] == "oval" else 1.0  # an oval needs more room around the soap's corners
    hx = (p["soap_length"] / 2 + p["room"]) * grow + p["wall"]
    hy = (p["soap_width"] / 2 + p["room"]) * grow + p["wall"]
    rise = 0.05 * 2 * (hy - p["wall"]) if p["drain"] == "spout" else 0.0
    return {"hx": hx, "hy": hy, "rise": rise, "rib_top": _DISH_FLOOR + rise + p["ribs"],
            "tx": hx + _TRAY_PLAY + p["wall"], "ty": hy + _TRAY_PLAY + p["wall"]}


def _soap_check(p):
    L = _dish_layout(p)
    errors, warnings = [], []
    if p["height"] < L["rib_top"] + 1:
        errors.append(fp_msg("The dish must be at least {n} mm high to hold the soap on its ribs.", n=math.ceil(L["rib_top"] + 1)))
    if p["drain"] == "tray":
        if p["height"] + _DISH_FLOOR + p["water"] < p["tray_height"] + 3:
            errors.append("The tray is so high that the dish cannot be lifted out. Lower the tray or raise the dish.")
        if p["tray_height"] < _DISH_FLOOR + p["water"] + 1:
            errors.append(fp_msg("The tray must be at least {n} mm high for this much water.",
                                 n=math.ceil(_DISH_FLOOR + p["water"] + 1)))
        facts = [_size(2 * L["tx"], 2 * L["ty"], _DISH_FLOOR + p["water"] + p["height"])]
    else:
        if p["spout"] + 2 * p["wall"] > L["hx"]:
            errors.append(fp_msg("The spout can be at most {n} mm wide.", n=math.floor(L["hx"] - 2 * p["wall"])))
        warnings.append("Place it with the spout over the sink, or the water runs onto the counter.")
        facts = [_size(2 * L["hx"], 2 * L["hy"] + p["spout_length"], p["height"])]
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _soap_build(p):
    L, w, F = _dish_layout(p), p["wall"], _DISH_FLOOR
    hx, hy, H = L["hx"], L["hy"], p["height"]
    outer, _ = _dish_outline(p, hx, hy, 0)
    inner, reach = _dish_outline(p, hx, hy, w)
    s = FpSolid()
    s.add(s.bevelled("z", outer, 0, H, 0.6, 0))
    count = int((hx - w - 5) // _SLOT_PITCH)
    ribs = [i * _SLOT_PITCH for i in range(-count, count + 1)]
    if p["drain"] == "tray":
        s.cut(s.prism("z", inner, F, H + 1))
        for x in ribs:
            y = min(reach(x - _RIB_WIDTH / 2), reach(x + _RIB_WIDTH / 2)) + w * 0.4
            s.add(s.box(x - _RIB_WIDTH / 2, x + _RIB_WIDTH / 2, -y, y, 1, L["rib_top"]))
        for a, b in zip(ribs, ribs[1:]):
            x = (a + b) / 2
            y = min(reach(x - 2), reach(x + 2)) - 3
            if y > 6:
                slot = [(x + q, z) for q, z in fp_arc(0, y - 2, 2, 0, 180) + fp_arc(0, 2 - y, 2, 180, 360)]
                s.cut(s.prism("z", slot, -1, F + 1))
    else:
        half, tip = p["spout"] / 2, -hy - p["spout_length"]
        slope = L["rise"] / (2 * (hy - w))
        front = -reach(half + w)
        s.add(s.box(-half - w, half + w, tip, front - w * 0.3, 0, F + 4))
        s.cut(_tilted(inner, lambda y: F + slope * (y + hy - w), H + 1))
        s.cut(s.box(-half, half, tip - 1, front + 0.5, F, H + 1))
        # The gutter falls on towards its tip.
        channel = [(-half, tip - 1), (half, tip - 1), (half, -hy), (-half, -hy)]
        s.cut(_tilted(channel, lambda y: F - 1.2 * (-hy - y) / (p["spout_length"] + 1), F + 1))
        for x in ribs:
            y = min(reach(x - _RIB_WIDTH / 2), reach(x + _RIB_WIDTH / 2))
            if y > 9:
                s.add(s.box(x - _RIB_WIDTH / 2, x + _RIB_WIDTH / 2, 6 - y, y + w * 0.4, 1, L["rib_top"]))
    dish = s.mesh("soap_dish")
    if p["drain"] != "tray":
        return [fp_item("Soap dish", dish, count=p["quantity"])]
    t = FpSolid()
    tray_out, _ = _dish_outline(p, L["tx"], L["ty"], 0)
    tray_in, _ = _dish_outline(p, L["tx"], L["ty"], w)
    t.add(t.bevelled("z", tray_out, 0, p["tray_height"], 0.6, 0)).cut(t.prism("z", tray_in, F, p["tray_height"] + 1))
    for y in (-hy * 0.45, hy * 0.45):
        t.add(t.box(-hx * 0.6, hx * 0.6, y - 1.5, y + 1.5, 1, F + p["water"]))
    return [fp_item("Drip tray", t.mesh("soap_tray"), count=p["quantity"], assembled=np.eye(4), color="#8aa0b8"),
            fp_item("Soap dish", dish, count=p["quantity"], assembled=fp_pose(move=(0, 0, F + p["water"])),
                    motion={"type": "slide", "axis": [0, 0, 1], "range": [0, 40], "start": 0.0})]


SOAP_DISH = {
    "id": "soap_dish", "family": KITCHEN_FAMILY, "name": "Draining soap dish",
    "hint": "Ribs keep the soap dry. The water runs into a removable tray or down a spout into the sink.",
    "icon": '<path d="M6 26h36l-4 12H10zM12 26c0-8 4-12 12-12s12 4 12 12M16 31v3M24 31v3M32 31v3"/>',
    "fields": [
        _choice("shape", "Shape", "rect", [["rect", "Rectangle"], ["oval", "Oval"]]),
        _choice("drain", "Drains into", "tray", [["tray", "A removable tray"], ["spout", "The sink, through a spout"]]),
        _num("soap_length", "Soap length", 90, 30, 200, group="Soap"), _num("soap_width", "Soap width", 60, 20, 150, group="Soap"),
        _num("room", "Room around the soap", 5, 1, 30, group="Soap"),
        _num("height", "Dish height", 18, 6, 60, group="Dish"),
        _num("ribs", "Rib height", 3, 1, 12, 0.5, group="Dish"), _num("wall", "Wall thickness", 2, 1.2, 5, 0.1, group="Dish"),
        _num("water", "Water depth in the tray", 5, 2, 25, group="Drain", show_if={"drain": "tray"}),
        _num("tray_height", "Tray height", 12, 5, 50, group="Drain", show_if={"drain": "tray"}),
        _num("spout", "Spout width", 20, 6, 60, group="Drain", show_if={"drain": "spout"}),
        _num("spout_length", "Spout length", 15, 5, 60, group="Drain", show_if={"drain": "spout"}),
        _COPIES,
    ],
    "presets": [
        {"name": "Dish with tray", "params": {}},
        {"name": "Dish with spout", "params": {"drain": "spout"}},
        {"name": "Oval dish", "params": {"shape": "oval"}},
        {"name": "Sponge", "params": {"soap_length": 110, "soap_width": 70, "ribs": 5, "height": 20}},
    ],
    "check": _soap_check, "build": _soap_build, "slicer": {"spiral_mode": "0", "wall_loops": "4"},
}


# Toothbrush stand ----------------------------------------------------------------
_STAND_PLAY = 0.5


def _brush_layout(p):
    sizes = [p["hole"]] * p["brushes"] + [p["big_hole"]] * p["big_holes"]
    inside = sum(sizes) + (len(sizes) + 1) * p["gap"]
    deep = max(sizes, default=0) + 2 * p["gap"]
    x, holes = -inside / 2, []
    for d in sizes:
        holes.append((x + p["gap"] + d / 2, d / 2))
        x += p["gap"] + d
    return {"holes": holes, "hx": inside / 2 + p["wall"], "hy": deep / 2 + p["wall"], "sizes": sizes}


def _brush_check(p):
    L = _brush_layout(p)
    errors, warnings = [], []
    if not L["sizes"]:
        return {"errors": ["Add at least one hole."], "warnings": [], "facts": []}
    if L["hy"] < p["height"] / 5:
        warnings.append("This stand is tall and narrow and may tip over. Make it lower or the holes wider apart.")
    if 2 * L["hx"] > 250:
        warnings += _long_warning(2 * (L["hx"] + _STAND_PLAY + p["wall"]))
    grow = _STAND_PLAY + p["wall"]
    return {"errors": errors, "warnings": warnings,
            "facts": [_size(2 * (L["hx"] + grow), 2 * (L["hy"] + grow), p["height"] + p["wall"])]}


def _brush_build(p):
    """The stand prints upside down, its top plate on the bed."""
    L, w, H = _brush_layout(p), p["wall"], p["height"]
    hx, hy = L["hx"], L["hy"]
    corner = min(p["corner"], hy - 0.2, hx - 0.2)

    def outline(grow):
        a, b, r = hx + grow, hy + grow, max(corner + grow, 0.0)
        pts = [(-a, -b), (a, -b), (a, b), (-a, b)]
        return fp_rounded(pts, r) if r > 0.1 else pts
    s = FpSolid()
    s.add(s.bevelled("z", outline(0), 0, H, 0.6, 0)).cut(s.prism("z", outline(-w), w, H + 1))
    for x, r in L["holes"]:
        s.cut(s.cylinder("z", (x, 0), r, -1, w + 1), s.cone("z", (x, 0), r + 0.9, r, -0.3, 0.6))
    if p["windows"]:
        low, high, half = w + 6, H - 14, 5.0
        n = int((2 * (hx - max(corner, w)) - 6) // 18)
        if n > 0 and high - low > 2.5 * half:
            for i in range(n):
                x = (i - (n - 1) / 2) * 18
                # Pointed at the end that prints last, so nothing hangs in the air.
                s.cut(s.prism("y", [(x - half, low), (x + half, low), (x + half, high - half), (x, high), (x - half, high - half)],
                              -hy - 1, hy + 1))
    t = FpSolid()
    grow = _STAND_PLAY + w
    t.add(t.bevelled("z", outline(grow), 0, w + 9, 0.6, 0)).cut(t.prism("z", outline(_STAND_PLAY), w, w + 10))
    return [fp_item("Drip tray", t.mesh("brush_tray"), assembled=np.eye(4), color="#8aa0b8"),
            fp_item("Toothbrush stand", s.mesh("brush_stand"), assembled=fp_pose(rx=180, move=(0, 0, H + w)),
                    motion={"type": "slide", "axis": [0, 0, 1], "range": [0, 60], "start": 0.0})]


BRUSH_STAND = {
    "id": "toothbrush_stand", "family": KITCHEN_FAMILY, "name": "Toothbrush stand",
    "hint": "An open, airy stand on a drip tray. It lifts off the tray for cleaning.",
    "icon": '<path d="M10 20h28v20H10zM8 40h32v3H8zM17 20V8h4v12M27 20V6h4v14"/>',
    "fields": [
        _count("brushes", "Toothbrushes", 4, 0, 10, group="Holes"),
        _num("hole", "Toothbrush hole", 17, 8, 40, 0.5, group="Holes", hint="Handle at its thickest point, plus about 2 mm."),
        _count("big_holes", "Large holes", 1, 0, 4, group="Holes"),
        _num("big_hole", "Large hole diameter", 40, 15, 80, 0.5, group="Holes", hint="For toothpaste, a razor or an electric toothbrush."),
        _num("gap", "Space between holes", 8, 3, 40, group="Holes"),
        _num("height", "Height", 85, 30, 180, group="Stand size"), _num("corner", "Corner radius", 12, 0, 40, group="Stand size"),
        _num("wall", "Wall thickness", 2.4, 1.6, 5, 0.1, group="Stand size"),
        _toggle("windows", "Air openings", True, group="Stand size"),
    ],
    "presets": [
        {"name": "Family", "params": {}},
        {"name": "For two", "params": {"brushes": 2, "big_holes": 1}},
        {"name": "Electric toothbrushes", "params": {"brushes": 0, "big_holes": 2, "big_hole": 36, "height": 70}},
    ],
    "check": _brush_check, "build": _brush_build, "slicer": _TOUGH,
}


# Wall holder for toothbrushes and razors -------------------------------------------
def _comb_layout(p):
    r = p["slot"] / 2
    seat = p["plate"] + p["wall_room"]         # slot centre, measured from the wall
    reach = seat + r + p["front"]
    brace = max(0.0, min(12.0, seat - r - p["plate"] - 1.0))
    low = brace + 1.0                          # underside of the shelf
    top = low + p["shelf"]
    zone = SCREWS[p["screw"]][1] + 6 if p["mount"] == "screw" else 20.0
    return {"r": r, "seat": seat, "reach": reach, "brace": brace, "low": low, "top": top, "height": top + zone,
            "width": p["count"] * p["pitch"], "xs": [(i - (p["count"] - 1) / 2) * p["pitch"] for i in range(p["count"])]}


def _comb_check(p):
    L = _comb_layout(p)
    errors, warnings = [], []
    if p["pitch"] < p["slot"] + 6:
        errors.append(fp_msg("The slots are too close. Use at least {n} mm for each item.", n=math.ceil(p["slot"] + 6)))
    if p["wall_room"] < L["r"] + 3:
        errors.append(fp_msg("The slots need at least {n} mm of room to the wall.", n=math.ceil(L["r"] + 3)))
    if p["lip"] > p["front"]:
        errors.append("The front lip is too high for the material in front of the slot.")
    if p["mount"] == "screw":
        errors += _screw_plate_error(p["screw"], p["plate"])
        if L["width"] < 2 * (SCREWS[p["screw"]][1] + 6):
            errors.append("The holder is too narrow for two screws. Use adhesive tape or more room for each item.")
    else:
        warnings.append("Use tape made for wet rooms on clean, smooth tiles, and wait a day before you load it.")
    return {"errors": errors, "warnings": warnings,
            "facts": [_size(L["width"], L["reach"], L["height"]), _size(p["slot"], label="Slot width")]}


def _comb_build(p):
    """Printed with its back on the bed; the slots open upwards."""
    L, T = _comb_layout(p), p["plate"]
    half, low, top, reach, seat, r = L["width"] / 2, L["low"], L["top"], L["reach"], L["seat"], L["r"]
    s = FpSolid()
    plate = fp_rounded([(-half, 0), (half, 0), (half, L["height"]), (-half, L["height"])], [0.0, 0.0, 5.0, 5.0])
    s.add(s.prism("z", plate, 0, T), s.box(-half, half, low, top, 0, reach))
    if L["brace"] > 0.5:
        b = L["brace"]
        s.add(s.prism("x", [(low + 0.5, T - 0.5), (low + 0.5, T + b), (low, T + b), (low - b, T), (low - b, T - 0.5)], -half, half))
    if p["lip"] > 0:
        e = p["lip"]
        s.add(s.prism("x", [(top - 0.5, reach - 1 - e - 0.5), (top + e, reach - 1), (top + e, reach), (top - 0.5, reach)], -half, half))
    for x in L["xs"]:
        s.cut(s.cylinder("y", (x, seat), r, low - 1, top + p["lip"] + 1),
              s.box(x - r, x + r, low - 1, top + p["lip"] + 1, seat, reach + 1))
    if p["mount"] == "screw":
        head = SCREWS[p["screw"]][1]
        for x in (-half + head / 2 + 3, half - head / 2 - 3):
            _screw_through(s, "z", (x, L["height"] - head / 2 - 3), p["screw"], 0, T, "hi")
    return [fp_item("Wall holder", s.mesh("wall_holder"), count=p["quantity"], assembled=_LYING)]


WALL_COMB = {
    "id": "wall_brush_holder", "family": KITCHEN_FAMILY, "name": "Wall holder for toothbrushes and razors",
    "hint": "Toothbrushes or razors hang by the head in open slots, taped or screwed to the wall.",
    "icon": '<path d="M8 6h32v14H8zM8 20h32v6H8zM16 20v6M24 20v6M32 20v6M22 26v16h4V26"/>',
    "fields": [
        _count("count", "Number of slots", 4, 1, 12, group="Slots"),
        _num("slot", "Slot width", 8, 3, 40, 0.5, group="Slots", hint="Neck just below the head, plus about 1 mm. It must be narrower than the head."),
        _num("pitch", "Room for each item", 28, 10, 120, group="Slots", hint="Width of the head, plus a little air."),
        _num("wall_room", "Slot to wall", 20, 6, 80, group="Slots", hint="From the wall to the middle of the neck."),
        _num("front", "Material in front of the slot", 7, 2, 30, group="Slots"),
        _num("lip", "Front lip height", 3, 0, 15, 0.5, group="Slots"),
        _num("shelf", "Shelf thickness", 5, 3, 15, 0.5, group="Holder"),
        _num("plate", "Plate thickness", 4, 2, 12, 0.2, group="Holder"),
        _choice("mount", "Mounting", "tape", [["tape", "Adhesive tape"], ["screw", "Screws"]], group="Mounting"),
        {**_SCREW, "show_if": {"mount": "screw"}}, _COPIES,
    ],
    "presets": [
        {"name": "Toothbrushes", "params": {}},
        {"name": "Razors", "params": {"count": 2, "slot": 14, "pitch": 55, "wall_room": 24, "lip": 4}},
    ],
    "check": _comb_check, "build": _comb_build, "slicer": _TOUGH,
}

KITCHEN_PARTS: list[dict[str, Any]] = [BAG_CLIP, SPICE_RACK, SPICE_STEPS, SOAP_DISH, BRUSH_STAND, WALL_COMB]
