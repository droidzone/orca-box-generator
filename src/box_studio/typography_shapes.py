"""Shapes and patterns for the Typography & Graphics studio.

A shape object places one outline (circle, oval, hexagon, ... or outlines
imported from SVG/DXF/symbols) or a pattern of it on any surface. The result
is a list of closed loops in mm, exactly like a text layout, so placement on
flat and curved faces, raised/inlay/engrave and the 3MF/STL export are shared
with text.

Contour format (also for imported outlines): a list of closed loops, each a
list of [x, y] in mm, y up, first point not repeated, filled by the nonzero
rule (outer loops counter-clockwise, holes clockwise), centred on (0, 0).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .typography_geometry import ArtworkError

SHAPES = ("circle", "oval", "hexagon", "square", "rectangle", "triangle", "diamond", "star", "custom")
PATTERNS = ("single", "grid", "staggered")
AREA_SHAPES = ("rect", "ellipse")
MAX_ELEMENTS = 1500
MAX_CONTOUR_POINTS = 20000

# Shapes whose height always equals their width (only "size" applies).
SQUARE_SHAPES = ("circle", "hexagon", "square", "triangle", "star")


def _ccw(loop: np.ndarray) -> np.ndarray:
    x, y = loop[:, 0], loop[:, 1]
    area = 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    return loop if area >= 0 else loop[::-1]


def _ellipse(w, h, segments=None):
    r = max(w, h) / 2
    n = segments or int(min(160, max(24, math.ceil(2 * math.pi * r / 0.35))))
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return np.column_stack((w / 2 * np.cos(t), h / 2 * np.sin(t)))


def _polygon(sides, w, h, start=math.pi / 2):
    t = start + np.arange(sides) * 2 * math.pi / sides
    pts = np.column_stack((np.cos(t), np.sin(t)))
    span = pts.max(axis=0) - pts.min(axis=0)
    pts = (pts - (pts.max(axis=0) + pts.min(axis=0)) / 2) / span * np.array([w, h])
    return pts


def _rounded_rect(w, h, r):
    r = max(0.0, min(r, w / 2 - 1e-3, h / 2 - 1e-3))
    if r < 0.05:
        return np.array([[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]])
    n = int(min(24, max(4, math.ceil(math.pi / 2 * r / 0.3))))
    pts = []
    for cx, cy, a0 in ((w / 2 - r, -h / 2 + r, -math.pi / 2), (w / 2 - r, h / 2 - r, 0.0),
                       (-w / 2 + r, h / 2 - r, math.pi / 2), (-w / 2 + r, -h / 2 + r, math.pi)):
        for t in np.linspace(a0, a0 + math.pi / 2, n + 1):
            pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return np.array(pts)


def _star(points, w, h, inner=0.45):
    k = max(3, int(points))
    t = math.pi / 2 + np.arange(2 * k) * math.pi / k
    rad = np.where(np.arange(2 * k) % 2 == 0, 1.0, inner)
    pts = np.column_stack((rad * np.cos(t), rad * np.sin(t)))
    span = pts.max(axis=0) - pts.min(axis=0)
    return (pts - (pts.max(axis=0) + pts.min(axis=0)) / 2) / span * np.array([w, h])


def normalize_contours(raw: Any) -> list[list[list[float]]]:
    """Clean user/imported contours: finite points, >= 3 per loop, capped."""
    out = []
    total = 0
    if not isinstance(raw, list):
        return out
    for loop in raw[:4000]:
        if not isinstance(loop, (list, tuple)):
            continue
        pts = []
        for p in loop:
            if not isinstance(p, (list, tuple)) or len(p) < 2:
                continue
            try:
                x, y = float(p[0]), float(p[1])
            except (TypeError, ValueError):
                continue
            if math.isfinite(x) and math.isfinite(y):
                pts.append([round(max(-2000.0, min(2000.0, x)), 4), round(max(-2000.0, min(2000.0, y)), 4)])
        if len(pts) >= 3:
            if total + len(pts) > MAX_CONTOUR_POINTS:
                break
            total += len(pts)
            out.append(pts)
    return out


def _custom(contours, w, h, keep_aspect):
    loops = [np.asarray(l, dtype=float) for l in contours if len(l) >= 3]
    if not loops:
        raise ArtworkError("empty", "Nothing to place: the shape has no outline.")
    allp = np.vstack(loops)
    lo, hi = allp.min(axis=0), allp.max(axis=0)
    span = np.maximum(hi - lo, 1e-6)
    sx, sy = w / span[0], h / span[1]
    if keep_aspect:
        sx = sy = min(sx, sy)
    mid = (lo + hi) / 2
    return [(l - mid) * np.array([sx, sy]) for l in loops]


def element_loops(obj: dict[str, Any]) -> list[np.ndarray]:
    """One shape, centred, before pattern placement and rotation."""
    shape = obj["shape"]
    w = obj["size"]
    h = w if shape in SQUARE_SHAPES else obj["shape_height"]
    if shape == "circle":
        loops = [_ellipse(w, w)]
    elif shape == "oval":
        loops = [_ellipse(w, h)]
    elif shape == "hexagon":
        # Pointy top, width across the flats: rows of these nest into a honeycomb.
        loops = [_polygon(6, w, w * 2 / math.sqrt(3))]
    elif shape == "square":
        loops = [_rounded_rect(w, w, obj["corner"])]
    elif shape == "rectangle":
        loops = [_rounded_rect(w, h, obj["corner"])]
    elif shape == "triangle":
        loops = [_polygon(3, w, w * math.sqrt(3) / 2)]
    elif shape == "diamond":
        loops = [np.array([[0, -h / 2], [w / 2, 0], [0, h / 2], [-w / 2, 0]], dtype=float)]
    elif shape == "star":
        loops = [_star(obj["star_points"], w, w)]
    else:
        loops = _custom(obj["contours"], w, h, obj["keep_aspect"])
    a = math.radians(obj["shape_rotation"])
    if a:
        rot = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        loops = [l @ rot for l in loops]
    if shape != "custom":
        loops = [_ccw(np.asarray(l, dtype=float)) for l in loops]
    return loops


def _area_loop(obj):
    w, h = obj["area_width"], obj["area_height"]
    return _ellipse(w, h) if obj["area_shape"] == "ellipse" else _rounded_rect(w, h, 0.0)


def _inside_area(points, obj, margin):
    w, h = obj["area_width"] / 2 - margin, obj["area_height"] / 2 - margin
    if w <= 0 or h <= 0:
        return False
    if obj["area_shape"] == "ellipse":
        return bool((((points[:, 0] / w) ** 2 + (points[:, 1] / h) ** 2) <= 1.0 + 1e-9).all())
    return bool((np.abs(points[:, 0]) <= w + 1e-9).all() and (np.abs(points[:, 1]) <= h + 1e-9).all())


def pattern_pitch(obj, elem_w, elem_h):
    gap = obj["gap"]
    px = elem_w + gap
    if obj["pattern"] == "staggered":
        # Equal gaps for circles and pointy-top hexagons (hexagonal packing).
        py = px * math.sqrt(3) / 2 if obj["shape"] in ("circle", "hexagon") else (elem_h + gap) * math.sqrt(3) / 2
        py = max(py, elem_h * 0.5 + gap)
    else:
        py = elem_h + gap
    return px, py


def pattern_centres(obj, elem_w, elem_h, phase=(0.0, 0.0)):
    """Grid points over the area; ``phase`` shifts the grid (fractions of a pitch)."""
    px, py = pattern_pitch(obj, elem_w, elem_h)
    nx = int(obj["area_width"] / max(px, 1e-3)) + 2
    ny = int(obj["area_height"] / max(py, 1e-3)) + 2
    if (2 * nx + 1) * (2 * ny + 1) > 40 * MAX_ELEMENTS:
        raise ArtworkError("too_many", "The pattern would need more than {max} shapes. Make the shapes bigger or the area smaller.",
                           max=MAX_ELEMENTS)
    out = []
    for j in range(-ny, ny + 1):
        shift = px / 2 if obj["pattern"] == "staggered" and j % 2 else 0.0
        for i in range(-nx, nx + 1):
            out.append(((i + phase[0]) * px + shift, (j + phase[1]) * py))
    return out


def _fill(obj, elem, ew, eh, margin):
    """Elements inside the area, trying the grid phases that keep it centred."""
    phases = [(0.0, 0.0), (0.5, 0.0), (0.0, 0.5), (0.5, 0.5)]
    if obj["pattern"] == "staggered":
        phases = [(0.0, 0.0), (0.25, 0.0), (0.0, 0.5), (0.25, 0.5)]
    best = []
    for phase in phases:
        found = []
        for cx, cy in pattern_centres(obj, ew, eh, phase):
            moved = [l + (cx, cy) for l in elem]
            if _inside_area(np.vstack(moved), obj, margin):
                found.append(moved)
                if len(found) > MAX_ELEMENTS:
                    raise ArtworkError("too_many", "The pattern would need more than {max} shapes. Make the shapes bigger or the area smaller.",
                                       max=MAX_ELEMENTS)
        if len(found) > len(best):
            best = found
    return best


def layout_shape(obj: dict[str, Any]):
    """Loops (mm, centred, rotated) and the box, like layout_text."""
    elem = element_loops(obj)
    allp = np.vstack(elem)
    ew, eh = (allp.max(axis=0) - allp.min(axis=0))
    if obj["pattern"] == "single":
        loops = list(elem)
    else:
        margin = obj["gap"] if obj["invert"] else 0.0
        loops = [l for moved in _fill(obj, elem, float(ew), float(eh), margin) for l in moved]
        if not loops:
            raise ArtworkError("pattern_empty", "No shape fits in the pattern area. Make the area bigger or the shapes smaller.")
        if obj["invert"]:
            # A plate with the shapes as holes (a lattice / mesh).
            loops = [_ccw(_area_loop(obj))] + [l[::-1] for l in loops]
    theta = math.radians(obj["rotation"])
    if theta:
        rot = np.array([[math.cos(theta), math.sin(theta)], [-math.sin(theta), math.cos(theta)]])
        loops = [l @ rot for l in loops]
    allp = np.vstack(loops)
    lo, hi = allp.min(axis=0), allp.max(axis=0)
    return loops, (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1]))

