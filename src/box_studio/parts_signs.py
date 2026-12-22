"""Signboards and nameboards: text, symbols and imported shapes on a board for the wall, desk or garden.

The board is planned on one mask like the keychains in ``parts_shapes`` and lifted
into a stepped solid.  Screw holes, keyhole slots and magnet pockets are exact
loops, so countersinks are true cones instead of steps.  Raised parts can be a
second-colour volume; imported shapes can be flat, bevelled, rounded or domed.
"""

from __future__ import annotations

import json
import math
import threading
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .mesh_generator import topology_report
from .parts_core import fp_item, fp_mesh, fp_msg, fp_pose, fp_transform
from .parts_shapes import (SHAPE_STYLE_OPTIONS, ShapePartError, art_loops, base_outline, shape_around, shape_art,
                           shape_box, shape_centred, shape_choice, shape_clean, shape_edge_along, shape_field,
                           shape_fill_holes, shape_fit, shape_grouped, shape_inset, shape_number, shape_outer_loops,
                           shape_place_in, shape_size_report, shape_switch, shape_thin_warning, text_loops)
from .parts_solid import FpSolid, fp_move
from .shape_import import MaskGrid, circle_loop, offset_mask
from .typography_geometry import (ArtworkError, _dilate, _point_in_loop, signed_area, simplify_closed, trace_mask,
                                  triangulate)

SIGN_FLOOR_MM = 0.6      # closed material left behind an engraving or a pocket
SIGN_GAP_PX = 6          # clear pixels between two neighbouring outlines
SIGN_KEYHOLE_LIP_MM = 1.4
SIGN_KEYHOLE_TRAVEL_MM = 8.0
SIGN_STAND_SLOT_MM = 9.0
_INTRICATE = "The outline is too intricate to build. Simplify it or make it larger."


# ---------------------------------------------------------------------------
# masks and exact holes to one closed solid


@dataclass
class SignShaft:
    """A hole from the back to the front: [(z, loop)], rising, equal point counts."""
    rings: list


@dataclass
class SignPocket:
    """A blind pocket in the back: [(depth, loop)]; each loop lies inside the next."""
    steps: list


class _SignMesh:
    """Triangles from rings; a ring is (vertex numbers, 2D points)."""

    def __init__(self):
        self.vertices: list[np.ndarray] = []
        self.faces: list[np.ndarray] = []
        self.count = 0

    def ring(self, loop, z):
        numbers = self.count + np.arange(len(loop))
        self.vertices.append(np.column_stack((loop, np.full(len(loop), float(z)))))
        self.count += len(loop)
        return numbers, loop

    @staticmethod
    def flip(ring):
        return ring[0][::-1], ring[1][::-1]

    def wall(self, low, high):
        """Side between two rings of equal length; faces away from the left side."""
        a, b = low[0], high[0]
        aj, bj = np.roll(a, -1), np.roll(b, -1)
        self.faces.append(np.column_stack((a, aj, bj)))
        self.faces.append(np.column_stack((a, bj, b)))

    def cap(self, rings, up):
        """Horizontal face: CCW rings bound it from outside, CW rings are holes in it."""
        outer, inner = [], []
        for ring in rings:
            area = signed_area(ring[1])
            (outer if area > 0 else inner).append((abs(area), ring, ring[1].min(axis=0), ring[1].max(axis=0)))
        outer.sort(key=lambda o: o[0])
        holes: list[list] = [[] for _ in outer]
        for area, ring, lo, hi in inner:
            for i, (outer_area, o, olo, ohi) in enumerate(outer):
                if (outer_area > area and (olo <= lo).all() and (ohi >= hi).all()
                        and _point_in_loop(ring[1][:1], o[1])[0]):
                    holes[i].append(ring)
                    break
            else:
                raise ShapePartError(_INTRICATE)
        for (_area, ring, _lo, _hi), inside in zip(outer, holes):
            members = [ring, *inside]
            points = np.concatenate([m[1] for m in members])
            numbers = np.concatenate([m[0] for m in members])
            ends = np.cumsum([len(m[1]) for m in members])
            ids = [list(range(e - len(m[1]), e)) for m, e in zip(members, ends)]
            try:
                tris = numbers[np.asarray(triangulate(points, ids[0], ids[1:]), dtype=np.int64).reshape(-1, 3)]
            except ArtworkError:
                raise ShapePartError(_INTRICATE) from None
            self.faces.append(tris if up else tris[:, ::-1])


def sign_solid(grid: MaskGrid, levels, bottom=0.0, shafts=(), pockets=()):
    """``_stack`` with finer outlines when simplified ones cannot be triangulated."""
    for tolerance in (0.8, 0.5, 0.25):
        try:
            return _stack(grid, levels, bottom, shafts, pockets, tolerance)
        except ShapePartError as exc:
            if exc.template != _INTRICATE or tolerance == 0.25:
                raise


def _stack(grid, levels, bottom, shafts, pockets, tolerance):
    """Closed mesh of stacked areas ``[(mask, top z)]``, each inside the one below.

    Shafts run from ``bottom`` to the top of one level and pockets stay below the
    lowest level top; both must be clear of every outline.
    """
    outlines: dict[tuple, dict] = {}
    for index, (mask, _top) in enumerate(levels):
        for raw in trace_mask(mask, grid.x0, grid.y0, grid.h):
            if abs(signed_area(raw)) < 12 * grid.h * grid.h:
                continue
            k = int(np.lexsort((raw[:, 1], raw[:, 0]))[0])
            key = (len(raw), round(float(raw[k, 0]), 6), round(float(raw[k, 1]), 6), round(signed_area(raw), 6))
            outlines.setdefault(key, {"raw": raw, "levels": []})["levels"].append(index)
    if not outlines:
        raise ShapePartError("There is nothing to print with these settings.")
    heights = [float(bottom)] + [float(top) for _mask, top in levels]
    mesh = _SignMesh()
    caps: list[list] = [[] for _ in heights]
    for entry in outlines.values():
        loop = simplify_closed(entry["raw"], tolerance * grid.h)
        first, last = min(entry["levels"]), max(entry["levels"]) + 1
        low, high = mesh.ring(loop, heights[first]), mesh.ring(loop, heights[last])
        mesh.wall(low, high)
        # The underside lies inside the outline; where a step starts higher up,
        # the visible face lies outside it.
        caps[first].append(mesh.flip(low) if first else low)
        caps[last].append(high)
    for shaft in shafts:
        rings = [mesh.ring(loop[::-1], z) for z, loop in shaft.rings]
        for low, high in zip(rings, rings[1:]):
            mesh.wall(low, high)
        caps[0].append(rings[0])
        caps[min(range(len(heights)), key=lambda i: abs(heights[i] - shaft.rings[-1][0]))].append(rings[-1])
    for pocket in pockets:
        z, below = float(bottom), None
        for depth, loop in pocket.steps:
            low, high = mesh.ring(loop[::-1], z), mesh.ring(loop[::-1], bottom + depth)
            mesh.wall(low, high)
            if below is None:
                caps[0].append(low)
            else:  # the ledge behind a narrower opening
                mesh.cap([mesh.flip(low), below], up=True)
            below, z = high, bottom + depth
        mesh.cap([mesh.flip(below)], up=False)
    for z, rings in enumerate(caps):
        if rings:
            mesh.cap(rings, up=z > 0)
    return np.concatenate(mesh.vertices), np.concatenate(mesh.faces).astype(np.int64)


# ---------------------------------------------------------------------------
# board shapes, borders and backgrounds


def sign_outline(kind, w, h, r):
    """Closed loops (painted as a union) of a ready-made board, centred, w x h."""
    x, y = w / 2, h / 2
    if kind == "oval":
        return base_outline("circle", w, h, 0)
    if kind in ("hexagon", "shield", "heart", "bone"):
        return base_outline(kind, w, h, 0)
    if kind == "arch":
        rise = min(0.45 * h, 0.5 * w)
        t = np.linspace(0, math.pi, 73)
        top = np.column_stack((x * np.cos(t), y - rise + rise * np.sin(t)))
        return [np.concatenate(([(-x, -y), (x, -y)], top))]
    if kind in ("plaque", "cut"):
        c = min(max(r, 2.0), 0.4 * w, 0.4 * h)
        n = 25 if kind == "plaque" else 2
        pts = []
        for cx, cy, start in ((x, y, 1.5), (-x, y, 2.0), (-x, -y, 0.5), (x, -y, 1.0)):
            t = (start + np.linspace(0, -0.5, n)) * math.pi
            pts.append(np.column_stack((cx + c * np.cos(t), cy + c * np.sin(t))))
        return [np.concatenate(pts)]
    if kind in ("arrow_right", "arrow_left"):
        head = min(0.6 * h, 0.45 * w)
        pts = np.array([(-x, -y), (x - head, -y), (x, 0), (x - head, y), (-x, y)])
        return [pts if kind == "arrow_right" else (pts * (-1, 1))[::-1]]
    if kind == "ribbon":
        notch = min(0.35 * h, 0.2 * w)
        return [np.array([(-x, -y), (x, -y), (x - notch, 0), (x, y), (-x, y), (notch - x, 0)])]
    if kind == "house":
        eaves = y - min(0.45 * h, 0.35 * w)
        return [np.array([(-x, -y), (x, -y), (x, eaves), (0, y), (-x, eaves)])]
    if kind == "scallop":
        size = min(w, h) / 5
        nx, ny = max(2, round(w / size)), max(2, round(h / size))
        sx, sy = w / (nx + 1), h / (ny + 1)
        ax, ay = np.linspace(sx - x, x - sx, nx), np.linspace(sy - y, y - sy, ny)
        ends = [(cx, cy) for cx in ax for cy in (ay[0], ay[-1])] + [(cx, cy) for cy in ay for cx in (ax[0], ax[-1])]
        lobe = circle_loop(0, 0, 1.0, 72) * (sx, sy)
        inner = np.array([(ax[0], ay[0]), (ax[-1], ay[0]), (ax[-1], ay[-1]), (ax[0], ay[-1])])
        return [inner] + [lobe + c for c in ends]
    return base_outline("tag", w, h, r)


def _rounded_mask(grid, mask, r):
    """Outer corners rounded to radius r without closing notches."""
    return offset_mask(grid, offset_mask(grid, mask, -r), r) if r > 4 * grid.h else mask


def _border_mask(grid, body, kind, gap, width):
    """Border ring and the area left inside it."""
    def inner(d):
        return offset_mask(grid, body, -d) if d > 0 else body

    def band(a, b):
        return inner(a) & ~inner(b)

    end = gap + width
    if kind == "double":
        thin = max(0.8, 0.45 * width)
        ring = band(gap, end) | band(end + max(1.0, 0.7 * width), end + max(1.0, 0.7 * width) + thin)
        end += max(1.0, 0.7 * width) + thin
    elif kind == "dots":
        ring = grid.empty()
        for loop in grid.loops(inner(gap + width / 2)):
            if signed_area(loop) <= 0:
                continue
            closed = np.vstack((loop, loop[:1]))
            run = np.concatenate(([0.0], np.cumsum(np.hypot(*np.diff(closed, axis=0).T))))
            n = max(3, int(run[-1] / (2.0 * width)))
            at = np.arange(n) * run[-1] / n
            for cx, cy in zip(np.interp(at, run, closed[:, 0]), np.interp(at, run, closed[:, 1])):
                grid.paint(ring, [circle_loop(cx, cy, width / 2, 28)])
    elif kind == "corners":
        ring = band(gap, end)
        rows, cols = np.nonzero(body)
        reach = 0.28 * min(np.ptp(rows), np.ptp(cols)) + 2 * width / grid.h
        ring[:, int(cols.min() + reach):int(cols.max() - reach)] = False
        ring[int(rows.min() + reach):int(rows.max() - reach), :] = False
    else:
        ring = band(gap, end)
    return ring, inner(end)


def _pattern_mask(grid, kind, pitch, line):
    """Endless background lines, sampled at the pixel centres."""
    x = (grid.x0 + (np.arange(grid.width) + 0.5) * grid.h)[None, :]
    y = (grid.y0 + (np.arange(grid.height) + 0.5) * grid.h)[:, None]

    def near(u, step):
        return np.abs((u / step + 0.5) % 1.0 - 0.5) * step < line / 2

    if kind == "stripes":
        return near((x + y) / math.sqrt(2), pitch)
    if kind == "grid":
        return near(x, pitch) | near(y, pitch)
    if kind == "bricks":
        row = np.floor(y / pitch)
        return near(y, pitch) | near(x + (row % 2) * pitch * 1.1, 2.2 * pitch)
    if kind == "dots":
        rise = pitch * math.sqrt(3) / 2
        out = np.zeros((grid.height, grid.width), dtype=bool)
        for shift in (0, 1):
            dx = ((x - shift * pitch / 2) / pitch + 0.5) % 1.0 - 0.5
            dy = ((y - shift * rise) / (2 * rise) + 0.5) % 1.0 - 0.5
            out |= (dx * pitch) ** 2 + (dy * 2 * rise) ** 2 < line * line
        return out
    if kind == "honeycomb":
        rise = pitch * math.sqrt(3) / 2
        edge = np.full((grid.height, grid.width), -np.inf, dtype=np.float32)
        for shift in (0, 1):  # distance to the edge of the nearest hexagon
            dx = np.abs(((x - shift * pitch / 2) / pitch + 0.5) % 1.0 - 0.5) * pitch
            dy = np.abs(((y - shift * rise) / (2 * rise) + 0.5) % 1.0 - 0.5) * 2 * rise
            edge = np.maximum(edge, pitch / 2 - np.maximum(dx, dx / 2 + dy * math.sqrt(3) / 2))
        return edge < line / 2
    # Wood grain: level lines of a gently waving field with a few knots.
    x, y = x.astype(np.float32), y.astype(np.float32)
    field_mm = y + pitch * (0.45 * np.sin(x / (5.1 * pitch) + 0.7) + 0.25 * np.sin(x / (2.3 * pitch) + y / (4 * pitch)))
    for kx, ky, size in ((-9.0, 2.2, 1.5), (7.5, -2.6, 1.9), (17.0, 3.4, 1.4), (-20.0, -3.1, 1.7)):
        dx, dy = x / pitch - kx, y / pitch - ky
        field_mm = field_mm + pitch * 0.9 * size * np.tanh(dy / size) * np.exp(-(dx / (2.6 * size)) ** 2 - (dy / (1.6 * size)) ** 2)
    slope = np.hypot(*np.gradient(field_mm, grid.h))
    out = np.abs((field_mm / pitch + 0.5) % 1.0 - 0.5) * pitch < line / 2 * np.clip(slope, 0.4, 2.5)
    if kind == "planks":
        board = 5 * pitch
        away = np.abs((y / board) % 1.0 - 0.5) * board
        out = (out & (away > 1.6 * line + 0.8)) | (away < 0.9 * line)
    return out


# ---------------------------------------------------------------------------
# text and artwork


def _bend(loops, degrees):
    """Wrap a centred line of text around an arc; positive bends the ends down."""
    if abs(degrees) < 2 or not loops:
        return loops
    lo, hi = shape_box(loops)
    radius = max(float(hi[0] - lo[0]) / math.radians(abs(degrees)), 1.2 * float(hi[1] - lo[1]))
    side = 1.0 if degrees > 0 else -1.0
    out = []
    for loop in loops:
        step = np.roll(loop, -1, axis=0) - loop
        n = np.maximum(1, np.ceil(np.hypot(step[:, 0], step[:, 1]) / 0.5)).astype(int)
        k = np.repeat(np.arange(len(loop)), n)
        t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / n[k]
        q = loop[k] + step[k] * t[:, None]
        angle, r = q[:, 0] / radius, radius + side * q[:, 1]
        out.append(np.column_stack((r * np.sin(angle), side * (r * np.cos(angle) - radius))))
    return shape_centred(out)


def _turned(loops, degrees):
    a = math.radians(degrees)
    m = np.array([(math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))])
    return [l @ m for l in loops]


def _divider(kind, width):
    line = np.array([(-width / 2, -0.45), (width / 2, -0.45), (width / 2, 0.45), (-width / 2, 0.45)])
    if kind == "line":
        return [line]
    gem = np.array([(-2.6, 0), (0, -2.0), (2.6, 0), (0, 2.0)])
    if kind == "diamond":
        half = width / 2 - 4.2
        return [gem] + [np.array([(s * (half / 2 + 4.2) + u * half / 2, v * 0.45) for u, v in
                                  ((-1, -1), (1, -1), (1, 1), (-1, 1))]) for s in (-1, 1)]
    return [circle_loop(dx, 0, 1.0, 32) for dx in (-6, -3, 0, 3, 6)]


def sign_design(p, warnings):
    """(text loops, artwork loops), arranged together; the main text has 10 mm capitals."""
    def line(text, font, bold, scale):
        loops = text_loops({"text": text, "font": font, "bold": bold, "letter_spacing": p["letter_spacing"]}, warnings)
        return [l * scale for l in loops]

    small = p["small_size"] / 100.0
    main = _bend(line(p["text"], p["font"], p["bold"], 1.0), p["text_curve"])
    above = line(p["text_above"], p["small_font"], p["small_bold"], small)
    details = [d for d in (line(p[k], p["small_font"], p["small_bold"], small)
                           for k in ("detail_1", "detail_2", "detail_3")) if d]
    gap = 3.2 + 4.0 * small
    rows = [(above, gap), (main, gap)] + [(d, 3.0 + 4.0 * small) for d in details]
    rows = [(loops, space) for loops, space in rows if loops]
    if p["divider"] != "none" and main and (details or above):
        width = max(20.0, 0.8 * max(float(np.ptp(np.array(shape_box(l))[:, 0])) for l, _s in rows))
        at = next(i for i, (l, _s) in enumerate(rows) if l is main) + (1 if details else 0)
        rows.insert(at, (_divider(p["divider"], width), gap))
    text, y, widest = [], 0.0, max((float(shape_box(l)[1][0]) for l, _s in rows), default=0.0)
    for i, (loops, space) in enumerate(rows):
        lo, hi = shape_box(loops)
        y -= (space if i else 0.0) + float(hi[1])
        shift = -widest - float(lo[0]) if p["align"] == "left" else 0.0
        text += [l + (shift, y) for l in loops]
        y += float(lo[1])
    text = shape_centred(text) if text else []
    art = art_loops(p["art"]) if p["art_position"] != "none" else []
    if not art:
        return text, []
    side, scale = p["art_position"], p["art_scale"] / 100.0
    if not text:
        return [], shape_fit(art, 40 * scale, 40 * scale)
    tw, th = shape_box(text)[1] * 2
    if side in ("left", "right", "both"):
        art = shape_fit(art, 1e9, max(th, 10.0) * 1.1 * scale)
        shift = tw / 2 + float(shape_box(art)[1][0]) + 4.0
        placed = [l + (s * shift, 0) for s in {"left": (-1,), "right": (1,), "both": (-1, 1)}[side] for l in art]
    else:
        art = shape_fit(art, max(tw, 14.0), 18.0 * scale)
        shift = th / 2 + float(shape_box(art)[1][1]) + 3.0
        placed = [l + (0, shift if side == "above" else -shift) for l in art]
    lo, hi = shape_box(text + placed)
    middle = (lo + hi) / 2
    return [l - middle for l in text], [l - middle for l in placed]


def _relief(grid, mask, height, profile):
    """Nested areas [(mask, height)] that give raised artwork a 3D surface."""
    if profile == "flat" or not mask.any():
        return [(mask, height)]
    deepest = 0.0  # half the width of the boldest stroke
    while deepest < 60 and offset_mask(grid, mask, -(deepest + 0.5)).any():
        deepest += 0.5
    run = max(deepest, 0.5) if profile == "domed" else min(max(deepest, 0.5), height)
    count = int(min(12, max(1, run // max(SIGN_GAP_PX * grid.h, 0.3))))
    out, area = [], mask
    for i in range(count + 1):
        if i:
            area = shape_clean(offset_mask(grid, mask, -run * i / count) & shape_inset(area))
            if not area.any():
                break
        x = min(1.0, (i + 0.5) / (count + 0.5))
        rise = 0.35 + 0.65 * x if profile == "bevelled" else math.sqrt(1 - (1 - x) ** 2)
        out.append((area, round(height * rise, 3)))
    return out


# ---------------------------------------------------------------------------
# mounting


_NO_HOLES = "There is no room for the holes. Make the board larger or the holes smaller."


def _hole_pairs(layout):
    """Rows of the layout: (vertical direction, two holes side by side?)."""
    return {"sides": ((0, True),), "corners": ((1, True), (-1, True)), "top_1": ((1, False),),
            "top_2": ((1, True),), "top_bottom": ((1, False), (-1, False))}[layout]


def _hole_points(grid, area, layout, radius, edge):
    """Hole centres near the edges of ``area``; holes side by side are level."""
    allowed = offset_mask(grid, area, -(radius + edge))
    rows, cols = np.nonzero(area)
    level = np.nonzero(allowed.any(axis=1))[0]
    if not len(level):
        raise ShapePartError(_NO_HOLES)
    left, right, low, high = cols.min(), cols.max(), rows.min(), rows.max()
    points = []
    for up, pair in _hole_pairs(layout):
        away = level - (low + high + up * (high - low)) / 2
        if pair:
            first = allowed[level].argmax(axis=1)
            last = grid.width - 1 - allowed[level][:, ::-1].argmax(axis=1)
            k = int(np.argmin((first - left) ** 2 + (right - last) ** 2 + 2 * away ** 2))
            found = [(first[k], level[k]), (last[k], level[k])]
        else:
            r, c = np.nonzero(allowed)
            k = int(np.argmin((c - (left + right) / 2) ** 2 + (r - (low + high + up * (high - low)) / 2) ** 2))
            found = [(c[k], r[k])]
        points += [np.array([grid.x0 + (c + 0.5) * grid.h, grid.y0 + (r + 0.5) * grid.h]) for c, r in found]
    if _too_close(points, radius):
        raise ShapePartError(_NO_HOLES)
    return points


def _too_close(points, radius):
    return any(math.dist(a, b) < 2 * radius + 1 for i, a in enumerate(points) for b in points[:i])


def _hole_ears(grid, body, layout, radius, edge, pad):
    """Hole centres beside a free-form body, and the body with an ear around each."""
    out, points = body.copy(), []
    for up, pair in _hole_pairs(layout):
        found = []
        for side in (-1, 1) if pair else (0,):
            at, u = shape_edge_along(grid, body, (side, up))
            found.append(at + u * max(0.0, radius + 1.0 - pad))
        y = max(up * c[1] for c in found) * up if up else found[0][1]
        for c in found:
            r = radius + edge
            grid.paint(out, [circle_loop(c[0], c[1], r), circle_loop(c[0], y, r)])
            if abs(c[1] - y) > grid.h:  # raised to be level with its neighbour
                lo, hi = sorted((c[1], y))
                grid.paint(out, [np.array([(c[0] - r, lo), (c[0] + r, lo), (c[0] + r, hi), (c[0] - r, hi)])])
            points.append(np.array([c[0], y]))
    if _too_close(points, radius):
        raise ShapePartError(_NO_HOLES)
    return points, shape_fill_holes(grid, shape_clean(out))


def _screw_rings(p, centre, t):
    shank, head = p["screw_diameter"] / 2 + 0.25, max(p["head_diameter"], p["screw_diameter"] + 1) / 2 + 0.2
    unit = circle_loop(0, 0, 1.0, 72)
    if p["screw_head"] == "none":
        profile = [(0, shank), (t, shank)]
    elif p["screw_head"] == "countersunk":
        profile = [(0, shank), (t - 0.2 - (head - shank), shank), (t - 0.2, head), (t, head)]
    else:
        profile = [(0, shank), (t - p["head_height"], shank), (t - p["head_height"], head), (t, head)]
    need = SIGN_FLOOR_MM + t - profile[1][0] if len(profile) > 2 else 0.0
    if need > t + 1e-6:
        raise ShapePartError("These screw heads need a board at least {n} mm thick.", n=math.ceil(need * 5) / 5)
    return SignShaft([(z, unit * r + centre) for z, r in profile])


def _slot_loop(centre, low_r, top_r, travel):
    """Keyhole outline: a circle with a (narrower or equal) slot running up from it."""
    if top_r >= low_r - 1e-6:
        a0, a1 = math.pi, 2 * math.pi
    else:
        lean = math.asin(top_r / low_r)
        a0, a1 = math.pi / 2 + lean, 2.5 * math.pi - lean
    t, u = np.linspace(a0, a1, 61), np.linspace(0, math.pi, 31)
    low = np.column_stack((low_r * np.cos(t), low_r * np.sin(t)))
    top = np.column_stack((top_r * np.cos(u), travel + top_r * np.sin(u)))
    return np.concatenate((low, top)) + centre - (0, travel / 2)


def _need_thickness(p, depth):
    need = depth + SIGN_FLOOR_MM
    if p["thickness"] < need - 1e-6:
        raise ShapePartError("This mounting needs a board at least {n} mm thick.", n=math.ceil(need * 5) / 5)
    return depth


def _tape_pockets(grid, body, p):
    """Shallow recesses in the back for strips of double-sided tape."""
    depth, width = _need_thickness(p, p["tape_depth"]), p["tape_width"]
    allowed = offset_mask(grid, body, -2.5)
    rows = np.nonzero(allowed.any(axis=1))[0]
    pockets = []
    if len(rows):
        y0, y1 = grid.y0 + rows[0] * grid.h, grid.y0 + (rows[-1] + 1) * grid.h
        two = y1 - y0 >= 2 * width + 6
        for y in ((y0 + 0.24 * (y1 - y0), y0 + 0.76 * (y1 - y0)) if two else ((y0 + y1) / 2,)):
            y = min(max(y, y0 + width / 2), y1 - width / 2) if y1 - y0 > width else (y0 + y1) / 2
            first, last = int((y - width / 2 - grid.y0) / grid.h), int((y + width / 2 - grid.y0) / grid.h) + 1
            free = np.concatenate(([False], allowed[max(first, 0):last].all(axis=0), [False]))
            turns = np.nonzero(free[1:] != free[:-1])[0].reshape(-1, 2)
            if not len(turns):
                continue
            a, b = turns[int(np.argmax(turns[:, 1] - turns[:, 0]))]
            length = (b - a) * grid.h
            if length < 15:
                continue
            loop = base_outline("tag", length, width, 1.0)[0] + (grid.x0 + (a + b) / 2 * grid.h, y)
            pockets.append(SignPocket([(depth, loop)]))
    if not pockets:
        raise ShapePartError("There is no room for the tape. Make the board larger or the tape narrower.")
    return pockets


def _mount_radius(p):
    """(largest hole radius, distance from the edge) of the chosen mounting."""
    kind = p["mount"]
    if kind == "screws":
        head = 0.0 if p["screw_head"] == "none" else p["head_diameter"]
        return max(head, p["screw_diameter"] + 1) / 2 + 0.2, p["hole_edge"]
    if kind == "keyhole":
        return p["head_diameter"] / 2 + 0.75 + SIGN_KEYHOLE_TRAVEL_MM / 2, p["hole_edge"]
    if kind == "magnets":
        return p["magnet_diameter"] / 2 + 0.1, p["hole_edge"]
    return p["cord_diameter"] / 2, p["hole_edge"]


def _mount_cuts(p, points):
    """Shafts and pockets at the hole centres."""
    t, kind = p["thickness"], p["mount"]
    if kind == "screws":
        return [_screw_rings(p, c, t) for c in points], []
    if kind == "hang":
        loop = circle_loop(0, 0, p["cord_diameter"] / 2, 64)
        return [SignShaft([(0.0, loop + c), (t, loop + c)]) for c in points], []
    if kind == "magnets":
        depth = _need_thickness(p, p["magnet_thickness"] + 0.2)
        loop = circle_loop(0, 0, p["magnet_diameter"] / 2 + 0.1, 72)
        return [], [SignPocket([(depth, loop + c)]) for c in points]
    depth = _need_thickness(p, SIGN_KEYHOLE_LIP_MM + p["head_height"] + 0.4)
    entry, shank = p["head_diameter"] / 2 + 0.5, p["screw_diameter"] / 2 + 0.35
    if shank > entry - 0.8:
        raise ShapePartError("The screw head must be wider than the screw so it can hold the sign.")
    return [], [SignPocket([(SIGN_KEYHOLE_LIP_MM, _slot_loop(c, entry, shank, SIGN_KEYHOLE_TRAVEL_MM)),
                            (depth, _slot_loop(c, entry + 0.25, entry + 0.25, SIGN_KEYHOLE_TRAVEL_MM))]) for c in points]


def _stand(grid, body, raised, p):
    """Desk foot with a tilted slot, and the pose of the sign standing in it."""
    rows = np.nonzero(body.any(axis=1))[0]
    first, slot = int(rows[0]), int(SIGN_STAND_SLOT_MM / grid.h)
    cols = np.nonzero(body[first + 2])[0]
    height = len(rows) * grid.h
    width = len(cols) * grid.h
    if width < 0.3 * np.ptp(np.nonzero(body.any(axis=0))[0]) * grid.h or width < 20:
        raise ShapePartError("A desk stand needs a board with a straight bottom edge.")
    front = max((z for mask, z in raised if mask[first:first + slot + 4].any()), default=0.0)
    a, floor = math.radians(p["stand_angle"]), 3.0
    room = p["thickness"] + front
    x = 0.36 * width
    back = max(14.0, 0.75 * height * math.sin(a) + 12)
    ahead = room + max(8.0, 0.12 * height)
    top = floor + SIGN_STAND_SLOT_MM
    s = FpSolid()
    s.add(s.prism("x", [(-ahead, 0), (back, 0), (back, 3), (6 + 9 * math.tan(a), top), (-room - 6, top - 3),
                        (-ahead, 3)], -x, x))
    s.cut(fp_move(s.box(-x - 1, x + 1, 0, 40, -0.15, room + 0.25), fp_pose(rx=90 - p["stand_angle"], move=(0, 0, floor))))
    bottom = grid.y0 + first * grid.h
    middle = grid.x0 + (cols.min() + cols.max() + 1) / 2 * grid.h
    pose = fp_pose(rx=90 - p["stand_angle"], move=(0, 0, floor)) @ fp_pose(move=(-middle, -bottom, 0))
    return s.mesh(), pose


# ---------------------------------------------------------------------------
# the board


@dataclass
class SignBuild:
    board: tuple
    front: tuple | None
    stand: Any = None
    pose: Any = None
    warnings: list = field(default_factory=list)
    report: dict[str, Any] = field(default_factory=dict)


def _sign_body(p, design, warnings):
    """(grid, board area, hole centres, design scale and centre when already placed)."""
    w, h, kind = p["width"], p["height"], p["board"]
    holed = p["mount"] in ("screws", "keyhole", "magnets", "hang")
    radius, edge = _mount_radius(p) if holed else (0.0, 0.0)
    ring = p["border_width"] * 2.2 + p["border_gap"] if p["border"] != "none" else 0.0
    stake = p["stake_length"] if p["mount"] == "stake" else 0.0
    placed = None
    if kind == "contour":
        if not design:
            raise ShapePartError("Add some text, a symbol or an imported shape first.")
        pad = p["margin"] + ring
        lo, hi = shape_box(design)
        span = np.maximum(hi - lo, 1e-9)
        scale = float(min(max(4.0, w - 2 * pad) / span[0], max(4.0, h - 2 * pad) / span[1]))
        lo, hi = lo * scale - pad - 12, hi * scale + pad + 12
        placed = (scale, np.zeros(2))
    else:
        if kind == "art":
            loops = art_loops(p["board_art"])
            if not loops:
                raise ShapePartError("Choose a symbol or import a file for the board shape.")
            loops = shape_fit(loops, w, h)
        else:
            loops = sign_outline(kind, w, h, p["corner_radius"])
        lo, hi = shape_box(loops)
    reach = 2 * (radius + edge) + 2 + 0.3 * h if holed and kind == "contour" else 2.0
    lo, hi = lo - reach, hi + reach
    lo = lo - (0, stake)
    span = float(max(hi - lo))
    grid = MaskGrid(lo, hi, max(0.03, min(0.12, span / 1900), span / 2800))
    if kind == "contour":
        art = shape_clean(grid.paint(grid.empty(), [l * placed[0] for l in design]))
        body = shape_around(grid, art, pad)
    else:
        body = grid.empty()
        for loop in loops if kind in ("scallop", "bone") else [None]:
            grid.paint(body, loops if loop is None else [loop])
        if kind == "art":
            body = shape_fill_holes(grid, body)
        if kind in ("arrow_right", "arrow_left", "ribbon", "house", "hexagon", "arch"):
            body = _rounded_mask(grid, body, min(p["corner_radius"], 0.2 * min(w, h)))
        body = shape_clean(body)
    points = []
    if holed and kind == "contour":  # ears beside the design
        points, body = _hole_ears(grid, body, p["hole_layout"], radius, edge, pad)
    if len(shape_outer_loops(grid, body)) != 1:
        raise ShapePartError("The board falls apart into separate pieces. Use a bolder shape or a wider margin.")
    return grid, body, points, placed


def build_sign(p: dict[str, Any]) -> SignBuild:
    warnings: list[tuple[str, dict]] = []
    t = p["thickness"]
    text, art = sign_design(p, warnings)
    design = text + art
    grid, face, points, placed = _sign_body(p, design, warnings)
    clear = SIGN_GAP_PX * grid.h
    body = face
    if p["mount"] == "stake":
        rows, cols = np.nonzero(face)
        x, y = grid.x0 + (cols.min() + cols.max() + 1) / 2 * grid.h, grid.y0 + rows.min() * grid.h
        half, length = p["stake_width"] / 2, p["stake_length"]
        up = y + 0.5 * np.ptp(rows) * grid.h
        spike = np.array([(x, y - length), (x + half, y - 0.6 * length), (x + half, up), (x - half, up),
                          (x - half, y - 0.6 * length)])
        body = shape_clean(grid.paint(face.copy(), [spike]))
        if len(shape_outer_loops(grid, body)) != 1:
            raise ShapePartError("The board falls apart into separate pieces. Use a bolder shape or a wider margin.")

    # Border and the area it leaves free.
    border, inside = None, face
    if p["border"] != "none":
        gap = p["border_gap"]
        if gap < clear and (gap > 0 or p["mount"] == "stake"):
            gap = clear * 1.2
        border, inside = _border_mask(grid, face, p["border"], gap, p["border_width"])
        if gap:
            border = shape_clean(border) & shape_inset(face)

    # Holes: exact loops, kept clear of everything on the front.
    shafts, pockets, taken = [], [], None
    if p["mount"] in ("screws", "keyhole", "magnets", "hang"):
        radius, edge = _mount_radius(p)
        if not points:
            points = _hole_points(grid, inside, p["hole_layout"], radius, edge)
        shafts, pockets = _mount_cuts(p, points)
        if shafts:
            taken = grid.empty()
            for c in points:
                grid.paint(taken, [circle_loop(c[0], c[1], radius + 1.0)])
    elif p["mount"] == "tape":
        pockets = _tape_pockets(grid, face, p)

    # Place the design in the free area.
    text_area, art_area, cap_height = grid.empty(), grid.empty(), 0.0
    room = offset_mask(grid, inside, -max(p["margin"], clear))
    if taken is not None:
        room &= ~offset_mask(grid, taken, 2.0)
    if design:
        if placed:
            scale, middle = placed
        else:
            scale, middle = shape_place_in(grid, room, design, (0.0, 0.0))
            scale *= p["design_scale"] / 100.0
            middle = middle + (0, p["design_y"])
        if scale <= 0:
            raise ShapePartError("There is no room for the design. Make the board larger or the margin smaller.")
        cap_height = 10.0 * scale
        grid.paint(text_area, [l * scale + middle for l in text])
        grid.paint(art_area, [l * scale + middle for l in art])
    if p["extra"]:
        loops = art_loops(p["extra_art"])
        if not loops:
            raise ShapePartError("Choose a symbol or import a file first.")
        rows, cols = np.nonzero(face)
        centre = (grid.x0 + (cols.min() + cols.max() + 1) / 2 * grid.h + p["extra_x"],
                  grid.y0 + (rows.min() + rows.max() + 1) / 2 * grid.h + p["extra_y"])
        extra = grid.empty()
        grid.paint(extra, [l + centre for l in _turned(shape_fit(loops, p["extra_size"], p["extra_size"]), p["extra_angle"])])
        art_area |= extra
    limit = shape_inset(face, SIGN_GAP_PX)
    if taken is not None:
        limit &= ~taken
    wanted = int(art_area.sum()) + int(text_area.sum())
    art_area = shape_clean(art_area & limit)
    trimmed = shape_clean(text_area & limit & ~_dilate(art_area, SIGN_GAP_PX))
    if wanted and int(art_area.sum()) + int(trimmed.sum()) < 0.985 * wanted:
        warnings.append(("Part of the design is cut off by an edge, a hole or another shape.", {}))
    text_area = trimmed
    if design and not (art_area.any() or text_area.any()):
        raise ShapePartError("There is no room for the design. Make the board larger or the margin smaller.")
    if border is not None:
        trimmed = border & ~_dilate(art_area | text_area, SIGN_GAP_PX)
        if taken is not None:
            trimmed &= ~taken
        # A border may share the board's edge only as a whole ring; a part of it
        # would leave faces that touch along the edge.
        whole = p["border"] in ("line", "double") and p["border_gap"] == 0 and body is face
        if not (whole and np.array_equal(trimmed, border)):
            trimmed = shape_clean(trimmed & shape_inset(face))
        border = trimmed
    for area in (art_area, text_area):
        if area.any():
            shape_thin_warning(grid, area, warnings)
            break

    # Sort everything into raised steps and recesses.
    behind = max((s[-1][0] for s in (k.steps for k in pockets)), default=0.0)
    deepest = round(t - behind - SIGN_FLOOR_MM, 3)
    raised: list[tuple[np.ndarray, float]] = []
    recess: dict[float, np.ndarray] = {}
    inlay = grid.empty()
    inlay_depth = 0.0
    limited = False

    def cut(area, depth):
        nonlocal limited
        if depth > deepest + 1e-6:
            depth, limited = deepest, True
        if depth >= 0.15 and area.any():
            key = round(depth, 3)
            recess[key] = recess[key] | area if key in recess else area.copy()
            return key
        return 0.0

    panel = p["background"] == "panel"
    sunk = min(p["background_depth"], max(0.0, deepest)) if panel else 0.0
    lettering = art_area | text_area
    if p["style"] == "raised":
        if text_area.any():
            raised.append((text_area, p["depth"]))
        raised += [(m, z) for m, z in _relief(grid, art_area, p["art_height"], p["art_profile"]) if m.any()]
    else:
        inlay_depth = cut(lettering, p["depth"] + sunk)
        if p["style"] == "inlay" and inlay_depth:
            inlay = lettering
    if border is not None and border.any():
        if p["border_style"] == "raised":
            raised.append((border, p["border_height"]))
        else:
            cut(border, p["border_height"])
    if p["background"] != "none":
        field_area = offset_mask(grid, inside, -max(1.2, clear)) if p["border"] != "none" else offset_mask(grid, inside, -2.0)
        if taken is not None:
            field_area &= ~taken
        if panel:
            field_area = shape_clean(field_area)
            if p["style"] == "raised":
                field_area &= ~lettering  # letters rise from the sunken field itself
            else:
                field_area &= ~_dilate(lettering, SIGN_GAP_PX) if p["style"] == "inlay" else ~lettering
        else:
            field_area = field_area & ~offset_mask(grid, lettering, 1.2 if p["style"] == "raised" else 2.5) if lettering.any() else field_area
            field_area = shape_clean(_pattern_mask(grid, p["background"], p["pattern_size"], p["pattern_line"]) & field_area)
        cut(field_area, p["background_depth"])
    if limited:
        warnings.append(("The engraving was limited to {depth} mm so the back stays closed.", {"depth": max(0.0, deepest)}))

    levels, solid = [], body
    for depth in sorted(recess, reverse=True):
        levels.append((solid, t - depth))
        solid = solid & ~recess[depth]
    levels.append((solid, t))
    steps = []
    for z in sorted({round(z, 3) for _m, z in raised}):
        area = grid.empty()
        for mask, top in raised:
            if round(top, 3) >= z:
                area |= mask
        steps.append((area, t + z))
    second = None
    if steps and p["second_color"]:
        second = sign_solid(grid, steps, t)
    elif steps:
        levels += steps
    if inlay.any():
        second_inlay = sign_solid(grid, [(inlay, t)], t - inlay_depth)
        if second is None:
            second = second_inlay
        else:
            second = (np.concatenate((second[0], second_inlay[0])),
                      np.concatenate((second[1], second_inlay[1] + len(second[0]))))
    board = sign_solid(grid, levels, 0.0, shafts, pockets)

    top = max((z for _m, z in raised), default=0.0) + t
    report = shape_size_report(grid, body, top)
    report["cap_height"] = round(cap_height, 1) if text else 0.0
    report["holes"] = [c.tolist() for c in points] if (shafts or pockets) else []
    report["tape"] = len(pockets) if p["mount"] == "tape" else 0
    if max(report["width_mm"], report["depth_mm"]) > 256:
        warnings.append(("This sign is longer than 256 mm. Check that it fits your printer.", {}))
    stand = pose = None
    if p["mount"] == "stand":
        stand, pose = _stand(grid, body, raised, p)
    return SignBuild(board, second, stand, pose, warnings, report)


# ---------------------------------------------------------------------------
# part definitions


_SIGN_BUILT: dict[str, Any] = {}
_SIGN_LOCK = threading.Lock()


def _sign_built(p):
    """The last few results, because check, preview and export ask for the same one."""
    key = json.dumps(p, sort_keys=True)
    with _SIGN_LOCK:
        if key in _SIGN_BUILT:
            return _SIGN_BUILT[key]
    try:
        result = build_sign(p)
    except ShapePartError as exc:
        result = exc
    with _SIGN_LOCK:
        while len(_SIGN_BUILT) >= 6:
            _SIGN_BUILT.pop(next(iter(_SIGN_BUILT)))
        _SIGN_BUILT[key] = result
    return result


def _sign_check(p):
    built = _sign_built(p)
    if isinstance(built, ShapePartError):
        return {"errors": [fp_msg(built.template, **built.values)]}
    r = built.report
    facts = [("Overall size", "{width_mm:g} × {depth_mm:g} × {height_mm:g} mm".format(**r))]
    if r["cap_height"]:
        facts.append(("Height of the main letters", f"{r['cap_height']:g} mm"))
    if len(r["holes"]) > 1:
        x, y = np.array(r["holes"]).T
        across, high = float(np.ptp(x)), float(np.ptp(y))
        if across > 1:
            facts.append(("Hole centers, across", f"{across:.1f} mm"))
        if high > 1:
            facts.append(("Hole centers, up", f"{high:.1f} mm"))
    if r["tape"]:
        facts.append(("Tape strips", str(r["tape"])))
    return {"warnings": [fp_msg(text, **values) for text, values in built.warnings], "facts": facts}


def _sign_items(name, p):
    built = _sign_built(p)
    if isinstance(built, ShapePartError):
        raise built
    board = fp_mesh(*built.board)
    lo, hi = board.bounds_mm["min"], board.bounds_mm["max"]
    centre = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2])
    flat = fp_pose(move=(-centre[0], -centre[1], 0))
    back = fp_pose(move=(centre[0], centre[1], 0))
    if built.pose is not None:
        upright = built.pose @ back
    else:  # hanging on the wall, seen from the front
        upright = fp_pose(rx=90, move=(0, 0, (hi[1] - lo[1]) / 2))
    inlays = []
    if built.front is not None:
        inlays.append(("Design", fp_transform(fp_mesh(*built.front), flat)))
    items = [fp_item(name, fp_transform(board, flat), assembled=upright, inlays=inlays)]
    if built.stand is not None:
        foot = built.stand
        flo, fhi = foot.bounds_mm["min"], foot.bounds_mm["max"]
        move = np.array([(flo[0] + fhi[0]) / 2, (flo[1] + fhi[1]) / 2, flo[2]])
        items.append(fp_item("Desk stand", fp_transform(foot, fp_pose(move=-move)), assembled=fp_pose(move=move)))
    return items


_SCREWED = {"mount": ["screws", "keyhole"]}
_HOLED = {"mount": ["screws", "keyhole", "magnets", "hang"]}
_PATTERNS = ["planks", "grain", "bricks", "honeycomb", "stripes", "grid", "dots"]


def _symbol(name):
    return {"source": "symbol", "id": name}


def _sign_fields(**defaults):
    """The form shared by both parts; ``defaults`` changes starting values."""
    def words(key, label, value):
        return shape_field("text", key, label, value, max_length=80, wide=True)

    def face(key, label):
        return shape_field("custom", key, label, "Roboto", control="shapeFont", max_bytes=400)

    fields = shape_grouped(
        "Text",
        words("text_above", "Small line above", ""),
        words("text", "Main text", "Welcome"),
        words("detail_1", "Detail line 1", ""),
        words("detail_2", "Detail line 2", ""),
        words("detail_3", "Detail line 3", ""),
        face("font", "Font"),
        shape_switch("bold", "Bold", True),
        face("small_font", "Font of the small lines"),
        shape_switch("small_bold", "Bold small lines", True),
        shape_number("small_size", "Size of the small lines", 45, 15, 100, 5, "%"),
        shape_choice("align", "Alignment", "center", [("center", "Centered"), ("left", "Left")]),
        shape_choice("divider", "Line between name and details", "none",
                [("none", "None"), ("line", "Line"), ("diamond", "Line with a diamond"), ("dots", "Dots")]),
        shape_number("text_curve", "Curve the main text", 0, -180, 180, 5, "°"),
        shape_number("letter_spacing", "Letter spacing", 0, -1, 6, 0.1),
    ) + shape_grouped(
        "Design",
        shape_choice("art_position", "Symbol position", "none",
                [("none", "None"), ("left", "Left of the text"), ("right", "Right of the text"),
                 ("both", "Both sides"), ("above", "Above the text"), ("below", "Below the text")]),
        {**shape_art("Symbol or imported shape", _symbol("flower")),
         "show_if": {"art_position": ["left", "right", "both", "above", "below"]}},
        shape_number("art_scale", "Symbol size", 100, 30, 250, 5, "%",
                {"art_position": ["left", "right", "both", "above", "below"]}),
        shape_switch("extra", "Add another shape anywhere", False),
        {**shape_art("Second symbol or imported shape", _symbol("star")), "key": "extra_art", "show_if": {"extra": [True]}},
        shape_number("extra_size", "Longest side", 25, 4, 400, 1, show_if={"extra": [True]}),
        shape_number("extra_x", "Move right", 0, -250, 250, 1, show_if={"extra": [True]}),
        shape_number("extra_y", "Move up", 0, -200, 200, 1, show_if={"extra": [True]}),
        shape_number("extra_angle", "Turn", 0, -180, 180, 5, "°", {"extra": [True]}),
        shape_choice("style", "Design style", "raised", SHAPE_STYLE_OPTIONS),
        shape_number("depth", "Text height or depth", 1.6, 0.2, 10, 0.2),
        shape_choice("art_profile", "3D surface of the shapes", "flat",
                [("flat", "Flat"), ("bevelled", "Beveled edge"), ("rounded", "Rounded edge"), ("domed", "Domed")],
                {"style": ["raised"]}),
        shape_number("art_height", "Height of the shapes", 1.6, 0.2, 20, 0.2, show_if={"style": ["raised"]}),
        shape_number("design_scale", "Design size", 100, 20, 100, 5, "%"),
        shape_number("design_y", "Move the design up", 0, -100, 100, 1),
        shape_switch("second_color", "Print raised parts in a second filament", True),
    ) + shape_grouped(
        "Board size and shape",
        shape_choice("board", "Board shape", "tag",
                [("tag", "Rounded rectangle"), ("plaque", "Plaque with scooped corners"), ("cut", "Cut corners"),
                 ("oval", "Oval"), ("arch", "Arched top"), ("scallop", "Scalloped edge"), ("ribbon", "Ribbon"),
                 ("arrow_right", "Arrow right"), ("arrow_left", "Arrow left"), ("house", "House"),
                 ("hexagon", "Hexagon"), ("shield", "Shield"), ("heart", "Heart"), ("bone", "Dog bone"),
                 ("contour", "Follows the design"), ("art", "My symbol or shape")]),
        {**shape_art("Board from a symbol or imported shape", _symbol("cloud")), "key": "board_art", "show_if": {"board": ["art"]}},
        shape_number("width", "Width", 180, 40, 500, 1),
        shape_number("height", "Height", 80, 20, 400, 1),
        shape_number("thickness", "Thickness", 4.0, 1.2, 20, 0.2),
        shape_number("corner_radius", "Corner radius", 8, 0, 80, 0.5,
                show_if={"board": ["tag", "plaque", "cut", "arch", "ribbon", "arrow_right", "arrow_left", "house",
                                   "hexagon"]}),
        shape_number("margin", "Margin around the design", 6, 0.8, 60, 0.5),
    ) + shape_grouped(
        "Border and background",
        shape_choice("border", "Border", "line",
                [("none", "None"), ("line", "Line"), ("double", "Double line"), ("dots", "Dots"),
                 ("corners", "Corners only")]),
        shape_choice("border_style", "Border style", "raised", [("raised", "Raised"), ("engraved", "Engraved")],
                {"border": ["line", "double", "dots", "corners"]}),
        shape_number("border_width", "Border width", 2.0, 0.8, 15, 0.2, show_if={"border": ["line", "double", "dots", "corners"]}),
        shape_number("border_gap", "Border distance from the edge", 3.0, 0, 30, 0.5,
                show_if={"border": ["line", "double", "dots", "corners"]}),
        shape_number("border_height", "Border height or depth", 1.2, 0.2, 10, 0.2,
                show_if={"border": ["line", "double", "dots", "corners"]}),
        shape_choice("background", "Background", "none",
                [("none", "Smooth"), ("panel", "Sunken panel"), ("planks", "Wooden planks"), ("grain", "Wood grain"),
                 ("bricks", "Bricks"), ("honeycomb", "Honeycomb"), ("stripes", "Diagonal lines"), ("grid", "Squares"),
                 ("dots", "Dots")]),
        shape_number("background_depth", "Background depth", 1.0, 0.2, 6, 0.2, show_if={"background": ["panel"] + _PATTERNS}),
        shape_number("pattern_size", "Pattern size", 6, 2.5, 40, 0.5, show_if={"background": _PATTERNS}),
        shape_number("pattern_line", "Pattern line width", 1.0, 0.5, 5, 0.1, show_if={"background": _PATTERNS}),
    ) + shape_grouped(
        "Mounting",
        {**shape_choice("mount", "Mounting", "screws",
                   [("none", "None"), ("screws", "Screw holes"), ("keyhole", "Hidden keyhole slots"),
                    ("tape", "Double-sided tape"), ("magnets", "Magnets in the back"), ("hang", "Holes for a cord or chain"),
                    ("stand", "Desk stand"), ("stake", "Garden stake")]),
         "fills": {"keyhole": {"thickness": 7.0, "hole_layout": "top_2"}, "hang": {"hole_layout": "top_2"},
                   "magnets": {"hole_layout": "corners"}, "screws": {"hole_layout": "sides"}}},
        shape_choice("hole_layout", "Hole positions", "sides",
                [("sides", "Left and right"), ("corners", "Four corners"), ("top_1", "One at the top"),
                 ("top_2", "Two at the top"), ("top_bottom", "Top and bottom")], _HOLED),
        shape_number("screw_diameter", "Screw diameter", 4.0, 2, 8, 0.1, show_if=_SCREWED),
        shape_choice("screw_head", "Screw head", "countersunk",
                [("countersunk", "Countersunk"), ("pan", "Round or pan head"), ("none", "Plain hole")],
                {"mount": ["screws"]}),
        shape_number("head_diameter", "Screw head diameter", 8.0, 3, 18, 0.1, show_if=_SCREWED),
        shape_number("head_height", "Screw head height", 2.8, 0.8, 8, 0.1, show_if=_SCREWED),
        shape_number("hole_edge", "Material around the holes", 2.5, 1.2, 40, 0.5, show_if=_HOLED),
        shape_number("tape_width", "Tape width", 19, 6, 60, 1, show_if={"mount": ["tape"]}),
        {**shape_number("tape_depth", "Recess for the tape", 0.6, 0.2, 3, 0.1, show_if={"mount": ["tape"]}),
         "hint": "Make it a little less than the tape thickness so the tape touches the wall."},
        shape_number("magnet_diameter", "Magnet diameter", 10, 3, 30, 0.5, show_if={"mount": ["magnets"]}),
        shape_number("magnet_thickness", "Magnet thickness", 2, 0.8, 8, 0.1, show_if={"mount": ["magnets"]}),
        shape_number("cord_diameter", "Hole diameter", 5, 2, 20, 0.5, show_if={"mount": ["hang"]}),
        shape_number("stand_angle", "Lean back", 12, 0, 30, 1, "°", {"mount": ["stand"]}),
        shape_number("stake_length", "Stake length", 90, 30, 250, 5, show_if={"mount": ["stake"]}),
        shape_number("stake_width", "Stake width", 16, 8, 40, 1, show_if={"mount": ["stake"]}),
    )
    known = {f["key"] for f in fields}
    if set(defaults) - known:
        raise ValueError(f"Unknown sign fields: {sorted(set(defaults) - known)}")
    return [{**f, "default": defaults[f["key"]]} if f["key"] in defaults else f for f in fields]


def _preset(name, **params):
    return {"name": name, "params": params}


def _sign_part(part_id, name, hint, icon, defaults, presets):
    return {"id": part_id, "family": "Signs", "name": name, "hint": hint, "icon": icon,
            "fields": _sign_fields(**defaults), "presets": presets, "check": _sign_check,
            "build": lambda p: _sign_items(name, p)}


SIGN_PARTS = [
    _sign_part(
        "signboard", "Signboard", "Your own text, symbols and imported shapes on a board for a wall, door, desk or garden.",
        '<rect x="6" y="12" width="36" height="22" rx="4"/><path d="M14 27v-8M14 23h6M20 19v8M26 19h8M26 23h6M26 27h8"/>',
        {"art_position": "above", "art": _symbol("flower"), "art_profile": "rounded", "art_height": 2.4, "height": 100},
        [
            _preset("Open sign", text="OPEN", art_position="none", detail_1="Come on in", board="ribbon", width=200,
                    height=80, border_gap=3.5, mount="hang", hole_layout="top_2"),
            _preset("House number", text="24", art_position="none", detail_1="Maple Street", board="arch", width=150,
                    height=130, border="double", border_width=1.8, art_height=2.0),
            _preset("Restroom", text="Restroom", art=_symbol("human-male-female-child"), art_position="above",
                    art_scale=180, art_profile="flat", art_height=1.6, board="tag", width=120, height=120, mount="tape"),
            _preset("Wooden garden sign", text="Herb Garden", art=_symbol("sprout"), art_position="left", board="cut",
                    width=190, height=70, background="planks", mount="stake", border="none", thickness=5.0),
            _preset("Direction arrow", text="Parking", art=_symbol("car"), art_position="left", art_profile="flat",
                    art_height=1.6, board="arrow_right", width=210, height=75, corner_radius=4),
            _preset("Warning", text="CAUTION", detail_1="Hot surface", art=_symbol("alert"), art_position="left",
                    art_profile="flat", art_height=1.6, board="tag", width=190, height=70, border="line", border_gap=0,
                    border_width=3),
            _preset("Brick wall", text="THE WORKSHOP", art=_symbol("tools"), art_position="both", board="tag",
                    width=220, height=80, background="bricks", pattern_size=9, corner_radius=3),
            _preset("Cloud for a child's room", text="Sweet dreams", art=_symbol("moon-waning-crescent"),
                    art_position="above", art_profile="domed", art_height=5, board="art", board_art=_symbol("cloud"),
                    width=200, height=140, border_gap=0, border_width=2.5, mount="keyhole", hole_layout="sides",
                    thickness=7.0),
        ]),
    _sign_part(
        "nameboard", "Nameboard", "A name with details such as a title, address or phone number, to screw or stick on a wall.",
        '<path d="M10 12h28a4 4 0 0 0 4 4v16a4 4 0 0 0-4 4H10a4 4 0 0 0-4-4V16a4 4 0 0 0 4-4z"/><path d="M15 21h18M19 27h10"/>',
        {"text": "The Millers", "detail_1": "24 Maple Street", "divider": "diamond", "board": "plaque", "width": 190,
         "height": 90, "corner_radius": 10, "border": "double", "border_width": 1.6, "mount": "tape", "small_size": 40},
        [
            _preset("Family house", text="The Millers", text_above="Welcome", detail_1="24 Maple Street",
                    art=_symbol("home"), art_position="left", art_profile="rounded", art_height=2.4, width=220, height=95,
                    mount="screws"),
            _preset("Office door", text="Anna Miller", detail_1="Head of Design", detail_2="Room 204", board="tag",
                    corner_radius=3, border="none", divider="line", align="left", width=180, height=65, thickness=3.0),
            _preset("Doctor's practice", text="Dr. Anna Miller", detail_1="General Practice", detail_2="Mon-Fri 9:00-17:00",
                    detail_3="Tel. 555 0100", art=_symbol("stethoscope"), art_position="left", board="tag", corner_radius=6,
                    border="line", width=240, height=100, small_size=50, mount="screws", hole_layout="corners"),
            _preset("Classic engraved", text="Miller", text_above="Family", detail_1="Est. 2012", board="plaque",
                    style="inlay", depth=0.8, border="double", border_style="engraved", border_height=0.8, width=170,
                    height=95),
            _preset("Raised on a sunken panel", text="Anna & Tom", detail_1="Apartment 7", board="oval", border="line",
                    border_width=3, border_gap=0, background="panel", background_depth=1.2, width=180, height=100,
                    mount="magnets", hole_layout="sides"),
            _preset("Wood look", text="The Millers", detail_1="Est. 2012", art=_symbol("tree"), art_position="both",
                    art_profile="rounded", art_height=2.4, background="planks", board="cut", border="corners", width=220,
                    height=90, mount="screws"),
            _preset("Desk name plate", text="Anna Miller", detail_1="Head of Design", board="tag", corner_radius=4,
                    border="line", width=180, height=60, mount="stand"),
        ]),
]
