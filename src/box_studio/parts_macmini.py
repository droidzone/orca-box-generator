"""Enclosures for a complete Mac mini: desk case, upright tower, desk/wall mount, rack shelf.

Everything prints without supports.  The desk case is a cover printed on its top and a
base printed on its upper face.  The other three are sleeves printed standing on their
front; the Mac slides in from the back.

Coordinates: the Mac stands on z = 0 with its left front corner at x = y = 0, seen from
the front.  x to the right, y to the back.
"""

from __future__ import annotations

import math
from typing import Any

from .parts_core import fp_item, fp_msg, fp_pose, fp_transform
from .parts_hardware import (
    SCREW_FIELD, SINK_FIELD, hw_choice, hw_count, hw_head, hw_num, hw_row, hw_row_errors, hw_screw_errors, hw_screw_hole,
    hw_toggle)
from .parts_solid import FpSolid, fp_rounded

MACMINI_FAMILY = "Mac mini"
_MM_CURRENT = {
    "size": (127.0, 127.0, 50.0), "corner": 20.0, "foot": (47.5, 54.5, 6.6), "support": 45.0,
    "button": (16.7, 110.6), "back": (9.0, 113.0, 34.0),
    "front": [(19.5, 48.0, 14.5, 31.0), (82.5, 107.0, 16.0, 29.5)],
    "ports": [("front", 26.3, 22.7, 2.6, 8.9), ("front", 41.3, 22.7, 2.6, 8.9), ("front", 99.8, 22.7, 3.8, 3.8),
              ("back", 95.5, 22.7, 20.4, 12.0), ("back", 73.6, 22.7, 12.6, 10.6), ("back", 54.6, 22.7, 14.8, 5.2),
              ("back", 39.7, 22.7, 2.6, 8.9), ("back", 31.1, 22.7, 2.6, 8.9), ("back", 22.4, 22.7, 2.6, 8.9)],
}
_MM_FLAT = {
    "size": (197.0, 197.0, 36.0), "corner": 20.0, "foot": (72.0, 78.0, 3.8), "support": 62.0,
    "back": (4.0, 193.0, 32.5), "front": [(159.0, 168.0, 4.5, 12.5)],
    "ports": [("back", 187.7, 23.4, 7.0, 7.0), ("back", 169.8, 23.4, 16.0, 8.5), ("back", 150.0, 23.0, 12.6, 10.6),
              ("back", 67.5, 23.4, 14.8, 5.2), ("back", 46.8, 23.4, 13.3, 5.6), ("back", 28.6, 23.4, 13.3, 5.6),
              ("back", 98.5, 12.5, 75.0, 9.0), ("back", 37.7, 12.5, 3.8, 3.8)],
}
# Width, depth and height are Apple's published sizes.  Port, button and foot positions were
# measured on the pictures of Apple's Mac mini user guides (about 0.5 mm; 1 to 2 mm for the
# models before 2018), so every opening has room to spare.
# corner: a radius the real, rounder corners always clear.  foot: radius at the bottom, at the
# body, height.  support: what the base may touch without covering the air ring.
# button: power button under the Mac.  back: x range and upper end of the rear opening.
# front: openings x0, x1, z0, z1.  ports: side, middle x and z, width, height (preview only).
MACMINI_MODELS: dict[str, dict[str, Any]] = {
    "2024": {"name": "M4, M4 Pro, M5 Pro, M6 (2024-2026)", **_MM_CURRENT},
    "2018": {"name": "Intel, M1, M2, M2 Pro (2018-2023)", **_MM_FLAT},
    "2011": {"name": "Intel (2011-2014)", **_MM_FLAT, "front": [(157.0, 177.0, 22.0, 33.0)],
             "ports": _MM_FLAT["ports"][:3] + [("front", 165.0, 28.0, 4.5, 4.5), ("back", 28.0, 23.4, 27.0, 3.0)]},
    "2010": {"name": "Intel (2010)", **_MM_FLAT, "front": [(24.0, 177.0, 23.0, 33.0)],
             "ports": _MM_FLAT["ports"][:3] + [("front", 98.3, 28.0, 138.0, 3.0), ("back", 28.0, 23.4, 27.0, 3.0)]},
    "2005": {"name": "PowerPC, Intel (2005-2009)", "size": (165.1, 165.1, 50.8), "corner": 10.0, "foot": None,
             "support": 58.0, "back": (8.0, 157.0, 47.0),
             "front": [(8.0, 156.0, 38.0, 48.0), (136.0, 146.0, 5.5, 14.5)],
             "ports": [("front", 81.5, 43.4, 135.0, 3.5), ("back", 142.0, 33.0, 10.0, 10.0), ("back", 101.0, 33.0, 60.0, 13.0),
                       ("back", 82.0, 12.5, 124.0, 13.0)]},
}
_MM_BOSS = 3.8          # radius of the corner posts of the case
_MM_BORE = 3.2          # screw head of an M3 screw
_MM_SEAT = 3.0          # material under the screw head
_MM_BRIDGE = 60.0       # wider front openings of the cover reach its lower edge
_MM_FLOOR = 0.1
_MM_TAB = 30.0          # length of a rear clip
_MM_BUTTON_R = 11.0
_MM_VENTS = 160         # most holes in one wall
_MM_RAISE = 5.0         # air and room for the clips between the holder and the desk
RACK10 = {"width": 254.0, "holes": 236.525, "opening": 222.0, "unit": 44.45, "rows": (6.35, 22.225, 38.1)}
_MM_HEAT = "The Mac gets warm. Print this in PETG, ABS or ASA, not in PLA."
_MM_LARGE = "The part is larger than 250 mm. Check that it fits your print bed."


def macmini_model(p: dict[str, Any]) -> dict[str, Any]:
    """Row of the chosen model; your own size gets an open front and back."""
    m = MACMINI_MODELS.get(p["model"])
    if m:
        return m
    w, d, h = p["custom_width"], p["custom_depth"], p["custom_height"]
    return {"name": "Mac mini", "size": (w, d, h), "corner": 0.0, "foot": None, "support": 0.33 * min(w, d),
            "back": (0.0, w, h - 3.0), "front": [], "ports": []}


# Openings ---------------------------------------------------------------------------
def _mm_vents(s: FpSolid, p, axis: str, area, span, up: int, blocked=()):
    """Air openings through ``span`` along ``axis``.  area: u0, u1, v0, v1 of the two other
    axes in x, y, z order.  up: which of them (0 or 1) points up on the print bed."""
    u0, u1, v0, v1 = area
    if up == 0:  # work with v as the vertical direction
        u0, u1, v0, v1 = v0, v1, u0, u1
        blocked = [(c, d, a, b) for a, b, c, d in blocked]
    size = p["vent_size"]
    if u1 - u0 < size or v1 - v0 < size:
        return []
    if p["vent_shape"] != "slots":  # hundreds of tiny holes would make the preview slow
        limit = _MM_VENTS / math.sqrt(p.get("count", 1))
        size = max(size, math.sqrt((u1 - u0) * (v1 - v0) / limit / 0.866) - 2.4)
    rib = max(2.4, 0.22 * size)
    shapes = []

    def put(points):
        (ulo, uhi), (vlo, vhi) = ((min(q[i] for q in points), max(q[i] for q in points)) for i in (0, 1))
        if any(uhi > b[0] and ulo < b[1] and vhi > b[2] and vlo < b[3] for b in blocked):
            return
        shapes.extend(s.prism(axis, [(v, u) for u, v in points] if up == 0 else points, *span))

    if p["vent_shape"] == "slots":
        width = min(size, 8.0)
        cols = int((u1 - u0 + rib) // (width + rib))
        rows = max(1, math.ceil((v1 - v0 + 5) / 45))
        length = (v1 - v0 - (rows - 1) * 5) / rows
        if length < width + 2:
            return shapes
        for i in range(cols):
            u = (u0 + u1) / 2 + (i - (cols - 1) / 2) * (width + rib)
            for j in range(rows):
                v = v0 + j * (length + 5)
                k = width / 2 - 0.4
                put([(u - width / 2, v + k), (u - 0.4, v), (u + 0.4, v), (u + width / 2, v + k), (u + width / 2, v + length - k),
                     (u + 0.4, v + length), (u - 0.4, v + length), (u - width / 2, v + length - k)])
        return shapes
    if p["vent_shape"] == "hexagons":
        r, corners = size / math.sqrt(3), 6  # size is measured across the flats
    else:
        r, corners = size / 2 / math.cos(math.pi / 12), 12
    step = size + rib
    rise = step * math.sqrt(3) / 2
    rows, cols = int((v1 - v0 - 2 * r) // rise) + 1, int((u1 - u0 - size) // step) + 1
    if v1 - v0 < 2 * r or u1 - u0 < size:
        return shapes
    for j in range(rows):
        odd = j % 2
        for i in range(cols - odd):
            u = (u0 + u1) / 2 + (i - (cols - 1 - odd) / 2) * step
            v = (v0 + v1) / 2 + (j - (rows - 1) / 2) * rise
            put([(u + r * math.sin(2 * math.pi * k / corners), v + r * math.cos(2 * math.pi * k / corners)) for k in range(corners)])
    return shapes


def _mm_tiles(s: FpSolid, axis: str, area, lo: float, hi: float, size: float = 34.0):
    """Lay a wall out again in tiles.  It changes nothing in the shape, but each opening
    then only meets the tile around it, which makes walls with many openings much faster."""
    u0, u1, v0, v1 = area
    n, m = max(1, round((u1 - u0) / size)), max(1, round((v1 - v0) / size))
    for i in range(n):
        for j in range(m):
            a, b = u0 + (u1 - u0) * i / n, u0 + (u1 - u0) * (i + 1) / n
            c, e = v0 + (v1 - v0) * j / m, v0 + (v1 - v0) * (j + 1) / m
            s.add(s.prism(axis, [(a, c), (b, c), (b, e), (a, e)], lo, hi))


def _mm_rect(s: FpSolid, axis: str, a0, a1, b0, b1, lo, hi, radius: float = 3.0):
    r = min(radius, (a1 - a0) / 2 - 0.05, (b1 - b0) / 2 - 0.05)
    return s.prism(axis, fp_rounded([(a0, b0), (a1, b0), (a1, b1), (a0, b1)], r), lo, hi)


def _mm_reference(p, m):
    """The Mac itself, for the preview."""
    s = FpSolid()
    w, d, h = m["size"]
    foot = m["foot"]
    z0 = foot[2] if foot else 0.0
    r = max(m["corner"] + (4.0 if m["corner"] > 15 else 0.0), 0.5)
    s.add(s.bevelled("z", fp_rounded([(0, 0), (w, 0), (w, d), (0, d)], r), z0, h, 0.6, 0.6))
    if foot:
        s.add(s.cone("z", (w / 2, d / 2), foot[0], foot[1], 0, z0 + 0.2, 64))
    for side, x, z, a, b in m["ports"]:
        s.cut(s.box(x - a / 2, x + a / 2, *((-1, 1.2) if side == "front" else (d - 1.2, d + 1)), z - b / 2, z + b / 2))
    if m.get("button"):
        s.cut(s.cylinder("z", m["button"], 5.3, z0 - 1, z0 + 0.8, 24))
    return s.mesh("mac")


# Fields shared by all four ------------------------------------------------------------
def _mm_fields(gap: float):
    own = {"model": "custom"}
    return [
        hw_choice("model", "Mac mini model", "2024",
                  [[k, m["name"]] for k, m in MACMINI_MODELS.items()] + [["custom", "Own size"]], group="Mac mini", wide=True),
        hw_num("custom_width", "Width", 127, 60, 230, 0.5, group="Mac mini", show_if=own),
        hw_num("custom_depth", "Depth", 127, 60, 230, 0.5, group="Mac mini", show_if=own),
        hw_num("custom_height", "Height", 50, 25, 120, 0.5, group="Mac mini", show_if=own),
        hw_num("gap", "Gap around the Mac", gap, 0.4, 4, 0.1, group="Mac mini"),
        hw_choice("front", "Front", "ports", [["ports", "Openings for ports and light"], ["open", "Large window"]],
                  group="Openings", wide=True, show_if={"model": list(MACMINI_MODELS)}),
        hw_choice("vent_shape", "Vent shape", "hexagons", [["hexagons", "Hexagons"], ["round", "Round holes"], ["slots", "Slots"]],
                  group="Openings"),
        hw_num("vent_size", "Vent size", 10, 6, 16, 0.5, group="Openings",
               hint="Small round or hexagonal vents become larger on large walls."),
    ]


def _mm_common(p, m):
    errors = []
    if min(m["size"][:2]) < 2 * m["support"] + 15:
        errors.append("These sizes do not fit together. Check the size of the Mac.")
    return errors


def _mm_outside(*size):
    return ("Outside size", " × ".join(f"{v:.1f}" for v in size) + " mm")


def _mm_front_openings(p, m):
    """x0, x1, z0, z1 of every opening in front of the Mac."""
    w, _, h = m["size"]
    if p["front"] == "ports" and m["front"]:
        return [(a, b, c, e) for a, b, c, e in m["front"]]
    return [(12.0, w - 12.0, 9.0, h - 5.0)]


# Desk case ------------------------------------------------------------------------------
def macmini_case_layout(p) -> dict[str, Any]:
    m = macmini_model(p)
    w, d, h = m["size"]
    g, t = p["gap"], p["wall"]
    k: dict[str, Any] = {"m": m}
    k["in"] = (-g, w + g, -g, d + g)
    k["out"] = (-g - t, w + g + t, -g - t, d + g + t)
    # The posts stand in the corners that the round corners of the Mac leave free.
    r = m["corner"]
    c = r - (r + _MM_BOSS + 0.3) / math.sqrt(2)
    c = min(c, 4.0)
    if c < -g - 0.6:  # a square corner has no room: the case grows around the posts
        k["grow"] = -g - 0.6 - c
        c0 = -g - 0.6 - k["grow"]
    else:
        k["grow"], c0 = 0.0, c
    e = k["grow"]
    k["in"] = (k["in"][0] - e, k["in"][1] + e, k["in"][2] - e, k["in"][3] + e)
    k["out"] = (k["out"][0] - e, k["out"][1] + e, k["out"][2] - e, k["out"][3] + e)
    k["posts"] = [(x, y) for x in (c0, w - c0) for y in (c0, d - c0)]
    k["edge"] = c0 - k["out"][0]  # from the post to the outside of the case
    k["radius"] = max(0.2, min(p["corner"], (k["edge"] * math.sqrt(2) - _MM_BORE - 1.4) / (math.sqrt(2) - 1)))
    k["ceiling"] = h + p["top_space"]
    k["top"] = k["ceiling"] + t
    k["free"] = c0 + _MM_BOSS + 0.4
    k["hole"] = 2.0 if p["thread"] == "inserts" else 1.3
    k["hole_depth"] = 7.2 if p["thread"] == "inserts" else 10.0
    return k


def _case_check(p):
    k = macmini_case_layout(p)
    errors = _mm_common(p, k["m"])
    warnings = [_MM_HEAT]
    x0, x1, y0, y1 = k["out"]
    if p["legs"] < 10:
        warnings.append("The Mac takes in air from below. Use feet at least 10 mm high.")
    if max(x1 - x0, y1 - y0) > 250:
        warnings.append(_MM_LARGE)
    room = _MM_SEAT + k["hole_depth"]
    return {"errors": errors, "warnings": warnings, "facts": [
        _mm_outside(x1 - x0, y1 - y0, k["top"] + p["base"] + p["legs"]),
        ("Screws from below", f"4 × M3 × {max(n for n in (8, 10, 12) if n <= room - 0.5)} mm")]}


def _case_outline(k):
    x0, x1, y0, y1 = k["out"]
    return fp_rounded([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], k["radius"])


def macmini_case_cover(p, k):
    s = FpSolid()
    m = k["m"]
    w, d, h = m["size"]
    x0, x1, y0, y1 = k["in"]
    ox0, ox1, oy0, oy1 = k["out"]
    s.add(s.prism("z", _case_outline(k), 0, k["top"]))
    s.cut(_mm_rect(s, "z", x0, x1, y0, y1, -1, k["ceiling"], max(0.3, k["radius"] - p["wall"])))
    side = (k["free"] + 1, d - k["free"] - 1, 2, k["ceiling"] - 0.5)
    _mm_tiles(s, "x", side, ox0, x0)
    _mm_tiles(s, "x", side, x1, ox1)
    _mm_tiles(s, "z", (k["free"] + 1, w - k["free"] - 1, k["free"] + 1, d - k["free"] - 1), k["ceiling"], k["top"])
    for c in k["posts"]:
        s.add(s.cylinder("z", c, _MM_BOSS, 0, k["ceiling"] + 0.5))
    a, b, high = m["back"]
    a, b = max(a, k["free"]), min(b, w - k["free"])
    s.cut(s.box(a, b, y1 - 0.01, oy1 + 1, -1, high if p["back"] == "ports" else k["ceiling"]))
    lowest = h
    for a, b, lo, hi in _mm_front_openings(p, m):
        a, b = max(a, k["free"]), min(b, w - k["free"])
        lowest = min(lowest, lo)
        if b - a > _MM_BRIDGE:  # a long bridge would sag, so this one is open at the bottom
            s.cut(s.box(a, b, oy0 - 1, y0 + 0.01, -1, hi))
        else:
            s.cut(_mm_rect(s, "y", a, b, lo, hi, oy0 - 1, y0 + 0.01))
    if p["side_vents"]:
        s.cut(_mm_vents(s, p, "x", (k["free"] + 3, d - k["free"] - 3, 5, k["ceiling"] - 2), (ox0 - 1, ox1 + 1), 1))
    if p["top_vents"]:
        s.cut(_mm_vents(s, p, "z", (k["free"] + 3, w - k["free"] - 3, k["free"] + 3, d - k["free"] - 3),
                        (k["ceiling"] - 0.5, k["top"] + 1), 1))
    for c in k["posts"]:
        s.cut(s.cylinder("z", c, k["hole"], -1, k["hole_depth"]))
    return s.mesh("cover")


def macmini_case_base(p, k):
    s = FpSolid()
    m = k["m"]
    w, d, _ = m["size"]
    mid, thick, legs = (w / 2, d / 2), p["base"], p["legs"]
    s.add(s.prism("z", _case_outline(k), -thick, 0))
    outer, ring = min(w, d) / 2 - 3.5, m["support"]
    if m.get("button"):  # a finger reaches the power button from below
        s.cut(s.cylinder("z", m["button"], 12.0, -thick - 1, 1))
    s.cut(s.cylinder("z", mid, outer, -thick - 1, 1))
    s.add(s.cylinder("z", mid, ring, -thick, 0))
    for u in (-1, 1):
        a, b = sorted((u * (ring - 3), u * (outer + 2)))
        s.add(s.box(mid[0] + a, mid[0] + b, mid[1] - 6, mid[1] + 6, -thick, 0),
              s.box(mid[0] - 6, mid[0] + 6, mid[1] + a, mid[1] + b, -thick, 0))
    s.cut(s.cylinder("z", mid, ring - 12, -thick - 1, 1))
    size = k["edge"] + _MM_BORE + 1.4
    x0, x1, y0, y1 = k["out"]
    for i, c in enumerate(k["posts"]):
        a0, a1 = (x0, x0 + size) if i < 2 else (x1 - size, x1)
        b0, b1 = (y0, y0 + size) if i % 2 == 0 else (y1 - size, y1)
        # Radius of the case on the outer corner of the leg
        big = {0: 0, 2: 1, 3: 2, 1: 3}[i]
        radii = [k["radius"] if n == big else 2.0 for n in range(4)]
        s.add(s.prism("z", fp_rounded([(a0, b0), (a1, b0), (a1, b1), (a0, b1)], radii), -thick - legs, -thick + 0.5))
    for c in k["posts"]:
        s.cut(s.cylinder("z", c, 1.7, -thick - legs, 1),
              s.cylinder("z", c, _MM_BORE, -thick - legs - 1, -_MM_SEAT))
    return s.mesh("base")


def _case_build(p):
    k = macmini_case_layout(p)
    high = p["base"] + p["legs"]
    cover = fp_pose(rx=180, move=(0, 0, k["top"]))
    base = fp_pose(rx=180)
    back_cover = fp_pose(rx=180, move=(0, 0, high + k["top"]))
    back_base = fp_pose(rx=180, move=(0, 0, high))
    return [
        fp_item("Cover", fp_transform(macmini_case_cover(p, k), cover), assembled=back_cover,
                motion={"type": "slide", "origin": [0, 0, 0], "axis": [0, 0, 1], "range": [0, k["top"] + 25]}),
        fp_item("Base", fp_transform(macmini_case_base(p, k), base), assembled=back_base),
        fp_item("Mac mini", _mm_reference(p, k["m"]), reference=True, color="#c9ccd1",
                assembled=fp_pose(move=(0, 0, high + 0.02))),
    ]


MACMINI_CASE = {
    "id": "macmini_case", "family": MACMINI_FAMILY, "name": "Mac mini desk case",
    "hint": "Cover and raised base with air openings. The cover drops over the Mac, even with its cables plugged in.",
    "icon": '<rect x="6" y="12" width="36" height="22" rx="4"/><path d="M10 34v4M38 34v4M12 27v-4M17 27v-4"/>'
            '<circle cx="35" cy="25" r="1.5"/>',
    "fields": [
        *_mm_fields(1.5),
        hw_choice("back", "Rear", "ports", [["ports", "Opening around the ports"], ["open", "Fully open"]], group="Openings", wide=True),
        hw_toggle("side_vents", "Vents in the sides", True, group="Openings"),
        hw_toggle("top_vents", "Vents in the top", True, group="Openings"),
        hw_num("top_space", "Space above the Mac", 4, 0.5, 60, 0.5, group="Case"),
        hw_num("legs", "Height of the feet", 16, 5, 60, group="Case", hint="Leaves room for air and for a finger under the Mac."),
        hw_num("corner", "Corner radius", 12, 0, 30, group="Case", hint="Made smaller where the corner screws need the room."),
        hw_choice("thread", "Screws go into", "plastic", [["plastic", "The plastic"], ["inserts", "Heat-set inserts"]],
                  group="Case", wide=True),
        hw_num("wall", "Wall thickness", 3, 2, 6, 0.2, group="Thickness"),
        hw_num("base", "Base thickness", 4, 3.4, 8, 0.2, group="Thickness"),
    ],
    "presets": [
        {"name": "Round holes", "params": {"vent_shape": "round", "vent_size": 12, "corner": 14}},
        {"name": "Open at the front and back", "params": {"front": "open", "back": "open", "vent_shape": "slots", "vent_size": 6}},
    ],
    "check": _case_check, "build": _case_build,
    "slicer": {"spiral_mode": "0", "wall_loops": "3"},
}


# Sleeves -------------------------------------------------------------------------------
def macmini_sleeve_layout(p, cells: int = 1, air: float = 0.0, front: float | None = None) -> dict[str, Any]:
    m = macmini_model(p)
    w, d, h = m["size"]
    g, t = p["gap"], p["wall"]
    k: dict[str, Any] = {"m": m, "cells": cells}
    k["x"] = (-g, w + g)
    k["z"] = (-_MM_FLOOR, h + g)
    k["pitch"] = k["z"][1] - k["z"][0] + 2 * t + air
    k["front"] = -g - (front or t)
    k["face"] = -g
    k["bump"] = g + 1.5
    k["rear"] = d + (0.5 + 2.2 * k["bump"] if p["clips"] else 2.0)
    k["out"] = (-g - t, w + g + t, k["z"][0] - t, k["z"][1] + t + (cells - 1) * k["pitch"])
    k["length"] = k["rear"] - k["front"]
    return k


def _mm_sleeve_add(s: FpSolid, p, k):
    x0, x1, z0, z1 = k["out"]
    s.add(_mm_rect(s, "y", x0, x1, z0, z1, k["front"], k["rear"], min(p["corner"], 2 * p["wall"]) + 0.01))


def _mm_sleeve_cut(s: FpSolid, p, k, x_walls=(True, True)):
    m = k["m"]
    w, d, h = m["size"]
    t = p["wall"]
    x0, x1 = k["x"]
    front, rear = k["front"], k["rear"]
    tabs = [w * 0.3, w * 0.7] if p["clips"] else []
    for n in range(k["cells"]):
        up = n * k["pitch"]
        z0, z1 = k["z"][0] + up, k["z"][1] + up
        s.cut(s.box(x0, x1, k["face"], rear + 1, z0, z1))
        if n:  # air channel between two Macs
            s.cut(s.box(x0, x1, front - 1, rear + 1, z0 - k["pitch"] + (k["z"][1] - k["z"][0]) + t, z0 - t))
        tiled = (4, w - 4, 4, d - 4)
        _mm_tiles(s, "z", tiled, z0 - t, z0)
        _mm_tiles(s, "z", tiled, z1, z1 + t)
        side = (4, d - 4, z0 + 1, z1 - 1)
        for a, b, on in ((x0 - t, x0, x_walls[0]), (x1, x1 + t, x_walls[1])):
            if on:
                _mm_tiles(s, "x", side, a, b)
        for a, b, lo, hi in _mm_front_openings(p, m):
            s.cut(_mm_rect(s, "y", a, b, lo + up, hi + up, front - 1, k["face"] + 0.01))
        blocked = []
        if m.get("button"):  # notch from the back to the power button under the Mac
            bx, by = m["button"]
            r = _MM_BUTTON_R
            blocked.append((bx - r - 3, bx + r + 3, by - r - 3, rear + 1))
            s.cut(s.cylinder("z", (bx, by), r, z0 - t - 0.5, z0 + 0.01), s.box(bx - r, bx + r, by, rear + 1, z0 - t - 0.5, z0 + 0.01))
        area = (7, w - 7, 6, d - 6)
        s.cut(_mm_vents(s, p, "z", area, (z0 - t - 0.5, z0 + 0.01), 1, blocked))
        guard = [(x - 12, x + 12, rear - _MM_TAB - 5, rear + 1) for x in tabs]
        s.cut(_mm_vents(s, p, "z", area, (z1 - 0.01, z1 + t + 0.5), 1, guard))
        lo, hi = (x0 - t - 1 if x_walls[0] else x1 - 1), (x1 + t + 1 if x_walls[1] else x0 + 1)
        if hi > lo:
            s.cut(_mm_vents(s, p, "x", (6, d - 6, z0 + 3, z1 - 3), (lo, hi), 0))
        for x in tabs:  # spring clip in the wall above the Mac
            start = rear - _MM_TAB
            for a in (x - 8.2, x + 7):
                s.cut(s.box(a, a + 1.2, start, rear + 1, z1 - 0.01, z1 + t + 0.5))
            if t > 2.2:
                s.cut(s.box(x - 7.5, x + 7.5, start, rear + 1, z1 + 2, z1 + t + 0.5))
            b, y = k["bump"], d + 0.4
            s.add(s.prism("x", [(y - 0.24, z1 + 0.3), (y + 0.8 * b, z1 - b), (y + b, z1 - b), (rear, z1), (rear, z1 + 0.3)], x - 7, x + 7))


_MM_LAY = fp_pose(rx=-90)


def _mm_sleeve_items(name, s: FpSolid, p, k, turn, extra=()):
    """turn: pose of the Mac in the preview."""
    mesh = fp_transform(s.mesh("sleeve"), fp_pose(rx=90, move=(0, 0, -k["front"])))
    lay = turn @ fp_pose(move=(0, k["front"], 0)) @ _MM_LAY
    mac = _mm_reference(p, k["m"])
    poses = [turn @ fp_pose(move=(0, 0, n * k["pitch"])) for n in range(k["cells"])]
    out = [fp_item(name, mesh, assembled=lay),
           fp_item("Mac mini", mac, count=k["cells"], reference=True, color="#c9ccd1", assembled=poses,
                   motion={"type": "slide", "origin": [0, 0, 0], "axis": [0, 1, 0], "range": [0, k["m"]["size"][1] + 30]})]
    return out + list(extra)


def _mm_sleeve_warnings(size):
    return [_MM_HEAT] + ([_MM_LARGE] if max(size) > 250 else [])


_MM_SLEEVE_END = [
    hw_toggle("clips", "Clips at the back", True, group="Holder", hint="Two springy clips keep the Mac from sliding out."),
    hw_num("corner", "Corner radius", 6, 0, 12, group="Holder"),
    hw_num("wall", "Wall thickness", 3, 2, 6, 0.2, group="Thickness"),
]


# Tower
def macmini_tower_layout(p):
    return macmini_sleeve_layout(p, p["count"], p["air"])


def _tower_check(p):
    k = macmini_tower_layout(p)
    x0, x1, z0, z1 = k["out"]
    size = (z1 - z0 + 2 * p["foot_width"], k["length"], x1 - x0)
    warnings = _mm_sleeve_warnings(size)
    if p["count"] == 1 and size[0] < 0.42 * size[2]:
        warnings.append("The tower is narrow for its height. Make the feet wider.")
    if p["count"] > 1 and p["air"] < 15:
        warnings.append("Leave at least 15 mm between the Macs, so that each of them gets cool air.")
    return {"errors": _mm_common(p, k["m"]), "warnings": warnings, "facts": [_mm_outside(*size)]}


def _tower_build(p):
    k = macmini_tower_layout(p)
    s = FpSolid()
    _mm_sleeve_add(s, p, k)
    _, x1, z0, z1 = k["out"]
    f, t = p["foot_width"], max(4.0, p["wall"])
    if f > 0:  # feet along both sides, at the Mac's right side, which points down
        r = min(f * 0.6, 8.0)
        s.add(s.prism("y", [(x1, z0 - f), (x1, z1 + f), (x1 - t, z1 + f), (x1 - t, z1 + r), (x1 - t - r, z1 - 0.1),
                            (x1 - t - r, z0 + 0.1), (x1 - t, z0 - r), (x1 - t, z0 - f)], k["front"], k["rear"]))
    _mm_sleeve_cut(s, p, k, (True, False))
    turn = fp_pose(ry=90, move=(0, 0, x1))
    return _mm_sleeve_items("Tower", s, p, k, turn)


MACMINI_TOWER = {
    "id": "macmini_tower", "family": MACMINI_FAMILY, "name": "Mac mini tower",
    "hint": "Stands one to four Macs on their side. They slide in from the back; the power button stays within reach.",
    "icon": '<path d="M8 42h32M13 42V8h10v34M25 42V8h10v34M16 13v5M28 13v5"/>',
    "fields": [
        *_mm_fields(0.8),
        hw_count("count", "Number of Macs", 1, 1, 4, group="Holder"),
        hw_num("air", "Air gap between the Macs", 20, 8, 50, group="Holder", show_if={"count": [2, 3, 4]}),
        hw_num("foot_width", "Width of the feet", 18, 0, 60, group="Holder"),
        *_MM_SLEEVE_END,
    ],
    "presets": [
        {"name": "Two Macs side by side", "params": {"count": 2, "foot_width": 10}},
        {"name": "Slots", "params": {"vent_shape": "slots", "vent_size": 6}},
    ],
    "check": _tower_check, "build": _tower_build,
    "slicer": {"spiral_mode": "0", "wall_loops": "3"},
}


# Under a desk or on a wall
def _mount_flange(p):
    return hw_head(p) + 6


def _mount_check(p):
    k = macmini_sleeve_layout(p)
    x0, x1, z0, z1 = k["out"]
    t = max(4.0, p["wall"])
    size = (x1 - x0 + 2 * _mount_flange(p), k["length"], z1 - z0 + _MM_RAISE)
    return {"errors": _mm_common(p, k["m"]) + hw_screw_errors(p, t) + hw_row_errors(p, p["screws"], k["length"]),
            "warnings": ["Test the part with a small load before you rely on it."] + _mm_sleeve_warnings(size),
            "facts": [_mm_outside(*size)]}


def _mount_build(p):
    k = macmini_sleeve_layout(p)
    s = FpSolid()
    _mm_sleeve_add(s, p, k)
    x0, x1, _, z1 = k["out"]
    t, F, wall = max(4.0, p["wall"]), _mount_flange(p), p["wall"]
    top = z1 + _MM_RAISE
    span = (k["front"], k["rear"])
    rib = 4.0
    for side, x in ((-1, x0), (1, x1)):
        a, b = sorted((x, x - side * wall))
        s.add(s.box(a, b, *span, z1 - 2 * wall - 1, top))
        a, b = sorted((x, x + side * F))
        s.add(s.box(a, b, *span, top - t, top))
        s.add(s.prism("y", [(x, top - t), (x + side * rib, top - t), (x, top - t - rib)], *span))
    _mm_sleeve_cut(s, p, k)
    for side, x in ((-1, x0), (1, x1)):
        for y in hw_row(p, p["screws"], *span):
            hw_screw_hole(s, "z", (x + side * (rib / 2 + F / 2), y), p, top - t, top, "lo")
    desk = FpSolid()
    desk.add(desk.box(x0 - F - 20, x1 + F + 20, k["front"] - 15, k["rear"] + 15, top + 0.02, top + 16))
    return _mm_sleeve_items("Holder", s, p, k, fp_pose(), [fp_item("Desk", desk.mesh(), reference=True)])


MACMINI_MOUNT = {
    "id": "macmini_mount", "family": MACMINI_FAMILY, "name": "Mac mini under-desk or wall mount",
    "hint": "Screws under a desk or to a wall. On a wall, let the open end point up or to the side.",
    "icon": '<path d="M4 8h40M8 12h6v20h20V12h6"/><rect x="17" y="16" width="14" height="12" rx="2"/>',
    "fields": [
        *_mm_fields(0.8), *_MM_SLEEVE_END[:2],
        SCREW_FIELD, SINK_FIELD, hw_count("screws", "Screws per side", 2, 2, 5, group="Screws"),
        _MM_SLEEVE_END[2],
    ],
    "presets": [
        {"name": "Large window", "params": {"front": "open", "vent_shape": "slots", "vent_size": 7}},
    ],
    "check": _mount_check, "build": _mount_build,
    "slicer": {"spiral_mode": "0", "wall_loops": "5"},
}


# 10-inch rack
def macmini_rack_layout(p):
    k = macmini_sleeve_layout(p, front=max(4.0, p["wall"]))
    x0, x1, z0, z1 = k["out"]
    k["units"] = max(1, math.ceil((z1 - z0 + 0.8) / RACK10["unit"] - 1e-9))
    k["high"] = k["units"] * RACK10["unit"] - 0.8
    cx, cz = (x0 + x1) / 2, (z0 + z1) / 2
    k["panel"] = (cx - RACK10["width"] / 2, cx + RACK10["width"] / 2, cz - k["high"] / 2, cz + k["high"] / 2)
    return k


def _rack_check(p):
    k = macmini_rack_layout(p)
    errors = _mm_common(p, k["m"])
    x0, x1, _, _ = k["out"]
    if x1 - x0 > RACK10["opening"] - 1:
        errors.append(fp_msg("The holder is {a} mm wide, but only {b} mm fits between the rails of a 10-inch rack.",
                             a=round(x1 - x0, 1), b=RACK10["opening"]))
    size = (RACK10["width"], k["length"], k["high"])
    return {"errors": errors, "warnings": _mm_sleeve_warnings(size),
            "facts": [_mm_outside(*size), ("Rack height", f"{k['units']} U")]}


def _rack_build(p):
    k = macmini_rack_layout(p)
    s = FpSolid()
    _mm_sleeve_add(s, p, k)
    x0, x1, z0, z1 = k["out"]
    a0, a1, b0, b1 = k["panel"]
    front, face = k["front"], k["face"]
    s.add(_mm_rect(s, "y", a0, a1, b0, b1, front, face, 3.0))
    reach = min(20.0, (RACK10["opening"] - (x1 - x0)) / 2 - 0.5)
    if reach > 2:  # braces between the panel and the sleeve
        for lo, hi in ((z0 + 6, z0 + 10), (z1 - 10, z1 - 6)):
            s.add(s.prism("z", [(x0 + 1, face - 1), (x0 - reach, face - 1), (x0 - reach, face), (x0, face + reach), (x0 + 1, face + reach)], lo, hi),
                  s.prism("z", [(x1 - 1, face - 1), (x1 + reach, face - 1), (x1 + reach, face), (x1, face + reach), (x1 - 1, face + reach)], lo, hi))
    _mm_sleeve_cut(s, p, k)
    cx = (x0 + x1) / 2
    for u in range(k["units"]):
        for row in RACK10["rows"]:
            z = b0 - 0.4 + u * RACK10["unit"] + row
            for side in (-1, 1):
                x = cx + side * RACK10["holes"] / 2
                s.cut(_mm_rect(s, "y", x - 5, x + 5, z - 3.3, z + 3.3, front - 1, face + 1, 3.2))
    # Air openings in the rest of the panel, clear of the braces and the rails
    half = RACK10["opening"] / 2 - 4
    for lo, hi in ((cx - half, x0 - reach - 1), (x1 + reach + 1, cx + half)):
        s.cut(_mm_vents(s, p, "y", (lo, hi, b0 + 4, b1 - 4), (front - 1, face + 1), 1))
    return _mm_sleeve_items("Rack shelf", s, p, k, fp_pose())


MACMINI_RACK = {
    "id": "macmini_rack", "family": MACMINI_FAMILY, "name": "Mac mini rack shelf, 10 inch",
    "hint": "Front panel with a holder behind it for 10-inch racks. The rack height follows from the model.",
    "icon": '<path d="M4 12h40v24H4zM8 17v2M8 29v2M40 17v2M40 29v2"/><rect x="14" y="17" width="20" height="14" rx="2"/>',
    "fields": [*_mm_fields(0.8), *_MM_SLEEVE_END],
    "presets": [
        {"name": "Large window", "params": {"front": "open", "vent_shape": "slots", "vent_size": 6}},
    ],
    "check": _rack_check, "build": _rack_build,
    "slicer": {"spiral_mode": "0", "wall_loops": "4"},
}

MACMINI_PARTS = [MACMINI_CASE, MACMINI_TOWER, MACMINI_MOUNT, MACMINI_RACK]
