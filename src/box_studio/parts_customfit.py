"""Custom-fit inserts: a block with a pocket in the exact outline of each tool.

An outline is a list of [x, y] points in millimetres (y up), traced from a photo
or read from a drawing. The pocket is that outline plus a clearance, with
rounded inside corners and finger notches for lifting the tool out.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_msg, fp_plain
from .parts_fit import FIT_ACTIONS
from .parts_pocket import (
    Pocket,
    PocketError,
    pocket_block_outline,
    pocket_field_outlines,
    pocket_distance,
    pocket_block,
    pocket_rect_distance,
)
from .parts_tools import MIN_TOOL_FLOOR, MIN_TOOL_WALL, tool_number
from .typography_geometry import signed_area, simplify_closed

MAX_FIT_TOOLS = 12  # also named in a message and in customfit_ui.py
MAX_FIT_POINTS = 4000
FIT_FINGER_ROOM = 13.0  # how far a finger notch reaches past the tool on each side


def _sample_wrench() -> dict[str, Any]:
    """The tool shown until the first real one is added; the page then drops it."""
    def arc(cx, r, start, end, steps=16):
        return [[round(cx + r * math.cos(a), 2), round(r * math.sin(a), 2)]
                for a in (math.radians(start + (end - start) * k / steps) for k in range(steps + 1))]

    points = arc(55, 11, -145, 145) + arc(-55, 13, 27.5, 150) + [[-56, 6.5], [-56, -6.5]] + arc(-55, 13, -150, -27.5)
    return {"name": "Sample wrench", "sample": True, "points": points, "depth": 0}


FIT_DEFAULTS: dict[str, Any] = {
    "tools": [],  # [{"name", "points", "depth", "x", "y", "rotation", "mirror", "notch"}]
    "arrange": "auto",
    "clearance": 0.5,
    "depth": 12.0,
    "notches": "both",  # both sides, one side or none
    "notch_width": 20.0,
    "smoothing": 1.0,
    "spacing": 5.0,
    "margin": 5.0,
    "bottom": 1.6,
    "chamfer": 0.8,
    "width": 0.0,
    "length": 0.0,
    "height": 0.0,
    "corner_radius": 3.0,
    "space_height": 0.0,
}
_FIT_LIMITS = {
    "clearance": (0, 5), "depth": (1, 120), "notch_width": (8, 60), "smoothing": (0, 10), "spacing": (0.4, 60),
    "margin": (0.4, 60), "bottom": (0.2, 20), "chamfer": (0, 5), "width": (0, 500), "length": (0, 500),
    "height": (0, 200), "corner_radius": (0, 60), "space_height": (0, 500),
}


def fit_clean_outline(points: Any) -> np.ndarray | None:
    """Counter-clockwise closed outline centred on its bounding box, or None."""
    try:
        loop = np.asarray(points, dtype=float)
    except (TypeError, ValueError):
        return None
    if loop.ndim != 2 or loop.shape[1] != 2 or not 3 <= len(loop) <= MAX_FIT_POINTS or not np.isfinite(loop).all():
        return None
    loop = loop[np.any(np.abs(loop - np.roll(loop, 1, axis=0)) > 1e-6, axis=1)]
    if len(loop) < 3:
        return None
    size = np.ptp(loop, axis=0)
    if size.min() < 1.0 or size.max() > 600 or abs(signed_area(loop)) < 2.0:
        return None
    if signed_area(loop) < 0:
        loop = loop[::-1]
    loop = simplify_closed(loop, 0.02)
    return loop - (loop.min(axis=0) + loop.max(axis=0)) / 2


def normalize_fit_params(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    p = dict(FIT_DEFAULTS)
    for key, (low, high) in _FIT_LIMITS.items():
        p[key] = tool_number(src.get(key, p[key]), FIT_DEFAULTS[key], low, high)
    p["arrange"] = "manual" if src.get("arrange") == "manual" else "auto"
    p["notches"] = src.get("notches") if src.get("notches") in ("both", "one", "none") else "both"
    tools = []
    for item in (src.get("tools") if isinstance(src.get("tools"), list) else [])[:MAX_FIT_TOOLS]:
        item = item if isinstance(item, dict) else {}
        loop = fit_clean_outline(item.get("points"))
        tools.append({
            "name": str(item.get("name") or "")[:60],
            "points": loop.round(3).tolist() if loop is not None else [],
            "depth": tool_number(item.get("depth", 0), 0, 0, 120),  # 0 = the insert's depth
            "x": tool_number(item.get("x", 0), 0, -300, 300),
            "y": tool_number(item.get("y", 0), 0, -300, 300),
            "rotation": tool_number(item.get("rotation", 0), 0, -360, 360),
            "mirror": item.get("mirror") is True,
            "notch": tool_number(item.get("notch", 0), 0, -45, 45),  # percent of the length from the middle
        })
    p["tools"] = tools
    return p


@dataclass
class FitTool:
    name: str
    outline: np.ndarray  # placed tool outline
    mouth: np.ndarray  # pocket outline at the top face
    pocket: np.ndarray  # pocket outline below the entry chamfer
    depth: float


@dataclass
class FitLayout:
    tools: list[FitTool]
    width: float
    length: float
    height: float
    errors: list[str] = field(default_factory=list)


def fit_long_axis(loop: np.ndarray) -> float:
    """Angle in degrees of the long side of the tightest box around the outline."""
    best = (math.inf, 0.0)
    for degrees in np.arange(0, 90, 0.5):
        size = np.ptp(_turn(loop, -degrees), axis=0)
        # Prefer the drawing's own axes unless turning clearly helps.
        area = float(size[0] * size[1]) * (1.0 if degrees == 0 else 1.002)
        if area < best[0]:
            best = (area, float(degrees) + (90.0 if size[1] > size[0] * 1.001 else 0.0))
    return best[1]


def _turn(loop, degrees):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return loop @ np.array([[c, s], [-s, c]])


def _crossings(loop, axis_point, direction):
    """Where a line crosses the outline, as distances along ``direction``."""
    normal = np.array([-direction[1], direction[0]])
    side = (loop - axis_point) @ normal
    along = (loop - axis_point) @ direction
    s2, a2 = np.roll(side, -1), np.roll(along, -1)
    hit = (side > 0) != (s2 > 0)
    if not hit.any():
        return None
    t = side[hit] / (side[hit] - s2[hit])
    values = along[hit] + t * (a2[hit] - along[hit])
    return float(values.min()), float(values.max())


def fit_pocket_outlines(loop: np.ndarray, p: dict[str, Any], notch: float = 0.0) -> tuple[np.ndarray, np.ndarray]:
    """(mouth, pocket) outlines for one tool outline."""
    clear, smooth, chamfer = p["clearance"], p["smoothing"], p["chamfer"]
    capsule = None
    if p["notches"] != "none":
        # The notch crosses the tool at right angles to its longest direction.
        a = math.radians(fit_long_axis(loop))
        axis = np.array([math.cos(a), math.sin(a)])
        across = np.array([-axis[1], axis[0]])
        along = loop @ axis
        middle = (along.min() + along.max()) / 2 + notch / 100 * np.ptp(along)
        r = min(p["notch_width"] / 2, max(4.0, np.ptp(along) * 0.3))
        # Reach past the widest part under the finger, not only the centre line.
        spans = [_crossings(loop, axis * (middle + d), across) for d in np.linspace(-r * 0.8, r * 0.8, 7)]
        spans = [s for s in spans if s]
        if spans:
            low, high = min(s[0] for s in spans), max(s[1] for s in spans)
            end_high = high + FIT_FINGER_ROOM - r
            end_low = low - FIT_FINGER_ROOM + r if p["notches"] == "both" else (low + high) / 2
            if end_low > end_high:
                end_low = end_high = (end_low + end_high) / 2
            capsule = (axis * middle + across * end_low, axis * middle + across * end_high, r)

    def raw(points):
        d = pocket_distance(points, loop) - clear
        if capsule:
            a, b, r = capsule
            ab = b - a
            t = np.clip(((points - a) @ ab) / max(float(ab @ ab), 1e-12), 0, 1)
            d = np.minimum(d, np.hypot(*(points - a - t[:, None] * ab).T) - r)
        return d

    low, high = loop.min(axis=0), loop.max(axis=0)
    if capsule:
        ends = np.array([capsule[0], capsule[1]])
        low = np.minimum(low, ends.min(axis=0) - capsule[2])
        high = np.maximum(high, ends.max(axis=0) + capsule[2])
    low, high = low - clear, high + clear
    step = min(1.0, max(0.25, float(max(high - low)) / 500))
    if smooth > 0.05:
        # Closing: grow, then shrink. Inside corners get at least this radius.
        grown = pocket_field_outlines(raw, low, high, step, [smooth])[0]
        levels = [chamfer - smooth, -smooth]
        mouth, pocket = pocket_field_outlines(lambda q: pocket_distance(q, grown), low - smooth, high + smooth, step, levels)
    else:
        mouth, pocket = pocket_field_outlines(raw, low, high, step, [chamfer, 0.0])
    return mouth, pocket


_OUTLINE_CACHE: dict[tuple, tuple[np.ndarray, np.ndarray]] = {}


def _cached_outlines(loop, p, notch):
    key = (loop.round(4).tobytes(), notch) + tuple(p[k] for k in ("clearance", "smoothing", "chamfer", "notches", "notch_width"))
    if key not in _OUTLINE_CACHE:
        if len(_OUTLINE_CACHE) >= 48:
            _OUTLINE_CACHE.pop(next(iter(_OUTLINE_CACHE)))
        _OUTLINE_CACHE[key] = fit_pocket_outlines(loop, p, notch)
    return _OUTLINE_CACHE[key]


def fit_layout(raw: Any) -> FitLayout:
    p = normalize_fit_params(raw)
    errors: list[str] = []
    shapes = []
    for number, item in enumerate(p["tools"], 1):
        if not item["points"]:
            errors.append(fp_msg("Tool {n}: the outline is missing or too small.", n=number))
            continue
        loop = np.array(item["points"])
        if item["mirror"]:
            loop = (loop * [-1, 1])[::-1]
        turn = item["rotation"]
        if p["arrange"] == "auto":
            turn -= fit_long_axis(loop)  # lay every tool along the insert's width
        # Outlines are computed unrotated and turned, so moving a tool stays quick.
        mouth, pocket = _cached_outlines(loop, p, item["notch"])
        loop, mouth, pocket = (_turn(q, turn) for q in (loop, mouth, pocket))
        shapes.append([item, loop, mouth, pocket])
    margin, spacing = p["margin"], p["spacing"]
    if not shapes:
        if not errors:
            errors.append("Add a tool outline first.")
        return FitLayout([], p["width"] or 80.0, p["length"] or 40.0, p["height"] or p["depth"] + p["bottom"], errors)
    if p["arrange"] == "auto":
        room = p["width"] - 2 * margin if p["width"] else max(np.ptp(s[2][:, 0]) for s in shapes)
        # Shelves: biggest first, left to right, then a new row.
        rows, used = [[]], 0.0
        for s in sorted(shapes, key=lambda s: -np.ptp(s[2][:, 0])):
            w = np.ptp(s[2][:, 0])
            if rows[-1] and used + spacing + w > room + 1e-6:
                rows.append([])
                used = 0.0
            used += w + (spacing if rows[-1] else 0.0)
            rows[-1].append(s)
        heights = [max(np.ptp(s[2][:, 1]) for s in row) for row in rows]
        total = sum(heights) + spacing * (len(rows) - 1)
        y = total / 2
        for row, tall in zip(rows, heights):
            x = -(sum(np.ptp(s[2][:, 0]) for s in row) + spacing * (len(row) - 1)) / 2
            for s in row:
                low, high = s[2].min(axis=0), s[2].max(axis=0)
                move = np.array([x - low[0], y - tall / 2 - (low[1] + high[1]) / 2])
                s[1:] = [q + move for q in s[1:]]
                x += high[0] - low[0] + spacing
            y -= tall + spacing
    else:
        for s in shapes:
            s[1:] = [q + np.array([s[0]["x"], s[0]["y"]]) for q in s[1:]]
    points = np.concatenate([s[2] for s in shapes])
    reach = 2 * np.abs(points).max(axis=0) + 2 * margin
    width = p["width"] or math.ceil(reach[0] * 10 - 1e-6) / 10
    length = p["length"] or math.ceil(reach[1] * 10 - 1e-6) / 10
    tools = [FitTool(s[0]["name"], s[1], s[2], s[3], s[0]["depth"] or p["depth"]) for s in shapes]
    height = p["height"] or round(max(t.depth for t in tools) + p["bottom"], 3)
    return FitLayout(tools, width, length, height, errors)


def check_fit_params(raw: Any, layout: FitLayout | None = None) -> dict[str, list]:
    p = normalize_fit_params(raw)
    try:
        lay = layout or fit_layout(p)
    except PocketError as exc:
        return {"errors": [str(exc)], "warnings": [], "facts": []}
    errors, warnings = list(lay.errors), []
    radius = min(p["corner_radius"], lay.width / 2, lay.length / 2)
    for number, tool in enumerate(lay.tools, 1):
        if pocket_rect_distance(tool.mouth, lay.width, lay.length, radius).max() > 0.02 - MIN_TOOL_WALL:
            errors.append(fp_msg("Tool {n} does not fit in the insert; make the insert larger or move the tool.", n=number))
        if lay.height - tool.depth < MIN_TOOL_FLOOR - 1e-6:
            errors.append(fp_msg("Tool {n}: the pocket is deeper than the insert allows.", n=number))
        if tool.depth < 2 * p["chamfer"]:
            errors.append(fp_msg("Tool {n}: the entry chamfer is too large for this pocket depth.", n=number))
        for other, second in enumerate(lay.tools[number:], number + 1):
            low = np.maximum(tool.mouth.min(axis=0), second.mouth.min(axis=0))
            high = np.minimum(tool.mouth.max(axis=0), second.mouth.max(axis=0))
            if (high - low + MIN_TOOL_WALL < 0).any():
                continue
            gap = min(pocket_distance(second.mouth, tool.mouth).min(), pocket_distance(tool.mouth, second.mouth).min())
            if gap < MIN_TOOL_WALL - 0.02:
                errors.append(fp_msg("Tools {a} and {b} are too close together.", a=number, b=other))
    if p["bottom"] < MIN_TOOL_FLOOR:
        errors.append(fp_msg("Keep at least {mm} mm of floor under the holes.", mm=MIN_TOOL_FLOOR))
    if lay.tools and p["notches"] == "none":
        warnings.append("Without finger notches a flush tool is hard to lift out.")
    facts = [("Tools", str(len(lay.tools))), ("Outer size", f"{lay.width:g} × {lay.length:g} × {lay.height:g} mm")]
    for number, tool in enumerate(lay.tools, 1):
        w, l = np.ptp(_turn(tool.outline, -fit_long_axis(tool.outline)), axis=0)
        facts.append((fp_msg("Tool {n}", n=number), f"{w:.1f} × {l:.1f} mm"))
    if 0 < p["space_height"] < lay.height:
        warnings.append(fp_msg("The insert with its contents is {n} mm high, but only {max} mm is free.",
                               n=lay.height, max=p["space_height"]))
    unique = {fp_plain(e): e for e in errors}
    return {"errors": list(unique.values()), "warnings": warnings, "facts": facts}


def build_custom_fit(raw: Any):
    """Print orientation, standing on z = 0."""
    p = normalize_fit_params(raw)
    lay = fit_layout(p)
    problems = check_fit_params(p, lay)["errors"]
    if problems:
        raise PocketError("\n".join(fp_plain(e) for e in problems))
    top = lay.height
    pockets = []
    for tool in lay.tools:
        rings = [(top, tool.pocket), (top - tool.depth, tool.pocket)]
        if p["chamfer"] > 0.05:
            rings = [(top, tool.mouth), (top - p["chamfer"], tool.pocket), (top - tool.depth, tool.pocket)]
        pockets.append(Pocket(rings))
    outline = pocket_block_outline(lay.width, lay.length, lay.height, p["corner_radius"])
    return [fp_item("Custom-fit insert", pocket_block(outline, pockets, "custom_fit_insert"))]


def fit_read_drawings(raw: Any, _box: Any = None) -> dict[str, Any]:
    """Turn tools that still carry an SVG or DXF file into outlines, one per closed shape."""
    from .shape_import import ShapeImportError, import_shape  # only needed for drawings

    tools = []
    for item in raw.get("tools") if isinstance(raw.get("tools"), list) else []:
        if not (isinstance(item, dict) and item.get("file")):
            tools.append(item)
            continue
        name = str(item.get("name") or "Drawing")[:200]
        try:
            contours = import_shape({"name": name, "data": item["file"]})["contours"]
        except ShapeImportError as exc:
            raise PocketError(str(exc)) from exc
        outer = [c for c in (np.asarray(c, dtype=float) for c in contours) if len(c) > 2 and signed_area(c) > 0]
        found = [q for q in (fit_clean_outline(simplify_closed(c, 0.03)) for c in outer) if q is not None]
        if not found:
            raise PocketError("The outline is too small to make a pocket from.")
        stem = name.rsplit(".", 1)[0][:50]
        tools += [{"name": stem if len(found) == 1 else f"{stem} {k}", "points": q.round(3).tolist(), "depth": 0}
                  for k, q in enumerate(found, 1)]
    if len(tools) > MAX_FIT_TOOLS:
        raise PocketError("Use at most 12 tools in one insert.")
    return {"tools": tools}


def _fit_number(key, label, step, group, unit="mm", hint="", **extra):
    low, high = _FIT_LIMITS[key]
    return {"key": key, "label": label, "type": "number", "default": FIT_DEFAULTS[key], "min": low, "max": high,
            "step": step, "unit": unit, "hint": hint, "group": group, **extra}


CUSTOM_FIT_PARTS: list[dict[str, Any]] = [{
    "id": "custom_fit",
    "family": "Tool inserts",
    "name": "Custom-fit insert",
    "hint": "Add photos of your tools and get a pocket in the exact shape of each one.",
    "icon": '<path d="M5 12h38v26H5z"/><path d="M11 24a5 5 0 0 1 9-3h12l3-3 4 3v6l-4 3-3-3H20a5 5 0 0 1-9-3z"/>',
    "fields": [
        {"key": "tools", "label": "", "type": "custom", "control": "fit_outlines", "default": [_sample_wrench()], "group": "Tools",
         "max_bytes": 3_000_000},
        _fit_number("depth", "Pocket depth", 0.5, "Pocket"),
        _fit_number("clearance", "Clearance per side", 0.1, "Pocket"),
        {"key": "notches", "label": "Finger notches", "type": "select", "default": "both", "group": "Pocket",
         "options": [["both", "Both sides"], ["one", "One side"], ["none", "None"]]},
        _fit_number("notch_width", "Finger notch width", 1, "Pocket", show_if={"notches": ["both", "one"]}),
        _fit_number("smoothing", "Round inside corners", 0.5, "Pocket"),
        _fit_number("chamfer", "Entry chamfer", 0.1, "Pocket"),
        {"key": "arrange", "label": "Placement", "type": "select", "default": "auto", "group": "Placement",
         "options": [["auto", "Automatic"], ["manual", "Set X and Y"]]},
        _fit_number("spacing", "Wall between tools", 0.5, "Placement", show_if={"arrange": "auto"}),
        _fit_number("margin", "Wall around the tools", 0.5, "Placement"),
        _fit_number("bottom", "Floor thickness", 0.2, "Outer size"),
        _fit_number("width", "Outer width", 0.5, "Outer size", hint="0 = automatic"),
        _fit_number("length", "Outer length", 0.5, "Outer size", hint="0 = automatic"),
        _fit_number("height", "Outer height", 0.5, "Outer size", hint="0 = automatic"),
        _fit_number("corner_radius", "Corner radius", 0.5, "Outer size"),
        _fit_number("space_height", "Free height where it goes", 0.5, "Outer size", hint="0 = not checked"),
    ],
    # The page's outline control runs the action without a label itself.
    "actions": [*FIT_ACTIONS, {"id": "read_drawings", "label": "", "run": fit_read_drawings}],
    "check": check_fit_params,
    "build": build_custom_fit,
}]
