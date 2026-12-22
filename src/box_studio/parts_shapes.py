"""Keychains and flat 3D parts made from text, symbols and imported artwork.

Everything is planned on one fine mask and then lifted into a stepped solid.
Each step is a sub-area of the one below it, and every outline is traced once
and shared by the faces above and below, so the result is one closed shell
without a Boolean engine. Second-colour artwork becomes its own closed volume.
"""

from __future__ import annotations

import json
import math
import threading
from dataclasses import dataclass, field
from functools import partial
from typing import Any

import numpy as np

from .mesh_generator import topology_report
from .parts_core import fp_item, fp_mesh, fp_msg, fp_pose, fp_transform
from .shape_import import MaskGrid, ShapeImportError, circle_loop, import_shape, offset_mask, orient_contours
from .symbols import symbol_catalog, symbol_contours, symbol_ids
from .typography import DEFAULT_TEXT_OBJECT, layout_text
from .typography_geometry import (ArtworkError, _dilate, _erode, _point_in_loop, signed_area, simplify_closed,
                                  trace_mask, triangulate)

SHAPE_LINE_MM = 0.42
_FACE_TOL_PX = 0.8


class ShapePartError(ValueError):
    """A design problem the user can fix; ``template`` is translatable."""

    def __init__(self, message: str, **values):
        super().__init__(message.format(**values) if values else message)
        self.template = message
        self.values = values


@dataclass
class ShapeMesh:
    name: str
    vertices: np.ndarray
    faces: np.ndarray
    second_color: bool = False


@dataclass
class ShapePart:
    meshes: list[ShapeMesh]
    warnings: list[tuple[str, dict]] = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# masks to solids


def _clean(mask):
    """Drop features and gaps thinner than about three pixels."""
    padded = np.pad(mask, 4)
    padded = _erode(_dilate(padded, 1), 1)
    padded = _dilate(_erode(padded, 1), 1)
    out = padded[4:-4, 4:-4]
    for _ in range(6):  # pixels that touch only at a corner would pinch the wall
        a, b, c, d = out[:-1, :-1], out[:-1, 1:], out[1:, :-1], out[1:, 1:]
        pinch = (a & d & ~b & ~c) | (b & c & ~a & ~d)
        if not pinch.any():
            break
        out = out.copy()
        rows, cols = np.nonzero(pinch)
        for dr in (0, 1):
            for dc in (0, 1):
                out[rows + dr, cols + dc] = True
    return out


def _raw_key(raw):
    k = int(np.lexsort((raw[:, 1], raw[:, 0]))[0])
    return len(raw), round(float(raw[k, 0]), 6), round(float(raw[k, 1]), 6), round(signed_area(raw), 6)


def terrace_solid(grid: MaskGrid, levels, bottom=0.0):
    """Closed mesh of stacked areas: ``levels`` is [(mask, top z)], z rising.

    Every mask must lie inside the previous one, and two outlines must either
    be the same pixels or stay clear of each other.
    """
    outlines: dict[tuple, dict] = {}
    for index, (mask, _top) in enumerate(levels):
        for raw in trace_mask(mask, grid.x0, grid.y0, grid.h):
            if abs(signed_area(raw)) < 12 * grid.h * grid.h:
                continue
            entry = outlines.setdefault(_raw_key(raw), {"raw": raw, "levels": []})
            entry["levels"].append(index)
    if not outlines:
        raise ShapePartError("There is nothing to print with these settings.")
    points, count = [], 0
    for entry in outlines.values():
        loop = simplify_closed(entry["raw"], _FACE_TOL_PX * grid.h)
        entry["loop"] = loop
        entry["start"] = count
        entry["area"] = signed_area(loop)
        count += len(loop)
        points.append(loop)
    P = np.concatenate(points)
    heights = [float(bottom)] + [float(top) for _mask, top in levels]
    vertices: list[np.ndarray] = []
    index_of: dict[tuple[int, int], int] = {}  # (outline start, z index) -> first vertex
    total = 0
    faces = []

    def ring(entry, z):
        nonlocal total
        key = (entry["start"], z)
        if key not in index_of:
            index_of[key] = total
            n = len(entry["loop"])
            vertices.append(np.column_stack((entry["loop"], np.full(n, heights[z]))))
            total += n
        return index_of[key]

    for entry in outlines.values():
        lo, hi = min(entry["levels"]), max(entry["levels"]) + 1
        a, b, n = ring(entry, lo), ring(entry, hi), len(entry["loop"])
        k = np.arange(n)
        j = (k + 1) % n
        faces.append(np.column_stack((a + k, a + j, b + j)))
        faces.append(np.column_stack((a + k, b + j, b + k)))

    def cap(z, members, up):
        """Horizontal face at height index z bounded by (outline, sign) pairs."""
        outer = [(e, s) for e, s in members if e["area"] * s > 0]
        inner = [(e, s) for e, s in members if e["area"] * s < 0]
        remap = np.zeros(len(P), dtype=np.int64)
        for e, _s in members:
            n = len(e["loop"])
            remap[e["start"]:e["start"] + n] = ring(e, z) + np.arange(n)

        def ids(e, s):
            out = list(range(e["start"], e["start"] + len(e["loop"])))
            return out if s > 0 else out[::-1]

        holes: dict[int, list] = {i: [] for i in range(len(outer))}
        for e, s in inner:
            best = None
            for i, (o, _os) in enumerate(outer):
                if abs(o["area"]) <= abs(e["area"]) or (best is not None and abs(o["area"]) >= best[0]):
                    continue
                if _point_in_loop(e["loop"][:1], o["loop"])[0]:
                    best = (abs(o["area"]), i)
            if best is None:
                raise ShapePartError("The outline is too intricate to build. Simplify it or make it larger.")
            holes[best[1]].append(ids(e, s))
        for i, (o, s) in enumerate(outer):
            tris = np.asarray(triangulate(P, ids(o, s), holes[i]), dtype=np.int64).reshape(-1, 3)
            tris = remap[tris]
            faces.append(tris if up else tris[:, ::-1])

    try:
        for z in range(len(heights)):
            # Area on level z-1 but not on level z faces up at heights[z].
            members = []
            for e in outlines.values():
                below, above = (z - 1) in e["levels"], z in e["levels"]
                if below and not above:
                    members.append((e, 1))
                elif above and not below:
                    members.append((e, -1))
            if z == 0:
                cap(0, [(e, 1) for e, _s in members], up=False)
            elif members:
                cap(z, members, up=True)
    except ArtworkError:
        raise ShapePartError("The outline is too intricate to build. Simplify it or make it larger.") from None
    return np.concatenate(vertices), np.concatenate(faces).astype(np.int64)


def _outer_loops(grid, mask):
    return [l for l in grid.loops(mask, 0.5) if signed_area(l) > 0]


def _fill_holes(grid, mask):
    loops = _outer_loops(grid, mask)
    return grid.paint(mask.copy(), loops) if loops else mask


def _around(grid, art, margin):
    """One plate around the artwork, closing gaps until it is a single piece."""
    body = art
    for bridge in (0.0, 1.0, 2.0, 4.0, 8.0):
        body = _fill_holes(grid, offset_mask(grid, art, margin + bridge))
        if bridge:
            body = _fill_holes(grid, offset_mask(grid, body, -bridge))
        if len(_outer_loops(grid, body)) == 1:
            break
    return _clean(body)


def _disc(grid, mask, centre, radius, value=True):
    return grid.paint(mask, [circle_loop(centre[0], centre[1], radius)], value=value)


def _grid_for(lo, hi):
    span = float(max(hi[0] - lo[0], hi[1] - lo[1]))
    return MaskGrid(lo, hi, min(0.12, max(0.02, span / 1900.0)))


# ---------------------------------------------------------------------------
# artwork


def _box(loops):
    lo = np.min([l.min(axis=0) for l in loops], axis=0)
    hi = np.max([l.max(axis=0) for l in loops], axis=0)
    return lo, hi


def _centred(loops):
    lo, hi = _box(loops)
    return [l - (lo + hi) / 2 for l in loops]


def _fit(loops, width, height):
    lo, hi = _box(loops)
    span = np.maximum(hi - lo, 1e-9)
    return [l * min(width / span[0], height / span[1]) for l in _centred(loops)]


_ART_CACHE: dict[str, list] = {}


def art_loops(value: Any) -> list[np.ndarray]:
    """Loops of a symbol or an imported outline; empty when none is chosen."""
    if not isinstance(value, dict):
        return []
    if value.get("source") == "symbol":
        symbol = value.get("id")
        if symbol not in symbol_ids():
            return []
        key = "s:" + symbol
        contours = None
    elif value.get("source") == "file":
        contours = value.get("contours")
        if not isinstance(contours, list) or not contours:
            return []
        key = "f:" + json.dumps(contours)
    else:
        return []
    if key not in _ART_CACHE:
        if contours is None:
            loops = [np.array(l) for l in symbol_contours(symbol, 20.0)]
        else:
            try:
                raw = [np.array(l, dtype=float) for l in contours[:4000]]
                ok = (all(l.ndim == 2 and l.shape[1] == 2 and np.isfinite(l).all() for l in raw)
                      and sum(map(len, raw)) <= 40000)
            except (TypeError, ValueError):
                ok = False
            if not ok:
                raise ShapePartError("The imported shape is damaged. Import the file again.")
            loops = orient_contours(raw)
            if not loops:
                raise ShapePartError("The imported shape is damaged. Import the file again.")
        while len(_ART_CACHE) > 12:
            _ART_CACHE.pop(next(iter(_ART_CACHE)))
        _ART_CACHE[key] = _centred(loops)
    return _ART_CACHE[key]


def text_loops(p, warnings) -> list[np.ndarray]:
    """The text at 10 mm capital height, centred."""
    text = str(p.get("text") or "").replace("\\n", "\n").strip()
    if not text:
        return []
    obj = dict(DEFAULT_TEXT_OBJECT)
    obj.update(text="\n".join(text.split("\n")[:6])[:120], font_family=str(p.get("font") or "Roboto"),
               bold=bool(p.get("bold", True)), italic=False, size=10.0, size_unit="mm",
               tracking=float(p.get("letter_spacing", 0.0)), align="center")
    try:
        layout = layout_text(obj, tolerance_mm=0.02)
    except ArtworkError as exc:
        raise ShapePartError(exc.template, **exc.values) from None
    if layout.missing:
        warnings.append(("The font has no glyph for: {chars}", {"chars": " ".join(layout.missing[:12])}))
    return _centred(layout.loops) if layout.loops else []


def design_loops(p, warnings, with_art=True):
    """Text and artwork arranged together, centred, in arbitrary scale."""
    text = text_loops(p, warnings)
    art = art_loops(p.get("art")) if with_art else []
    if not art or not text:
        return text or art
    side = p.get("art_position", "left")
    tlo, thi = _box(text)
    tw, th = thi - tlo
    scale = float(p.get("art_scale", 100.0)) / 100.0
    if side in ("left", "right"):
        art = _fit(art, 1e9, max(th, 10.0) * 1.25 * scale)
        aw = _box(art)[1][0] * 2
        shift = (tw + aw) / 2 + 3.0
        art = [l + ((-shift if side == "left" else shift), 0) for l in art]
    else:
        art = _fit(art, max(tw, 14.0), 16.0 * scale)
        ah = _box(art)[1][1] * 2
        shift = (th + ah) / 2 + 2.5
        art = [l + (0, (shift if side == "above" else -shift)) for l in art]
    return _centred(text + art)


def base_outline(kind, w, h, radius):
    """Closed loops of a ready-made keychain body, centred, w x h."""
    if kind in ("heart", "star", "shield"):
        loops = [np.array(l) for l in symbol_contours(kind, 100.0)]
        lo, hi = _box(loops)
        return [(l - (lo + hi) / 2) * (np.array([w, h]) / (hi - lo)) for l in loops]
    if kind == "circle":
        return [circle_loop(0, 0, 0.5, 180) * (w, h)]
    if kind == "hexagon":
        t = np.arange(6) * math.pi / 3
        pts = np.column_stack((np.cos(t), np.sin(t)))
        return [pts / np.ptp(pts, axis=0) * (w, h)]
    if kind == "bone":
        r = min(h / 3.4, w / 5)
        ends = [circle_loop(sx * (w / 2 - r), sy * (h / 2 - r), r, 90) for sx in (-1, 1) for sy in (-1, 1)]
        bx, by = w / 2 - r, h / 2 - r * 0.9
        return ends + [np.array([(-bx, -by), (bx, -by), (bx, by), (-bx, by)])]
    r = min(max(radius, 0.0), w / 2, h / 2)
    if r < 0.05:
        return [np.array([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)])]
    arcs = []
    for cx, cy, start in ((w / 2 - r, h / 2 - r, 0), (r - w / 2, h / 2 - r, 1),
                          (r - w / 2, r - h / 2, 2), (w / 2 - r, r - h / 2, 3)):
        t = (start + np.linspace(0, 1, 25)) * math.pi / 2
        arcs.append(np.column_stack((cx + r * np.cos(t), cy + r * np.sin(t))))
    return [np.concatenate(arcs)]


# ---------------------------------------------------------------------------
# planning


_SIDES = {"left": (-1.0, 0.0), "right": (1.0, 0.0), "top": (0.0, 1.0), "top_left": (-1.0, 1.0), "top_right": (1.0, 1.0)}


def _edge_along(grid, mask, direction):
    """Where the ray from the middle of the mask leaves it for the last time."""
    rows, cols = np.nonzero(mask)
    centre = np.array([grid.x0 + (cols.min() + cols.max() + 1) / 2 * grid.h,
                       grid.y0 + (rows.min() + rows.max() + 1) / 2 * grid.h])
    u = np.array(direction) / math.hypot(*direction)
    if direction[0] and direction[1]:  # aim at the corner of the bounding box
        half = np.array([np.ptp(cols) + 1, np.ptp(rows) + 1]) * grid.h / 2
        u = u * half
        u = u / math.hypot(*u)
    t = np.arange(0, math.hypot(*mask.shape) * grid.h, grid.h)
    c = ((centre[0] + u[0] * t - grid.x0) / grid.h).astype(int)
    r = ((centre[1] + u[1] * t - grid.y0) / grid.h).astype(int)
    ok = (c >= 0) & (r >= 0) & (c < grid.width) & (r < grid.height)
    hit = np.nonzero(mask[r[ok], c[ok]])[0]
    if len(hit):
        return centre + u * t[hit[-1]], u
    k = int(np.argmax(cols * u[0] + rows * u[1]))
    return np.array([grid.x0 + (cols[k] + 0.5) * grid.h, grid.y0 + (rows[k] + 0.5) * grid.h]), u


def _ring_tab(grid, base, design, p, inside):
    """(base with a tab, hole centre): the ring hole clear of the design."""
    r, wall = p["hole_diameter"] / 2, p["hole_wall"]
    outer = r + wall
    edge, u = _edge_along(grid, base, _SIDES.get(p["hole_side"], _SIDES["left"]))
    centre = edge - u * outer
    if not inside:
        reach = -outer
        while reach < r + 0.2 * wall:
            centre = edge + u * reach
            (r0, r1, c0, c1), disc = grid.fill([circle_loop(*centre, r + max(0.8, 0.5 * wall))])
            if design is None or not (design[r0:r1, c0:c1] & disc).any():
                break
            reach += 0.2
        else:
            centre = edge + u * (r + 0.2 * wall)
    out = _disc(grid, base.copy(), centre, outer)
    # A straight neck back into the body avoids a weak pinched joint.
    side = np.array([-u[1], u[0]]) * outer
    back = centre - u * outer * 1.6
    neck = np.array([centre - side, centre + side, back + side, back - side])
    neck = neck if signed_area(neck) > 0 else neck[::-1]
    if not inside:
        near = offset_mask(grid, base, wall)
        (r0, r1, c0, c1), part = grid.fill([neck])
        out[r0:r1, c0:c1] |= part & near[r0:r1, c0:c1]
    return out, centre


def _place_in(grid, allowed, loops, centre):
    """Scale and position that make ``loops`` as large as fits in the mask."""
    pts = []
    lo, hi = _box(loops)
    step = float(max(hi - lo)) / 120
    for l in loops:
        d = np.roll(l, -1, axis=0) - l
        n = np.maximum(1, np.ceil(np.hypot(d[:, 0], d[:, 1]) / step)).astype(int)
        k = np.repeat(np.arange(len(l)), n)
        t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / n[k]
        pts.append(l[k] + d[k] * t[:, None])
    pts = np.concatenate(pts)
    rows, cols = np.nonzero(allowed)
    if not len(rows):
        return 0.0, centre
    alo = np.array([cols.min(), rows.min()]) * grid.h + (grid.x0, grid.y0)
    ahi = np.array([cols.max() + 1, rows.max() + 1]) * grid.h + (grid.x0, grid.y0)
    top = float(np.min((ahi - alo) / np.maximum(hi - lo, 1e-9)))

    def fits(c, s):
        q = pts * s + c
        i = ((q[:, 0] - grid.x0) / grid.h).astype(int)
        j = ((q[:, 1] - grid.y0) / grid.h).astype(int)
        if i.min() < 0 or j.min() < 0 or i.max() >= grid.width or j.max() >= grid.height:
            return False
        return bool(allowed[j, i].all())

    def largest(c, floor=0.0):
        if floor and not fits(c, floor):
            return 0.0
        a, b = floor, top
        for _ in range(11):
            m = (a + b) / 2
            a, b = (m, b) if fits(c, m) else (a, m)
        return a

    middle = (alo + ahi) / 2
    best = (0.0, middle)
    for c in (middle, np.array(centre), np.array([middle[0], centre[1]]), np.array([centre[0], middle[1]])):
        s = largest(c)
        if s > best[0] * 1.01:
            best = (s, c)
    for fx in np.linspace(0.15, 0.85, 9):
        for fy in np.linspace(0.15, 0.85, 9):
            c = alo + (ahi - alo) * (fx, fy)
            s = largest(c, best[0] * 1.25)  # leave the middle only for a large gain
            if s > best[0]:
                best = (s, c)
    # The search lands anywhere in the free room: prefer centred when that fits too.
    s, c = best[0] * 0.995, best[1]
    for snapped in (middle, np.array([c[0], middle[1]]), np.array([middle[0], c[1]])):
        if s > 0 and fits(snapped, s):
            return s, snapped
    return best


def _thin_warning(grid, mask, warnings):
    steps = max(1, int(round(SHAPE_LINE_MM / 2 / grid.h)))
    opened = _dilate(_erode(mask, steps), steps)
    if float((mask & ~opened).sum()) > 0.04 * float(mask.sum()):
        warnings.append(("Some details are thinner than one {width} mm line and may not print. "
                         "Make the design larger or bolder.", {"width": SHAPE_LINE_MM}))


def _size_report(grid, mask, height):
    rows, cols = np.nonzero(mask)
    return {"width_mm": round(float(np.ptp(cols) + 1) * grid.h, 1),
            "depth_mm": round(float(np.ptp(rows) + 1) * grid.h, 1),
            "height_mm": round(height, 2)}


def _solid(name, grid, levels, bottom=0.0, second_color=False):
    v, f = terrace_solid(grid, levels, bottom)
    return ShapeMesh(name, v, f, second_color)


def _lift(grid, body, art, rim, p, warnings, names=("Body", "Design")):
    """Meshes for a body with raised, engraved or inlaid artwork and a rim."""
    t, d, style = p["thickness"], p["depth"], p["style"]
    second = bool(p["second_color"]) and style != "engraved"
    none = grid.empty()
    art = none if art is None else art
    rim = none if rim is None else rim
    top = t
    if style in ("engraved", "inlay") and art.any():
        floor = min(d, t - 0.6)
        if floor < d - 1e-6:
            warnings.append(("The engraving was limited to {depth} mm so the back stays closed.",
                             {"depth": round(floor, 2)}))
        levels = [(body, t - floor), (body & ~art, t)]
        if rim.any():
            levels.append((rim, t + d))
            top = t + d
        meshes = [_solid(names[0], grid, levels)]
        if style == "inlay":
            meshes.append(_solid(names[1], grid, [(art, t)], t - floor, True))
        return meshes, top
    raised = art | rim
    if not raised.any():
        return [_solid(names[0], grid, [(body, t)])], t
    if second:
        return [_solid(names[0], grid, [(body, t)]), _solid(names[1], grid, [(raised, t + d)], t, True)], t + d
    return [_solid(names[0], grid, [(body, t), (raised, t + d)])], t + d


# ---------------------------------------------------------------------------
# keychain


def build_keychain(p: dict[str, Any]) -> ShapePart:
    warnings: list[tuple[str, dict]] = []
    w, h, base_kind = p["width"], p["height"], p["base"]
    own_shape = base_kind == "art"
    design = design_loops(p, warnings, with_art=not own_shape)
    hole = bool(p["hole"])
    tab = p["hole_diameter"] + 2 * p["hole_wall"] if hole else 0.0
    rim_width = p["rim_width"] if p["rim"] else 0.0
    pad = p["margin"]
    if base_kind == "contour":
        if not design:
            raise ShapePartError("Add some text, a symbol or an imported shape first.")
        placed = _fit(design, max(2.0, w - 2 * (pad + rim_width)), max(2.0, h - 2 * (pad + rim_width)))
        lo, hi = _box(placed)
        reach = pad + rim_width + tab + 10.0
        grid = _grid_for(lo - reach, hi + reach)
        art = _clean(grid.paint(grid.empty(), placed))
        body = _around(grid, art, pad + rim_width)
        solid = body
        centre = None
        if hole:
            body, centre = _ring_tab(grid, body, art, p, inside=False)
    else:
        if own_shape:
            loops = art_loops(p.get("art"))
            if not loops:
                raise ShapePartError("Choose a symbol or import a file for the keychain shape.")
            loops = _fit(loops, w, h)
        else:
            loops = base_outline(base_kind, w, h, p["corner_radius"])
        lo, hi = _box(loops)
        grid = _grid_for(lo - tab - 2, hi + tab + 2)
        solid = grid.paint(grid.empty(), loops)
        if own_shape and p["fill_holes"]:
            solid = _fill_holes(grid, solid)
        solid = _clean(solid)
        body, centre = solid, None
        if hole:
            body, centre = _ring_tab(grid, solid, None, p, inside=not own_shape)
        art = None
        if design:
            allowed = offset_mask(grid, solid, -(pad + rim_width))
            if centre is not None:
                _disc(grid, allowed, centre, tab / 2 + max(0.6, rim_width), value=False)
            scale, middle = _place_in(grid, allowed, design, (0.0, 0.0))
            scale *= min(100.0, max(20.0, p["design_scale"])) / 100.0
            if scale <= 0:
                raise ShapePartError("There is no room for the design. Make the keychain larger or the margin smaller.")
            art = _clean(grid.paint(grid.empty(), [l * scale + middle for l in design]))
    if hole:
        body = _clean(body)
        _disc(grid, body, centre, p["hole_diameter"] / 2, value=False)
    if len(_outer_loops(grid, body)) != 1:
        raise ShapePartError("The keychain falls apart into separate pieces. Use a bolder shape or a wider margin.")
    rim = None
    if rim_width:
        inner = _clean(offset_mask(grid, body, -rim_width)) & _inset(body)
        rim = body & ~inner
    if art is not None:
        art = _clean(art & _inset(body if rim is None else inner))
        if not art.any():
            raise ShapePartError("There is no room for the design. Make the keychain larger or the margin smaller.")
        _thin_warning(grid, art, warnings)
    if p["thickness"] < 1.6:
        warnings.append(("A keychain thinner than 1.6 mm breaks easily.", {}))
    meshes, top = _lift(grid, body, art, rim, p, warnings, ("Keychain", "Keychain design"))
    return ShapePart(meshes, warnings, _size_report(grid, body, top))


def _inset(mask, pixels=4):
    """The mask pulled in a few pixels, so another outline never touches it."""
    return _erode(np.pad(mask, 1), pixels)[1:-1, 1:-1]


def clean_inset(grid, mask, distance=0.0):
    """The mask pulled in by ``distance``, never touching the outline it came from."""
    return _clean(offset_mask(grid, mask, -distance)) & _inset(mask)


def paint_design(grid, allowed, loops, percent, warnings):
    """Artwork as large as fits in the allowed area, times ``percent``, as a mask."""
    scale, middle = _place_in(grid, allowed, loops, (0.0, 0.0))
    scale *= percent / 100.0
    art = grid.empty()
    if scale > 0:
        art = _clean(grid.paint(art, [l * scale + middle for l in loops])) & allowed
    if not art.any():
        raise ShapePartError("There is no room for the design. Make the part larger or the margin smaller.")
    _thin_warning(grid, art, warnings)
    return art


# ---------------------------------------------------------------------------
# shape parts


def _shape_mask(p, reach, mirror=False):
    loops = art_loops(p.get("art"))
    if not loops:
        raise ShapePartError("Choose a symbol or import a file first.")
    loops = _fit(loops, p["size"], p["size"])
    if mirror:
        loops = [(l * (-1.0, 1.0))[::-1] for l in loops]
    lo, hi = _box(loops)
    grid = _grid_for(lo - reach, hi + reach)
    return grid, _clean(grid.paint(grid.empty(), loops)), lo, hi


def _pieces_warning(grid, mask, warnings):
    n = len(_outer_loops(grid, mask))
    if n > 1:
        warnings.append(("This shape is made of {count} separate pieces. Add a backing plate to hold them together.",
                         {"count": n}))


def _backing(grid, art, lo, hi, kind, margin):
    if kind == "rectangle":
        size = hi - lo + 2 * margin
        return grid.paint(grid.empty(), [l + (lo + hi) / 2 for l in base_outline("tag", *size, min(3.0, margin + 1))])
    if kind == "circle":
        pts = np.concatenate(_outer_loops(grid, art))
        middle = (lo + hi) / 2
        radius = float(np.hypot(*(pts - middle).T).max()) + margin
        return _disc(grid, grid.empty(), middle, radius)
    return _around(grid, art, margin)


def build_shape(p: dict[str, Any]) -> ShapePart:
    """A symbol or imported drawing as a solid, alone or on a backing plate."""
    warnings: list[tuple[str, dict]] = []
    plate = p["plate"]
    tab = p["hole_diameter"] + 2 * p["hole_wall"] if p["hole"] else 0.0
    grow = p["grow"]
    reach = max(grow, 0.0) + p["margin"] + tab + (10 if plate == "contour" else 3) + (0.22 * p["size"] if plate == "circle" else 0.0)
    grid, art, lo, hi = _shape_mask(p, reach, p["mirror"])
    if abs(grow) > 0.01:
        art = _clean(offset_mask(grid, art, grow))
        lo, hi = lo - grow, hi + grow
    if p["fill_holes"]:
        art = _fill_holes(grid, art)
    if not art.any():
        raise ShapePartError("There is nothing to print with these settings.")
    _thin_warning(grid, art, warnings)
    if plate == "none":
        body = art
        if p["hole"]:
            body, centre = _ring_tab(grid, art, None, p, inside=False)
            body = _clean(body)
            _disc(grid, body, centre, p["hole_diameter"] / 2, value=False)
        _pieces_warning(grid, body, warnings)
        meshes, top = [_solid("Shape", grid, [(body, p["thickness"])])], p["thickness"]
    else:
        body = _backing(grid, art, lo, hi, plate, p["margin"])
        if p["hole"]:
            body, centre = _ring_tab(grid, body, art, p, inside=False)
            body = _clean(body)
            _disc(grid, body, centre, p["hole_diameter"] / 2, value=False)
        _pieces_warning(grid, body, warnings)
        art = _clean(art & _inset(body))
        q = {"thickness": p["plate_thickness"], "depth": p["thickness"], "style": p["style"],
             "second_color": p["second_color"]}
        meshes, top = _lift(grid, body, art, None, q, warnings, ("Plate", "Shape"))
    return ShapePart(meshes, warnings, _size_report(grid, body, top))


def build_cutter(p: dict[str, Any]) -> ShapePart:
    """Cookie or clay cutter around the outside of a shape, blade up."""
    warnings: list[tuple[str, dict]] = []
    flange = max(p["flange_width"], p["blade"])
    grid, art, _lo, _hi = _shape_mask(p, flange + 3)
    inside = _fill_holes(grid, art)
    if p["round_corners"] > 0:
        r = p["round_corners"]
        inside = offset_mask(grid, offset_mask(grid, inside, r), -2 * r)
        inside = offset_mask(grid, inside, r)
    inside = _fill_holes(grid, _clean(inside))
    if not inside.any():
        raise ShapePartError("There is nothing to print with these settings.")
    base = _clean(_fill_holes(grid, offset_mask(grid, inside, flange)))
    blade = _clean(_fill_holes(grid, offset_mask(grid, inside, p["blade"])))
    if len(_outer_loops(grid, inside)) > 1:
        warnings.append(("This shape is made of {count} separate pieces, so it cuts {count} separate cookies.",
                         {"count": len(_outer_loops(grid, inside))}))
    base = base & ~inside
    blade = blade & ~inside
    if flange - p["blade"] < 5 * grid.h:
        levels = [(blade, p["height"])]
        base = blade
    else:
        levels = [(base, p["flange_height"]), (blade & (_inset(base | inside) & ~inside), p["height"])]
    if p["blade"] < 0.8:
        warnings.append(("A blade under 0.8 mm is only one or two lines wide and may tear.", {}))
    return ShapePart([_solid("Cutter", grid, levels)], warnings, _size_report(grid, base, p["height"]))


def build_stamp(p: dict[str, Any]) -> ShapePart:
    """Mirrored raised artwork on a block, so the print reads the right way."""
    warnings: list[tuple[str, dict]] = []
    reach = p["margin"] + (10 if p["plate"] == "contour" else 3) + (0.22 * p["size"] if p["plate"] == "circle" else 0.0)
    grid, art, lo, hi = _shape_mask(p, reach, mirror=True)
    body = _backing(grid, art, lo, hi, p["plate"], p["margin"])
    art = _clean(art & _inset(body))
    raised = body & ~art if p["invert"] else art
    levels = [(body, p["block"]), (raised, p["block"] + p["relief"])]
    _thin_warning(grid, levels[1][0], warnings)
    _pieces_warning(grid, body, warnings)
    top = p["block"] + p["relief"]
    return ShapePart([_solid("Stamp", grid, levels)], warnings, _size_report(grid, body, top))


# ---------------------------------------------------------------------------
# messages of the artwork control (shapes_ui)

SHAPE_MESSAGES = ("shape_symbols", "shape_outline", "shape_import")


def shape_message(msg: dict[str, Any]) -> dict[str, Any]:
    """The reply to one ``shape_*`` message; never raises for bad files."""
    action = msg.get("type")
    if action == "shape_symbols":
        return {"type": "shape_symbols_result", "categories": symbol_catalog()}
    reply = {"type": "shape_outline_result" if action == "shape_outline" else "shape_import_result",
             "request_id": msg.get("request_id"), "ok": True}
    try:
        if action == "shape_outline":
            reply["contours"] = symbol_contours(str(msg.get("id")), 20.0)
        else:
            reply.update(import_shape(msg))
    except KeyError:
        reply.update(ok=False, message="This symbol is not available.")
    except ShapeImportError as exc:
        reply.update(ok=False, message=str(exc))
    except (ArithmeticError, IndexError, MemoryError, RecursionError, ValueError):
        reply.update(ok=False, message="This file could not be read.")
    return reply


# ---------------------------------------------------------------------------
# part definitions


def _field(kind, key, label, default, show_if=None, **more):
    out = {"key": key, "label": label, "type": kind, "default": default, **more}
    if show_if:
        out["show_if"] = show_if
    return out


def _number(key, label, default, lo, hi, step=0.5, unit="mm", show_if=None):
    return _field("number", key, label, default, show_if, min=lo, max=hi, step=step, unit=unit)


def _choice(key, label, default, options, show_if=None):
    return _field("select", key, label, default, show_if, options=[list(o) for o in options])


def _switch(key, label, default, show_if=None):
    return _field("toggle", key, label, default, show_if)


def _grouped(group, *fields):
    return [{**f, "group": group} for f in fields]


_RING_FIELDS = [
    _switch("hole", "Ring hole", True),
    _choice("hole_side", "Hole position", "left", [("left", "Left"), ("right", "Right"), ("top", "Top"),
                                                     ("top_left", "Top left"), ("top_right", "Top right")],
            {"hole": [True]}),
    _number("hole_diameter", "Hole diameter", 4.0, 2.0, 15.0, 0.5, show_if={"hole": [True]}),
    _number("hole_wall", "Material around the hole", 2.5, 1.2, 8.0, 0.1, show_if={"hole": [True]}),
]
_STYLE_OPTIONS = [("raised", "Raised"), ("engraved", "Engraved"), ("inlay", "Flush, second color")]
_PLATE_OPTIONS = [("contour", "Follows the shape"), ("rectangle", "Rectangle"), ("circle", "Circle")]
_ART_DEFAULT = {"source": "symbol", "id": "heart"}


def _art(label, default):
    # An imported outline travels inside the design, so saved designs keep working without the file.
    return _field("custom", "art", label, default, control="shapeArt", max_bytes=2_000_000)


# Results of the last few designs: the screen checks, previews and exports the same one.
_BUILT: dict[str, Any] = {}
_BUILT_LOCK = threading.Lock()


def _built(part_id, builder, p):
    key = part_id + json.dumps(p, sort_keys=True)
    with _BUILT_LOCK:
        if key in _BUILT:
            return _BUILT[key]
    try:
        result = builder(p)
    except ShapePartError as exc:
        result = exc
    with _BUILT_LOCK:
        while len(_BUILT) >= 6:
            _BUILT.pop(next(iter(_BUILT)))
        _BUILT[key] = result
    return result


def _check(part_id, builder, p):
    part = _built(part_id, builder, p)
    if isinstance(part, ShapePartError):
        return {"errors": [fp_msg(part.template, **part.values)]}
    size = part.report
    return {"warnings": [fp_msg(text, **values) for text, values in part.warnings],
            "facts": [("Overall size", "{width_mm:g} × {depth_mm:g} × {height_mm:g} mm".format(**size))]}


def _items(part_id, name, builder, p):
    """The part as one printable object; second-colour artwork is a volume of it."""
    part = _built(part_id, builder, p)
    if isinstance(part, ShapePartError):
        raise part
    body = fp_mesh(part.meshes[0].vertices, part.meshes[0].faces)
    lo, hi = body.bounds_mm["min"], body.bounds_mm["max"]
    pose = fp_pose(move=(-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
    inlays = [(m.name, fp_transform(fp_mesh(m.vertices, m.faces), pose)) for m in part.meshes[1:]]
    # Artwork such as an "i" or paw prints may be several separate pieces on purpose.
    pieces = topology_report(body)["components"]
    return [fp_item(name, fp_transform(body, pose), inlays=inlays, shells=pieces)]


def _definition(part_id, family, name, hint, icon, builder, fields):
    return {"id": part_id, "family": family, "name": name, "hint": hint, "icon": icon, "fields": fields,
            "check": partial(_check, part_id, builder), "build": partial(_items, part_id, name, builder)}


_PLATED = {"plate": ["contour", "rectangle", "circle"]}

SHAPE_PARTS = [
    _definition(
        "keychain", "Keychains", "Keychain", "A name, symbol or your own drawing on a tag with a ring hole.",
        '<rect x="17" y="13" width="27" height="22" rx="6"/><circle cx="23" cy="24" r="2.5"/><circle cx="12" cy="24" r="8"/>'
        '<path d="M34 30l-5-5a3 3 0 0 1 5-4 3 3 0 0 1 5 4z"/>',
        build_keychain,
        _grouped(
            "Design",
            _field("text", "text", "Text", "Alex", max_length=120, wide=True),
            _field("custom", "font", "Font", "Roboto", control="shapeFont", max_bytes=400),
            _switch("bold", "Bold", True),
            _art("Symbol or imported shape", _ART_DEFAULT),
            _choice("art_position", "Symbol position", "left",
                    [("left", "Left of the text"), ("right", "Right of the text"),
                     ("above", "Above the text"), ("below", "Below the text")]),
            _number("art_scale", "Symbol size", 100, 40, 250, 5, "%"),
            _choice("style", "Design style", "raised", _STYLE_OPTIONS),
            _number("depth", "Design height or depth", 1.0, 0.2, 5, 0.2),
            _switch("second_color", "Print the design in a second filament", True, {"style": ["raised"]}),
        ) + [
            _choice("base", "Keychain shape", "contour",
                    [("contour", "Follows the design"), ("tag", "Rounded tag"), ("circle", "Circle"),
                     ("hexagon", "Hexagon"), ("heart", "Heart"), ("star", "Star"), ("shield", "Shield"),
                     ("bone", "Dog bone"), ("art", "My symbol or shape")]),
            _number("width", "Width", 60, 15, 200, 1),
            _number("height", "Height", 25, 10, 200, 1),
            _number("corner_radius", "Corner radius", 5, 0, 60, 0.5, show_if={"base": ["tag"]}),
            _switch("fill_holes", "Fill holes in the shape", True, {"base": ["art"]}),
            _number("design_scale", "Design size", 100, 20, 100, 5, "%",
                    {"base": ["tag", "circle", "hexagon", "heart", "star", "shield", "bone", "art"]}),
            _number("margin", "Margin around the design", 2.5, 0.8, 15, 0.1),
            _number("thickness", "Thickness", 3.0, 1.0, 10, 0.2),
            _switch("rim", "Raised rim", False),
            _number("rim_width", "Rim width", 1.2, 0.8, 5, 0.1, show_if={"rim": [True]}),
        ] + _grouped("Ring hole", *_RING_FIELDS)),
    _definition(
        "shape_solid", "Shapes", "Shape to 3D", "Turn a symbol, an SVG or DXF drawing, or a picture into a solid part.",
        '<path d="M22 8l4 9 10 1-7 7 2 10-9-5-9 5 2-10-7-7 10-1z"/><path d="M36 18l5 4-7 7 2 10-5-4M22 30l5 4"/>',
        build_shape,
        _grouped("Design", _art("Symbol or imported shape", {"source": "symbol", "id": "star"}),
                 _switch("fill_holes", "Fill holes in the shape", False), _switch("mirror", "Mirror", False)) + [
            _number("size", "Longest side", 50, 5, 300, 1),
            _number("thickness", "Thickness of the shape", 3.0, 0.4, 60, 0.2),
            _number("grow", "Grow or shrink the outline", 0, -5, 10, 0.1),
        ] + _grouped(
            "Backing plate",
            _choice("plate", "Backing plate", "none", [("none", "None")] + _PLATE_OPTIONS),
            _number("plate_thickness", "Plate thickness", 2.0, 0.8, 20, 0.2, show_if=_PLATED),
            _number("margin", "Margin around the shape", 3.0, 0.8, 30, 0.2, show_if=_PLATED),
            _choice("style", "Shape style", "raised", _STYLE_OPTIONS, _PLATED),
            _switch("second_color", "Print the shape in a second filament", True, {**_PLATED, "style": ["raised"]}),
        ) + _grouped("Ring hole", {**_RING_FIELDS[0], "default": False}, {**_RING_FIELDS[1], "default": "top"},
                     *_RING_FIELDS[2:])),
    _definition(
        "cookie_cutter", "Shapes", "Cookie cutter", "A cutter that follows the outside of any symbol or imported shape.",
        '<path d="M24 40L9 24a9 9 0 0 1 15-11 9 9 0 0 1 15 11z"/><path d="M24 34L14 23a5 5 0 0 1 10-5 5 5 0 0 1 10 5z"/>',
        build_cutter,
        _grouped("Design", _art("Symbol or imported shape", _ART_DEFAULT)) + [
            _number("size", "Longest side of the cookie", 70, 15, 250, 1),
            _number("height", "Cutter height", 14, 6, 40, 0.5),
            _number("blade", "Blade thickness", 0.9, 0.4, 3, 0.05),
            _number("flange_width", "Grip width", 4, 0, 12, 0.5),
            _number("flange_height", "Grip thickness", 2.4, 0.8, 5, 0.2),
            _number("round_corners", "Soften sharp corners", 0.5, 0, 5, 0.1),
        ]),
    _definition(
        "stamp", "Shapes", "Stamp", "Mirrored raised artwork for clay, soap or ink. Print it in TPU for ink.",
        '<path d="M19 24c0-5-3-6-3-10a8 8 0 0 1 16 0c0 4-3 5-3 10h9a3 3 0 0 1 3 3v6H7v-6a3 3 0 0 1 3-3z"/><path d="M9 39h30"/>',
        build_stamp,
        _grouped("Design", _art("Symbol or imported shape", {"source": "symbol", "id": "paw"}),
                 _switch("invert", "Leave the shape blank and print around it", False)) + [
            _number("size", "Longest side of the artwork", 35, 8, 200, 1),
            _choice("plate", "Block shape", "circle", _PLATE_OPTIONS),
            _number("margin", "Margin around the shape", 2.0, 0.8, 30, 0.2),
            _number("block", "Block thickness", 6, 1.2, 40, 0.5),
            _number("relief", "Artwork height", 2, 0.6, 10, 0.2),
        ]),
]


# Shared with parts_signs.py. The single-file build renames private names that occur
# in several modules, so another module can only import public ones.
SHAPE_STYLE_OPTIONS = _STYLE_OPTIONS
shape_around = _around
shape_art = _art
shape_box = _box
shape_centred = _centred
shape_choice = _choice
shape_clean = _clean
shape_edge_along = _edge_along
shape_field = _field
shape_fill_holes = _fill_holes
shape_fit = _fit
shape_grouped = _grouped
shape_inset = _inset
shape_number = _number
shape_outer_loops = _outer_loops
shape_place_in = _place_in
shape_size_report = _size_report
shape_switch = _switch
shape_thin_warning = _thin_warning
