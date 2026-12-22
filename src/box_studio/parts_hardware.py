"""Brackets, hooks, under-desk mounts, hinges, latches and knobs.

Every part prints without supports in the orientation it is built in.  Loads are
never promised: strength depends on the material, the print and the wall.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_mesh, fp_msg, fp_pose
from .parts_solid import FpSolid, fp_arc, fp_rounded, fp_strip

STRONG_SLICER = {"spiral_mode": "0", "wall_loops": "5", "top_shell_layers": "5",
                 "bottom_shell_layers": "5", "sparse_infill_density": "40%"}

# (clearance hole, countersunk head) diameters in mm; heads per ISO 10642 / common wood screws.
SCREWS = {
    "3": (3.4, 6.8), "3.5": (4.0, 7.6), "4": (4.5, 8.6), "4.5": (5.0, 9.4), "5": (5.5, 10.6), "6": (6.6, 12.8),
}
SCREW_FIELD = {"key": "screw", "label": "Screw size", "type": "select", "default": "4", "group": "Screws",
               "literal_options": True, "options": [[k, f"{k} mm"] for k in SCREWS]}
SINK_FIELD = {"key": "countersunk", "label": "Countersunk heads", "type": "toggle", "default": True,
              "group": "Screws"}


def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _count(key, label, default, lo, hi, **kw):
    return {"key": key, "label": label, "type": "integer", "default": default, "min": lo, "max": hi, **kw}


def _choice(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": options, **kw}


def _toggle(key, label, default, **kw):
    return {"key": key, "label": label, "type": "toggle", "default": default, **kw}


def _screw_hole(s: FpSolid, axis: str, center, p: dict[str, Any], lo: float, hi: float, head_at: str) -> None:
    """Through hole from lo to hi; the countersink opens at head_at ("lo" or "hi")."""
    hole, head = SCREWS[p["screw"]]
    s.cut(s.cylinder(axis, center, hole / 2, lo - 1, hi + 1))
    if not p.get("countersunk", True):
        return
    depth = (head - hole) / 2  # 90 degree screw heads
    if head_at == "hi":
        s.cut(s.cone(axis, center, hole / 2, head / 2 + 0.3, hi - depth, hi + 0.3))
    else:
        s.cut(s.cone(axis, center, head / 2 + 0.3, hole / 2, lo - 0.3, lo + depth))


def _screw_errors(p: dict[str, Any], thickness: float) -> list[Any]:
    hole, head = SCREWS[p["screw"]]
    if p.get("countersunk", True) and (head - hole) / 2 > thickness - 0.8:
        return [fp_msg("The plate is too thin for this countersunk head. Use at least {n} mm.",
                       n=math.ceil(((head - hole) / 2 + 0.8) * 2) / 2)]
    return []


def _spread(count: int, lo: float, hi: float) -> list[float]:
    return [(lo + hi) / 2] if count == 1 else np.linspace(lo, hi, count).tolist()


# Knob ---------------------------------------------------------------------------
_NUTS = {"M3": (5.5, 2.4, 3.4), "M4": (7.0, 3.2, 4.5), "M5": (8.0, 4.7, 5.5), "M6": (10.0, 5.2, 6.6),
         "M8": (13.0, 6.8, 9.0)}  # across flats, nut height, clearance hole


def _knob_check(p):
    errors, warnings = [], []
    nut_af, nut_h, hole = _NUTS[p["thread"]]
    bore = {"screw": hole, "nut": nut_af / math.cos(math.pi / 6) + 0.3, "shaft": p["shaft"]}[p["mount"]]
    if p["stem_diameter"] < bore + 4:
        errors.append(fp_msg("The stem needs to be at least {n} mm wide for this fastener.", n=math.ceil(bore + 4)))
    if p["stem_diameter"] > p["diameter"]:
        errors.append("The stem must not be wider than the grip.")
    if p["mount"] != "screw" and p["hole_depth"] > p["height"] - 2:
        errors.append(fp_msg("The hole must leave at least 2 mm of material. Use at most {n} mm.", n=p["height"] - 2))
    if p["mount"] == "nut" and p["hole_depth"] < nut_h + 2:
        errors.append(fp_msg("The nut needs a hole at least {n} mm deep.", n=math.ceil(nut_h + 2)))
    grip = p["height"] - p["stem_height"]
    if grip < 5:
        errors.append("The grip must be at least 5 mm high. Make the knob taller or the stem shorter.")
    return {"errors": errors, "warnings": warnings,
            "facts": [("Overall size", f"Ø{p['diameter']:g} × {p['height']:g} mm")]}


def _knob_build(p):
    """Printed grip down: z = 0 is the front of the knob, the stem points up."""
    s = FpSolid()
    R, H, stem = p["diameter"] / 2, p["height"], p["stem_height"]
    grip = H - stem
    edge = min(2.0, grip / 3)

    def bevelled_disc(center, r, segments=None):
        e = min(edge, r * 0.5)
        return s.revolve("z", center, [(r - e, 0), (r, e), (r, grip - e), (r - e, grip)], segments)

    if p["shape"] == "lobed":
        n = p["lobes"]
        lobe = R * min(0.34, 0.95 * math.sin(math.pi / n) / (1 + math.sin(math.pi / n)))
        s.add(bevelled_disc((0, 0), R - lobe * 0.9))
        for k in range(n):
            a = 2 * math.pi * k / n
            s.add(bevelled_disc(((R - lobe) * math.cos(a), (R - lobe) * math.sin(a)), lobe))
    elif p["shape"] == "ribbed":
        s.add(bevelled_disc((0, 0), R - 0.8))
        n = max(12, int(R * 1.6))
        for k in range(n):
            a = 2 * math.pi * (k + 0.25) / n
            s.add(s.cylinder("z", ((R - 0.9) * math.cos(a), (R - 0.9) * math.sin(a)), 0.9, edge, grip - edge, 12))
    else:
        s.add(bevelled_disc((0, 0), R))
    if stem > 0:
        s.add(s.cylinder("z", (0, 0), p["stem_diameter"] / 2, grip - 1, H))
    nut_af, nut_h, hole = _NUTS[p["thread"]]
    if p["mount"] == "screw":  # screw from the front, head hidden in the grip
        s.cut(s.cylinder("z", (0, 0), hole / 2, -1, H + 1),
              s.cylinder("z", (0, 0), hole + 0.3, -1, min(grip * 0.5, hole)))
    elif p["mount"] == "nut":
        r = (nut_af + 0.25) / 2 / math.cos(math.pi / 6)
        hexagon = [(r * math.cos(k * math.pi / 3), r * math.sin(k * math.pi / 3)) for k in range(6)]
        s.cut(s.prism("z", hexagon, H - nut_h - 0.2, H + 1), s.cylinder("z", (0, 0), hole / 2, H - p["hole_depth"], H + 1))
    else:
        r = p["shaft"] / 2 + 0.1
        flat = min(r * 0.98, p["shaft"] / 2 - p["shaft_flat"] + 0.1)
        half = math.degrees(math.acos(max(-0.9, flat / r)))
        s.cut(s.prism("z", fp_arc(0, 0, r, half, 360 - half), H - p["hole_depth"], H + 1))
    # Seen from the front, on its panel
    return [fp_item("Knob", s.mesh("knob"), count=p["quantity"], assembled=fp_pose(ry=180, move=(0, 0, H)))]


KNOB = {
    "id": "knob", "family": "Latches and knobs", "name": "Knob",
    "hint": "Cabinet knob, clamping star knob or dial for a shaft.",
    "icon": '<path d="M10 14h28l-3 12H13zM19 26v12h10V26"/>',
    "fields": [
        _choice("shape", "Grip shape", "round", [["round", "Round"], ["lobed", "Star"], ["ribbed", "Ribbed"]]),
        _num("diameter", "Grip diameter", 32, 10, 90),
        _count("lobes", "Points", 5, 3, 10, show_if={"shape": "lobed"}),
        _num("height", "Total height", 26, 8, 70),
        _num("stem_diameter", "Stem diameter", 16, 6, 60),
        _num("stem_height", "Stem height", 10, 0, 50),
        _choice("mount", "Fastening", "screw", [["screw", "Screw through the front"], ["nut", "Hexagon nut in the back"],
                                                ["shaft", "Round shaft with a flat"]], group="Fastening"),
        _choice("thread", "Screw or nut", "M4", [[k, k] for k in _NUTS], group="Fastening", literal_options=True,
                show_if={"mount": ["screw", "nut"]}),
        _num("shaft", "Shaft diameter", 6, 3, 12, 0.1, group="Fastening", show_if={"mount": "shaft"}),
        _num("shaft_flat", "Depth of the flat", 1.5, 0, 3, 0.1, group="Fastening", show_if={"mount": "shaft"}),
        _num("hole_depth", "Hole depth", 14, 4, 60, group="Fastening", show_if={"mount": ["nut", "shaft"]}),
        _count("quantity", "Copies", 1, 1, 24, group="Quantity"),
    ],
    "presets": [
        {"name": "Cabinet knob", "params": {}},
        {"name": "Star knob", "params": {"shape": "lobed", "diameter": 45, "height": 22, "stem_diameter": 20, "stem_height": 8,
                                         "mount": "nut", "thread": "M6", "hole_depth": 16}},
        {"name": "Dial", "params": {"shape": "ribbed", "diameter": 24, "height": 16, "stem_height": 0, "stem_diameter": 14,
                                    "mount": "shaft", "hole_depth": 12}},
    ],
    "check": _knob_check, "build": _knob_build, "slicer": STRONG_SLICER,
}


# Shared pieces ------------------------------------------------------------------
_UPRIGHT = fp_pose(rx=90)  # a profile drawn in XY and printed lying down, stood up
_QUANTITY = _count("quantity", "Copies", 1, 1, 24, group="Quantity")
_TEST_FIRST = "Test the part with a small load before you rely on it."


def _size(*values: float) -> tuple[str, str]:
    return "Overall size", " × ".join(f"{v:.4g}" for v in values) + " mm"


def _head(p) -> float:
    hole, head = SCREWS[p["screw"]]
    return head


def _row_errors(p, count: int, room: float) -> list[Any]:
    """Can ``count`` screw heads sit in a row with this much room, edges included?"""
    need = count * (_head(p) + 2) + 2
    if room < need:
        return [fp_msg("The screws need {n} mm of room, but only {m} mm is free. Use fewer or smaller screws, or make the part longer.",
                       n=round(need, 1), m=round(max(0.0, room), 1))]
    return []


def _row(p, count: int, lo: float, hi: float) -> list[float]:
    edge = _head(p) / 2 + 2
    return _spread(count, lo + edge, hi - edge)


def _bent(points, radius: float):
    """Open path with rounded bends."""
    return fp_rounded(points, [0.0] + [radius] * (len(points) - 2) + [0.0])


def _plate(s: FpSolid, x0, x1, y0, y1, z0, z1, radius: float, bevel: float = 0.0):
    r = min(radius, (x1 - x0) / 2 - 0.1, (y1 - y0) / 2 - 0.1)
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return s.bevelled("z", fp_rounded(pts, r) if r > 0.1 else pts, z0, z1, 0, bevel)


# Brackets -----------------------------------------------------------------------
def _angle_check(p):
    T, W, web = p["thickness"], p["width"], p["web"] if p["ribbed"] else 0.0
    errors = _screw_errors(p, T)
    if W - web < _head(p) + 2:
        errors.append(fp_msg("The bracket must be at least {n} mm wide for these screws.", n=math.ceil(_head(p) + 2 + web)))
    inner = T + p["fillet"]
    for leg, count in ((p["wall_leg"], p["wall_screws"]), (p["shelf_leg"], p["shelf_screws"])):
        if leg < inner + 5:
            errors.append("Each leg must be longer than the plate thickness plus the inner radius.")
            break
        errors += _row_errors(p, count, leg - inner)
    return {"errors": errors, "warnings": [_TEST_FIRST], "facts": [_size(p["shelf_leg"], p["wall_leg"], W)]}


def _angle_build(p):
    s = FpSolid()
    T, W, A, B, r = p["thickness"], p["width"], p["wall_leg"], p["shelf_leg"], p["fillet"]
    web = p["web"] if p["ribbed"] else 0.0
    end = min(T * 0.45, 3)
    profile = fp_rounded([(0, 0), (B, 0), (B, T), (T, T), (T, A), (0, A)], [min(T * 0.4, 2), 0.1, end, r, end, 0.1])
    s.add(s.prism("z", profile, 0, W))
    if web:
        s.add(s.prism("z", [(T / 2, T / 2), (B - end - 1, T / 2), (B - end - 1, T), (T, A - end - 1), (T / 2, A - end - 1)], 0, web))
    z = (web + W) / 2
    for y in _row(p, p["wall_screws"], T + r, A):
        _screw_hole(s, "x", (y, z), p, 0, T, "hi")
    for x in _row(p, p["shelf_screws"], T + r, B):
        _screw_hole(s, "y", (x, z), p, 0, T, "hi")
    return [fp_item("Angle bracket", s.mesh(), count=p["quantity"], assembled=fp_pose(rx=-90, move=(0, 0, A)))]


ANGLE_BRACKET = {
    "id": "angle_bracket", "family": "Brackets", "name": "Angle bracket",
    "hint": "Shelf or corner bracket. Prints on its side, so the layers run along both legs.",
    "icon": '<path d="M10 40V8h6v26h24v6zM16 14l18 20"/>',
    "fields": [
        _num("wall_leg", "Wall leg", 90, 20, 300), _num("shelf_leg", "Shelf leg", 110, 20, 300),
        _num("width", "Width", 24, 10, 80), _num("thickness", "Plate thickness", 5, 2, 15, 0.5),
        _num("fillet", "Inner radius", 8, 0, 40),
        _toggle("ribbed", "Side rib", True, group="Rib"),
        _num("web", "Rib thickness", 5, 1.6, 20, 0.2, group="Rib", show_if={"ribbed": True}),
        SCREW_FIELD, SINK_FIELD,
        _count("wall_screws", "Screws in the wall leg", 2, 1, 6, group="Screws"),
        _count("shelf_screws", "Screws in the shelf leg", 2, 1, 6, group="Screws"),
        {**_QUANTITY, "default": 2},
    ],
    "presets": [
        {"name": "Shelf bracket", "params": {}},
        {"name": "Large shelf bracket", "params": {"wall_leg": 150, "shelf_leg": 180, "width": 32, "thickness": 7, "web": 7,
                                                   "fillet": 14, "screw": "5", "wall_screws": 3, "shelf_screws": 3}},
        {"name": "Small corner", "params": {"wall_leg": 30, "shelf_leg": 30, "width": 18, "thickness": 4, "web": 3, "fillet": 3,
                                            "screw": "3.5", "wall_screws": 1, "shelf_screws": 1, "quantity": 4}},
    ],
    "check": _angle_check, "build": _angle_build, "slicer": STRONG_SLICER,
}


def _join_check(p):
    errors = _screw_errors(p, p["thickness"])
    if p["width"] < _head(p) + 4:
        errors.append(fp_msg("The plate must be at least {n} mm wide for these screws.", n=math.ceil(_head(p) + 4)))
    arm = p["arm"] - (0 if p["shape"] == "straight" else p["width"] / 2)
    errors += _row_errors(p, p["screws"], arm)
    W, A = p["width"], p["arm"]
    size = {"straight": (2 * A, W), "corner": (A + W / 2, A + W / 2), "tee": (2 * A, A + W / 2)}[p["shape"]]
    return {"errors": errors, "warnings": [], "facts": [_size(*size, p["thickness"])]}


def _join_build(p):
    s = FpSolid()
    W, A, T = p["width"], p["arm"], p["thickness"]
    bevel, r = min(1.0, T / 4), min(W * 0.25, 5)
    left = -A if p["shape"] != "corner" else -W / 2
    s.add(_plate(s, left, A, -W / 2, W / 2, 0, T, r, bevel))
    if p["shape"] != "straight":
        s.add(_plate(s, -W / 2, W / 2, -W / 2, A, 0, T, r, bevel))
    start = 0.0 if p["shape"] == "straight" else W / 2
    for u in _row(p, p["screws"], start, A):
        _screw_hole(s, "z", (u, 0), p, 0, T, "hi")
        if p["shape"] != "corner":
            _screw_hole(s, "z", (-u, 0), p, 0, T, "hi")
        if p["shape"] != "straight":
            _screw_hole(s, "z", (0, u), p, 0, T, "hi")
    return [fp_item("Joining plate", s.mesh(), count=p["quantity"])]


JOINING_PLATE = {
    "id": "joining_plate", "family": "Brackets", "name": "Joining plate",
    "hint": "Flat plate that joins two or three boards: straight, corner or T.",
    "icon": '<path d="M6 10h36v12H30v18H18V22H6z"/><circle cx="12" cy="16" r="2"/><circle cx="36" cy="16" r="2"/><circle cx="24" cy="33" r="2"/>',
    "fields": [
        _choice("shape", "Shape", "straight", [["straight", "Straight"], ["corner", "Corner"], ["tee", "T-shape"]]),
        _num("arm", "Arm length", 45, 15, 200), _num("width", "Width", 20, 8, 80),
        _num("thickness", "Plate thickness", 4, 2, 12, 0.5),
        SCREW_FIELD, SINK_FIELD, _count("screws", "Screws per arm", 2, 1, 8, group="Screws"), _QUANTITY,
    ],
    "check": _join_check, "build": _join_build, "slicer": STRONG_SLICER,
}


# Hooks --------------------------------------------------------------------------
def _bend_errors(reach: float, tip: float, thickness: float) -> list[Any]:
    if reach < 2.2 * thickness or tip < thickness:
        return ["The hook is too small for its thickness. Make it deeper and taller, or thinner."]
    return []


def _coat_check(p):
    T = p["thickness"]
    errors = _screw_errors(p, p["plate"]) + _bend_errors(p["reach"] - T / 2, p["tip"], T)
    if p["width"] < _head(p) + 2:
        errors.append(fp_msg("The hook must be at least {n} mm wide for these screws.", n=math.ceil(_head(p) + 2)))
    low, high = _coat_screw_zone(p)
    errors += _row_errors(p, p["screws"], high - low)
    return {"errors": errors, "warnings": [_TEST_FIRST], "facts": [_size(p["reach"] + p["plate"], p["height"], p["width"])]}


def _coat_screw_zone(p):
    # The screwdriver has to pass above the tip of the hook.
    return max(p["tip"], p["thickness"] + 2), p["height"] - (p["thickness"] if p["double"] else 0)


def _coat_build(p):
    """Profile in XY: the wall is x = 0, y is up."""
    s = FpSolid()
    T, P, W, H = p["thickness"], p["plate"], p["width"], p["height"]
    end = P * 0.4
    s.add(s.prism("z", fp_rounded([(0, 0), (P, 0), (P, H), (0, H)], [0.2, 0.2, end, 0.2]), 0, W))
    bend = min(p["reach"] * 0.45, p["tip"] * 0.9, 25)
    path = _bent([(P / 2, T / 2), (P + p["reach"] - T / 2, T / 2), (P + p["reach"] - T / 2, max(T, p["tip"] - T / 2))], max(bend, T * 0.6))
    s.add(s.prism("z", fp_strip(path, T), 0, W))
    s.cut(s.box(-T, 0, -T, H + T, -1, W + 1))
    if p["double"]:
        top = H - T * 0.75
        run = p["reach"] * 1.15
        s.add(s.prism("z", fp_strip([(P / 2 + 0.3, top), (P + run * 0.5, top + run * 0.15), (P + run, top + run * 0.55)], T), 0, W))
        s.cut(s.box(-T, 0, H - 3 * T, H + T, -1, W + 1))
    low, high = _coat_screw_zone(p)
    for y in _row(p, p["screws"], low, high):
        _screw_hole(s, "x", (y, W / 2), p, 0, P, "hi")
    return [fp_item("Wall hook", s.mesh(), count=p["quantity"], assembled=_UPRIGHT)]


WALL_HOOK = {
    "id": "wall_hook", "family": "Hooks", "name": "Wall hook",
    "hint": "Screwed hook for coats, bags, cables or tools. Prints on its side for strength.",
    "icon": '<path d="M12 6h5v24c0 10 16 10 16 0v-4h5v5c0 17-26 15-26 0z"/>',
    "fields": [
        _num("height", "Plate height", 75, 25, 200), _num("width", "Width", 18, 8, 80),
        _num("reach", "Hook depth", 35, 8, 120), _num("tip", "Tip height", 22, 5, 80),
        _num("thickness", "Hook thickness", 7, 3, 20, 0.5), _num("plate", "Plate thickness", 5, 2, 15, 0.5),
        _toggle("double", "Second hook on top", False),
        SCREW_FIELD, SINK_FIELD, _count("screws", "Screws", 2, 1, 6, group="Screws"), _QUANTITY,
    ],
    "presets": [
        {"name": "Coat hook", "params": {"double": True, "height": 85}},
        {"name": "Tool hook", "params": {"reach": 60, "tip": 16, "height": 70, "width": 22, "thickness": 9, "plate": 6}},
        {"name": "Key hook", "params": {"height": 36, "width": 10, "reach": 14, "tip": 10, "thickness": 4, "plate": 4,
                                        "screw": "3", "screws": 1, "quantity": 5}},
    ],
    "check": _coat_check, "build": _coat_build, "slicer": STRONG_SLICER,
}


def _headphone_check(p):
    T = p["thickness"]
    errors = _bend_errors(p["reach"] - T / 2, p["lip"], T)
    if p["drop"] < p["lip"] + 15:
        errors.append(fp_msg("Leave at least 15 mm above the lip so the headband fits. Set the drop to {n} mm or more.", n=p["lip"] + 15))
    warnings = [_TEST_FIRST]
    if p["mount"] == "screw":
        errors += _screw_errors(p, T) + _row_errors(p, p["screws"], p["grip"])
        if p["width"] < _head(p) + 2:
            errors.append(fp_msg("The hook must be at least {n} mm wide for these screws.", n=math.ceil(_head(p) + 2)))
        high = 0.0
    else:
        high = p["desk"] + T
        warnings.append("Measure the desk edge exactly. The clamp holds by friction only.")
    return {"errors": errors, "warnings": warnings, "facts": [_size(p["grip"] + p["reach"], p["drop"] + high, p["width"])]}


def _headphone_build(p):
    """Profile in XY: the underside of the desk is y = 0, the desk is at x < 0."""
    s = FpSolid()
    T, W, G = p["thickness"], p["width"], p["grip"]
    c = T / 2
    bend = max(T * 0.6, min(p["reach"] * 0.4, p["lip"] * 0.8, 14))
    top = -c if p["mount"] == "screw" else p["desk"] + c
    points = [(-G + c, top), (c, top), (c, -p["drop"] + c), (p["reach"] - c, -p["drop"] + c), (p["reach"] - c, -p["drop"] + max(p["lip"] - c, T))]
    radii = [0.0, T * 0.6, bend, bend, 0.0]
    s.add(s.prism("z", fp_strip(fp_rounded(points, radii), T), 0, W))
    if p["mount"] == "screw":
        for x in _row(p, p["screws"], -G, 0):
            _screw_hole(s, "y", (x, W / 2), p, -T, 0, "lo")
        desk = (0.0, 18.0)
    else:
        s.add(s.prism("z", fp_strip([(-G + c, -c), (c, -c)], T), 0, W))
        s.cut(s.box(-G - T, 0, 0, p["desk"], -1, W + 1))
        desk = (0.0, p["desk"])
    ghost = FpSolid()
    ghost.add(ghost.box(-G - 60, 0 if p["mount"] == "clamp" else 40, desk[0] + 0.01, desk[1] - 0.01, -30, W + 30))
    return [fp_item("Headphone hook", s.mesh(), count=p["quantity"], assembled=_UPRIGHT),
            fp_item("Desk", ghost.mesh(), assembled=_UPRIGHT, reference=True)]


HEADPHONE_HOOK = {
    "id": "headphone_hook", "family": "Hooks", "name": "Headphone hook",
    "hint": "Hangs under a desk with screws, or slides onto the desk edge.",
    "icon": '<path d="M6 10h36M24 10v22h12v-6"/><path d="M6 14h22"/>',
    "fields": [
        _choice("mount", "Mounting", "screw", [["screw", "Screwed under the desk"], ["clamp", "Clamped on the desk edge"]]),
        _num("desk", "Desk thickness", 25, 8, 60, 0.1, show_if={"mount": "clamp"}),
        _num("grip", "Mounting length", 40, 14, 100), _num("width", "Width", 38, 10, 80),
        _num("drop", "Drop", 55, 25, 150), _num("reach", "Hook depth", 40, 12, 100), _num("lip", "Lip height", 14, 5, 40),
        _num("thickness", "Thickness", 6, 3, 14, 0.5),
        {**SCREW_FIELD, "show_if": {"mount": "screw"}}, {**SINK_FIELD, "show_if": {"mount": "screw"}},
        _count("screws", "Screws", 2, 1, 4, group="Screws", show_if={"mount": "screw"}), _QUANTITY,
    ],
    "presets": [{"name": "Under-desk hook", "params": {}}, {"name": "Desk clamp hook", "params": {"mount": "clamp", "thickness": 7}}],
    "check": _headphone_check, "build": _headphone_build, "slicer": STRONG_SLICER,
}


def _door_check(p):
    T = p["thickness"]
    errors = _bend_errors(p["reach"] - T / 2, p["tip"], T)
    if p["drop"] < p["tip"] + 10:
        errors.append(fp_msg("The drop must be at least {n} mm.", n=p["tip"] + 10))
    return {"errors": errors, "warnings": [_TEST_FIRST, fp_msg("The door needs a gap of more than {n} mm above it.", n=T)],
            "facts": [_size(p["door"] + 2 * T + p["reach"], p["drop"] + T, p["width"])]}


def _door_build(p):
    """Profile in XY: the top of the door is y = 0, the hook side is x > 0."""
    s = FpSolid()
    T, W, D = p["thickness"], p["width"], p["door"]
    c = T / 2
    bend = max(T * 0.6, min(p["reach"] * 0.45, p["tip"] * 0.8, 20))
    points = [(-D - c, -p["clip"] + c), (-D - c, c), (c, c), (c, -p["drop"] + c), (T + p["reach"] - c, -p["drop"] + c),
              (T + p["reach"] - c, -p["drop"] + max(p["tip"] - c, T))]
    s.add(s.prism("z", fp_strip(fp_rounded(points, [0.0, T * 0.6, T * 0.6, bend, bend, 0.0]), T), 0, W))
    s.cut(s.box(-D, 0, -max(p["clip"], p["drop"]) - T, 0, -1, W + 1))
    ghost = FpSolid()
    ghost.add(ghost.box(-D + 0.01, -0.01, -p["drop"] - 40, -0.01, -40, W + 40))
    return [fp_item("Over-door hook", s.mesh(), count=p["quantity"], assembled=_UPRIGHT),
            fp_item("Door", ghost.mesh(), assembled=_UPRIGHT, reference=True)]


DOOR_HOOK = {
    "id": "door_hook", "family": "Hooks", "name": "Over-door hook",
    "hint": "Hangs over a door, drawer front or panel. No screws.",
    "icon": '<path d="M10 22V8h16v26h12v-8"/><path d="M14 14v28h8V14z" stroke-dasharray="3 3"/>',
    "fields": [
        _num("door", "Door thickness", 40, 3, 80, 0.1), _num("clip", "Back length", 35, 10, 120),
        _num("drop", "Drop", 70, 20, 220), _num("reach", "Hook depth", 35, 10, 100), _num("tip", "Tip height", 20, 5, 60),
        _num("width", "Width", 25, 8, 80), _num("thickness", "Thickness", 4, 2, 12, 0.5), _QUANTITY,
    ],
    "check": _door_check, "build": _door_build, "slicer": STRONG_SLICER,
}


def _s_check(p):
    errors = []
    if p["height"] < (p["top"] + p["bottom"]) / 2 + 2 * p["thickness"]:
        errors.append(fp_msg("The hook must be at least {n} mm tall for these openings.",
                             n=math.ceil((p["top"] + p["bottom"]) / 2 + 2 * p["thickness"])))
    T = p["thickness"]
    return {"errors": errors, "warnings": [_TEST_FIRST],
            "facts": [_size(p["top"] + p["bottom"] + 3 * T, p["height"], p["width"])]}


def _s_build(p):
    s = FpSolid()
    T = p["thickness"]
    a, b = (p["top"] + T) / 2, (p["bottom"] + T) / 2
    hi, lo = p["height"] - T / 2 - a, T / 2 + b
    path = fp_arc(a, hi, a, -25, 180) + fp_arc(-b, lo, b, 0, -205)
    s.add(s.prism("z", fp_strip(path, T), 0, p["width"]))
    return [fp_item("S-hook", s.mesh(), count=p["quantity"], assembled=_UPRIGHT)]


S_HOOK = {
    "id": "s_hook", "family": "Hooks", "name": "S-hook",
    "hint": "Hangs from a rail or rod, with its own size for each end.",
    "icon": '<path d="M34 16c0-12-16-12-16 0 0 8 12 8 12 16 0 12-16 12-16 0"/>',
    "fields": [
        _num("top", "Top opening", 20, 4, 80, 0.5), _num("bottom", "Bottom opening", 20, 4, 80, 0.5),
        _num("height", "Total height", 70, 20, 200), _num("thickness", "Thickness", 6, 2, 15, 0.5),
        _num("width", "Width", 10, 3, 40), {**_QUANTITY, "default": 4},
    ],
    "check": _s_check, "build": _s_build, "slicer": STRONG_SLICER,
}


# Under-desk mounts ----------------------------------------------------------------
def _cradle_flange(p) -> float:
    return _head(p) + 5


def _cradle_lip(p) -> tuple[float, float]:
    """Lip height and the room for the device between the back and the lip. The device is lifted over the
    lip, so the holder is taller by the lip's height."""
    h = min(p["lip"], p["device_height"] * 0.4)
    return h, p["length"] - (p["wall"] if p["stop"] else 0) - (2 * h + 1)


def _cradle_check(p):
    errors = _screw_errors(p, p["wall"]) + _row_errors(p, p["screws"], p["length"])
    warnings = [_TEST_FIRST]
    if p["length"] > 60 and not p["vents"]:
        warnings.append("Devices that get warm need air. Turn on the openings.")
    W = p["device_width"] + 2 * (p["clearance"] + p["wall"] + _cradle_flange(p))
    h, room = _cradle_lip(p)
    facts = [_size(W, p["device_height"] + 2 * p["clearance"] + h + p["wall"], p["length"])]
    if h > 0:
        if room < 10:
            errors.append("The front lip leaves no room for the device. Make the holder longer or the lip lower.")
        facts.append(("Longest device behind the lip", f"{room - 0.5:.4g} mm"))
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _cradle_build(p):
    """Profile in XY (y = 0 touches the desk), extruded along the device, printed standing."""
    s = FpSolid()
    t, L, c = p["wall"], p["length"], p["clearance"]
    h, room = _cradle_lip(p)
    half, H, F = p["device_width"] / 2 + c, p["device_height"] + 2 * c + h, _cradle_flange(p)
    r = min(4.0, t)
    s.add(s.box(-half - t, half + t, -H - t, -H, 0, L))
    for side in (-1, 1):
        x0, x1 = sorted((side * half, side * (half + t)))
        s.add(s.box(x0, x1, -H - t, 0, 0, L))
        x2, x3 = sorted((side * (half + t), side * (half + t + F)))
        s.add(s.box(x2, x3, -t, 0, 0, L))
        e = side * (half + t)
        s.add(s.prism("z", [(e, -t), (e + side * r, -t), (e, -t - r)], 0, L))
        for z in _row(p, p["screws"], 0, L):
            _screw_hole(s, "y", (side * (half + t + r / 2 + (F - r / 2) / 2), z), p, -t, 0, "lo")
    if p["stop"]:  # closes the back, open towards the middle for cables
        lip = min(half * 0.5, max(8.0, half * 0.3))
        s.add(s.box(-half, -half + lip, -H, 0, 0, t), s.box(half - lip, half, -H, 0, 0, t))
    if h > 0:  # sloped both ways: prints without support and lets the device slide in
        s.add(s.prism("x", [(-H, L), (-H - 0.4, L), (-H - 0.4, L - 2 * h - 1), (-H, L - 2 * h - 1), (-H + h, L - h - 1), (-H + h, L - h)], -half, half))
    if p["vents"]:
        size = min(12.0, max(6.0, p["device_width"] / 8))
        lo = (t if p["stop"] else 0) + size / 2 + 4
        hi = L - size / 2 - 4 - (2 * h + 1 if h > 0 else 0)
        rows = int((hi - lo) // (size + 4)) + 1 if hi >= lo else 0
        columns = int((2 * half - size - 6) // (size + 4)) + 1 if 2 * half > size + 6 else 0
        for z in _spread(rows, (lo + hi) / 2 - (rows - 1) * (size + 4) / 2, (lo + hi) / 2 + (rows - 1) * (size + 4) / 2) if rows else []:
            for k in range(columns):
                x = (k - (columns - 1) / 2) * (size + 4)
                d = size / 2
                s.cut(s.prism("y", [(x, z - d), (x + d, z), (x, z + d), (x - d, z)], -H - t - 1, -H + 0.5))
    device, desk = FpSolid(), FpSolid()
    back = t if p["stop"] else 0 if h > 0 else -20
    front = back + room if h > 0 else max(L + 20, back + p["device_width"] * 0.7)
    device.add(device.box(-half + c, half - c, -H + 0.02, -H + p["device_height"], back + 0.1, front - 0.1))
    desk.add(desk.box(-half - t - F - 20, half + t + F + 20, 0.02, 18, -30, L + 40))
    return [fp_item("Under-desk holder", s.mesh(), count=p["quantity"], assembled=_UPRIGHT),
            fp_item("Device", device.mesh(), assembled=_UPRIGHT, reference=True),
            fp_item("Desk", desk.mesh(), assembled=_UPRIGHT, reference=True)]


DESK_CRADLE = {
    "id": "desk_cradle", "family": "Under-desk mounts", "name": "Under-desk holder",
    "hint": "Holds a dock, hub, mini PC or power brick under the desk.",
    "icon": '<path d="M4 10h40M8 14h6v18h20V14h6"/><rect x="17" y="17" width="14" height="11"/>',
    "fields": [
        _num("device_width", "Device width", 90, 15, 300, 0.5, group="Device"),
        _num("device_height", "Device height", 28, 5, 120, 0.5, group="Device"),
        _num("clearance", "Gap around the device", 0.6, 0.2, 5, 0.1, group="Device"),
        _num("length", "Holder length", 70, 15, 250), _num("wall", "Wall thickness", 4, 2, 10, 0.2),
        _toggle("stop", "Back stop", True), _num("lip", "Front lip height", 0, 0, 8, 0.5),
        _toggle("vents", "Air openings", True),
        SCREW_FIELD, SINK_FIELD, _count("screws", "Screws per side", 2, 1, 5, group="Screws"), _QUANTITY,
    ],
    "presets": [
        {"name": "Dock or hub", "params": {}},
        {"name": "Mini PC", "params": {"device_width": 130, "device_height": 52, "length": 142, "wall": 5, "clearance": 1, "lip": 2}},
        {"name": "Pair of straps", "params": {"length": 22, "stop": False, "lip": 0, "vents": False, "screws": 1, "quantity": 2}},
    ],
    "check": _cradle_check, "build": _cradle_build, "slicer": STRONG_SLICER,
}


def _rail_check(p):
    errors = _screw_errors(p, p["wall"]) + _row_errors(p, p["screws"], p["length"] - (p["wall"] if p["stop"] else 0))
    if p["ledge"] < _head(p) + 4:
        errors.append(fp_msg("The ledge must be at least {n} mm deep for these screws.", n=math.ceil(_head(p) + 4)))
    height = p["device_height"] + 2 * p["clearance"] + 2 * p["wall"]
    return {"errors": errors, "warnings": [_TEST_FIRST],
            "facts": [_size(p["ledge"] + p["wall"], height, p["length"]),
                      ("Space between the rails", f"{p['device_width'] + 2 * p['clearance']:.4g} mm")]}


def _rail_mesh(p, mirrored: bool):
    """C-shaped rail lying on its wall: x runs down from the desk, z towards the device."""
    s = FpSolid()
    t, L, D = p["wall"], p["length"], p["ledge"]
    H = p["device_height"] + 2 * p["clearance"]
    s.add(s.box(0, H + 2 * t, 0, L, 0, t), s.box(0, t, 0, L, 0, t + D), s.box(H + t, H + 2 * t, 0, L, 0, t + D))
    if p["stop"]:
        y0, y1 = (L - t, L) if mirrored else (0, t)
        s.add(s.box(0, H + 2 * t, y0, y1, 0, t + D))
    lo, hi = (0, L - t) if mirrored else (t, L)
    if not p["stop"]:
        lo, hi = 0, L
    z = t + D / 2
    for y in _row(p, p["screws"], lo, hi):
        _screw_hole(s, "x", (y, z), p, 0, t, "hi")
        s.cut(s.cylinder("x", (y, z), _head(p) / 2 + 0.8, H + t - 1, H + 2 * t + 1))  # screwdriver access
    return s.mesh()


def _rail_build(p):
    t, L = p["wall"], p["length"]
    H, half = p["device_height"] + 2 * p["clearance"], p["device_width"] / 2 + p["clearance"]
    # print x -> down, print z -> towards the device
    left, right = np.eye(4), np.eye(4)
    left[:3, :3] = [[0, 0, 1], [0, 1, 0], [-1, 0, 0]]
    left[:3, 3] = [-half - t, 0, 0]
    right[:3, :3] = [[0, 0, -1], [0, -1, 0], [-1, 0, 0]]
    right[:3, 3] = [half + t, L, 0]
    device, desk = FpSolid(), FpSolid()
    c = p["clearance"]
    device.add(device.box(-half + c, half - c, (t if p["stop"] else -20) + 0.1, max(L + 20, p["device_width"] * 0.7), -t - H + 0.02, -t - 2 * c))
    desk.add(desk.box(-half - 60, half + 60, -30, L + 60, 0.02, 18))
    if p["stop"]:
        rails = [fp_item("Left rail", _rail_mesh(p, False), assembled=left), fp_item("Right rail", _rail_mesh(p, True), assembled=right)]
    else:
        rails = [fp_item("Rail", _rail_mesh(p, False), count=2, assembled=[left, right])]
    return rails + [fp_item("Device", device.mesh(), reference=True), fp_item("Desk", desk.mesh(), reference=True)]


DESK_RAILS = {
    "id": "desk_rails", "family": "Under-desk mounts", "name": "Under-desk rails",
    "hint": "Two rails for a laptop, tablet or keyboard. The size does not limit the device width.",
    "icon": '<path d="M4 8h40M8 12v18h10M14 12H8M40 12v18H30M34 12h6"/><path d="M12 22h24"/>',
    "fields": [
        _num("device_width", "Device width", 320, 60, 600, 0.5, group="Device"),
        _num("device_height", "Device height", 19, 4, 80, 0.5, group="Device"),
        _num("clearance", "Gap around the device", 1, 0.2, 5, 0.1, group="Device"),
        _num("length", "Rail length", 160, 30, 350), _num("ledge", "Ledge depth", 20, 10, 60),
        _num("wall", "Wall thickness", 5, 2, 10, 0.2), _toggle("stop", "Back stop", True),
        SCREW_FIELD, SINK_FIELD, _count("screws", "Screws per rail", 3, 1, 8, group="Screws"),
    ],
    "check": _rail_check, "build": _rail_build, "slicer": STRONG_SLICER,
}


# Hinges -------------------------------------------------------------------------
def _hinge_radius(p) -> float:
    return p["pin"] / 2 + p["clearance"] + p["barrel_wall"]


def _hinge_facts(p, r):
    return [_size(2 * p["leaf"], p["length"], 2 * r), ("Gap when closed", f"{2 * r - 2 * p['thickness']:.3g} mm")]


def _hinge_common(p, r):
    errors = _screw_errors(p, p["thickness"]) + _row_errors(p, p["screws"], p["length"])
    if p["leaf"] - r - 1 < _head(p) + 3:
        errors.append(fp_msg("Each leaf must be at least {n} mm wide for these screws.", n=math.ceil(_head(p) + 4 + r)))
    if p["thickness"] > r:
        errors.append(fp_msg("The leaves are thicker than half the barrel, so the hinge cannot close. Use at most {n} mm.", n=round(r, 2)))
    return errors


def _hinge_leaf(s, p, side: int, r: float, gap: float):
    """One leaf and its knuckles.  The axis is x = 0, z = r; side +1 lies at x > 0."""
    L, n, T = p["length"], p["knuckles"], p["thickness"]
    step = L / n
    x0, x1 = sorted((side * (r + gap), side * p["leaf"]))
    corner = [(x0, 0), (x1, 0), (x1, L), (x0, L)]
    big = min(4.0, L / 6)
    s.add(s.prism("z", fp_rounded(corner, [0, big, big, 0] if side > 0 else [big, 0, 0, big]), 0, T))
    owned = [i for i in range(n) if (i % 2 == 0) == (side > 0)]
    spans = [(i * step + (gap / 2 if i else 0), (i + 1) * step - (gap / 2 if i < n - 1 else 0)) for i in owned]
    for a, b in spans:
        s.add(s.cylinder("y", (0, r), r, a, b))
        xa, xb = sorted((0, side * (r + gap + 0.5)))
        s.add(s.box(xa, xb, a, b, 0, min(T, r)))
    for y in _row(p, p["screws"], 0, L):
        _screw_hole(s, "z", (side * (r + gap + (p["leaf"] - r - gap) / 2), y), p, 0, T, "hi")
    return spans


def _hinge_swing(r: float):
    return {"type": "rotate", "origin": [0, 0, r], "axis": [0, 1, 0], "range": [180, 0], "start": 0.7}


def _butt_check(p):
    r = _hinge_radius(p)
    errors = _hinge_common(p, r)
    if p["length"] / p["knuckles"] < 4:
        errors.append(fp_msg("The knuckles are too short. Use at most {n}.", n=max(3, int(p["length"] // 4) // 2 * 2 - 1)))
    if p["knuckles"] % 2 == 0:
        errors.append("Use an odd number of knuckles.")
    facts = _hinge_facts(p, r)
    if not p["print_pin"]:
        facts.append(("Pin to buy or cut", f"Ø{p['pin']:g} × {p['length']:g} mm"))
    return {"errors": errors, "warnings": [], "facts": facts}


def _butt_build(p):
    r, L, gap = _hinge_radius(p), p["length"], max(0.3, p["clearance"] * 1.5)
    out = []
    for side, name in ((1, "Leaf A"), (-1, "Leaf B")):
        s = FpSolid()
        _hinge_leaf(s, p, side, r, gap)
        s.cut(s.cylinder("y", (0, r), p["pin"] / 2 + p["clearance"], -1, L + 1))
        out.append(fp_item(name, s.mesh(), count=p["quantity"], assembled=np.eye(4), motion=_hinge_swing(r) if side < 0 else None))
    if p["print_pin"]:
        s = FpSolid()
        q, flat, head = p["pin"] / 2, p["pin"] * 0.4, r * 0.95
        s.add(s.cylinder("y", (0, flat), q, 0, L + 1), s.cylinder("y", (0, flat), head, -2.4, 0.0))
        s.add(s.cone("y", (0, flat), q, q * 0.7, L + 1, L + 2))
        s.cut(s.box(-2 * head, 2 * head, -5, L + 5, -2 * head, 0))  # flat underside to print on
        out.append(fp_item("Hinge pin", s.mesh(), count=p["quantity"], assembled=fp_pose(move=(0, 0, r - flat))))
    return out


_LEAF_FIELDS = [
    _num("length", "Hinge length", 60, 15, 250), _num("leaf", "Leaf width", 28, 12, 120),
    _num("thickness", "Leaf thickness", 3.6, 1.6, 10, 0.2),
]
BUTT_HINGE = {
    "id": "butt_hinge", "family": "Hinges", "name": "Hinge with pin",
    "hint": "Two leaves joined by a printed pin, a metal rod or a nail.",
    "icon": '<path d="M6 10h14v28H6zM28 10h14v28H28zM20 8h8v32h-8zM20 18h8M20 29h8"/>',
    "fields": [
        *_LEAF_FIELDS, _count("knuckles", "Knuckles (odd)", 5, 3, 15),
        _num("pin", "Pin diameter", 4, 1.5, 12, 0.1, group="Pin"), _toggle("print_pin", "Print the pin", True, group="Pin"),
        _num("barrel_wall", "Barrel wall", 2, 1, 6, 0.1, group="Pin"),
        _num("clearance", "Clearance", 0.2, 0.05, 0.6, 0.05, group="Pin", hint="Gap around the pin. Raise it if the hinge is stiff."),
        SCREW_FIELD, SINK_FIELD, _count("screws", "Screws per leaf", 2, 1, 6, group="Screws"), _QUANTITY,
    ],
    "presets": [
        {"name": "Cabinet hinge", "params": {}},
        {"name": "Heavy hinge", "params": {"length": 100, "leaf": 42, "thickness": 5, "pin": 6, "barrel_wall": 3, "screw": "5", "screws": 3}},
        {"name": "Small box hinge", "params": {"length": 30, "leaf": 16, "thickness": 2.6, "pin": 2, "barrel_wall": 1.8, "knuckles": 3,
                                               "screw": "3", "countersunk": False, "print_pin": False}},
    ],
    "check": _butt_check, "build": _butt_build, "slicer": STRONG_SLICER,
}


def _inplace_cone(p) -> tuple[float, float]:
    base = p["barrel"] / 2 - 1.4
    return base, base - 0.8  # radius at the face, depth of the 45 degree cone


def _inplace_check(p):
    r = p["barrel"] / 2
    errors = _hinge_common(p, r)
    if p["knuckles"] % 2 == 0:
        errors.append("Use an odd number of knuckles.")
    _, depth = _inplace_cone(p)
    need = 2 * (depth + 2 * p["gap"]) + 1.6
    if p["length"] / p["knuckles"] - p["gap"] < need:
        errors.append(fp_msg("Each knuckle must be at least {n} mm long. Use fewer knuckles, a longer hinge or a thinner barrel.", n=round(need + p["gap"], 1)))
    return {"errors": errors, "warnings": ["Print flat as laid out, without supports. Free the hinge by moving it gently once it is cold."],
            "facts": _hinge_facts(p, r)}


def _inplace_build(p):
    """Both leaves in one print; cones on leaf B turn inside sockets of leaf A."""
    r, g, L = p["barrel"] / 2, p["gap"], p["length"]
    base, depth = _inplace_cone(p)
    a, b = FpSolid(), FpSolid()
    # Knuckle faces are g apart; the socket is the cone moved along the axis until the
    # gap square to its 45 degree surface is g as well.
    shift = math.sqrt(2) * g
    for lo, hi in _hinge_leaf(b, p, -1, r, g):
        b.add(b.cone("y", (0, r), base, base - depth, hi, hi + depth), b.cone("y", (0, r), base - depth, base, lo - depth, lo))
    for lo, hi in _hinge_leaf(a, p, 1, r, g):
        mouth, end = base + shift, base + shift - depth - g  # radii at the cone's own face and past its tip
        if lo > 0:  # leaf B's face lies at lo - g
            a.cut(a.cone("y", (0, r), mouth, end, lo - g, lo + depth))
        if hi < L:
            a.cut(a.cone("y", (0, r), end, mouth, hi - depth, hi + g))
    left, right = a.mesh(), b.mesh()
    joined = np.concatenate((left.vertices, right.vertices))
    faces = np.concatenate((left.triangles, right.triangles + len(left.vertices)))
    return [fp_item("Print-in-place hinge", fp_mesh(joined, faces), count=p["quantity"], shells=2)]


INPLACE_HINGE = {
    "id": "inplace_hinge", "family": "Hinges", "name": "Print-in-place hinge",
    "hint": "Comes off the bed already assembled. No pin and no supports.",
    "icon": '<path d="M6 12h14v24H6zM28 12h14v24H28zM20 12h8v8l-4 4 4 4v8h-8v-8l4-4-4-4z"/>',
    "fields": [
        *_LEAF_FIELDS, _count("knuckles", "Knuckles (odd)", 3, 3, 11),
        _num("barrel", "Barrel diameter", 9, 6, 24, 0.5, group="Joint"),
        _num("gap", "Joint gap", 0.35, 0.2, 0.8, 0.05, group="Joint", hint="Raise it if the parts fuse, lower it if the hinge is loose."),
        SCREW_FIELD, SINK_FIELD, _count("screws", "Screws per leaf", 2, 1, 6, group="Screws"), _QUANTITY,
    ],
    "check": _inplace_check, "build": _inplace_build, "slicer": STRONG_SLICER,
}


# Latches ------------------------------------------------------------------------
_KNOB_SCREW = {"M3": (2.6, 3.4), "M4": (3.5, 4.5), "M5": (4.4, 5.5)}  # thread-forming hole, clearance


def _bolt_size(p):
    B, c, w = p["bolt"], p["clearance"], p["wall"]
    T = 2.4
    body = p["travel"] + _KNOB_SCREW[p["handle"]][1] + 14
    flange = _head(p) + 4
    return B, c, w, T, body, flange


def _bolt_check(p):
    B, c, w, T, body, flange = _bolt_size(p)
    errors = []
    pilot, clear = _KNOB_SCREW[p["handle"]]
    if B < clear + 3:
        errors.append(fp_msg("The bolt must be at least {n} mm wide for this handle screw.", n=math.ceil(clear + 3)))
    if p["countersunk"] and (_head(p) - SCREWS[p["screw"]][0]) / 2 > 3.2:
        errors.append("Use smaller screws, or turn countersunk heads off.")
    return {"errors": errors, "warnings": [],
            "facts": [_size(body, B + 2 * (c + w + flange), T + B * 0.8 + 2 * c + w),
                      ("Handle screw", f"{p['handle']} × {math.ceil(w + c + B * 0.6 + 6)} mm")]}


def _bolt_build(p):
    B, c, w, T, body, flange = _bolt_size(p)
    pilot, clear = _KNOB_SCREW[p["handle"]]
    h = B * 0.8
    half, roof = B / 2 + c, T + h + 2 * c
    plate = 4.0  # flange thickness
    travel = p["travel"]
    keeper = max(10.0, travel - 1)

    def housing(length):
        s = FpSolid()
        s.add(s.box(0, length, -half - w, half + w, 0, roof + w))
        s.add(_plate(s, 0, length, -half - w - flange, half + w + flange, 0, plate, 3))
        s.cut(s.box(-1, length + 1, -half, half, T, roof))
        xs = [length / 2] if length < 2 * (_head(p) + 5) else [_head(p) / 2 + 2.5, length - _head(p) / 2 - 2.5]
        for x in xs:
            for side in (-1, 1):
                _screw_hole(s, "z", (x, side * (half + w + flange / 2)), p, 0, plate, "hi")
        return s

    s = housing(body)
    x0, x1 = 7 + clear / 2, 7 + clear / 2 + travel
    s.cut(s.box(x0, x1, -clear / 2 - 0.2, clear / 2 + 0.2, roof - 1, roof + w + 1),
          s.cylinder("z", (x0, 0), clear / 2 + 0.2, roof - 1, roof + w + 1), s.cylinder("z", (x1, 0), clear / 2 + 0.2, roof - 1, roof + w + 1))
    k = housing(keeper)
    # The bolt is flush with the housing when it is drawn back.
    b = FpSolid()
    e = min(2.0, B / 5)
    b.add(b.bevelled("x", [(-B / 2, 0), (B / 2, 0), (B / 2, h), (-B / 2, h)], 0, body, 0, e))
    b.cut(b.cylinder("z", (x0, 0), pilot / 2, h * 0.25, h + 1))
    gap = 2.0
    return [
        fp_item("Bolt housing", s.mesh(), count=p["quantity"]),
        fp_item("Bolt", b.mesh(), count=p["quantity"], assembled=fp_pose(move=(0, 0, T + c)),
                motion={"type": "slide", "axis": [1, 0, 0], "range": [travel, 0], "start": 0.0}),
        fp_item("Keeper", k.mesh(), count=p["quantity"], assembled=fp_pose(move=(body + gap, 0, 0))),
    ]


BOLT_LATCH = {
    "id": "bolt_latch", "family": "Latches and knobs", "name": "Sliding bolt",
    "hint": "Bolt, housing and keeper for a door or lid. A screw is the handle and the stop.",
    "icon": '<path d="M4 16h24v16H4zM34 16h10v16H34zM28 21h10v6H28M10 24h10"/>',
    "fields": [
        _num("bolt", "Bolt width", 12, 6, 30), _num("travel", "Travel", 16, 8, 50), _num("wall", "Wall thickness", 3, 1.6, 8, 0.2),
        _num("clearance", "Clearance", 0.3, 0.1, 0.8, 0.05),
        _choice("handle", "Handle screw", "M4", [[k, k] for k in _KNOB_SCREW], literal_options=True),
        {**SCREW_FIELD, "default": "3.5"}, SINK_FIELD, _QUANTITY,
    ],
    "check": _bolt_check, "build": _bolt_build, "slicer": STRONG_SLICER,
}


def _turn_check(p):
    errors = _screw_errors(p, p["thickness"])
    if p["width"] < _head(p) + 4:
        errors.append(fp_msg("The latch must be at least {n} mm wide for this screw.", n=math.ceil(_head(p) + 4)))
    if p["length"] < p["width"] * 1.5:
        errors.append("The latch must be longer than it is wide.")
    return {"errors": errors, "warnings": [], "facts": [_size(p["length"], p["width"], p["thickness"] + p["spacer"])]}


def _turn_build(p):
    s = FpSolid()
    L, W, T = p["length"], p["width"], p["thickness"]
    r = W / 2
    pivot = 0.0 if p["pivot"] == "middle" else -L / 2 + r
    outline = fp_arc(L / 2 - r, 0, r, -90, 90) + fp_arc(-L / 2 + r, 0, r, 90, 270)
    s.add(s.bevelled("z", outline, 0, T, 0, min(1.2, T / 4)))
    if p["grip"]:
        rib = L / 2 - r * 0.6
        a = _head(p) / 2 + 2 + pivot
        if rib - a > 4:
            s.add(s.bevelled("z", [(a, -1.6), (rib, -1.6), (rib, 1.6), (a, 1.6)], T - 0.5, T + 5, 0, 0.6))
    _screw_hole(s, "z", (pivot, 0), p, 0, T, "hi")
    lift = p["spacer"]
    out = [fp_item("Turn latch", s.mesh(), count=p["quantity"], assembled=fp_pose(move=(-pivot, 0, lift)),
                   motion={"type": "rotate", "origin": [0, 0, 0], "axis": [0, 0, 1], "range": [0, 90]})]
    if lift > 0:
        q = FpSolid()
        hole = SCREWS[p["screw"]][0]
        q.add(q.cylinder("z", (0, 0), max(r * 0.9, hole / 2 + 2), 0, lift)).cut(q.cylinder("z", (0, 0), hole / 2, -1, lift + 1))
        out.append(fp_item("Spacer", q.mesh(), count=p["quantity"]))
    return out


TURN_LATCH = {
    "id": "turn_latch", "family": "Latches and knobs", "name": "Turn latch",
    "hint": "One bar on one screw that turns to hold a door or panel shut.",
    "icon": '<rect x="6" y="17" width="36" height="14" rx="7"/><circle cx="24" cy="24" r="3"/>',
    "fields": [
        _num("length", "Length", 50, 15, 160), _num("width", "Width", 16, 8, 50), _num("thickness", "Thickness", 5, 2, 15, 0.5),
        _choice("pivot", "Screw position", "middle", [["middle", "Middle"], ["end", "At one end"]]),
        _toggle("grip", "Finger rib", True),
        _num("spacer", "Spacer height (0 = none)", 0, 0, 40, 0.5, hint="Lifts the latch when the door stands proud of the frame."),
        {**SCREW_FIELD, "group": "Screws"}, SINK_FIELD, {**_QUANTITY, "default": 2},
    ],
    "check": _turn_check, "build": _turn_build, "slicer": STRONG_SLICER,
}


def _magnet_check(p):
    errors = _screw_errors(p, 4.0)
    return {"errors": errors, "warnings": ["Check the polarity of both magnets before you glue them in."],
            "facts": [_size(*_magnet_body(p), p["height"]),
                      ("Magnets needed", str(2 * p["quantity"]))]}


def _magnet_body(p):
    d = p["magnet"] + 2 * p["wall"] + 0.2
    return d + 2 * (_head(p) + 3), d


def _magnet_build(p):
    length, d = _magnet_body(p)
    pocket = p["magnet"] / 2 + 0.1
    foot = 4.0
    out = []
    for name, H in (("Magnet holder", max(p["height"], foot, p["magnet_height"] + 1.2)), ("Door plate", max(foot, p["magnet_height"] + 1.2))):
        s = FpSolid()
        s.add(_plate(s, -length / 2, length / 2, -d / 2, d / 2, 0, foot, 4), s.cylinder("z", (0, 0), d / 2, 0, H))
        s.cut(s.cylinder("z", (0, 0), pocket, H - p["magnet_height"] - 0.1, H + 1))
        for side in (-1, 1):
            _screw_hole(s, "z", (side * (length / 2 - _head(p) / 2 - 1.5), 0), p, 0, foot, "hi")
        pose = np.eye(4) if name == "Magnet holder" else fp_pose(rx=180, move=(0, 0, max(p["height"], foot, p["magnet_height"] + 1.2) + H + 0.5))
        out.append(fp_item(name, s.mesh(), count=p["quantity"], assembled=pose,
                           motion=None if name == "Magnet holder" else {"type": "slide", "axis": [0, 0, 1], "range": [0, 25], "start": 0.5}))
    return out


MAGNET_CATCH = {
    "id": "magnet_catch", "family": "Latches and knobs", "name": "Magnetic catch",
    "hint": "Two screwed holders for disc magnets that keep a door closed.",
    "icon": '<path d="M12 8v18a12 12 0 0 0 24 0V8h-8v18a4 4 0 0 1-8 0V8zM12 15h8M28 15h8"/>',
    "fields": [
        _num("magnet", "Magnet diameter", 10, 3, 30, 0.1), _num("magnet_height", "Magnet thickness", 3, 1, 12, 0.1),
        _num("height", "Holder height", 12, 4, 60), _num("wall", "Wall thickness", 2.4, 1.2, 8, 0.2),
        {**SCREW_FIELD, "default": "3.5"}, SINK_FIELD, _QUANTITY,
    ],
    "check": _magnet_check, "build": _magnet_build, "slicer": STRONG_SLICER,
}


# Drawer pull --------------------------------------------------------------------
_PULL_HOLES = {"M3": 2.6, "M4": 3.5, "M5": 4.4, "insert_m3": 4.0, "insert_m4": 5.6}


def _pull_check(p):
    errors = []
    hole = _PULL_HOLES[p["fastener"]]
    if min(p["thickness"], p["width"]) < hole + 3:
        errors.append(fp_msg("The handle must be at least {n} mm thick and wide for this fastener.", n=math.ceil(hole + 3)))
    if p["height"] < p["thickness"] + 15:
        errors.append(fp_msg("Leave at least 15 mm for the fingers. Set the height to {n} mm or more.", n=p["thickness"] + 15))
    if p["spacing"] < 3 * p["thickness"]:
        errors.append("The screw holes are too close together for this thickness.")
    if p["depth"] > p["height"] - 3:
        errors.append(fp_msg("The hole must leave at least 2 mm of material. Use at most {n} mm.", n=p["height"] - 3))
    return {"errors": errors, "warnings": [], "facts": [_size(p["spacing"] + p["thickness"], p["height"], p["width"])]}


def _pull_build(p):
    s = FpSolid()
    T, W, H, S = p["thickness"], p["width"], p["height"], p["spacing"]
    bend = min(H - T, S / 2) * {"square": 0.25, "round": 0.95}[p["shape"]]
    path = _bent([(0, 0), (0, H - T / 2), (S, H - T / 2), (S, 0)], max(bend, T * 0.55))
    s.add(s.prism("z", fp_strip(path, T, round_ends=False), 0, W))
    r = _PULL_HOLES[p["fastener"]] / 2
    for x in (0, S):
        s.cut(s.cylinder("y", (x, W / 2), r, -1, p["depth"]))
    return [fp_item("Drawer pull", s.mesh(), count=p["quantity"], assembled=_UPRIGHT)]


DRAWER_PULL = {
    "id": "drawer_pull", "family": "Latches and knobs", "name": "Drawer pull",
    "hint": "Bow handle for the standard hole spacings, screwed from behind.",
    "icon": '<path d="M8 38V20c0-6 4-8 8-8h16c4 0 8 2 8 8v18h-6V22c0-3-1-4-4-4H18c-3 0-4 1-4 4v16z"/>',
    "fields": [
        _choice("spacing_preset", "Standard spacing", "96", [["64", "64 mm"], ["96", "96 mm"], ["128", "128 mm"], ["160", "160 mm"], ["custom", "Custom"]],
                fills={k: {"spacing": int(k)} for k in ("64", "96", "128", "160")}),
        _num("spacing", "Hole spacing", 96, 30, 250, show_if={"spacing_preset": "custom"}),
        _choice("shape", "Shape", "square", [["square", "Straight"], ["round", "Arched"]]),
        _num("height", "Height", 32, 18, 80), _num("width", "Width", 14, 6, 40), _num("thickness", "Thickness", 10, 6, 25, 0.5),
        _choice("fastener", "Screw", "M4", [["M3", "M3 into plastic"], ["M4", "M4 into plastic"], ["M5", "M5 into plastic"],
                                            ["insert_m3", "M3 heat-set insert"], ["insert_m4", "M4 heat-set insert"]], group="Fastening"),
        _num("depth", "Hole depth", 16, 5, 60, group="Fastening"), _QUANTITY,
    ],
    "check": _pull_check, "build": _pull_build, "slicer": STRONG_SLICER,
}

HARDWARE_PARTS: list[dict[str, Any]] = [
    ANGLE_BRACKET, JOINING_PLATE, WALL_HOOK, HEADPHONE_HOOK, DOOR_HOOK, S_HOOK, DESK_CRADLE, DESK_RAILS,
    BUTT_HINGE, INPLACE_HINGE, KNOB, DRAWER_PULL, BOLT_LATCH, TURN_LATCH, MAGNET_CATCH,
]

# Names for other part modules.  The single-file build may rename a leading-underscore
# name that two modules define, so those cannot be imported.
HW_QUANTITY, HW_TEST_FIRST, HW_UPRIGHT = _QUANTITY, _TEST_FIRST, _UPRIGHT
hw_num, hw_count, hw_choice, hw_toggle = _num, _count, _choice, _toggle
hw_screw_hole, hw_screw_errors, hw_head = _screw_hole, _screw_errors, _head
hw_row, hw_row_errors, hw_spread, hw_size = _row, _row_errors, _spread, _size
