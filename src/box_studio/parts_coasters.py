"""Coasters with a rim, your own text, symbol or pattern, and a holder that fits the stack."""

from __future__ import annotations

import json
import math
import threading
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_mesh, fp_msg, fp_pose, fp_transform
from .parts_kitchen import KITCHEN_FAMILY
from .parts_shapes import ShapePartError, base_outline, clean_inset, design_loops, paint_design, terrace_solid
from .prism_mesh import PrismStack, prism_box, prism_circle, prism_rounded
from .shape_import import MaskGrid

_PIXEL = 0.08
_HOLDER_FLOOR = 2.4


def _outline(p, grow=0.0):
    """Convex outline of the coaster, grown evenly on all sides."""
    d = p["size"] + 2 * grow
    if p["shape"] == "round":
        return prism_circle(0.0, 0.0, d / 2)
    if p["shape"] == "hexagon":  # measured across the flats
        a = np.arange(6) * math.pi / 3
        return np.column_stack((np.cos(a), np.sin(a))) * d / math.sqrt(3)
    return prism_rounded(d, d, min(p["corner"], p["size"] / 2) + grow)


def _pattern(kind, grid, pitch, line):
    """Mask of the lines or dots of a pattern over the whole grid."""
    x = grid.x0 + (np.arange(grid.width) + 0.5) * grid.h
    y = (grid.y0 + (np.arange(grid.height) + 0.5) * grid.h)[:, None]
    near = lambda v, step: np.abs((v / step + 0.5) % 1.0 - 0.5) * step
    if kind == "lines":
        return np.broadcast_to(near((x + y) / math.sqrt(2), pitch) <= line / 2, (grid.height, grid.width)).copy()
    if kind == "grid":
        return (near(x + pitch / 2, pitch) <= line / 2) | (near(y + pitch / 2, pitch) <= line / 2)
    if kind == "rings":
        return near(np.hypot(x, y) + pitch / 2, pitch) <= line / 2
    # Dots and honeycomb share a triangular lattice: two rectangular ones, half a cell apart.
    row = pitch * math.sqrt(3)
    best = None
    for shift in (0.0, 0.5):
        dx, dy = near(x + shift * pitch, pitch), near(y + shift * row, row)
        if kind == "dots":
            d = np.hypot(dx, dy)
        else:  # distance to the nearest cell centre, measured across the flats
            d = np.maximum(dx, dx / 2 + dy * math.sqrt(3) / 2)
        best = d if best is None else np.minimum(best, d)
    return best <= pitch * 0.3 if kind == "dots" else best >= (pitch - line) / 2


def _plan(p):
    """(meshes [(name, mesh)], warnings) of one coaster."""
    warnings: list[tuple[str, dict]] = []
    t, d, style = p["thickness"], p["depth"], p["style"]
    if p["shape"] == "round":
        loops = base_outline("circle", p["size"], p["size"], 0)
    else:
        loops = [_outline(p)]
    lo, hi = np.min(loops[0], axis=0), np.max(loops[0], axis=0)
    grid = MaskGrid(lo - 1, hi + 1, _PIXEL if p["size"] <= 130 else 0.12)
    body = grid.paint(grid.empty(), loops)
    rim = p["rim_width"] if p["rim"] else 0.0
    field = clean_inset(grid, body, rim) if rim else body
    raised = [(body & ~field, t + p["rim_height"])] if rim else []
    art = None
    if p["design"] != "plain":
        allowed = clean_inset(grid, field, p["margin"])
        if p["design"] == "own":
            loops = design_loops(p, warnings)
            if not loops:
                raise ShapePartError("Add some text, a symbol or an imported shape first.")
            art = paint_design(grid, allowed, loops, p["design_scale"], warnings)
        else:
            if p["pattern_line"] > p["pattern_pitch"] * 0.7:
                raise ShapePartError("The pattern lines are too wide for their spacing.")
            art = clean_inset(grid, _pattern(p["design"], grid, p["pattern_pitch"], p["pattern_line"]) & allowed)
            if not art.any():
                raise ShapePartError("There is no room for the design. Make the part larger or the margin smaller.")
    solid = lambda levels, bottom=0.0: fp_mesh(*terrace_solid(grid, levels, bottom))
    if art is None:
        return [("Coaster", solid([(body, t), *raised]))], warnings
    if style == "raised":
        if rim and d > p["rim_height"]:
            warnings.append(("The design stands higher than the rim, so glasses rest on the design and coasters stack unevenly.", {}))
        if p["second_color"]:
            return [("Coaster", solid([(body, t), *raised])), ("Coaster design", solid([(art, t + d)], t))], warnings
        if not raised:
            return [("Coaster", solid([(body, t), (art, t + d)]))], warnings
        a, b = (art, t + d), raised[0]
        if abs(a[1] - b[1]) < 1e-6:
            return [("Coaster", solid([(body, t), (art | b[0], b[1])]))], warnings
        low, high = sorted((a, b), key=lambda x: x[1])
        return [("Coaster", solid([(body, t), (low[0] | high[0], low[1]), high]))], warnings
    cut = min(d, t - 0.8)
    if cut < d - 1e-6:
        warnings.append(("The engraving was limited to {depth} mm so the back stays closed.", {"depth": round(cut, 2)}))
    meshes = [("Coaster", solid([(body, t - cut), (body & ~art, t), *raised]))]
    if style == "inlay":
        meshes.append(("Coaster design", solid([(art, t)], t - cut)))
    return meshes, warnings


_PLANNED: dict[str, Any] = {}
_PLANNED_LOCK = threading.Lock()


def _planned(p):
    """The last few coasters: the screen checks, previews and exports the same one."""
    key = json.dumps({k: v for k, v in p.items() if k not in ("quantity", "holder", "play", "holder_wall")}, sort_keys=True)
    with _PLANNED_LOCK:
        if key in _PLANNED:
            return _PLANNED[key]
    try:
        result = _plan(p)
    except ShapePartError as exc:
        result = exc
    with _PLANNED_LOCK:
        while len(_PLANNED) >= 6:
            _PLANNED.pop(next(iter(_PLANNED)))
        _PLANNED[key] = result
    return result


def _coaster_height(p):
    top = p["thickness"] + (p["rim_height"] if p["rim"] else 0.0)
    if p["design"] != "plain" and p["style"] == "raised":
        top = max(top, p["thickness"] + p["depth"])
    return top


def _coaster_check(p):
    errors, warnings = [], []
    if p["rim"] and p["size"] - 2 * p["rim_width"] < 30:
        errors.append("The rim leaves too little room in the middle.")
    if p["shape"] == "square" and p["corner"] > p["size"] / 2:
        errors.append("The corner radius is larger than half the coaster.")
    if not errors:
        plan = _planned(p)
        if isinstance(plan, ShapePartError):
            errors.append(fp_msg(plan.template, **plan.values))
        else:
            warnings += [fp_msg(text, **values) for text, values in plan[1]]
    warnings.append("Hot mugs soften PLA. Print coasters for hot drinks in PETG, ABS or ASA.")
    height = _coaster_height(p)
    facts = [("Coaster size", f"{p['size']:g} × {height:g} mm")]
    if p["holder"]:
        facts.append(("Stack height", f"{p['quantity'] * height:g} mm"))
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _holder_mesh(p):
    play, wall = p["play"], p["holder_wall"]
    height = _HOLDER_FLOOR + p["quantity"] * _coaster_height(p) + 1.0
    s = PrismStack()
    s.add(_outline(p, play + wall), 0.0, height)
    s.cut(_outline(p, play), _HOLDER_FLOOR, height)
    # Two open sides to grip the stack, and a hole to push it up from below.
    half = min(p["size"] * 0.24, 30.0)
    s.cut(prism_box(-half, half, -p["size"], p["size"]), _HOLDER_FLOOR, height)
    s.cut(prism_circle(0.0, 0.0, min(12.0, p["size"] * 0.15)), 0.0, _HOLDER_FLOOR)
    return s.mesh("coaster_holder")


def _coaster_build(p):
    plan = _planned(p)
    if isinstance(plan, ShapePartError):
        raise plan
    meshes, _ = plan
    lo, hi = meshes[0][1].bounds_mm["min"], meshes[0][1].bounds_mm["max"]
    pose = fp_pose(move=(-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, 0))
    body, *art = [(name, fp_transform(mesh, pose)) for name, mesh in meshes]
    height, n = _coaster_height(p), p["quantity"]
    floor = _HOLDER_FLOOR if p["holder"] else 0.0
    stack = [fp_pose(move=(0, 0, floor + i * height + 0.02 * (i + 1))) for i in range(n)]
    items = [fp_item("Coaster", body[1], count=n, assembled=stack, inlays=art)]
    if p["holder"]:
        items.append(fp_item("Coaster holder", _holder_mesh(p), assembled=np.eye(4), color="#8aa0b8"))
    return items


def _f(kind, key, label, default, **more):
    return {"key": key, "label": label, "type": kind, "default": default, **more}


def _n(key, label, default, lo, hi, step=1.0, unit="mm", **more):
    return _f("number", key, label, default, min=lo, max=hi, step=step, unit=unit, **more)


_PATTERNS = ["honeycomb", "dots", "lines", "grid", "rings"]
_OWN, _PATTERNED, _ANY = {"design": "own"}, {"design": _PATTERNS}, {"design": ["own", *_PATTERNS]}

COASTER_PARTS = [{
    "id": "coaster", "family": KITCHEN_FAMILY, "name": "Coasters",
    "hint": "Round, square or hexagonal, with a rim, your own design and a holder for the stack.",
    "icon": '<circle cx="24" cy="24" r="18"/><circle cx="24" cy="24" r="14"/><path d="M16 20h13v6a6 6 0 0 1-6 6h-1a6 6 0 0 1-6-6zM29 21h3v5h-3"/>',
    "fields": [
        _f("select", "shape", "Shape", "round", options=[["round", "Round"], ["square", "Square coaster"], ["hexagon", "Hexagon"]]),
        _n("size", "Coaster width", 95, 50, 200, hint="For a hexagon, measured across the flats."),
        _n("corner", "Corner radius", 10, 0, 60, show_if={"shape": "square"}),
        _n("thickness", "Thickness", 3.6, 1.6, 12, 0.2),
        _f("toggle", "rim", "Raised rim", True),
        _n("rim_width", "Rim width", 3, 1.2, 15, 0.2, show_if={"rim": True}),
        _n("rim_height", "Rim height", 1.6, 0.4, 6, 0.2, show_if={"rim": True}),
        _f("integer", "quantity", "Number of coasters", 4, min=1, max=12),
        _f("select", "design", "Design", "own", group="Design", options=[
            ["own", "Text and symbol"], ["honeycomb", "Honeycomb"], ["dots", "Dots"], ["lines", "Diagonal lines"],
            ["grid", "Square grid"], ["rings", "Rings"], ["plain", "Plain"]]),
        _f("text", "text", "Text", "", max_length=120, wide=True, group="Design", show_if=_OWN),
        _f("custom", "font", "Font", "Roboto", control="shapeFont", max_bytes=400, group="Design", show_if=_OWN),
        _f("toggle", "bold", "Bold", True, group="Design", show_if=_OWN),
        _f("custom", "art", "Symbol or imported shape", {"source": "symbol", "id": "coffee"}, control="shapeArt",
           max_bytes=2_000_000, group="Design", show_if=_OWN),
        _f("select", "art_position", "Symbol position", "above", group="Design", show_if=_OWN, options=[
            ["left", "Left of the text"], ["right", "Right of the text"], ["above", "Above the text"], ["below", "Below the text"]]),
        _n("art_scale", "Symbol size", 100, 40, 250, 5, "%", group="Design", show_if=_OWN),
        _n("design_scale", "Design size", 85, 20, 100, 5, "%", group="Design", show_if=_OWN),
        _n("pattern_pitch", "Pattern spacing", 9, 4, 40, 0.5, group="Design", show_if=_PATTERNED),
        _n("pattern_line", "Pattern line width", 1.6, 0.8, 10, 0.1, group="Design",
           show_if={"design": ["honeycomb", "lines", "grid", "rings"]}),
        _n("margin", "Margin around the design", 2, 0.8, 20, 0.2, group="Design", show_if=_ANY),
        _f("select", "style", "Design style", "engraved", group="Design", show_if=_ANY, options=[
            ["raised", "Raised"], ["engraved", "Engraved"], ["inlay", "Flush, second color"]]),
        _n("depth", "Design height or depth", 0.8, 0.2, 5, 0.2, group="Design", show_if=_ANY),
        _f("toggle", "second_color", "Print the design in a second filament", True, group="Design",
           show_if={"design": ["own", *_PATTERNS], "style": "raised"}),
        _f("toggle", "holder", "Holder for the stack", True, group="Holder"),
        _n("play", "Room around the coasters", 0.8, 0.3, 4, 0.1, group="Holder", show_if={"holder": True}),
        _n("holder_wall", "Wall thickness", 2.4, 1.2, 8, 0.1, group="Holder", show_if={"holder": True}),
    ],
    "presets": [
        {"name": "Coffee cup", "params": {}},
        {"name": "Honeycomb", "params": {"shape": "hexagon", "design": "honeycomb"}},
        {"name": "Square with your text", "params": {"shape": "square", "text": "Cheers", "style": "inlay",
                                                     "art": {"source": "symbol", "id": "glass-wine"}}},
    ],
    "check": _coaster_check, "build": _coaster_build, "slicer": {"spiral_mode": "0", "wall_loops": "3"},
}]
