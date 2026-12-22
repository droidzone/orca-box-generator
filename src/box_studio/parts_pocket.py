"""Exact meshes for blocks with pockets (tool holders and custom-fit inserts).

A block is an outline extruded upwards; every pocket is a stack of rings going
down from the top face. The surface is written directly from those outlines, so
the mesh is closed and exact without a voxel grid or a general boolean. Pocket
outlines that need offsetting or merging come from a signed distance field
(:func:`offset_outline`), contoured with sub-sample accuracy.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .mesh_generator import MeshData
from .typography_geometry import ArtworkError, signed_area, simplify_closed, triangulate


class PocketError(ValueError):
    """A pocket block that cannot be built as asked; the text is user-facing."""


@dataclass
class Pocket:
    """Rings from the top face down: (z, CCW loop). ``islands`` are CW loops of
    solid left standing on the pocket floor up to the top face (letters)."""

    rings: list[tuple[float, np.ndarray]]
    islands: list[np.ndarray] = field(default_factory=list)


# --------------------------------------------------------------------------- outlines


def pocket_circle(cx, cy, r, tolerance=0.02):
    n = max(24, int(math.ceil(math.pi / math.acos(max(0.0, 1 - tolerance / max(r, 0.1))))))
    n = min(160, (n + 3) // 4 * 4)
    a = np.arange(n) * 2 * math.pi / n
    # Circumscribed, so the flats of the printed polygon never eat the clearance.
    k = r / math.cos(math.pi / n)
    return np.column_stack((cx + k * np.cos(a), cy + k * np.sin(a)))


def pocket_hex(cx, cy, across_flats):
    a = math.radians(30) + np.arange(6) * math.pi / 3
    r = across_flats / math.sqrt(3)
    return np.column_stack((cx + r * np.cos(a), cy + r * np.sin(a)))


def pocket_rect(cx, cy, width, length, radius=0.0, segments=None):
    hx, hy = width / 2, length / 2
    r = max(0.0, min(radius, hx - 0.01, hy - 0.01))
    if r < 0.02:
        return np.array([(cx - hx, cy - hy), (cx + hx, cy - hy), (cx + hx, cy + hy), (cx - hx, cy + hy)])
    n = segments or max(4, min(24, int(math.ceil(r * 3))))
    out = []
    for sx, sy, start in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for k in range(n + 1):
            a = math.radians(start + 90 * k / n)
            out.append((cx + sx * (hx - r) + r * math.cos(a), cy + sy * (hy - r) + r * math.sin(a)))
    return np.array(out)


def pocket_rect_distance(points, width, length, radius):
    """Signed distance to a centred rounded rectangle (negative inside)."""
    r = max(0.0, min(radius, width / 2, length / 2))
    qx = np.abs(points[:, 0]) - (width / 2 - r)
    qy = np.abs(points[:, 1]) - (length / 2 - r)
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def pocket_block_outline(width, length, height, radius):
    """Rings of a rounded block with a small foot chamfer against elephant's foot."""
    radius = min(radius, width / 2 - 0.01, length / 2 - 0.01)
    foot = 0.4 if radius >= 0.5 or radius < 0.02 else 0.0
    segments = max(4, min(24, int(math.ceil(radius * 3))))
    outer = pocket_rect(0, 0, width, length, radius, segments)
    if not foot:
        return [(0.0, outer), (height, outer)]
    inset = pocket_rect(0, 0, width - 2 * foot, length - 2 * foot, max(radius - foot, 0.0), segments)
    return [(0.0, inset), (foot, outer), (height, outer)]


# --------------------------------------------------------------------------- distance field


def pocket_distance(points, loop):
    """Signed distance of ``points`` to a closed outline (even-odd, negative inside)."""
    points = np.asarray(points, dtype=float)
    a = np.asarray(loop, dtype=float)
    b = np.roll(a, -1, axis=0)
    keep = ((b - a) ** 2).sum(axis=1) > 1e-18
    a, b = a[keep], b[keep]
    best = np.full(len(points), np.inf)
    inside = np.zeros(len(points), dtype=bool)
    x, y = points[:, 0], points[:, 1]
    for (ax, ay), (bx, by) in zip(a.tolist(), b.tolist()):
        dx, dy = bx - ax, by - ay
        px, py = x - ax, y - ay
        t = np.clip((px * dx + py * dy) / (dx * dx + dy * dy), 0.0, 1.0)
        np.minimum(best, (px - t * dx) ** 2 + (py - t * dy) ** 2, out=best)
        if ay != by:
            crosses = (ay > y) != (by > y)
            inside ^= crosses & (px < py * dx / dy)
    dist = np.sqrt(best)
    return np.where(inside, -dist, dist)


def _contour(values, x0, y0, h):
    """Closed zero contours of ``values`` (negative = inside); CCW around the inside."""
    v = np.where(values == 0, 1e-12, values)
    s = v < 0
    ny, nx = v.shape
    code = s[:-1, :-1] * 1 + s[:-1, 1:] * 2 + s[1:, 1:] * 4 + s[1:, :-1] * 8
    rows, cols = np.nonzero((code > 0) & (code < 15))
    # Cell edges: 0 bottom, 1 right, 2 top, 3 left; segments keep the inside on their left.
    table = {1: ((0, 3),), 2: ((1, 0),), 3: ((1, 3),), 4: ((2, 1),), 6: ((2, 0),), 7: ((2, 3),),
             8: ((3, 2),), 9: ((0, 2),), 11: ((1, 2),), 12: ((3, 1),), 13: ((0, 1),), 14: ((3, 0),)}

    def edge(r, c, e):
        return (("h", r, c), ("v", r, c + 1), ("h", r + 1, c), ("v", r, c))[e]

    following = {}
    for r, c in zip(rows.tolist(), cols.tolist()):
        k = int(code[r, c])
        if k in (5, 10):
            middle = v[r, c] + v[r, c + 1] + v[r + 1, c] + v[r + 1, c + 1] < 0
            if k == 5:
                segments = ((0, 1), (2, 3)) if middle else ((0, 3), (2, 1))
            else:
                segments = ((3, 0), (1, 2)) if middle else ((1, 0), (3, 2))
        else:
            segments = table[k]
        for a, b in segments:
            following[edge(r, c, a)] = edge(r, c, b)

    def point(key):
        kind, r, c = key
        p = v[r, c]
        q = v[r, c + 1] if kind == "h" else v[r + 1, c]
        t = p / (p - q)
        t = min(0.999, max(0.001, t))
        return (x0 + (c + t) * h, y0 + r * h) if kind == "h" else (x0 + c * h, y0 + (r + t) * h)

    loops = []
    while following:
        start, nxt = following.popitem()
        cycle = [start]
        while nxt != start:
            cycle.append(nxt)
            nxt = following.pop(nxt)
        loops.append(np.array([point(k) for k in cycle]))
    return loops


def pocket_field_outlines(function, low, high, step, levels, tolerance=0.02):
    """For each level, the largest closed outline of ``function(points) < level``."""
    pad = max(max(levels), 0.0) + 2 * step
    x0, y0 = low[0] - pad, low[1] - pad
    nx = int(math.ceil((high[0] + pad - x0) / step)) + 2
    ny = int(math.ceil((high[1] + pad - y0) / step)) + 2
    gx, gy = np.meshgrid(x0 + np.arange(nx) * step, y0 + np.arange(ny) * step)
    values = np.asarray(function(np.column_stack((gx.ravel(), gy.ravel())))).reshape(ny, nx)
    out = []
    for level in levels:
        loops = [l for l in _contour(values - level, x0, y0, step) if signed_area(l) > 0]
        if not loops:
            raise PocketError("The outline is too small to make a pocket from.")
        out.append(simplify_closed(max(loops, key=signed_area), tolerance))
    return out


# --------------------------------------------------------------------------- mesh


def pocket_block(outline: list[tuple[float, np.ndarray]], pockets: list[Pocket], part: str = "") -> MeshData:
    """Closed mesh of a block. ``outline``: (z, CCW loop) from bottom to top, equal counts."""
    vertices: list[np.ndarray] = []
    triangles: list[tuple[int, int, int]] = []
    count = 0

    def add(loop, z):
        nonlocal count
        vertices.append(np.column_stack((loop, np.full(len(loop), float(z)))))
        ids = list(range(count, count + len(loop)))
        count += len(loop)
        return ids

    def plane(outer, holes=()):
        points = np.concatenate(vertices)[:, :2]
        try:
            triangles.extend(triangulate(points, outer, holes))
        except ArtworkError as exc:
            raise PocketError("This layout could not be turned into a printable shape; change a size slightly.") from exc

    def wall(upper, lower):
        n = len(upper)
        for i in range(n):
            j = (i + 1) % n
            triangles.append((lower[i], upper[i], upper[j]))
            triangles.append((lower[i], upper[j], lower[j]))

    rings = [add(loop, z) for z, loop in outline]
    points = np.concatenate(vertices)[:, :2]
    triangles.extend((a, c, b) for a, b, c in triangulate(points, rings[0]))
    for lower, upper in zip(rings, rings[1:]):
        n = len(lower)
        for i in range(n):
            j = (i + 1) % n
            triangles.append((lower[i], lower[j], upper[j]))
            triangles.append((lower[i], upper[j], upper[i]))
    top_z = outline[-1][0]

    mouths = []
    for pocket in pockets:
        ids = None
        for k, (z, loop) in enumerate(pocket.rings):
            current = add(np.asarray(loop, dtype=float), z)
            if ids is None:
                mouths.append(current[::-1])
            elif len(current) == len(ids):
                wall(ids, current)
            else:
                plane(ids, [current[::-1]])
            ids = current
        floor_z = pocket.rings[-1][0]
        holes = []
        for island in pocket.islands:
            high, low = add(island, top_z), add(island, floor_z)
            wall(high, low)
            plane(high[::-1])
            holes.append(low)
        plane(ids, holes)
    plane(rings[-1], mouths)

    v = np.concatenate(vertices).astype(np.float64)
    t = np.asarray(triangles, dtype=np.int64)
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    normals = np.cross(b - a, c - a)
    volume = float(np.einsum("ij,ij->i", a, normals).sum() / 6.0)
    length = np.linalg.norm(normals, axis=1)
    normals = normals / np.maximum(length, 1e-30)[:, None]
    lo, hi = v.min(axis=0), v.max(axis=0)
    return MeshData(
        vertices=v.astype(np.float32), triangles=t.astype(np.int32), face_normals=normals.astype(np.float32),
        bounds_mm={"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
        volume_cm3=abs(volume) / 1000.0, part=part,
    )
