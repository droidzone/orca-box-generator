"""Tool and part holders: pick an item and a count, get a block with its holes.

Items are stored upright. Every size below is the item itself; the clearance is
added around it. Socket diameters are Wera Zyklop 8790 catalogue values (the
larger end of the socket), battery sizes are the nominal cell sizes.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_msg, fp_plain
from .parts_fit import FIT_ACTIONS
from .parts_pocket import (
    Pocket,
    PocketError,
    pocket_block_outline,
    pocket_circle,
    pocket_hex,
    pocket_block,
    pocket_rect_distance,
    pocket_rect,
)
from .typography import DEFAULT_TEXT_OBJECT, layout_text
from .typography_geometry import build_artwork

MIN_TOOL_WALL = 1.2
MIN_TOOL_FLOOR = 0.8
MAX_TOOL_HOLES = 400
TOOL_LABEL_DEPTH = 0.6
TOOL_LABEL_GAP = 1.2

TOOL_SOCKETS = {
    "socket_1_4": {4: 13, 4.5: 13, 5: 13, 5.5: 13, 6: 13, 7: 13, 8: 13, 9: 14, 10: 14.5, 11: 16, 12: 17, 13: 18,
                   14: 20, 15: 21.5},
    "socket_3_8": {6: 18, 7: 18, 8: 18, 9: 18, 10: 18, 11: 18, 12: 18, 13: 20, 14: 22, 15: 24, 16: 24, 17: 24,
                   18: 24.5, 19: 26, 20: 28, 21: 28, 22: 32, 24: 32},
    "socket_1_2": {10: 24, 11: 24, 12: 24, 13: 24, 14: 24, 15: 24, 16: 24, 17: 26, 18: 26, 19: 26.5, 20: 28, 21: 29,
                   22: 30.5, 24: 33, 27: 36.5, 30: 40, 32: 42},
}

# shape: hex / round use "size"; rect uses "size" = (width, thickness).
# head: space the item needs above its hole. sizes: default list for items that come in sets.
TOOL_ITEMS: dict[str, dict[str, Any]] = {
    "hex_bit": {"label": "Hex bits 1/4 in", "shape": "hex", "size": 6.35, "length": 25, "depth": 12, "count": 12},
    "hex_bit_4mm": {"label": "Precision bits 4 mm", "shape": "hex", "size": 4.0, "length": 28, "depth": 12, "count": 24},
    "drill": {"label": "Drill bits", "shape": "round", "length": 0, "depth": 25, "sizes": "2, 2.5, 3, 3.5, 4, 5, 6, 8, 10"},
    "socket_1_4": {"label": "Sockets 1/4 in drive", "shape": "round", "length": 23, "depth": 12,
                   "sizes": "5, 6, 7, 8, 9, 10, 11, 12, 13"},
    "socket_3_8": {"label": "Sockets 3/8 in drive", "shape": "round", "length": 29, "depth": 15,
                   "sizes": "8, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19"},
    "socket_1_2": {"label": "Sockets 1/2 in drive", "shape": "round", "length": 37, "depth": 18,
                   "sizes": "10, 12, 13, 14, 15, 17, 19, 21, 22, 24"},
    "battery_aa": {"label": "Batteries AA", "shape": "round", "size": 14.5, "length": 50.5, "depth": 30, "count": 8},
    "battery_aaa": {"label": "Batteries AAA", "shape": "round", "size": 10.5, "length": 44.5, "depth": 28, "count": 8},
    "battery_c": {"label": "Batteries C", "shape": "round", "size": 26.2, "length": 50, "depth": 28, "count": 4},
    "battery_d": {"label": "Batteries D", "shape": "round", "size": 34.2, "length": 61.5, "depth": 32, "count": 4},
    "battery_9v": {"label": "Batteries 9V", "shape": "rect", "size": (26.5, 17.5), "length": 48.5, "depth": 26, "count": 4},
    "battery_18650": {"label": "Batteries 18650", "shape": "round", "size": 18.6, "length": 65.2, "depth": 35, "count": 6},
    "battery_21700": {"label": "Batteries 21700", "shape": "round", "size": 21.5, "length": 70.2, "depth": 38, "count": 6},
    "battery_cr123": {"label": "Batteries CR123A", "shape": "round", "size": 17, "length": 34.5, "depth": 20, "count": 6},
    "battery_cr2032": {"label": "Coin cells CR2032", "shape": "rect", "size": (20, 3.2), "length": 20, "depth": 11, "count": 10},
    "card_sd": {"label": "SD cards", "shape": "rect", "size": (24, 2.1), "length": 32, "depth": 18, "count": 8},
    "card_microsd": {"label": "microSD cards", "shape": "rect", "size": (11, 1.0), "length": 15, "depth": 8.5, "count": 10},
    "usb_stick": {"label": "USB-A sticks (plug down)", "shape": "rect", "size": (12, 4.5), "length": 0, "depth": 12.5,
                  "head": (21, 10), "count": 6},
    "nozzle_m6": {"label": "3D printer nozzles M6", "shape": "round", "size": 6.0, "length": 12.5, "depth": 8,
                  "head": (8.1, 8.1), "count": 12},
    "custom_round": {"label": "Custom round item", "shape": "round", "size": 10, "length": 0, "depth": 15, "count": 6},
    "custom_hex": {"label": "Custom hex item", "shape": "hex", "size": 8, "length": 0, "depth": 15, "count": 6},
    "custom_rect": {"label": "Custom rectangular item", "shape": "rect", "size": (20, 5), "length": 0, "depth": 15, "count": 6},
}

TOOL_SIZED_ITEMS = tuple(k for k, v in TOOL_ITEMS.items() if "sizes" in v)
TOOL_COUNTED_ITEMS = tuple(k for k, v in TOOL_ITEMS.items() if "sizes" not in v)

TOOL_DEFAULTS: dict[str, Any] = {
    "item": "hex_bit",
    "count": 12,
    "fill": False,  # as many as fit in width x length
    "sizes": "",  # sets: "3, 4, 5"; "10=15.5" gives label and hole size
    "item_width": 10.0,
    "item_thickness": 5.0,
    "labels": True,
    "clearance": 0.25,  # per side
    "depth": 0.0,  # 0 = automatic
    "spacing": 2.4,
    "columns": 0,  # 0 = automatic
    "margin": 3.0,
    "bottom": 1.6,
    "chamfer": 0.6,
    "width": 0.0,  # 0 = automatic
    "length": 0.0,
    "height": 0.0,
    "corner_radius": 3.0,
    "space_height": 0.0,  # free height of the space it goes into; 0 = not checked
}
_LIMITS = {
    "count": (1, MAX_TOOL_HOLES), "columns": (0, 60), "item_width": (0.8, 120), "item_thickness": (0.4, 120),
    "clearance": (0, 2), "depth": (0, 150), "spacing": (0.4, 40), "margin": (0.4, 40), "bottom": (0.2, 20),
    "chamfer": (0, 3), "width": (0, 500), "length": (0, 500), "height": (0, 200), "corner_radius": (0, 60), "space_height": (0, 500),
}


def tool_number(value: Any, default: float, low: float, high: float) -> float:
    try:
        number = float(default if isinstance(value, bool) else value)
    except (TypeError, ValueError):
        number = float(default)
    if not math.isfinite(number):
        number = float(default)
    return round(min(high, max(low, number)), 3)


def normalize_tool_params(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    p = dict(TOOL_DEFAULTS)
    if src.get("item") in TOOL_ITEMS:
        p["item"] = src["item"]
    for key, (low, high) in _LIMITS.items():
        p[key] = tool_number(src.get(key, p[key]), TOOL_DEFAULTS[key], low, high)
    p["count"], p["columns"] = int(p["count"]), int(p["columns"])
    p["sizes"] = str(src.get("sizes") or "")[:600]
    for key in ("labels", "fill"):
        p[key] = bool(src.get(key, p[key]))
    return p


_SIZE_ENTRY = re.compile(r"^(\d+(?:\.\d+)?(?:/\d+)?)(?:\s*mm)?(?:\s*=\s*(\d+(?:\.\d+)?)(?:\s*mm)?)?$")


def tool_sizes(text: str, item: str) -> tuple[list[tuple[str, float]], list[str]]:
    """[(label, item diameter)] and the entries that could not be read."""
    table = TOOL_SOCKETS.get(item)
    out, bad = [], []
    # "2.5" is a decimal; "2,5" cannot be told from a list, so commas separate.
    for entry in re.split(r"[,;\n]+", text):
        entry = entry.strip()
        if not entry:
            continue
        match = _SIZE_ENTRY.match(entry)
        if not match:
            bad.append(entry)
            continue
        label = match.group(1)
        if match.group(2):
            size = float(match.group(2))
        elif "/" in label:  # inches; sockets need their own outside diameter
            top, bottom = label.split("/")
            if table is not None or float(bottom) == 0:
                bad.append(entry)
                continue
            size = float(top) / float(bottom) * 25.4
        elif table is not None:
            size = table.get(float(label), 0.0)
        else:
            size = float(label)
        if not 0.4 <= size <= 120:
            bad.append(entry)
            continue
        out.append((label, size))
    return out, bad


@dataclass
class ToolHole:
    label: str
    shape: str
    size: tuple[float, float]  # hole size in X and Y
    cell: tuple[float, float]  # room the item needs in X and Y, label strip included
    x: float = 0.0
    y: float = 0.0


@dataclass
class ToolLayout:
    holes: list[ToolHole]
    width: float
    length: float
    height: float
    depth: float
    label_size: float
    item_length: float
    errors: list[str] = field(default_factory=list)


def _label_size(p):
    return 3.6 if TOOL_ITEMS[p["item"]]["length"] and p["item"] == "socket_1_4" else 4.0


def _holes(p, errors):
    item = TOOL_ITEMS[p["item"]]
    clear = 2 * p["clearance"]
    shape = item["shape"]
    if "sizes" in item:
        entries, bad = tool_sizes(p["sizes"] or item["sizes"], p["item"])
        if bad:
            errors.append(fp_msg("Could not read these sizes: {sizes}. "
                                 "Write them like 5, 6.5, 8 or give the hole size as 10=15.5.",
                                 sizes=", ".join(b[:20] for b in bad[:5])))
        if not entries:
            errors.append("Enter at least one size.")
        if len(entries) > MAX_TOOL_HOLES:
            errors.append(fp_msg("Use at most {n} holes.", n=MAX_TOOL_HOLES))
            entries = entries[:MAX_TOOL_HOLES]
        strip = _label_size(p) + TOOL_LABEL_GAP if p["labels"] else 0.0
        return [ToolHole(label if p["labels"] else "", shape, (d + clear, d + clear), (d + clear, d + clear + strip))
                for label, d in entries]
    if p["item"] == "custom_rect":
        size = (p["item_width"], p["item_thickness"])
    elif p["item"].startswith("custom_"):
        size = (p["item_width"], p["item_width"])
    else:
        size = item["size"] if shape == "rect" else (item["size"], item["size"])
    hole = (size[0] + clear, size[1] + clear)
    # pocket_hex has its flats in X, so its corners reach further in Y.
    outer = hole if shape != "hex" else (hole[0], hole[1] * 2 / math.sqrt(3))
    head = item.get("head", (0, 0))
    cell = (max(outer[0], head[0]), max(outer[1], head[1]))
    return [ToolHole("", shape, hole, cell) for _ in range(p["count"])]


def _rows(holes, columns):
    return [holes[i:i + columns] for i in range(0, len(holes), columns)]


def _extent(rows, spacing):
    width = max(sum(h.cell[0] for h in row) + spacing * (len(row) - 1) for row in rows)
    length = sum(max(h.cell[1] for h in row) for row in rows) + spacing * (len(rows) - 1)
    return width, length


def _wrap(holes, spacing, width):
    rows, row, used = [], [], 0.0
    for h in holes:
        step = h.cell[0] + (spacing if row else 0.0)
        if row and used + step > width + 1e-6:
            rows.append(row)
            row, used, step = [], 0.0, h.cell[0]
        row.append(h)
        used += step
    return rows + [row]


def tool_layout(raw: Any) -> ToolLayout:
    p = normalize_tool_params(raw)
    item = TOOL_ITEMS[p["item"]]
    errors: list[str] = []
    holes = _holes(p, errors)
    depth = p["depth"] or item["depth"]
    height = p["height"] or round(depth + p["bottom"], 3)
    margin, spacing = p["margin"], p["spacing"]
    room_w = p["width"] - 2 * margin if p["width"] else math.inf
    room_l = p["length"] - 2 * margin if p["length"] else math.inf
    if p["fill"] and "sizes" not in item and holes:
        if not (p["width"] and p["length"]):
            errors.append("Set the outer width and length to fill the space.")
        else:
            cw, cl = holes[0].cell
            nx = int((room_w + spacing + 1e-6) // (cw + spacing))
            ny = int((room_l + spacing + 1e-6) // (cl + spacing))
            if nx < 1 or ny < 1:
                errors.append("The items do not fit in this outer size.")
            elif nx * ny > MAX_TOOL_HOLES:
                errors.append(fp_msg("Use at most {n} holes.", n=MAX_TOOL_HOLES))
            else:
                h = holes[0]
                holes = [ToolHole(h.label, h.shape, h.size, h.cell) for _ in range(nx * ny)]
                p["columns"] = nx
    rows = []
    if holes:
        options = [_rows(holes, p["columns"])] if p["columns"] else [_rows(holes, c) for c in range(1, len(holes) + 1)]
        if not p["columns"] and math.isfinite(room_w):
            options.append(_wrap(holes, spacing, room_w))

        def badness(rows):
            w, l = _extent(rows, spacing)
            over = max(0.0, w - room_w) + max(0.0, l - room_l)
            if math.isfinite(room_w) and math.isfinite(room_l):
                # Fill the given outline evenly in both directions.
                shape = abs((room_w - w) / (max(map(len, rows)) + 1) - (room_l - l) / (len(rows) + 1))
            else:
                shape = abs(math.log((w + 2 * margin) / (l + 2 * margin) / 1.5))
            ragged = 0.15 * (len(rows[0]) - len(rows[-1])) / len(rows[0])
            return (round(over, 6), shape + ragged)

        rows = min(options, key=badness)
        w, l = _extent(rows, spacing)
        if w > room_w + 1e-6 or l > room_l + 1e-6:
            errors.append("The items do not fit in this outer size.")
    else:
        w = l = 10.0
    width = p["width"] or math.ceil((w + 2 * margin) * 10 - 1e-6) / 10
    length = p["length"] or math.ceil((l + 2 * margin) * 10 - 1e-6) / 10
    if rows:
        # Extra room goes between the items as well as around them.
        row_h = [max(h.cell[1] for h in row) for row in rows]
        extra = max(0.0, length - 2 * margin - l) / (len(rows) + 1)
        y = length / 2 - margin - extra
        for row, tall in zip(rows, row_h):
            used = sum(h.cell[0] for h in row) + spacing * (len(row) - 1)
            if len(row) == len(rows[0]) or len(rows) == 1 or "sizes" in item:
                gap = max(0.0, width - 2 * margin - used) / (len(row) + 1)
                x = -width / 2 + margin + gap
            else:  # last row of equal items: keep the columns aligned
                full = sum(h.cell[0] for h in rows[0]) + spacing * (len(rows[0]) - 1)
                gap = max(0.0, width - 2 * margin - full) / (len(rows[0]) + 1)
                x = -width / 2 + margin + gap
            for h in row:
                h.x = x + h.cell[0] / 2
                strip = _label_size(p) + TOOL_LABEL_GAP if h.label else 0.0
                h.y = y - (tall - strip) / 2
                x += h.cell[0] + spacing + gap
            y -= tall + spacing + extra
    return ToolLayout(holes, width, length, height, depth, _label_size(p), item["length"], errors)


def _mouth(hole: ToolHole, grow: float):
    w, l = hole.size[0] + 2 * grow, hole.size[1] + 2 * grow
    if hole.shape == "round":
        return pocket_circle(hole.x, hole.y, w / 2) if grow == 0 else None
    if hole.shape == "hex":
        return pocket_hex(hole.x, hole.y, w)
    return pocket_rect(hole.x, hole.y, w, l)


def check_tool_params(raw: Any) -> dict[str, list]:
    p = normalize_tool_params(raw)
    lay = tool_layout(p)
    errors, warnings = list(lay.errors), []
    if p["margin"] - p["chamfer"] < 0.4 - 1e-6 or p["spacing"] - 2 * p["chamfer"] < 0.4 - 1e-6:
        errors.append("Leave more space between the holes, or make the entry chamfer smaller.")
    elif min(p["spacing"], p["margin"]) < MIN_TOOL_WALL:
        errors.append(fp_msg("Keep at least {mm} mm of wall between and around the holes.", mm=MIN_TOOL_WALL))
    if p["bottom"] < MIN_TOOL_FLOOR:
        errors.append(fp_msg("Keep at least {mm} mm of floor under the holes.", mm=MIN_TOOL_FLOOR))
    if lay.height - lay.depth < p["bottom"] - 1e-6:
        errors.append("The holes are deeper than the holder; make it taller or the holes shallower.")
    if p["chamfer"] > lay.depth / 2:
        errors.append("The entry chamfer is too large for this hole depth.")
    if not errors and _corner_wall(p, lay) < MIN_TOOL_WALL - 1e-6:
        errors.append("A hole is too close to a rounded corner; use a smaller corner radius or a larger margin.")
    if lay.item_length and lay.item_length - lay.depth < 3:
        warnings.append("The items sit too deep to grab easily; make the holes shallower.")
    if p["clearance"] < 0.1:
        warnings.append("Less than 0.1 mm of clearance usually prints too tight.")
    facts = [
        ("Holes", str(len(lay.holes))),
        ("Outer size", f"{lay.width:g} × {lay.length:g} × {lay.height:g} mm"),
        ("Hole depth", f"{lay.depth:g} mm"),
    ]
    tall = lay.height
    if lay.item_length:
        tall = max(tall, round(lay.height - lay.depth + lay.item_length, 2))
        facts.append(("Height with items", f"{tall:g} mm"))
    if 0 < p["space_height"] < tall:
        warnings.append(fp_msg("The insert with its contents is {n} mm high, but only {max} mm is free.",
                               n=tall, max=p["space_height"]))
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _corner_wall(p, lay):
    radius = min(p["corner_radius"], lay.width / 2, lay.length / 2)
    return min((-float(pocket_rect_distance(_mouth(h, 0), lay.width, lay.length, radius).max()) for h in lay.holes),
               default=math.inf)


_LABELS: dict[tuple[str, float], list] = {}


def tool_label_regions(text: str, size: float):
    """Letter outlines of ``text`` centred on the origin: [(outer CCW, holes CW)]."""
    key = (text, size)
    if key not in _LABELS:
        if len(_LABELS) > 400:
            _LABELS.clear()
        layout = layout_text({**DEFAULT_TEXT_OBJECT, "text": text, "size": size, "bold": True}, tolerance_mm=0.03)
        artwork = build_artwork(layout.loops, pixel_mm=0.04, simplify_mm=0.03)
        _LABELS[key] = [(region.outer, region.holes) for region in artwork.regions]
    return _LABELS[key]


def build_tool_holder(raw: Any):
    """Print orientation, standing on z = 0."""
    p = normalize_tool_params(raw)
    problems = check_tool_params(p)["errors"]
    if problems:
        raise PocketError("\n".join(fp_plain(e) for e in problems))
    lay = tool_layout(p)
    outline = pocket_block_outline(lay.width, lay.length, lay.height, p["corner_radius"])
    top, floor = lay.height, lay.height - lay.depth
    pockets = []
    for h in lay.holes:
        base = _mouth(h, 0)
        rings = [(top, base), (floor, base)]
        if p["chamfer"] > 0:
            if h.shape == "round":
                centre = np.array([h.x, h.y])
                wide = centre + (base - centre) * (1 + 2 * p["chamfer"] / h.size[0])
            else:
                wide = _mouth(h, p["chamfer"])
            rings = [(top, wide), (top - p["chamfer"], base), (floor, base)]
        pockets.append(Pocket(rings))
        if h.label:
            y = h.y - h.size[1] / 2 - TOOL_LABEL_GAP - lay.label_size / 2
            for region, islands in tool_label_regions(h.label, lay.label_size):
                shift = np.array([h.x, y])
                pockets.append(Pocket([(top, region + shift), (top - TOOL_LABEL_DEPTH, region + shift)],
                                      [island + shift for island in islands]))
    return [fp_item("Tool holder", pocket_block(outline, pockets, "tool_holder"))]


def _number(key, label, step, group, unit="mm", hint="", **extra):
    low, high = _LIMITS[key]
    kind = "integer" if isinstance(TOOL_DEFAULTS[key], int) else "number"
    return {"key": key, "label": label, "type": kind, "default": TOOL_DEFAULTS[key], "min": low, "max": high,
            "step": step, "unit": unit, "hint": hint, "group": group, **extra}


TOOL_PARTS: list[dict[str, Any]] = [{
    "id": "tool_holder",
    "family": "Tool inserts",
    "name": "Tool and part holder",
    "hint": "Pick an item and a count. The holes are laid out for you.",
    "icon": '<path d="M6 20h36v20H6z"/><ellipse cx="14" cy="20" rx="4" ry="2"/><ellipse cx="24" cy="20" rx="4" ry="2"/>'
            '<ellipse cx="34" cy="20" rx="4" ry="2"/><path d="M12 19V8h4v11M22 19V5h4v14M32 19V11h4v8"/>',
    "fields": [
        {"key": "item", "label": "Item", "type": "select", "default": TOOL_DEFAULTS["item"], "group": "Item",
         "options": [[key, item["label"]] for key, item in TOOL_ITEMS.items()],
         "fills": {key: {"count": item["count"]} for key, item in TOOL_ITEMS.items() if "count" in item}},
        _number("item_width", "Item width or diameter", 0.1, "Item",
                show_if={"item": ["custom_round", "custom_hex", "custom_rect"]}),
        _number("item_thickness", "Item thickness", 0.1, "Item", show_if={"item": "custom_rect"}),
        _number("count", "Count", 1, "Item", "", show_if={"item": list(TOOL_COUNTED_ITEMS), "fill": False}),
        {"key": "fill", "label": "As many as fit", "type": "toggle", "default": False, "group": "Item",
         "hint": "Fills the outer width and length you set below.", "show_if": {"item": list(TOOL_COUNTED_ITEMS)}},
        {"key": "sizes", "label": "Sizes (mm)", "type": "text", "default": "", "wide": True, "max_length": 600,
         "group": "Item", "show_if": {"item": list(TOOL_SIZED_ITEMS)},
         "hint": "Leave empty for a common set. Write 5, 6.5, 8 or give the hole size as 10=15.5."},
        {"key": "labels", "label": "Engrave the sizes", "type": "toggle", "default": True, "group": "Item",
         "show_if": {"item": list(TOOL_SIZED_ITEMS)}},
        _number("clearance", "Clearance per side", 0.05, "Holes"),
        _number("depth", "Hole depth", 0.5, "Holes", hint="0 = automatic"),
        _number("columns", "Columns", 1, "Holes", "", hint="0 = automatic"),
        _number("spacing", "Wall between holes", 0.2, "Holes"),
        _number("margin", "Wall around the holes", 0.2, "Holes"),
        _number("bottom", "Floor thickness", 0.2, "Holes"),
        _number("chamfer", "Entry chamfer", 0.1, "Holes"),
        _number("width", "Outer width", 0.5, "Outer size", hint="0 = automatic"),
        _number("length", "Outer length", 0.5, "Outer size", hint="0 = automatic"),
        _number("height", "Outer height", 0.5, "Outer size", hint="0 = automatic"),
        _number("corner_radius", "Corner radius", 0.5, "Outer size"),
        _number("space_height", "Free height where it goes", 0.5, "Outer size", hint="0 = not checked"),
    ],
    "actions": FIT_ACTIONS,
    "check": check_tool_params,
    "build": build_tool_holder,
}]
