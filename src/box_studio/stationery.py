"""Pen & stationery holders: data model, layout and checks (pure Python).

A holder group is a parametric block of identical or individually sized holders
(round sockets, horizontal channels, slots or snap clips) that belongs to a
parent: a suspended tray (it follows the tray) or the enclosure floor. A group
is either integrated (fused into its tray as one printable part) or a removable
insert printed as its own named part. Layout, geometry and validation all read
:func:`holder_layout`, so the preview, the export and the checks agree.

Group coordinates: ``x``/``y`` place the group centre relative to its parent's
centre. Items run along the group's local U axis, which ``rotation`` (0, 90, 180
or 270 degrees) turns in the XY plane; channels and clips hold items lying along
the local V axis.
"""

from __future__ import annotations

import copy
import math
from typing import Any

HOLDER_TYPES = ("round", "channel", "slot", "clip")
HOLDER_LAYOUTS = ("row", "grid", "custom")
BOTTOM_SHAPES = ("flat", "round", "cone")
ROTATIONS = (0, 90, 180, 270)
MAX_HOLDER_GROUPS = 8
MAX_HOLDER_ITEMS = 48
MIN_HOLDER_WALL = 1.2  # three perimeters of a 0.4 mm nozzle
MIN_HOLDER_BOTTOM = 0.8
MIN_RIM_WALL = 0.4  # what the entry chamfers and tapers may leave at the very top
CLIP_WIDTH = 6.0
CLIP_OPENING = 0.6  # clip top above the axis, as a fraction of the radius: 0.8 x diameter opening

# Editable starting points: choosing a preset fills these values into the group.
HOLDER_PRESETS: dict[str, dict[str, Any]] = {
    "pencil": {"diameter": 7.5, "item_length": 175.0},
    "ballpoint": {"diameter": 10.0, "item_length": 145.0},
    "gel": {"diameter": 11.0, "item_length": 145.0},
    "highlighter": {"diameter": 16.0, "item_length": 120.0},
    "marker": {"diameter": 19.0, "item_length": 140.0},
    "paintbrush": {"diameter": 8.0, "item_length": 200.0},
}

HOLDER_DEFAULTS: dict[str, Any] = {
    "type": "channel",
    "preset": "pencil",
    "count": 4,
    "diameter": 7.5,  # item diameter (slot: item thickness)
    "diameters": [],  # optional per-item diameters; overrides count when given
    "width": 20.0,  # slot width
    "depth": 15.0,  # socket / slot depth
    "length": None,  # channel / clip length; None = fill the parent
    "item_length": None,  # length of the stored item, for the lid and channel checks
    "wall": 2.0,
    "spacing": 2.0,  # wall between neighbouring holders
    "corner_radius": 2.0,
    "chamfer": 0.6,  # entry chamfer at the hole top
    "taper": 0.0,  # extra radius at the hole top (tapered opening)
    "bottom": 1.2,
    "bottom_shape": "flat",
    "retention": 0.3,  # clearance per side between item and hole
    "layout": "row",
    "rows": 2,
    "items": [],  # custom layout: [{"u": .., "v": .., "diameter": ..}]
    "rotation": 0,
    "x": 0.0,
    "y": 0.0,
    "height": None,  # block height above the parent floor; None = from the holes
    "insert": False,  # True = removable insert printed as its own part
}


def _num(value, default, lo, hi):
    try:
        out = float(value) if not isinstance(value, bool) else float(default)
    except (TypeError, ValueError):
        out = float(default)
    if not math.isfinite(out):
        out = float(default)
    return round(min(hi, max(lo, out)), 3)


def _opt(value, default, lo, hi):
    if value is None or value == "" or value == "auto":
        return None
    return _num(value, default, lo, hi)


def normalize_holder(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    g = copy.deepcopy(HOLDER_DEFAULTS)
    g["type"] = src.get("type") if src.get("type") in HOLDER_TYPES else HOLDER_DEFAULTS["type"]
    g["preset"] = src.get("preset") if src.get("preset") in HOLDER_PRESETS else "custom" if "preset" in src else "pencil"
    g["layout"] = src.get("layout") if src.get("layout") in HOLDER_LAYOUTS else "row"
    g["bottom_shape"] = src.get("bottom_shape") if src.get("bottom_shape") in BOTTOM_SHAPES else "flat"
    g["count"] = int(_num(src.get("count"), 4, 1, MAX_HOLDER_ITEMS))
    g["rows"] = int(_num(src.get("rows"), 2, 1, 12))
    for key, lo, hi in (
        ("diameter", 0.5, 80),
        ("width", 0.5, 200),
        ("depth", 0.5, 200),
        ("wall", 0.2, 20),
        ("spacing", 0.2, 50),
        ("corner_radius", 0, 30),
        ("chamfer", 0, 10),
        ("taper", 0, 10),
        ("bottom", 0.2, 20),
        ("retention", 0, 5),
        ("x", -200, 200),
        ("y", -200, 200),
    ):
        g[key] = _num(src.get(key), HOLDER_DEFAULTS[key], lo, hi)
    g["length"] = _opt(src.get("length"), 100, 3, 400)
    g["item_length"] = _opt(src.get("item_length"), 100, 1, 500)
    g["height"] = _opt(src.get("height"), 10, 0.5, 250)
    try:
        rot = int(round(float(src.get("rotation", 0)) / 90.0)) * 90 % 360
    except (TypeError, ValueError):
        rot = 0
    g["rotation"] = rot
    diameters = src.get("diameters") if isinstance(src.get("diameters"), list) else []
    g["diameters"] = [_num(d, g["diameter"], 0.5, 80) for d in diameters[:MAX_HOLDER_ITEMS]]
    items = src.get("items") if isinstance(src.get("items"), list) else []
    g["items"] = [
        {
            "u": _num(it.get("u") if isinstance(it, dict) else 0, 0, -200, 200),
            "v": _num(it.get("v") if isinstance(it, dict) else 0, 0, -200, 200),
            "diameter": _num(it.get("diameter") if isinstance(it, dict) else None, g["diameter"], 0.5, 80),
        }
        for it in items[:MAX_HOLDER_ITEMS]
    ]
    g["insert"] = src.get("insert") is True or src.get("insert") == 1
    return g


def normalize_holders(raw: Any) -> list[dict[str, Any]]:
    groups = raw if isinstance(raw, list) else []
    return [normalize_holder(g) for g in groups[:MAX_HOLDER_GROUPS]]


# --------------------------------------------------------------------------- layout


def _rotate(u: float, v: float, rotation: int) -> tuple[float, float]:
    return {0: (u, v), 90: (-v, u), 180: (-u, -v), 270: (v, -u)}[rotation]


def _hole_size(g: dict[str, Any], d: float) -> tuple[float, float]:
    """(along U, along V) size of one hole for an item of diameter ``d``."""
    clear = 2 * g["retention"]
    if g["type"] == "slot":
        return d + clear, g["width"] + clear
    return d + clear, d + clear


def _local_items(g: dict[str, Any]) -> list[tuple[float, float, float]]:
    """(u, v, item diameter) of every holder, centred on the group origin."""
    if g["layout"] == "custom" and g["items"]:
        return [(it["u"], it["v"], it["diameter"]) for it in g["items"]]
    diameters = list(g["diameters"]) or [g["diameter"]] * g["count"]
    rows = g["rows"] if g["layout"] == "grid" else 1
    rows = max(1, min(rows, len(diameters)))
    cols = math.ceil(len(diameters) / rows)
    pitch_v = max(_hole_size(g, d)[1] for d in diameters) + g["spacing"]
    if g["type"] in ("channel", "clip"):
        rows, cols = 1, len(diameters)
    out = []
    for r in range(rows):
        row = diameters[r * cols:(r + 1) * cols]
        if not row:
            continue
        sizes = [_hole_size(g, d)[0] for d in row]
        total = sum(sizes) + g["spacing"] * (len(row) - 1)
        u = -total / 2
        v = (r - (rows - 1) / 2) * pitch_v
        for d, s in zip(row, sizes):
            out.append((u + s / 2, v, d))
            u += s + g["spacing"]
    return out


def holder_layout(g: dict[str, Any], parent: dict[str, Any], number: int) -> dict[str, Any]:
    """Resolved geometry of one group in the parent's frame (assembled coordinates).

    ``parent``: {"kind", "index", "hx", "hy", "radius", "floor", "ceiling", "cx", "cy"}.
    """
    kind = g["type"]
    local = _local_items(g)
    wall = g["wall"]
    sizes = [_hole_size(g, d) for _, _, d in local]
    if kind in ("channel", "clip"):
        span_v = parent["hy"] if g["rotation"] in (0, 180) else parent["hx"]
        insert = g["insert"] or parent["kind"] == "box"
        length = g["length"] if g["length"] is not None else max(10.0, 2 * span_v - (4.0 if insert else 2.0))
        u0 = min(u - s[0] / 2 for (u, _, _), s in zip(local, sizes)) - wall
        u1 = max(u + s[0] / 2 for (u, _, _), s in zip(local, sizes)) + wall
        v0, v1 = -length / 2, length / 2
    else:
        length = None
        u0 = min(u - s[0] / 2 for (u, _, _), s in zip(local, sizes)) - wall
        u1 = max(u + s[0] / 2 for (u, _, _), s in zip(local, sizes)) + wall
        v0 = min(v - s[1] / 2 for (_, v, _), s in zip(local, sizes)) - wall
        v1 = max(v + s[1] / 2 for (_, v, _), s in zip(local, sizes)) + wall
    floor = parent["floor"]
    big = max(s[0] for s in sizes)
    if kind == "channel":
        auto = g["bottom"] + big / 2
    elif kind == "clip":
        auto = g["bottom"] + big / 2 * (1 + CLIP_OPENING) - 0.3
    else:
        auto = g["bottom"] + g["depth"] + (big / 2 if g["bottom_shape"] != "flat" else 0.0)
    height = g["height"] if g["height"] is not None else auto
    top = floor + height
    corners = [_rotate(a, b, g["rotation"]) for a, b in ((u0, v0), (u1, v1))]
    cx, cy = parent["cx"] + g["x"], parent["cy"] + g["y"]
    x0, x1 = sorted((cx + corners[0][0], cx + corners[1][0]))
    y0, y1 = sorted((cy + corners[0][1], cy + corners[1][1]))
    items = []
    for (u, v, d), (su, sv) in zip(local, sizes):
        du, dv = _rotate(u, v, g["rotation"])
        items.append({"x": cx + du, "y": cy + dv, "d": d, "hole": su, "slot": sv})
    u_axis = "x" if g["rotation"] in (0, 180) else "y"
    return {
        "number": number,
        "group": g,
        "type": kind,
        "parent": parent,
        "items": items,
        "x0": x0,
        "x1": x1,
        "y0": y0,
        "y1": y1,
        "cx": cx,
        "cy": cy,
        "floor": floor,
        "top": top,
        "height": height,
        "auto_height": auto,
        "length": length,
        "channel_length": (length - (2 * wall if kind == "channel" else 0.0)) if length is not None else None,
        "u_axis": u_axis,
        "v_axis": "y" if u_axis == "x" else "x",
        "hole_bottom": floor + g["bottom"],
        "insert": g["insert"] or parent["kind"] == "box",
    }


def insert_parts(parent: dict[str, Any], layouts: list[dict[str, Any]]) -> list[tuple[str, str, dict[str, Any]]]:
    """(part id, component name, layout) of each removable insert of one parent."""
    out = []
    k = 0
    for lay in layouts:
        if not lay["insert"]:
            continue
        k += 1
        if parent["kind"] == "box":
            out.append((f"box_insert_{k}", f"Box_Insert_{k:02d}", lay))
        else:
            n = parent["index"] + 1
            out.append((f"tray_{n}_insert_{k}", f"Tray_{n:02d}_Insert_{k:02d}", lay))
    return out


# ----------------------------------------------------------------------- validation


def _inside_rounded(x0, x1, y0, y1, hx, hy, r, margin):
    hx, hy, r = hx - margin, hy - margin, max(0.0, r - margin)
    if x0 < -hx - 1e-6 or x1 > hx + 1e-6 or y0 < -hy - 1e-6 or y1 > hy + 1e-6:
        return False
    for x in (x0, x1):
        for y in (y0, y1):
            ex, ey = abs(x) - (hx - r), abs(y) - (hy - r)
            if ex > 0 and ey > 0 and math.hypot(ex, ey) > r + 1e-6:
                return False
    return True


def _overlap(a, b, gap=0.0):
    return a[0] < b[1] + gap and b[0] < a[1] + gap and a[2] < b[3] + gap and b[2] < a[3] + gap


def holder_errors(layouts: list[dict[str, Any]], fit: float, obstacles: list[tuple[str, tuple]]) -> list[str]:
    """Checks for all groups of one parent. ``obstacles``: (message(n), rect) pairs."""
    errors: list[str] = []
    for lay in layouts:
        g, n, par = lay["group"], lay["number"], lay["parent"]
        kind = lay["type"]
        rect = (lay["x0"], lay["x1"], lay["y0"], lay["y1"])
        margin = fit if lay["insert"] else 0.0
        if not _inside_rounded(*rect, par["hx"], par["hy"], par["radius"], margin):
            errors.append(f"Holder group {n} does not fit in its space; move it or make it smaller.")
        for d in [it["d"] for it in lay["items"]]:
            if not 2.0 <= d <= 40.0:
                errors.append(f"Holder group {n}: diameters must be 2–40 mm.")
                break
        if not 0.1 <= g["retention"] <= 1.5:
            errors.append(f"Holder group {n}: retention clearance must be 0.1–1.5 mm.")
        between = g["spacing"] if len(lay["items"]) > 1 else g["wall"]
        if kind == "clip" and min(g["wall"], between) < MIN_HOLDER_WALL:
            errors.append(f"Holder group {n}: the clip arms must be at least 1.2 mm thick.")
        elif min(g["wall"], between) < MIN_HOLDER_WALL:
            errors.append(f"Holder group {n}: leave at least 1.2 mm of wall around and between the holes.")
        elif g["layout"] == "custom" and _custom_too_close(lay):
            errors.append(f"Holder group {n}: leave at least 1.2 mm of wall around and between the holes.")
        flare = g["chamfer"] + g["taper"]
        if kind in ("round", "slot") and flare > 0 and (
            between - 2 * flare < MIN_RIM_WALL - 1e-6 or g["wall"] - flare < MIN_RIM_WALL - 1e-6
        ):
            errors.append(f"Holder group {n}: the entry chamfer and taper must leave a wall between holes.")
        if g["bottom"] < MIN_HOLDER_BOTTOM:
            errors.append(f"Holder group {n}: the bottom must be at least 0.8 mm thick.")
        if lay["top"] > par["ceiling"] + 1e-6:
            errors.append(f"Holder group {n} is too tall for the space above it; reduce its height.")
        if lay["height"] < lay["auto_height"] - 1e-6:
            errors.append(f"Holder group {n}: the holes are deeper than the holder; reduce the hole depth.")
        length = g["item_length"]
        if length is not None:
            if kind in ("round", "slot") and lay["hole_bottom"] + length > par["lid"] + 1e-6:
                errors.append(f"Holder group {n}: the items stick out above the lid; use shorter items or a channel holder.")
            if kind in ("channel", "clip") and length > lay["channel_length"] + 1e-6:
                errors.append(f"Holder group {n}: the items are longer than the channel.")
        for message, other in obstacles:
            if _overlap(rect, other, margin):
                errors.append(message(n))
    for i, a in enumerate(layouts):
        for b in layouts[i + 1:]:
            gap = 0.3 if (a["insert"] or b["insert"]) else 0.0
            if _overlap((a["x0"], a["x1"], a["y0"], a["y1"]), (b["x0"], b["x1"], b["y0"], b["y1"]), gap - 1e-6):
                errors.append(f"Holder group {a['number']} overlaps holder group {b['number']}.")
    return list(dict.fromkeys(errors))


def _custom_too_close(lay):
    items = lay["items"]
    for i, a in enumerate(items):
        for b in items[i + 1:]:
            if math.hypot(a["x"] - b["x"], a["y"] - b["y"]) < (a["hole"] + b["hole"]) / 2 + MIN_HOLDER_WALL:
                return True
    return False
