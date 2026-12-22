"""Desk & cable organizers: pen cup, cable clips, desk-edge cable holder, power strip box.

Every part is made of vertical prisms in print orientation (the clips and the
desk-edge holder lie on their side), so nothing here needs support material.
"""

from __future__ import annotations

import math

import numpy as np

from .parts_core import fp_item, fp_msg, fp_pose
from .prism_mesh import PrismStack, prism_box, prism_circle, prism_rounded

DESK_FAMILY = "Desk & cables"
_SQRT3 = math.sqrt(3.0)
_SEAM_GAP = 0.1  # half the gap between two box pieces
_PILLAR_DEPTH = 8.0
_PILLAR_HALF = 10.0
_PILLAR_AXIS = 3.7  # dovetail centre, measured from the inner wall face
_TONGUE_LENGTH = 4.0
_TONGUE_NECK = 1.5
_TONGUE_TIP = 2.7
_LID_LIP = 6.0
_LID_LIP_WALL = 1.6
_VENT_WIDTH = 3.0
_VENT_PITCH = 8.0
_VENT_MAX_HEIGHT = 45.0
_STRONG = {"spiral_mode": "0", "wall_loops": "4"}


def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _count(key, label, default, lo, hi, **kw):
    return {"key": key, "label": label, "type": "integer", "default": default, "min": lo, "max": hi, **kw}


def _sel(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": options, **kw}


def _flag(key, label, default, **kw):
    return {"key": key, "label": label, "type": "toggle", "default": default, **kw}


def _sizes(*values):
    return " × ".join(f"{v:.1f}".rstrip("0").rstrip(".") for v in values) + " mm"


PEN_CUP_FIELDS = [
    _sel("shape", "Shape", "rect", [["rect", "Rectangle"], ["round", "Round"], ["hex", "Hexagon"]]),
    _num("width", "Width", 80.0, 30.0, 250.0, hint="Outside size. For a hexagon, measured across the flats."),
    _num("depth", "Depth", 80.0, 30.0, 250.0, show_if={"shape": "rect"}),
    _num("height", "Height", 100.0, 20.0, 220.0),
    _num("corner", "Corner radius", 8.0, 0.0, 40.0, 0.5, show_if={"shape": "rect"}),
    _num("wall", "Wall thickness", 2.0, 0.8, 6.0, 0.1),
    _num("floor", "Floor thickness", 2.0, 0.8, 8.0, 0.1),
    _count("cols", "Compartments across", 2, 1, 6),
    _count("rows", "Compartments deep", 2, 1, 6),
    _num("divider_drop", "Dividers below the rim", 15.0, 0.0, 150.0),
    _num("tray_depth", "Front tray depth", 0.0, 0.0, 120.0, show_if={"shape": "rect"},
         hint="A low tray in front for clips and erasers. 0 leaves it out."),
    _num("tray_height", "Front tray height", 25.0, 8.0, 100.0, show_if={"shape": "rect"}),
]

CABLE_CLIP_FIELDS = [
    _num("cable", "Cable diameter", 5.0, 2.0, 25.0, 0.1, hint="Measure the cable itself, not its plug."),
    _count("count", "Number of cables", 4, 1, 12),
    _num("clearance", "Room around the cable", 0.4, 0.0, 2.0, 0.1),
    _num("opening", "Opening", 75.0, 50.0, 100.0, 1.0, "%",
         hint="Width of the slot as a share of the cable. Smaller holds tighter."),
    _num("wall", "Clip wall", 1.8, 1.0, 5.0, 0.1),
    _num("gap", "Space between clips", 3.0, 0.0, 30.0, 0.5),
    _num("length", "Length along the cable", 12.0, 5.0, 60.0),
    _num("base", "Base thickness", 2.4, 1.2, 8.0, 0.1),
    _sel("mount", "Mounting", "tape", [["tape", "Adhesive tape"], ["screw", "Screws"]]),
    _num("screw", "Screw diameter", 4.0, 2.0, 8.0, 0.1, show_if={"mount": "screw"}),
    _count("quantity", "Copies", 1, 1, 24),
]

DESK_EDGE_FIELDS = [
    _num("desk", "Desk thickness", 25.0, 8.0, 80.0, 0.5),
    _num("cable", "Cable diameter", 5.0, 2.0, 15.0, 0.1, hint="Measure the cable itself, not its plug."),
    _count("count", "Number of cables", 4, 1, 10),
    _num("spacing", "Distance between cables", 16.0, 6.0, 60.0, 0.5),
    _num("opening", "Opening", 80.0, 50.0, 100.0, 1.0, "%",
         hint="Width of the slot as a share of the cable. Smaller holds tighter."),
    _num("reach", "Grip depth on the desk", 30.0, 12.0, 80.0),
    _num("grip", "Grip squeeze", 0.8, 0.0, 3.0, 0.1,
         hint="How much narrower the clamp is at its tip than the desk."),
    _num("wall", "Clamp thickness", 4.0, 2.4, 10.0, 0.1),
]

POWER_BOX_FIELDS = [
    _num("strip_length", "Power strip length", 300.0, 80.0, 700.0, group="Power strip"),
    _num("strip_width", "Power strip width", 55.0, 30.0, 150.0, group="Power strip"),
    _num("strip_height", "Power strip height", 40.0, 15.0, 100.0, group="Power strip"),
    _num("plug_height", "Room above for plugs", 60.0, 20.0, 150.0,
         hint="Height of the tallest charger or plug, plus its cable bend.", group="Power strip"),
    _num("side_room", "Room on each side", 10.0, 2.0, 80.0, group="Power strip"),
    _num("end_room", "Room at each end", 35.0, 2.0, 120.0, group="Power strip"),
    _sel("ends", "Cord openings at the ends", "both",
         [["both", "Both ends"], ["left", "Left end"], ["right", "Right end"], ["none", "None"]], group="Openings"),
    _count("back_exits", "Openings along the back", 2, 0, 8, group="Openings"),
    _num("exit_width", "Opening width", 25.0, 6.0, 60.0, group="Openings"),
    _num("exit_depth", "Opening depth", 30.0, 10.0, 100.0, hint="Measured down from the rim.", group="Openings"),
    _flag("vents", "Ventilation slots", True, group="Openings"),
    _flag("lid", "Lid", True, group="Box and printing"),
    _num("wall", "Wall thickness", 2.4, 1.6, 6.0, 0.1, group="Box and printing"),
    _num("floor", "Floor thickness", 2.4, 1.2, 6.0, 0.1, group="Box and printing"),
    _num("corner", "Corner radius", 8.0, 0.0, 30.0, 0.5, group="Box and printing"),
    _num("clearance", "Fit clearance", 0.25, 0.1, 0.8, 0.05, group="Box and printing"),
    _num("bed", "Longest piece your printer fits", 250.0, 100.0, 1000.0, 5.0,
         hint="A longer box is split into pieces that slide together.", group="Box and printing"),
]


def _round_bands(centre, r, peaked=False, step=0.15):
    """Height bands of a hole lying flat: (z0, z1, half width) for each thin layer.

    ``peaked`` gives the hole a 45 degree roof so it prints without support.
    """
    top = r * math.sqrt(2) if peaked else r
    n = 2 * int(math.ceil((r + top) / step / 2))
    edges = [-r + (r + top) * k / n for k in range(n + 1)]
    bands = []
    for a, b in zip(edges, edges[1:]):
        mid = (a + b) / 2
        half = top - mid if peaked and mid > r / math.sqrt(2) else math.sqrt(max(r * r - mid * mid, 0.0))
        bands.append((centre + a, centre + b, half))
    return bands


# --- pen cup -----------------------------------------------------------------


def _cup_outline(p, inset):
    if p["shape"] == "round":
        return prism_circle(0.0, 0.0, p["width"] / 2 - inset)
    if p["shape"] == "hex":
        r = (p["width"] - 2 * inset) / _SQRT3
        a = np.arange(6) * math.pi / 3
        return np.column_stack((r * np.cos(a), r * np.sin(a)))
    return prism_rounded(p["width"] - 2 * inset, p["depth"] - 2 * inset, max(p["corner"] - inset, 0.0))


def _cup_inner(p):
    """Inside width and depth of the cup."""
    if p["shape"] == "hex":
        return (p["width"] - 2 * p["wall"]) * 2 / _SQRT3, p["width"] - 2 * p["wall"]
    d = p["width"] if p["shape"] == "round" else p["depth"]
    return p["width"] - 2 * p["wall"], d - 2 * p["wall"]


def check_pen_cup(p):
    errors, warnings = [], []
    iw, idp = _cup_inner(p)
    cw = (iw - (p["cols"] - 1) * p["wall"]) / p["cols"]
    cd = (idp - (p["rows"] - 1) * p["wall"]) / p["rows"]
    depth = p["width"] if p["shape"] != "rect" else p["depth"]
    tray = p["tray_depth"] if p["shape"] == "rect" else 0.0
    if min(cw, cd) < 9.0:
        errors.append(fp_msg("Compartments are {size} mm wide: a pen needs at least 9 mm. Use fewer compartments or a bigger cup.",
                             size=round(min(cw, cd), 1)))
    if p["shape"] == "rect" and p["corner"] > min(p["width"], p["depth"]) / 2:
        errors.append("The corner radius is larger than half the cup.")
    if p["floor"] >= p["height"] - 5:
        errors.append("The cup is too shallow for this floor thickness.")
    if (p["cols"] > 1 or p["rows"] > 1) and p["height"] - p["divider_drop"] < p["floor"] + 5:
        errors.append("The dividers are too low: raise them closer to the rim.")
    if tray:
        if tray < 2 * p["wall"] + 8:
            errors.append(fp_msg("The front tray needs at least {size} mm of depth.", size=round(2 * p["wall"] + 8, 1)))
        if p["tray_height"] > p["height"]:
            errors.append("The front tray is taller than the cup.")
        elif p["tray_height"] < p["floor"] + 3:
            errors.append("The front tray is too low for this floor thickness.")
    if p["height"] > 2.5 * min(p["width"], depth + tray):
        warnings.append("This cup is tall and narrow and may tip over with long pens.")
    across = p["width"] * (2 / _SQRT3 if p["shape"] == "hex" else 1)
    facts = [("Overall size", _sizes(across, depth + tray, p["height"]))]
    if p["cols"] * p["rows"] > 1:
        facts.append(("Compartment size", _sizes(cw, cd)))
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _build_pen_cup(p):
    h, w, d, t, f = p["height"], p["width"], p["depth"], p["wall"], p["floor"]
    s = PrismStack()
    half_y = (d if p["shape"] == "rect" else w) / 2
    tray = p["tray_depth"] if p["shape"] == "rect" else 0.0
    if tray:
        # Drawn first: the cup then restores its own front wall over the tray.
        th = p["tray_height"]
        front = -half_y - tray
        rear = -half_y + min(max(p["corner"], t), d / 2)  # behind the cup's rounded front corners
        r = min(p["corner"], tray / 2, w / 2)
        s.add(prism_rounded(w, tray, r, 0.0, front + tray / 2), 0.0, th)
        s.add(prism_box(-w / 2, w / 2, front + tray / 2, rear), 0.0, th)
        s.cut(prism_rounded(w - 2 * t, tray - t, max(r - t, 0.0), 0.0, front + t + (tray - t) / 2), f, th)
    s.add(_cup_outline(p, 0.0), 0.0, h)
    s.cut(_cup_outline(p, t), f, h)
    top = h - p["divider_drop"]
    iw, idp = _cup_inner(p)
    cw = (iw - (p["cols"] - 1) * t) / p["cols"]
    cd = (idp - (p["rows"] - 1) * t) / p["rows"]
    middle = _cup_outline(p, t / 2)  # dividers end inside the wall
    for i in range(1, p["cols"]):
        x = -iw / 2 + i * cw + (i - 1) * t
        s.add(prism_box(x, x + t, -half_y, half_y), 0.0, top, middle)
    for i in range(1, p["rows"]):
        y = -idp / 2 + i * cd + (i - 1) * t
        s.add(prism_box(-w, w, y, y + t), 0.0, top, middle)
    return [fp_item("Pen cup", s.mesh("pen_cup"))]


# --- cable clips ---------------------------------------------------------------


def _clip_layout(p):
    r = (p["cable"] + p["clearance"]) / 2
    outer = r + p["wall"]
    pitch = 2 * outer + p["gap"]
    ear = 2.6 * p["screw"] + 4 if p["mount"] == "screw" else 0.0
    row = 2 * outer + (p["count"] - 1) * pitch
    width = row + 2 * ear
    xs = [(i - (p["count"] - 1) / 2) * pitch for i in range(p["count"])]
    return {"r": r, "outer": outer, "pitch": pitch, "ear": ear, "width": width, "xs": xs,
            "axis": p["base"] + r, "slot": p["cable"] * p["opening"] / 100}


def _clip_height(p, L):
    """Height of the clip tips, where the flared mouth cuts the round."""
    outer, slot, flare = L["outer"], L["slot"] / 2, p["wall"] * 0.6
    k = slot - (outer - flare)
    up = (math.sqrt(2 * outer**2 - k**2) - k) / 2
    if up < outer - flare:
        up = math.sqrt(max(outer**2 - slot**2, 0.0))
    return L["axis"] + up


def check_cable_clip(p):
    L = _clip_layout(p)
    errors, warnings = [], []
    if p["mount"] == "screw" and p["length"] < 2 * p["screw"] + 2:
        errors.append(fp_msg("For this screw the clip must be at least {size} mm long.", size=round(2 * p["screw"] + 2, 1)))
    # Each arm is treated as a cantilever along its arc, bent by half the difference.
    push = max(0.0, (p["cable"] - L["slot"]) / 2)
    arm = (L["r"] + p["wall"] / 2) * (math.pi - math.asin(min(1.0, L["slot"] / (2 * L["r"]))))
    strain = 1.5 * p["wall"] * push / arm**2 * 100
    if strain > 4:
        warnings.append(fp_msg("The clip arms bend about {strain} % and may snap. Use a wider opening or a thinner wall.",
                               strain=round(strain, 1)))
    elif strain > 2:
        warnings.append(fp_msg("The clip arms bend about {strain} %: print them in PETG rather than PLA.",
                               strain=round(strain, 1)))
    if L["slot"] >= p["cable"]:
        warnings.append("The opening is as wide as the cable, so the clip will not hold it.")
    return {"errors": errors, "warnings": warnings,
            "facts": [("Overall size", _sizes(L["width"], p["length"], _clip_height(p, L))),
                      ("Slot width", _sizes(L["slot"]))]}


def _build_cable_clip(p):
    # Drawn lying on its side: X along the row, Y away from the desk, Z along the cable.
    L = _clip_layout(p)
    axis, zl, half, slot = L["axis"], p["length"], L["width"] / 2, L["slot"] / 2
    top = axis + L["outer"]
    flare = p["wall"] * 0.6
    s = PrismStack()
    s.add(prism_box(-half, half, 0.0, p["base"]), 0.0, zl)
    for x in L["xs"]:
        s.add(prism_circle(x, axis, L["outer"]), 0.0, zl)
    if p["gap"] < 1.0:  # clips this close share one solid web instead of a sliver
        for a, b in zip(L["xs"], L["xs"][1:]):
            s.add(prism_box(a, b, 0.0, axis), 0.0, zl)
    s.cut(prism_box(-half - 1, half + 1, -L["outer"], 0.0), 0.0, zl)  # rounds stay above the desk
    for x in L["xs"]:
        s.cut(prism_circle(x, axis, L["r"]), 0.0, zl)
        s.cut(prism_box(x - slot, x + slot, axis, top + 1), 0.0, zl)
        # The mouth widens at 45 degrees so the cable finds its way in.
        s.cut(np.array([(x - slot, top - flare), (x + slot, top - flare),
                        (x + slot + flare + 1, top + 1), (x - slot - flare - 1, top + 1)]), 0.0, zl)
    if p["mount"] == "screw":
        for x in (-half + L["ear"] / 2, half - L["ear"] / 2):
            for z0, z1, w in _round_bands(zl / 2, p["screw"] / 2 + 0.2, peaked=True):
                s.cut(prism_box(x - w, x + w, -1.0, p["base"] + 1.0), z0, z1)
    # Lying on its side in print; standing on its base in the preview.
    return [fp_item("Cable clips", s.mesh("cable_clip"), count=p["quantity"], assembled=fp_pose(rx=90))]


# --- desk-edge holder ----------------------------------------------------------


def _edge_layout(p):
    r = p["cable"] / 2 + 0.2
    nose = 2 * r + p["wall"] + 1.0
    return {"r": r, "nose": nose, "slot": p["cable"] * p["opening"] / 100,
            "width": (p["count"] - 1) * p["spacing"] + 2 * r + 2 * p["wall"],
            "zs": [p["wall"] + r + i * p["spacing"] for i in range(p["count"])]}


def check_desk_edge(p):
    L = _edge_layout(p)
    errors, warnings = [], []
    if p["spacing"] < 2 * L["r"] + 2:
        errors.append(fp_msg("The cables are too close: use a distance of at least {size} mm.", size=round(2 * L["r"] + 2, 1)))
    if p["grip"] > p["reach"] / 12:
        warnings.append("The clamp squeezes hard for its depth and may crack. Lower the squeeze or make it deeper.")
    if L["slot"] >= p["cable"]:
        warnings.append("The opening is as wide as the cable, so only the plug keeps it from sliding down.")
    return {"errors": errors, "warnings": warnings,
            "facts": [("Overall size", _sizes(L["width"], p["reach"] + p["wall"] + L["nose"], p["desk"] + 2 * p["wall"])),
                      ("Slot width", _sizes(L["slot"]))]}


def _build_desk_edge(p):
    # On its side: X into the desk, Y up, Z along the desk edge.
    L = _edge_layout(p)
    t, desk, reach, width, nose = p["wall"], p["desk"], p["reach"], L["width"], L["nose"]
    shelf = max(t, 5.0)
    s = PrismStack()
    s.add(prism_box(-t, 0.0, -t, desk + t), 0.0, width)
    s.add(prism_box(-t, reach, desk, desk + t), 0.0, width)
    # The lower jaw rises towards its tip and springs open over the desk.
    s.add(np.array([(0.0, -t), (reach, p["grip"] - t), (reach, p["grip"]), (0.0, 0.0)]), 0.0, width)
    front = -t - nose
    s.add(prism_box(front, -t, desk + t - shelf, desk + t), 0.0, width)
    r, slot = L["r"], L["slot"] / 2
    cx = -t - 1.0 - r
    for z in L["zs"]:
        y0, y1 = desk + t - shelf - 1, desk + t + 1
        for z0, z1, w in _round_bands(z, r):
            s.cut(prism_box(cx - w, cx + w, y0, y1), z0, z1)
        s.cut(prism_box(front - 1, cx, y0, y1), z - slot, z + slot)
    table = PrismStack()
    table.add(prism_box(0.05, reach + 40, 0.05, desk - 0.05), 0.0, width)
    stand = fp_pose(rx=90)
    return [fp_item("Desk-edge cable holder", s.mesh("desk_edge"), assembled=stand),
            fp_item("Desk", table.mesh("desk"), assembled=stand, reference=True)]


# --- power strip box -----------------------------------------------------------


def power_box_layout(p):
    t = p["wall"]
    il = p["strip_length"] + 2 * p["end_room"]
    ol = il + 2 * t
    limit = p["bed"] - _TONGUE_LENGTH
    pieces = 1 if ol <= p["bed"] else int(math.ceil(ol / limit))
    iw = p["strip_width"] + 2 * p["side_room"]
    if pieces > 1:  # the joints stand inside the box, beside the strip
        iw = max(iw, p["strip_width"] + 2 * (_PILLAR_DEPTH + 1.0))
    ow = iw + 2 * t
    lip = _LID_LIP if p["lid"] else 0.0
    h = p["floor"] + p["strip_height"] + p["plug_height"] + lip
    seams = [-ol / 2 + ol * i / pieces for i in range(1, pieces)]
    corner = min(p["corner"], ow / 2, ol / 2)
    # Openings along the back are shared out between the pieces, clear of the joints.
    exits = []
    edges = [-ol / 2 + max(corner, t), *seams, ol / 2 - max(corner, t)]
    per = [p["back_exits"] // pieces + (1 if i < p["back_exits"] % pieces else 0) for i in range(pieces)]
    crowded = False
    for i, n in enumerate(per):
        lo = edges[i] + (_PILLAR_HALF + 2 if i else 2)
        hi = edges[i + 1] - (_PILLAR_HALF + 2 if i < pieces - 1 else 2)
        if n and (hi - lo) < n * (p["exit_width"] + 6):
            crowded = True
        exits += [lo + (hi - lo) * (k + 0.5) / n for k in range(n)]
    return {"p": p, "il": il, "iw": iw, "ol": ol, "ow": ow, "h": h, "pieces": pieces, "seams": seams,
            "corner": corner, "exits": exits, "crowded": crowded, "lip": lip}


def check_power_box(p):
    L = power_box_layout(p)
    errors, warnings = [], []
    if L["pieces"] > 6:
        errors.append("The box would need more than 6 pieces. Shorten it or raise the longest piece.")
    elif L["pieces"] > 1 and L["ol"] / L["pieces"] < 2 * _PILLAR_HALF + 40:
        errors.append("The pieces are too short to join. Raise the longest piece.")
    if L["crowded"]:
        errors.append("The openings along the back do not fit. Use fewer or narrower openings.")
    if p["exit_depth"] < L["lip"] + 6 and (p["ends"] != "none" or p["back_exits"]):
        errors.append(fp_msg("The openings must be at least {size} mm deep so a cable passes under the lid.",
                             size=L["lip"] + 6))
    if p["exit_depth"] > L["h"] - p["floor"] - 5:
        errors.append("The openings are deeper than the box.")
    if p["ends"] != "none" and p["exit_width"] > L["ow"] - 2 * max(L["corner"], p["wall"]) - 2:
        errors.append("The end openings are wider than the box end. Make them narrower or reduce the corner radius.")
    if p["ends"] == "none" and not p["back_exits"]:
        errors.append("The box has no opening for the power cord.")
    if not p["vents"]:
        warnings.append("Without ventilation slots, chargers inside the box can overheat.")
    warnings.append("Print it in PETG, ABS or ASA: chargers get warm and PLA softens. Do not run heaters or other heavy loads from a strip in a box.")
    facts = [("Overall size", _sizes(L["ol"], L["ow"], L["h"] + (p["floor"] if p["lid"] else 0))),
             ("Inside size", _sizes(L["il"], L["iw"], L["h"] - p["floor"]))]
    if L["pieces"] > 1:
        facts.append(("Box pieces", str(L["pieces"])))
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _vent_slots(L):
    """Slot centres along X, clear of corners and joints."""
    span = L["ol"] / 2 - max(L["corner"], L["p"]["wall"]) - 6
    n = int(span // _VENT_PITCH)
    clear = _PILLAR_HALF + _VENT_WIDTH / 2 + 2
    return [i * _VENT_PITCH for i in range(-n, n + 1)
            if all(abs(i * _VENT_PITCH - s) > clear for s in L["seams"])]


def _dovetail(seam, y, grow):
    """Outline of a tongue pointing to +X from ``seam``, widening towards its tip."""
    slope = (_TONGUE_TIP - _TONGUE_NECK) / _TONGUE_LENGTH
    side = grow * math.hypot(1.0, slope)
    x0, x1 = -1.0, _TONGUE_LENGTH + grow
    w0, w1 = (_TONGUE_NECK + slope * x + side for x in (x0, x1))
    return np.array([(seam + x0, y - w0), (seam + x1, y - w1), (seam + x1, y + w1), (seam + x0, y + w0)])


def _piece_range(L, i):
    lo = -L["ol"] / 2 if i == 0 else L["seams"][i - 1] + _SEAM_GAP
    hi = L["ol"] / 2 if i == L["pieces"] - 1 else L["seams"][i] - _SEAM_GAP
    return lo, hi


def _trim_piece(s, L, i, top):
    lo, hi = _piece_range(L, i)
    end, side = L["ol"] / 2 + 5, L["ow"] / 2 + 5
    if i:
        s.cut(prism_box(-end, lo, -side, side), 0.0, top)
    if i < L["pieces"] - 1:
        s.cut(prism_box(hi, end, -side, side), 0.0, top)


def _box_piece(L, i, name):
    p = L["p"]
    t, f, h = p["wall"], p["floor"], L["h"]
    lo, hi = _piece_range(L, i)
    s = PrismStack()
    s.add(prism_rounded(L["ol"], L["ow"], L["corner"]), 0.0, h)
    s.cut(prism_rounded(L["il"], L["iw"], max(L["corner"] - t, 0.0)), f, h)
    back, end = L["ow"] / 2, L["ol"] / 2
    z_exit, ew = h - p["exit_depth"], p["exit_width"]
    for x in L["exits"]:
        if lo < x < hi:
            s.cut(prism_box(x - ew / 2, x + ew / 2, back - t - 1, back + 1), z_exit, h)
    if i == 0 and p["ends"] in ("left", "both"):
        s.cut(prism_box(-end - 1, -end + t + 1, -ew / 2, ew / 2), z_exit, h)
    if i == L["pieces"] - 1 and p["ends"] in ("right", "both"):
        s.cut(prism_box(end - t - 1, end + 1, -ew / 2, ew / 2), z_exit, h)
    if p["vents"]:
        z0, z1 = f + 6, h - L["lip"] - 6
        rows = max(1, int(math.ceil((z1 - z0) / (_VENT_MAX_HEIGHT + 6))))
        slot_h = (z1 - z0 - 6 * (rows - 1)) / rows
        for row in range(rows):
            a = z0 + row * (slot_h + 6)
            for x in _vent_slots(L):
                if not lo + 2 < x < hi - 2:
                    continue
                for sign in (-1, 1):
                    # Below an opening the slots stop short of it.
                    near = sign > 0 and any(abs(x - e) < ew / 2 + 4 for e in L["exits"])
                    b = min(a + slot_h, z_exit - 5) if near else a + slot_h
                    if b - a >= 5:
                        y0, y1 = sorted((sign * (back + 1), sign * (back - t - 1)))
                        s.cut(prism_box(x - _VENT_WIDTH / 2, x + _VENT_WIDTH / 2, y0, y1), a, b)
    _trim_piece(s, L, i, h)
    top = h - L["lip"] - 0.5
    yi = L["iw"] / 2
    grooves = []
    for k in (i - 1, i):
        if not 0 <= k < len(L["seams"]):
            continue
        seam = L["seams"][k]
        a, b = (seam - _PILLAR_HALF, hi) if k == i else (lo, seam + _PILLAR_HALF)
        for sign in (-1, 1):
            y0, y1 = sorted((sign * (yi - _PILLAR_DEPTH), sign * (yi + t / 2)))
            s.add(prism_box(a, b, y0, y1), 0.0, top)
            axis = sign * (yi - _PILLAR_AXIS)
            if k == i:
                s.add(_dovetail(seam, axis, 0.0), 0.0, top)
            else:
                grooves.append(_dovetail(seam, axis, p["clearance"]))
    for groove in grooves:
        s.cut(groove, 0.0, h)
    return s.mesh(name)


def _lid_piece(L, i, name):
    p = L["p"]
    t, c, plate = p["wall"], p["clearance"], p["floor"]
    lo, hi = _piece_range(L, i)
    top = plate + _LID_LIP
    s = PrismStack()
    s.add(prism_rounded(L["ol"], L["ow"], L["corner"]), 0.0, top)
    s.cut(prism_box(-L["ol"], L["ol"], -L["ow"], L["ow"]), plate, top)
    r = max(L["corner"] - t - c, 0.0)
    lw, ld = L["il"] - 2 * c, L["iw"] - 2 * c
    s.add(prism_rounded(lw, ld, r), plate, top)
    s.cut(prism_rounded(lw - 2 * _LID_LIP_WALL, ld - 2 * _LID_LIP_WALL, max(r - _LID_LIP_WALL, 0.0)), plate, top)
    y = ld / 2 - _LID_LIP_WALL - 8
    if p["vents"] and y > 6:
        for x in _vent_slots(L):
            if lo + 4 < x < hi - 4:
                for a, b in ((-y, -2.5), (2.5, y)):
                    s.cut(prism_box(x - _VENT_WIDTH / 2, x + _VENT_WIDTH / 2, a, b), 0.0, plate)
    _trim_piece(s, L, i, top)
    return s.mesh(name)


def _build_power_box(p):
    L = power_box_layout(p)
    n = L["pieces"]
    label = (lambda text, i: f"{text} {i + 1}") if n > 1 else (lambda text, i: text)
    items = [fp_item(label("Power strip box", i), _box_piece(L, i, "power_box"), assembled=fp_pose())
             for i in range(n)]
    if p["lid"]:  # printed upside down
        closed = fp_pose(rx=180, move=(0, 0, L["h"] + p["floor"]))
        items += [fp_item(label("Lid", i), _lid_piece(L, i, "power_lid"), assembled=closed, color="#8aa0b8")
                  for i in range(n)]
    strip = PrismStack()
    strip.add(prism_rounded(p["strip_length"], p["strip_width"], 6), 0.0, p["strip_height"])
    items.append(fp_item("Power strip", strip.mesh("strip"), assembled=fp_pose(move=(0, 0, p["floor"] + 0.05)),
                         reference=True))
    return items


DESK_PARTS = [
    {"id": "pen_cup", "family": DESK_FAMILY, "name": "Pen cup",
     "hint": "A cup for pens and tools, with dividers and an optional front tray.",
     "icon": '<path d="M11 18h26l-3 24H14zM17 18V6h4v12M25 18l5-13 4 2-4 11"/>',
     "fields": PEN_CUP_FIELDS, "check": check_pen_cup, "build": _build_pen_cup,
     "presets": [
         {"name": "Pen cup", "params": {}},
         {"name": "Round cup", "params": {"shape": "round", "cols": 1, "rows": 1}},
         {"name": "Desk caddy", "params": {"width": 120, "cols": 3, "rows": 2, "tray_depth": 40}},
     ]},
    {"id": "cable_clip", "family": DESK_FAMILY, "name": "Cable clips",
     "hint": "A row of snap-in clips to tape or screw to a desk or wall.",
     "icon": '<path d="M4 38h40v5H4zM16 38a9 9 0 0 1-3-15M20 23a9 9 0 0 1-3 15M34 38a9 9 0 0 1-3-15M38 23a9 9 0 0 1-3 15"/>',
     "fields": CABLE_CLIP_FIELDS, "check": check_cable_clip, "build": _build_cable_clip, "slicer": _STRONG},
    {"id": "desk_edge", "family": DESK_FAMILY, "name": "Desk-edge cable holder",
     "hint": "Clamps onto the desk edge and keeps charging cables from falling behind it.",
     "icon": '<path d="M6 12h38v6H18v14h26v6H12V18H6zM22 21h22v8H22z"/>',
     "fields": DESK_EDGE_FIELDS, "check": check_desk_edge, "build": _build_desk_edge, "slicer": _STRONG},
    {"id": "power_box", "family": DESK_FAMILY, "name": "Power strip box",
     "hint": "Hides a power strip and its chargers, with cord openings, vents and a lid.",
     "icon": '<path d="M4 12h40v5H4zM6 17h36v22H6zM13 22v12M20 22v12M27 22v12M34 22v12"/>',
     "fields": POWER_BOX_FIELDS, "check": check_power_box, "build": _build_power_box},
]
