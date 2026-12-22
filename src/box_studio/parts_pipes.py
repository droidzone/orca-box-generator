"""Clips, clamps, joints and holders for round pipes, tubes and rods.

Clips and clamps are drawn as a profile in XY (y = 0 is the wall, the pipe runs along
z) and printed lying down, so the layers run around the pipe and nothing needs support.
Tube connectors print with their flat side down, rod end holders on their flange.

Pipe sizes are outside diameters: EN 1057 and CTS copper, Schedule 40 PVC, EMT conduit,
bicycle bars and camera rods.  Tolerances vary, so a measured diameter is always possible.
"""

from __future__ import annotations

import math
from typing import Any

from .parts_core import fp_item, fp_msg, fp_pose, fp_transform
from .parts_hardware import (
    HW_QUANTITY, HW_TEST_FIRST, HW_UPRIGHT, SCREW_FIELD, SCREWS, SINK_FIELD, STRONG_SLICER, hw_choice, hw_count, hw_head,
    hw_num, hw_row, hw_row_errors, hw_screw_errors, hw_screw_hole, hw_size, hw_spread, hw_toggle)
from .parts_solid import FpSolid, _frustum, fp_arc, fp_rounded, fp_strip

# id: (label, outside diameter in mm)
PIPE_SIZES: dict[str, tuple[str, float]] = {
    "cu15": ("Copper pipe 15 mm", 15.0),
    "cu22": ("Copper pipe 22 mm", 22.0),
    "cu28": ("Copper pipe 28 mm", 28.0),
    "cts12": ("Copper pipe 1/2 in (15.9 mm)", 15.9),
    "cts34": ("Copper pipe 3/4 in (22.2 mm)", 22.2),
    "pvc12": ("PVC pipe 1/2 in (21.3 mm)", 21.3),
    "pvc34": ("PVC pipe 3/4 in (26.7 mm)", 26.7),
    "pvc1": ("PVC pipe 1 in (33.4 mm)", 33.4),
    "emt12": ("EMT conduit 1/2 in (17.9 mm)", 17.9),
    "emt34": ("EMT conduit 3/4 in (23.4 mm)", 23.4),
    "emt1": ("EMT conduit 1 in (29.5 mm)", 29.5),
    "bar22": ("Bike handlebar at the grips (22.2 mm)", 22.2),
    "bar32": ("Bike handlebar at the stem (31.8 mm)", 31.8),
    "cam15": ("Camera rig rod 15 mm", 15.0),
    "cam19": ("Camera rig rod 19 mm", 19.0),
}
# name: (clearance hole, across flats, nut height, hex head height, cap head diameter)
PIPE_BOLTS: dict[str, tuple[float, float, float, float, float]] = {
    "M3": (3.4, 5.5, 2.4, 2.0, 5.5), "M4": (4.5, 7.0, 3.2, 2.8, 7.0), "M5": (5.5, 8.0, 4.7, 3.5, 8.5),
    "M6": (6.6, 10.0, 5.2, 4.0, 10.0), "M8": (9.0, 13.0, 6.8, 5.3, 13.0),
}
PIPE_MOUNT_BOLTS = {**PIPE_BOLTS, "1/4 in": (6.9, 11.11, 5.56, 4.2, 11.11), "3/8 in": (10.0, 14.29, 8.33, 6.2, 14.29)}
_PIPE_BOLT_LENGTHS = (8, 10, 12, 16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 80, 90, 100, 110, 120, 130, 140, 150)
_PIPE_COLOR = "#b9c2cc"
_SNAP_HINT = "Snap clips have to flex: PETG or nylon last longer than PLA."


def _pipe_size(key: str, diameter_key: str, label: str, default: str, **kw) -> list[dict[str, Any]]:
    """Common size and measured diameter; read them with _pipe_diameter."""
    options = [["custom", "Custom (measured)"]] + [[k, text] for k, (text, _) in PIPE_SIZES.items()]
    return [
        hw_choice(key, label, default, options, wide=True, fills={k: {diameter_key: d} for k, (_, d) in PIPE_SIZES.items()}, **kw),
        hw_num(diameter_key, "Outside diameter of the pipe", PIPE_SIZES[default][1], 4, 120, 0.1,
             **{**kw, "show_if": {**kw.get("show_if", {}), key: "custom"}}),
    ]


def _pipe_diameter(p, key: str = "pipe", diameter_key: str = "diameter") -> float:
    return PIPE_SIZES[p[key]][1] if p[key] in PIPE_SIZES else p[diameter_key]


def _pipe_gap(default: float, hint: str = "") -> dict[str, Any]:
    return hw_num("gap", "Room around the pipe", default, 0, 3, 0.05, hint=hint)


def _pipe_ghost(diameter: float, x: float, y: float, length: float, extra: float = 30.0):
    s = FpSolid()
    return s.add(s.cylinder("z", (x, y), diameter / 2 - 0.02, -extra, length + extra)).mesh()


def _pipe_hexagon(flats: float, cx: float, cy: float) -> list[tuple[float, float]]:
    """Hexagon with a corner in the second direction, so a sideways hole prints with a pointed roof."""
    r = (flats + 0.3) / math.sqrt(3)
    return [(cx + r * math.sin(k * math.pi / 3), cy + r * math.cos(k * math.pi / 3)) for k in range(6)]


def _bolt_radius(bolt) -> float:
    """Room a head or nut needs around the bolt."""
    return max(bolt[4] / 2, (bolt[1] + 0.3) / math.sqrt(3))


def _bolt_text(count: int, name: str, need: float) -> str:
    length = next((n for n in _PIPE_BOLT_LENGTHS if n >= need - 1e-6), math.ceil(need / 10) * 10)
    return f"{count} × {name} × {length} mm"


# Snap clip ------------------------------------------------------------------------
def _pipe_clip_layout(p) -> dict[str, Any]:
    r, t = _pipe_diameter(p) / 2 + p["gap"], p["wall"]
    mid = r + t / 2
    floor = max(p["base"], t) + p["standoff"]
    half_mouth = _pipe_diameter(p) * p["mouth"] / 200
    pitch = 2 * (r + t) + p["spacing"]
    xs = [(k - (p["count"] - 1) / 2) * pitch for k in range(p["count"])]
    neck = min(max(r * 0.55, hw_head(p) / 2 + 1.5 if p["mount"] == "middle" else 0), mid * 0.92)
    left = right = (p["count"] - 1) / 2 * pitch + max(neck, r * 0.8)
    if p["mount"] in ("sides", "side"):
        right = (p["count"] - 1) / 2 * pitch + r + t + hw_head(p) + 5
        if p["mount"] == "sides":
            left = right
    return {"r": r, "t": t, "mid": mid, "floor": floor, "yc": floor + r, "half_mouth": half_mouth, "xs": xs,
            "neck": neck, "left": -left, "right": right, "edge": (p["count"] - 1) / 2 * pitch + r + t}


def _clip_check(p):
    lay = _pipe_clip_layout(p)
    errors = []
    if p["mount"] == "middle":
        if min(lay["half_mouth"], lay["r"] - 0.3) < hw_head(p) / 2 + 0.3 or lay["neck"] < hw_head(p) / 2 + 1.4:
            errors.append("The pipe is too small for a screw behind it. Use a smaller screw or put the screws beside the pipe.")
        errors += hw_screw_errors({**p, "countersunk": True}, lay["floor"]) + hw_row_errors(p, 1, p["length"])
    elif p["mount"] != "none":
        errors += hw_screw_errors(p, p["base"]) + hw_row_errors(p, 1, p["length"])
    warnings = [_SNAP_HINT]
    if lay["t"] > lay["r"] * 0.45:
        warnings.append("The wall is thick for this pipe, so the clip will be stiff and may crack.")
    return {"errors": errors, "warnings": warnings,
            "facts": [hw_size(max(lay["right"], lay["edge"]) - min(lay["left"], -lay["edge"]), lay["yc"] + lay["r"], p["length"]),
                      ("Opening", f"{2 * lay['half_mouth']:.3g} mm")]}


def _clip_build(p):
    s = FpSolid()
    lay, L = _pipe_clip_layout(p), p["length"]
    r, t, mid, yc = lay["r"], lay["t"], lay["mid"], lay["yc"]
    edge = min(1.5, p["base"] * 0.4)
    x0, x1, b = lay["left"], lay["right"], p["base"]
    s.add(s.prism("z", fp_rounded([(x0, 0), (x1, 0), (x1, b), (x0, b)], [0.2, 0.2, edge, edge]), 0, L))
    # Angle between the opening's middle and the centre of a rounded tip.
    tip = math.degrees(math.asin(min(0.995, (lay["half_mouth"] + t / 2) / mid)))
    foot = math.degrees(math.asin(lay["neck"] / mid))
    for x in lay["xs"]:
        s.add(s.prism("z", [(x - lay["neck"], b / 2), (x + lay["neck"], b / 2)] + fp_arc(x, yc, mid, 270 + foot, 270 - foot), 0, L))
        s.add(s.prism("z", fp_strip(fp_arc(x, yc, mid, 90 - tip, tip - 270), t), 0, L))
        if p["mount"] == "middle":
            under = {**p, "countersunk": True}
            hw_screw_hole(s, "y", (x, L / 2), under, 0, lay["floor"], "hi")
            s.cut(s.cylinder("y", (x, L / 2), hw_head(p) / 2 + 0.3, lay["floor"] + 0.2, yc))
    if p["mount"] in ("sides", "side"):
        x = lay["edge"] + (hw_head(p) + 5) / 2
        for u in (x, -x) if p["mount"] == "sides" else (x,):
            hw_screw_hole(s, "y", (u, L / 2), p, 0, b, "hi")
    d = _pipe_diameter(p)
    ghosts = [fp_item("Pipe", _pipe_ghost(d, x, yc, L), assembled=HW_UPRIGHT, reference=True, color=_PIPE_COLOR) for x in lay["xs"]]
    return [fp_item("Pipe clip", s.mesh(), count=p["quantity"], assembled=HW_UPRIGHT)] + ghosts


PIPE_CLIP = {
    "id": "pipe_clip", "family": "Pipes and rods", "name": "Snap-in pipe clip",
    "hint": "The pipe or rod snaps in from the front. One clip or a row of them.",
    "icon": '<path d="M10 40h28M24 40v-5M15 12a13 13 0 1 0 18 0"/><circle cx="24" cy="22" r="8" stroke-dasharray="3 3"/>',
    "fields": [
        *_pipe_size("pipe", "diameter", "Pipe or rod", "cu15"),
        _pipe_gap(0.15), hw_num("wall", "Clip wall", 2.4, 1.2, 8, 0.2),
        hw_num("mouth", "Opening", 80, 60, 95, unit="%", hint="Share of the pipe diameter. Smaller holds tighter."),
        hw_num("length", "Length along the pipe", 14, 6, 80),
        hw_count("count", "Pipes side by side", 1, 1, 8), hw_num("spacing", "Space between clips", 6, 1, 100, show_if={"count": list(range(2, 9))}),
        hw_num("base", "Base thickness", 3.6, 2, 12, 0.2), hw_num("standoff", "Extra distance from the wall", 0, 0, 60),
        hw_choice("mount", "Mounting", "middle", [["middle", "Screw behind the pipe"], ["sides", "Screws on both sides"],
                                                ["side", "Screw on one side"], ["none", "Adhesive tape"]], group="Screws"),
        {**SCREW_FIELD, "default": "3.5", "show_if": {"mount": ["middle", "sides", "side"]}},
        {**SINK_FIELD, "show_if": {"mount": ["sides", "side"]}}, HW_QUANTITY,
    ],
    "presets": [
        {"name": "Copper pipe 15 mm", "params": {"quantity": 4}},
        {"name": "Pair of heating pipes", "params": {"count": 2, "spacing": 25, "standoff": 15}},
        {"name": "Broom holder", "params": {"pipe": "custom", "diameter": 24, "wall": 3, "mouth": 75, "length": 20, "standoff": 12, "screw": "4"}},
    ],
    "check": _clip_check, "build": _clip_build, "slicer": STRONG_SLICER,
}


# Strap ----------------------------------------------------------------------------
def _strap_layout(p) -> dict[str, float]:
    d = _pipe_diameter(p)
    r = d / 2 + p["gap"]
    return {"d": d, "r": r, "R": r + p["wall"], "yc": d - p["squeeze"] - r, "F": hw_head(p) + 5}


def _strap_check(p):
    lay, t = _strap_layout(p), p["wall"]
    errors = hw_screw_errors(p, t) + hw_row_errors(p, p["screws"], p["length"])
    if lay["yc"] < 1.3:
        errors.append("The strap would press the pipe flat. Lower the grip or the room around the pipe.")
    ends = 1 if p["one_sided"] else 2
    return {"errors": errors, "warnings": [HW_TEST_FIRST],
            "facts": [hw_size(2 * lay["R"] + ends * lay["F"], lay["yc"] + lay["R"], p["length"])]}


def _strap_build(p):
    """The pipe lies on the wall; the strap ends a little early, so the screws pull it tight."""
    s = FpSolid()
    lay, t, L = _strap_layout(p), p["wall"], p["length"]
    r, R, yc, F = lay["r"], lay["R"], lay["yc"], lay["F"]
    fillet = max(0.0, min(3.0, yc - t))
    corner = [(R, t + fillet), (R + fillet, t)] if fillet > 0.2 else [(R, t)]
    right = [(r, 0), (R + F, 0), (R + F, t)] + corner[::-1] if yc > t else [(r, 0), (R + F, 0), (R + F, t)]
    start = 0.0 if yc > t else math.degrees(math.asin((t - yc) / R))
    outer = fp_arc(0, yc, R, start, 180 if p["one_sided"] else 180 - start)
    left = [(-R, 0), (-r, 0)] if p["one_sided"] else [(-x, y) for x, y in right[::-1]]
    s.add(s.prism("z", right + outer + left + fp_arc(0, yc, r, 180, 0), 0, L))
    for side in (1,) if p["one_sided"] else (1, -1):
        for z in hw_row(p, p["screws"], 0, L):
            hw_screw_hole(s, "y", (side * (R + F / 2 + min(1.0, fillet / 3)), z), p, 0, t, "hi")
    return [fp_item("Pipe strap", s.mesh(), count=p["quantity"], assembled=HW_UPRIGHT),
            fp_item("Pipe", _pipe_ghost(lay["d"], 0, lay["yc"] + r - lay["d"] / 2, L), assembled=HW_UPRIGHT, reference=True, color=_PIPE_COLOR)]


PIPE_STRAP = {
    "id": "pipe_strap", "family": "Pipes and rods", "name": "Pipe strap",
    "hint": "Screws down over a pipe that lies on a wall, board or beam.",
    "icon": '<path d="M4 38h9V24a11 11 0 0 1 22 0v14h9"/><circle cx="24" cy="27" r="8" stroke-dasharray="3 3"/>',
    "fields": [
        *_pipe_size("pipe", "diameter", "Pipe or rod", "cu22"),
        _pipe_gap(0.2), hw_num("squeeze", "Grip on the pipe", 0.4, 0, 2, 0.1, hint="How much lower than the pipe the strap is. 0 lets the pipe slide."),
        hw_num("wall", "Strap thickness", 4, 2, 12, 0.2), hw_num("length", "Length along the pipe", 16, 8, 100),
        hw_toggle("one_sided", "Screws on one side only", False, group="Screws"),
        SCREW_FIELD, SINK_FIELD, hw_count("screws", "Screws per side", 1, 1, 5, group="Screws"), {**HW_QUANTITY, "default": 2},
    ],
    "check": _strap_check, "build": _strap_build, "slicer": STRONG_SLICER,
}


# Two-piece clamp --------------------------------------------------------------------
_SPLIT = 1.6  # gap between the halves, so the bolts can pull them onto the pipe


def _clamp_layout(p, d: float, mount: str, pocket: tuple[float, float, float] | None = None,
                  extra: float = 0.0) -> dict[str, Any]:
    """Both halves of a clamp.  pocket: (hole, across flats, depth) of the bolt under the pipe;
    extra: more material under the pipe."""
    bolt = PIPE_BOLTS[p["bolt"]]
    r, t, half = d / 2 + p["gap"], p["wall"], _SPLIT / 2
    R, room = r + t, _bolt_radius(bolt)
    ear = max(t, 3.0)
    low_ear = max(t, bolt[2] + 2.6)
    arch = math.sqrt(max(0.0, R * R - (half + ear) ** 2))
    xb = max(r + bolt[0] / 2 + 1.2, arch + room + 0.4)
    if pocket:
        xb = max(xb, pocket[1] / 2 + 0.15 + bolt[0] / 2 + 1.6)
    under = 0.0
    if mount == "plain":
        yc = max(R, half + low_ear)
    else:
        under = t if not pocket else max(t, 3.0) + pocket[2]
        yc = max(under + r, half + bolt[2] + 0.3 + 3.2) + extra
    meat = low_ear - bolt[2] - 0.3 if mount == "plain" else min(yc - half - bolt[2] - 0.3, max(5.0, t))
    return {"d": d, "r": r, "R": R, "yc": yc, "ear": ear, "low_ear": low_ear, "xb": xb, "X": xb + room + 1.5,
            "room": room, "bolt": bolt, "meat": meat, "pocket": pocket, "mount": mount,
            "top": yc + max(R, half + ear), "bolt_length": ear + _SPLIT + meat + bolt[2]}


def _clamp_errors(p, lay) -> list[Any]:
    edge = lay["room"] + 1.5
    need = 2 * edge + (p["bolts"] - 1) * (2 * lay["room"] + 1.5)
    if lay["pocket"]:
        need = max(need, 2 * (lay["pocket"][1] + 0.3) / math.sqrt(3) + 4)
    if p["length"] < need - 1e-6:
        return [fp_msg("The clamp must be at least {n} mm long for these bolts.", n=math.ceil(need))]
    return []


def _clamp_halves(p, lay) -> tuple[FpSolid, FpSolid]:
    """(cap, base) as profiles along the pipe."""
    L, r, R, yc, X, half = p["length"], lay["r"], lay["R"], lay["yc"], lay["X"], _SPLIT / 2
    lip = math.degrees(math.asin(half / r))
    bore_top = fp_arc(0, yc, r, 180 - lip, lip)
    bore_low = fp_arc(0, yc, r, 180 + lip, 360 - lip)

    def shell(ear, sign):
        """Ears and arch above (sign 1) or below the split."""
        y1 = half + ear
        if y1 < R - 0.05:
            a = math.degrees(math.asin(y1 / R))
            top = [(X, y1)] + fp_arc(0, 0, R, a, 180 - a) + [(-X, y1)]
        else:
            top = [(X, y1), (-X, y1)]
        pts = [(X, half)] + top + [(-X, half)]
        return [(x, yc + sign * y) for x, y in pts]

    cap, base = FpSolid(), FpSolid()
    cap.add(cap.prism("z", shell(lay["ear"], 1) + bore_top, 0, L))
    if lay["mount"] == "plain":
        base.add(base.prism("z", shell(lay["low_ear"], -1) + bore_low, 0, L))
    else:
        e = 0.8
        base.add(base.prism("z", [(X, yc - half), (X, e), (X - e, 0), (-X + e, 0), (-X, e), (-X, yc - half)] + bore_low, 0, L))
    bolt = lay["bolt"]
    seat = yc - half - lay["meat"]  # the nuts rest here
    edge = lay["room"] + 1.5
    for z in hw_spread(p["bolts"], edge, L - edge):
        for x in (-lay["xb"], lay["xb"]):
            for s in (cap, base):
                s.cut(s.cylinder("y", (x, z), bolt[0] / 2, -5, lay["top"] + 5))
            base.cut(base.prism("y", _pipe_hexagon(bolt[1], x, z), -5, seat))
    if lay["pocket"]:
        hole, flats, depth = lay["pocket"]
        base.cut(base.cylinder("y", (0, L / 2), hole / 2, -5, yc),
                 base.prism("y", _pipe_hexagon(flats, 0, L / 2), yc - r - depth, yc + 1))
    return cap, base


def _pipe_clamp_layout(p):
    pocket = None
    if p["mount"] == "thread":
        hole, flats, nut, _, _ = PIPE_MOUNT_BOLTS[p["thread"]]
        pocket = (hole, flats, nut + 0.3)
    return _clamp_layout(p, _pipe_diameter(p), p["mount"], pocket)


def _pipe_clamp_check(p):
    lay = _pipe_clamp_layout(p)
    errors = _clamp_errors(p, lay)
    width = 2 * lay["X"]
    if p["mount"] == "surface":
        errors += hw_screw_errors(p, p["base"]) + hw_row_errors(p, p["screws"], p["length"])
        width += 2 * (hw_head(p) + 5)
        if p["base"] > lay["yc"] - _SPLIT / 2 - 1:
            errors.append("The base is too thick for this pipe.")
    facts = [hw_size(width, lay["top"], p["length"]),
             ("Bolts and nuts", _bolt_text(2 * p["bolts"], p["bolt"], lay["bolt_length"]))]
    if lay["pocket"]:
        facts.append(("Nut under the pipe", p["thread"]))
    return {"errors": errors, "warnings": [HW_TEST_FIRST], "facts": facts}


def _pipe_clamp_build(p):
    lay, L = _pipe_clamp_layout(p), p["length"]
    cap, base = _clamp_halves(p, lay)
    if p["mount"] == "surface":
        F, X, b = hw_head(p) + 5, lay["X"], p["base"]
        for side in (-1, 1):
            # Starts beside the nuts, so their pockets stay open.
            x0, x1 = sorted((side * (X - 1), side * (X + F)))
            radii = [0, 0.2, b * 0.4, 0] if side > 0 else [0.2, 0, 0, b * 0.4]
            base.add(base.prism("z", fp_rounded([(x0, 0), (x1, 0), (x1, b), (x0, b)], radii), 0, L))
            for z in hw_row(p, p["screws"], 0, L):
                hw_screw_hole(base, "y", (side * (X + F / 2), z), p, 0, b, "hi")
    return [fp_item("Clamp base", base.mesh(), count=p["quantity"], assembled=HW_UPRIGHT),
            fp_item("Clamp cap", cap.mesh(), count=p["quantity"], assembled=HW_UPRIGHT, color="#8aa0b8"),
            fp_item("Pipe", _pipe_ghost(lay["d"], 0, lay["yc"], L), assembled=HW_UPRIGHT, reference=True, color=_PIPE_COLOR)]


_BOLT_FIELDS = [
    hw_choice("bolt", "Clamp bolt", "M4", [[k, k] for k in PIPE_BOLTS], group="Bolts", literal_options=True),
    hw_count("bolts", "Bolts per side", 1, 1, 4, group="Bolts"),
]
_LINER_HINT = "Raise it to line the clamp with rubber or tape."

PIPE_CLAMP = {
    "id": "pipe_clamp", "family": "Pipes and rods", "name": "Bolted pipe clamp",
    "hint": "Two halves that bolt around a pipe, bar or rod: on a wall, as a collar, or with a nut for a camera or lamp.",
    "icon": '<path d="M6 22h8a10 10 0 0 1 20 0h8M6 27h8a10 10 0 0 0 20 0h8M6 27v13h36V27"/>',
    "fields": [
        *_pipe_size("pipe", "diameter", "Pipe or rod", "cu22"),
        hw_choice("mount", "Mounting", "surface", [["surface", "Screwed to a wall or board"], ["thread", "Nut for a camera, lamp or accessory"],
                                                 ["plain", "Clamp only"]], wide=True),
        _pipe_gap(0.1, _LINER_HINT), hw_num("wall", "Wall thickness", 4, 2, 14, 0.2),
        hw_num("length", "Length along the pipe", 20, 8, 100),
        hw_choice("thread", "Accessory thread", "1/4 in", [[k, k] for k in PIPE_MOUNT_BOLTS], literal_options=True,
                hint="Cameras, action-cam mounts and most photo gear use 1/4 inch.", show_if={"mount": "thread"}),
        *_BOLT_FIELDS,
        hw_num("base", "Base thickness", 5, 2, 15, 0.2, show_if={"mount": "surface"}),
        {**SCREW_FIELD, "show_if": {"mount": "surface"}}, {**SINK_FIELD, "show_if": {"mount": "surface"}},
        hw_count("screws", "Screws per side", 1, 1, 5, group="Screws", show_if={"mount": "surface"}), HW_QUANTITY,
    ],
    "presets": [
        {"name": "Wall clamp", "params": {}},
        {"name": "Handlebar camera mount", "params": {"pipe": "bar32", "diameter": 31.8, "mount": "thread", "gap": 0.5, "length": 22}},
        {"name": "Stop collar", "params": {"pipe": "cam15", "diameter": 15, "mount": "plain", "gap": 0, "length": 12, "bolt": "M3", "wall": 3}},
    ],
    "check": _pipe_clamp_check, "build": _pipe_clamp_build, "slicer": STRONG_SLICER,
}


# Swivel joint -----------------------------------------------------------------------
def _swivel_layouts(p):
    hole, flats, nut, head, _ = PIPE_BOLTS[p["pivot"]]
    pocket = (hole, flats, max(nut, head) + 0.3)
    diameters = (_pipe_diameter(p), _pipe_diameter(p, "pipe_b", "diameter_b"))
    grip = sum(x["yc"] - x["r"] - x["pocket"][2] for x in (_clamp_layout(p, d, "thread", pocket) for d in diameters)) + nut
    # The pipes cover both ends of the pivot bolt, so the bases grow until a bolt you can buy fits exactly.
    length = next(n for n in _PIPE_BOLT_LENGTHS if n >= grip - 1e-6)
    return length, [_clamp_layout(p, d, "thread", pocket, (length - grip) / 2) for d in diameters]


def _swivel_check(p):
    length, (a, b) = _swivel_layouts(p)
    errors = _clamp_errors(p, max(a, b, key=lambda x: x["room"]))
    side_bolts = {}
    for lay in (a, b):
        text = _bolt_text(1, p["bolt"], lay["bolt_length"])[4:]
        side_bolts[text] = side_bolts.get(text, 0) + 2 * p["bolts"]
    facts = [hw_size(2 * max(a["X"], b["X"]), a["top"] + b["top"], p["length"]),
             ("Bolts and nuts", ", ".join(f"{n} × {text}" for text, n in side_bolts.items())),
             ("Pivot bolt, hex head", f"{p['pivot']} × {length} mm")]
    return {"errors": errors, "warnings": [HW_TEST_FIRST, "Put the nuts and the pivot bolt in first; the pipes cover them."], "facts": facts}


def _swivel_build(p):
    _, (a, b) = _swivel_layouts(p)
    L = p["length"]
    # Clamp B hangs upside down below clamp A and turns about the bolt between them.
    flip = fp_pose(rx=90, ry=180)
    centre = fp_pose(move=(0, L / 2, 0))
    up, down = centre @ HW_UPRIGHT, centre @ flip
    motion = {"type": "rotate", "origin": [0, 0, 0], "axis": [0, 0, 1], "range": [0, 180], "start": 0.5}
    items = []
    for name, lay, pose, turn in (("A", a, up, None), ("B", b, down, motion)):
        cap, base = _clamp_halves(p, lay)
        items += [fp_item(f"Clamp base {name}", base.mesh(), count=p["quantity"], assembled=pose, motion=turn),
                  fp_item(f"Clamp cap {name}", cap.mesh(), count=p["quantity"], assembled=pose, motion=turn, color="#8aa0b8"),
                  fp_item("Pipe", _pipe_ghost(lay["d"], 0, lay["yc"], L), assembled=pose, motion=turn, reference=True, color=_PIPE_COLOR)]
    return items


PIPE_SWIVEL = {
    "id": "pipe_swivel", "family": "Pipes and rods", "name": "Swivel tube joint",
    "hint": "Joins two tubes at any angle, each in its own clamp. The sizes may differ.",
    "icon": '<path d="M8 40 40 8M8 8l32 32"/><circle cx="24" cy="24" r="8"/><circle cx="24" cy="24" r="2"/>',
    "fields": [
        *_pipe_size("pipe", "diameter", "Tube A", "cam15"), *_pipe_size("pipe_b", "diameter_b", "Tube B", "cam15"),
        _pipe_gap(0.1, _LINER_HINT), hw_num("wall", "Wall thickness", 4, 2, 14, 0.2),
        hw_num("length", "Length along the pipe", 24, 8, 100),
        hw_choice("pivot", "Pivot bolt", "M6", [["M5", "M5"], ["M6", "M6"], ["M8", "M8"]], group="Bolts", literal_options=True),
        *_BOLT_FIELDS, HW_QUANTITY,
    ],
    "check": _swivel_check, "build": _swivel_build, "slicer": STRONG_SLICER,
}


# Fixed joint ------------------------------------------------------------------------
def _cross_layout(p):
    bolt, half = PIPE_BOLTS[p["bolt"]], _SPLIT / 2
    ds = [_pipe_diameter(p), _pipe_diameter(p, "pipe_b", "diameter_b")]
    rs = [d / 2 + p["gap"] for d in ds]
    c = max(rs) + bolt[0] / 2 + 1.6
    side = 2 * (c + _bolt_radius(bolt) + 1.5)
    heights = [max(p["wall"] + r - half, 3.0) for r in rs]
    return {"d": ds, "r": rs, "c": c, "side": side, "h": heights, "stack": 2 * sum(heights) + 2 * _SPLIT, "bolt": bolt}


def _cross_check(p):
    lay = _cross_layout(p)
    return {"errors": [], "warnings": [HW_TEST_FIRST],
            "facts": [hw_size(lay["side"], lay["side"], lay["stack"]),
                      ("Bolts and nuts", _bolt_text(4, p["bolt"], lay["stack"] + lay["bolt"][2] + 1))]}


def _cross_build(p):
    """Four plates in a stack, printed with the groove up; the same four bolts hold both tubes."""
    lay = _cross_layout(p)
    side, c, half = lay["side"], lay["c"], _SPLIT / 2
    S = side / 2
    items, ghosts, z = [], [], 0.0
    for name, d, r, h, turn in zip("AB", lay["d"], lay["r"], lay["h"], (0, 0 if p["angle"] == "parallel" else 90)):
        s = FpSolid()
        s.add(s.bevelled("z", fp_rounded([(-S, -S), (S, -S), (S, S), (-S, S)], min(4.0, side / 6)), 0, h, 0.6, 0))
        s.cut(s.cylinder("x", (0, h + half), r, -S - 1, S + 1))
        for x in (-c, c):
            for y in (-c, c):
                s.cut(s.cylinder("z", (x, y), lay["bolt"][0] / 2, -1, h + 1))
        high = z + 2 * h + _SPLIT
        poses = [fp_pose(rz=turn, move=(0, 0, z)), fp_pose(rx=180, rz=turn, move=(0, 0, high))]
        items.append(fp_item(f"Clamp plate {name}", s.mesh(), count=2 * p["quantity"], assembled=poses,
                             color=None if name == "A" else "#8aa0b8"))
        g = FpSolid()
        g.add(g.cylinder("x", (0, 0), d / 2 - 0.02, -S - 35, S + 35))
        ghosts.append(fp_item("Pipe", g.mesh(), assembled=fp_pose(rz=turn, move=(0, 0, z + h + half)), reference=True, color=_PIPE_COLOR))
        z = high
    return items + ghosts


PIPE_CROSS = {
    "id": "pipe_cross", "family": "Pipes and rods", "name": "Fixed tube joint",
    "hint": "Holds two tubes crossed or side by side with four long bolts. Stiffer than the swivel joint.",
    "icon": '<rect x="13" y="13" width="22" height="22" rx="3"/><path d="M20 4v9M28 4v9M20 35v9M28 35v9M4 20h9M4 28h9M35 20h9M35 28h9"/>',
    "fields": [
        *_pipe_size("pipe", "diameter", "Tube A", "emt12"), *_pipe_size("pipe_b", "diameter_b", "Tube B", "emt12"),
        hw_choice("angle", "Tube direction", "crossed", [["crossed", "Crossed at 90°"], ["parallel", "Side by side"]]),
        _pipe_gap(0.1, _LINER_HINT), hw_num("wall", "Material behind each tube", 4, 2, 20, 0.2),
        {**_BOLT_FIELDS[0], "default": "M5"}, HW_QUANTITY,
    ],
    "check": _cross_check, "build": _cross_build, "slicer": STRONG_SLICER,
}


# Tube connector ----------------------------------------------------------------------
# Directions of the sockets; the connector always lies flat on -z.
_CONNECTOR_ARMS = {
    "straight": ("+x", "-x"), "elbow": ("+x", "+z"), "tee": ("+x", "-x", "+z"), "corner": ("+x", "+y", "+z"),
    "tee4": ("+x", "-x", "+y", "+z"), "cross": ("+x", "-x", "+y", "-y"), "cross5": ("+x", "-x", "+y", "-y", "+z"),
}
_CONNECTOR_STOP = 1.6  # material between the ends of two tubes


def _connector_layout(p):
    d = _pipe_diameter(p) if p["profile"] == "round" else p["square"]
    b = d / 2 + p["gap"]
    start = b + _CONNECTOR_STOP
    return {"d": d, "b": b, "S": b + p["wall"], "start": start, "end": start + p["depth"]}


def _connector_check(p):
    lay = _connector_layout(p)
    errors, warnings = [], [HW_TEST_FIRST]
    if p["locked"]:
        need = hw_head(p) / 2 + 2
        if 0.3 * p["depth"] < need:
            errors.append(fp_msg("The sockets must be at least {n} mm deep for these screws.", n=math.ceil(need / 0.3)))
    elif p["gap"] > 0.05:
        warnings.append("Without screws, glue the tubes in or they can pull out.")
    if p["depth"] < 0.8 * lay["d"]:
        warnings.append("Short sockets wobble. Make them about as deep as the tube is wide, or deeper.")
    arms = _CONNECTOR_ARMS[p["shape"]]
    ends = [sum(lay["end"] if sign + axis in arms else lay["S"] for sign in "+-") for axis in "xyz"]
    return {"errors": errors, "warnings": warnings,
            "facts": [hw_size(*ends), ("Tube length lost at each end", f"{lay['start']:.4g} mm")]}


def _connector_bore(p, b: float, sideways: bool) -> list[tuple[float, float]]:
    if p["profile"] == "square":
        return [(-b, -b), (b, -b), (b, b), (-b, b)]
    if not sideways:
        return fp_arc(0, 0, b, 0, 360)[:-1]
    # A lying round hole gets a slightly raised flat roof, because its top layers sag.
    a = 60.0
    roof = b + min(0.4, p["wall"] / 4)
    x = b * math.cos(math.radians(a)) - (roof - b * math.sin(math.radians(a))) / math.tan(math.radians(90 - a))
    if x < 0.3:
        return fp_arc(0, 0, b, 0, 360)[:-1]
    return [(-x, roof)] + fp_arc(0, 0, b, 180 - a, 360 + a) + [(x, roof)]


def _connector_build(p):
    lay = _connector_layout(p)
    S, b, start, end = lay["S"], lay["b"], lay["start"], lay["end"]
    s = FpSolid()
    arms = _CONNECTOR_ARMS[p["shape"]]

    def spans(sign, lo, hi):
        return (lo, hi) if sign == "+" else (-hi, -lo)

    e = min(1.0, p["wall"] / 3)
    square = [(-S, -S), (S, -S), (S, S), (-S, S)]
    outline = [(-S + e, -S), (S - e, -S), (S, -S + e), (S, S - e), (S - e, S), (-S + e, S), (-S, S - e), (-S, -S + e)]
    s.add(s.box(-S, S, -S, S, -S, S))
    for sign, axis in arms:
        s.add(s.prism(axis, outline if axis != "z" else square, *spans(sign, S - 0.5, end)))
    if p["brace"] and "+z" in arms:
        reach, w = S + 0.45 * p["depth"], min(S - 0.5, p["wall"] / 2 + 1)
        for sign, axis in arms:
            if axis != "z":
                k = 1 if sign == "+" else -1
                pts = [(k * (S - 1), S - 1), (k * reach, S - 1), (k * reach, S), (k * S, reach), (k * (S - 1), reach)]
                s.add(s.prism("y" if axis == "x" else "x", pts, -w, w))
    for sign, axis in arms:
        bore = _connector_bore(p, b, axis != "z")
        lo, hi = spans(sign, start, end + 1)
        s.cut([_frustum(axis, bore, bore, lo, hi)])
        lead = min(0.8, p["wall"] / 3)
        wide = [(x * (1 + (lead + 0.2) / b), y * (1 + (lead + 0.2) / b)) for x, y in bore]
        if sign == "+":
            s.cut([_frustum(axis, bore, wide, end - lead, end + 0.2)])
        else:
            s.cut([_frustum(axis, wide, bore, -end - 0.2, -end + lead)])
        if p["locked"]:
            at = (1 if sign == "+" else -1) * (start + 0.7 * p["depth"])
            r = SCREWS[p["screw"]][0] / 2  # clearance: the screw bites into the tube
            if axis == "y":
                s.cut(s.cylinder("x", (at, 0), r, -S - 1, 0))
            elif axis == "x":
                s.cut(s.cylinder("y", (at, 0), r, -S - 1, 0))
            else:
                s.cut(s.cylinder("y", (0, at), r, -S - 1, 0))
    ghosts = []
    turns = {"x": fp_pose(ry=90), "y": fp_pose(rx=-90), "z": fp_pose()}
    for sign, axis in arms:
        g = FpSolid()
        lo, hi = spans(sign, start + 0.05, end + 40)
        q = lay["d"] / 2 - 0.02
        g.add(g.cylinder("z", (0, 0), q, lo, hi) if p["profile"] == "round" else g.box(-q, q, -q, q, lo, hi))
        ghosts.append(fp_item("Pipe", g.mesh(), assembled=fp_pose(move=(0, 0, S)) @ turns[axis], reference=True, color=_PIPE_COLOR))
    mesh = fp_transform(s.mesh(), fp_pose(move=(0, 0, S)))
    return [fp_item("Tube connector", mesh, count=p["quantity"])] + ghosts


TUBE_CONNECTOR = {
    "id": "tube_connector", "family": "Pipes and rods", "name": "Tube connector",
    "hint": "Corner, T and cross sockets for shelves, frames and stands, for round or square tube.",
    "icon": '<path d="M8 6h14v18h18v14H8z"/><path d="M8 13h14M33 24v14"/>',
    "fields": [
        hw_choice("shape", "Shape", "corner", [
            ["straight", "Straight"], ["elbow", "90° bend"], ["tee", "T-shape"], ["corner", "Corner, 3 tubes"],
            ["tee4", "Frame side, 4 tubes"], ["cross", "Flat cross, 4 tubes"], ["cross5", "Cross with upright, 5 tubes"]], wide=True),
        hw_choice("profile", "Tube type", "round", [["round", "Round"], ["square", "Square"]]),
        *_pipe_size("pipe", "diameter", "Pipe or rod", "pvc12", show_if={"profile": "round"}),
        hw_num("square", "Outside width of the square tube", 20, 6, 80, 0.1, show_if={"profile": "square"}),
        _pipe_gap(0.2, "Raise it if the tube does not go in."), hw_num("wall", "Wall thickness", 4, 1.6, 12, 0.2),
        hw_num("depth", "Socket depth", 30, 8, 120), hw_toggle("brace", "Corner braces", True),
        hw_toggle("locked", "Screw hole in each socket", True, group="Screws"),
        {**SCREW_FIELD, "default": "3.5", "show_if": {"locked": True}}, HW_QUANTITY,
    ],
    "presets": [
        {"name": "Shelf corner", "params": {"quantity": 4}},
        {"name": "Square tube 20 mm", "params": {"profile": "square", "wall": 3.6}},
        {"name": "Table leg joint", "params": {"shape": "tee4", "pipe": "pvc1", "diameter": 33.4, "depth": 45, "wall": 5, "screw": "4"}},
    ],
    "check": _connector_check, "build": _connector_build, "slicer": STRONG_SLICER,
}


# Rod end holder ------------------------------------------------------------------------
def _holder_layout(p):
    r = _pipe_diameter(p) / 2 + p["gap"]
    R = r + p["wall"]
    return {"r": r, "R": R, "ring": R + hw_head(p) / 2 + 1.5, "flange": R + hw_head(p) + 4}


def _holder_check(p):
    lay = _holder_layout(p)
    return {"errors": hw_screw_errors(p, p["base"]), "warnings": [HW_TEST_FIRST],
            "facts": [hw_size(2 * lay["flange"], 2 * lay["flange"], p["base"] + p["depth"])]}


def _holder_build(p):
    s = FpSolid()
    lay, b, H = _holder_layout(p), p["base"], p["base"] + p["depth"]
    r, R, F = lay["r"], lay["R"], lay["flange"]
    e = min(1.0, b / 3)
    s.add(s.revolve("z", (0, 0), [(F, 0), (F, b - e), (F - e, b)]), s.cylinder("z", (0, 0), R, b / 2, H))
    if p["open"]:
        s.cut(s.prism("z", [(r, F + 1), (-r, F + 1)] + fp_arc(0, 0, r, 180, 360), b, H + 1))
    else:
        s.cut(s.cylinder("z", (0, 0), r, b, H + 1))
    for k in range(p["screws"]):
        a = math.pi * (2 * k + 1) / p["screws"] + (0 if p["screws"] % 2 == 0 else math.pi / 2)
        hw_screw_hole(s, "z", (lay["ring"] * math.cos(a), lay["ring"] * math.sin(a)), p, 0, b, "hi")
    d = _pipe_diameter(p)
    g = FpSolid()
    g.add(g.cylinder("z", (0, 0), d / 2 - 0.02, b + 0.1, H + 60))
    drop = d / 2 - r  # the rod rests at the bottom of the socket
    return [fp_item("Rod holder", s.mesh(), count=p["quantity"], assembled=HW_UPRIGHT),
            fp_item("Pipe", g.mesh(), assembled=fp_pose(rx=90, move=(0, 0, drop)), reference=True, color=_PIPE_COLOR)]


ROD_HOLDER = {
    "id": "rod_holder", "family": "Pipes and rods", "name": "Rod end holder",
    "hint": "Holds the end of a closet, curtain or towel rod on a side wall.",
    "icon": '<circle cx="24" cy="24" r="19"/><path d="M13 8v16a11 11 0 0 0 22 0V8"/><circle cx="11" cy="35" r="1.5"/><circle cx="37" cy="35" r="1.5"/>',
    "fields": [
        *_pipe_size("pipe", "diameter", "Pipe or rod", "emt1"),
        hw_toggle("open", "Open at the top", True), _pipe_gap(0.5), hw_num("wall", "Wall thickness", 5, 2, 15, 0.2),
        hw_num("depth", "Socket depth", 18, 5, 80), hw_num("base", "Flange thickness", 5, 2, 15, 0.2),
        SCREW_FIELD, SINK_FIELD, hw_count("screws", "Screws", 4, 2, 8, group="Screws"), {**HW_QUANTITY, "default": 2},
    ],
    "check": _holder_check, "build": _holder_build, "slicer": STRONG_SLICER,
}

PIPE_PARTS: list[dict[str, Any]] = [PIPE_CLIP, PIPE_STRAP, PIPE_CLAMP, PIPE_SWIVEL, PIPE_CROSS, TUBE_CONNECTOR, ROD_HOLDER]
