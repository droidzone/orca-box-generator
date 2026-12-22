"""Exact boolean modelling with convex primitives.

A part is an ordered list of convex solids that are added, cut or intersected.
Every primitive face is split along the planes of the solids it meets, and each
fragment is kept when material lies on exactly one of its sides.  The result is
a sharp-edged, closed mesh with no overlapping shells, whatever the angles.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np

_CLIP_EPS = 1e-7
_WELD = 5e-6
_PROBE = 1e-5


@dataclass(frozen=True)
class ConvexSolid:
    """Convex polyhedron: outward planes ``n.x = d`` and one polygon per plane."""

    normals: np.ndarray
    offsets: np.ndarray
    faces: tuple[np.ndarray, ...]
    open_faces: frozenset[int] = frozenset()

    @property
    def low(self) -> np.ndarray:
        return np.concatenate(self.faces).min(axis=0)

    @property
    def high(self) -> np.ndarray:
        return np.concatenate(self.faces).max(axis=0)

    def contains(self, points: np.ndarray) -> np.ndarray:
        return np.all(points @ self.normals.T <= self.offsets, axis=1)


def convex_polygon(points) -> np.ndarray:
    """Counter-clockwise convex hull of 2D points, without collinear points."""
    pts = sorted({(round(float(x), 9), round(float(y), 9)) for x, y in points})
    if len(pts) < 3:
        raise ValueError("A convex outline needs at least three points.")

    def half(sequence):
        out: list[tuple[float, float]] = []
        for p in sequence:
            while len(out) > 1 and (
                (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])
            ) <= 1e-9:
                out.pop()
            out.append(p)
        return out[:-1]

    return np.array(half(pts) + half(reversed(pts)), dtype=float)


def convex_prism(outline, start: float, end: float, origin=(0, 0, 0),
                 u=(1, 0, 0), v=(0, 1, 0), open_sides: bool = False) -> ConvexSolid:
    """Extrude a convex outline given in the (u, v) frame along ``u x v``."""
    if end - start < 1e-6:
        raise ValueError("A prism needs a positive length.")
    poly = convex_polygon(outline)
    u, v, origin = (np.asarray(a, dtype=float) for a in (u, v, origin))
    w = np.cross(u, v)
    flat = origin + poly[:, :1] * u + poly[:, 1:] * v
    bottom, top = flat + start * w, flat + end * w
    faces = [bottom[::-1], top]
    normals = [-w, w]
    for i in range(len(poly)):
        j = (i + 1) % len(poly)
        faces.append(np.array([bottom[i], bottom[j], top[j], top[i]]))
        edge = flat[j] - flat[i]
        n = np.cross(edge, w)
        normals.append(n / np.linalg.norm(n))
    normals = np.array(normals)
    offsets = np.array([n @ f.mean(axis=0) for n, f in zip(normals, faces)])
    opened = frozenset(range(2, len(faces))) if open_sides else frozenset()
    return ConvexSolid(normals, offsets, tuple(faces), opened)


def convex_frustum(radius0: float, radius1: float, start: float, end: float, origin=(0, 0, 0),
                   u=(1, 0, 0), v=(0, 1, 0), count: int = 24) -> ConvexSolid:
    """Cone section along ``u x v`` with two positive radii."""
    base = convex_prism(circle_outline(1.0, count), start, end, origin, u, v)
    origin, axis = np.asarray(origin, dtype=float), np.cross(u, v).astype(float)
    faces, normals = [], []
    for face, normal in zip(base.faces, base.normals):
        t = (face - origin) @ axis
        radial = face - origin - t[:, None] * axis
        scale = np.where(t > (start + end) / 2, radius1, radius0)
        moved = origin + t[:, None] * axis + radial * scale[:, None]
        n = np.cross(moved[1] - moved[0], moved[2] - moved[0])
        faces.append(moved)
        normals.append(n / np.linalg.norm(n) if len(face) == 4 else normal)
    normals = np.array(normals)
    offsets = np.array([n @ f.mean(axis=0) for n, f in zip(normals, faces)])
    return ConvexSolid(normals, offsets, tuple(faces))


def convex_box(x0, x1, y0, y1, z0, z1) -> ConvexSolid:
    return convex_prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def circle_outline(radius: float, count: int = 48, cx: float = 0.0, cy: float = 0.0,
                   phase: float = 0.0) -> np.ndarray:
    a = phase + 2 * math.pi * np.arange(count) / count
    return np.column_stack((cx + radius * np.cos(a), cy + radius * np.sin(a)))


def rounded_rectangle(x0, x1, y0, y1, radius: float, steps: int = 8,
                      corners=(True, True, True, True)) -> np.ndarray:
    """Outline with chosen rounded corners, from (x0, y0) counter-clockwise."""
    radius = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
    signs = ((-1, -1), (1, -1), (1, 1), (-1, 1))
    out = []
    for k, (sx, sy) in enumerate(signs):
        x, y = (x0 if sx < 0 else x1), (y0 if sy < 0 else y1)
        if radius <= 1e-6 or not corners[k]:
            out.append((x, y))
            continue
        for a in np.linspace(math.pi + k * math.pi / 2, 1.5 * math.pi + k * math.pi / 2, steps + 1):
            out.append((x - sx * radius + radius * math.cos(a), y - sy * radius + radius * math.sin(a)))
    return np.array(out)


def _split(poly: np.ndarray, distance: np.ndarray):
    """Split a convex polygon by a plane into (inside, outside) parts."""
    inside, outside = [], []
    count = len(poly)
    for i in range(count):
        j = (i + 1) % count
        a, b = distance[i], distance[j]
        if a <= _CLIP_EPS:
            inside.append(poly[i])
        if a >= -_CLIP_EPS:
            outside.append(poly[i])
        if (a < -_CLIP_EPS and b > _CLIP_EPS) or (a > _CLIP_EPS and b < -_CLIP_EPS):
            # Always interpolate from the lower point so shared edges agree.
            p, q, s, t = poly[i], poly[j], a, b
            if tuple(p) > tuple(q):
                p, q, s, t = q, p, t, s
            cut = p + (q - p) * (s / (s - t))
            inside.append(cut)
            outside.append(cut)
    return (np.array(inside) if len(inside) > 2 else None,
            np.array(outside) if len(outside) > 2 else None)


def _split_by_solid(poly: np.ndarray, solid: ConvexSolid) -> list[np.ndarray]:
    distances = poly @ solid.normals.T - solid.offsets
    if np.any(distances.min(axis=0) >= -_CLIP_EPS) and not np.any(
        np.all(np.abs(distances) <= _CLIP_EPS, axis=0)
    ):
        return [poly]
    pieces = []
    rest = poly
    for n, d in zip(solid.normals, solid.offsets):
        distance = rest @ n - d
        if distance.max() <= _CLIP_EPS:
            continue
        if distance.min() >= -_CLIP_EPS:
            return [poly]
        rest, outer = _split(rest, distance)
        if outer is not None:
            pieces.append(outer)
        if rest is None:
            return [poly]
    return pieces + [rest]


def _weld(points: np.ndarray) -> np.ndarray:
    """Index of the representative vertex for every point."""
    order = np.lexsort((points[:, 2], points[:, 1], points[:, 0]))
    index = np.full(len(points), -1)
    xs = points[order, 0]
    ends = np.searchsorted(xs, xs + _WELD, side="right")
    for i, k in enumerate(order):
        if index[k] >= 0:
            continue
        index[k] = k
        near = order[i + 1:ends[i]]
        near = near[index[near] < 0]
        if len(near):
            index[near[np.all(np.abs(points[near] - points[k]) <= _WELD, axis=1)]] = k
    return index


def _simple_loops(ring: list[int]) -> list[list[int]]:
    """Split a ring that touches itself; slivers thinner than the weld vanish."""
    loops, path = [], []
    for k in ring:
        if k in path:
            at = path.index(k)
            loops.append(path[at:])
            path = path[:at]
        path.append(k)
    return [loop for loop in loops + [path] if len(loop) > 2]


def _triangulate(ids: list[int], points: list[np.ndarray], triangles: list) -> None:
    ring = np.array([points[i] for i in ids])
    before = ring - np.roll(ring, 1, axis=0)
    after = np.roll(ring, -1, axis=0) - ring
    turn = np.linalg.norm(np.cross(before, after), axis=1)
    if np.all(turn > 1e-6 * np.linalg.norm(before, axis=1) * np.linalg.norm(after, axis=1)):
        triangles.extend((ids[0], ids[i], ids[i + 1]) for i in range(1, len(ids) - 1))
        return
    corners = ring[turn > 1e-6 * np.linalg.norm(before, axis=1) * np.linalg.norm(after, axis=1)]
    if len(ids) == 3 or len(corners) < 3:
        triangles.extend((ids[0], ids[i], ids[i + 1]) for i in range(1, len(ids) - 1))
        return
    points.append(corners.mean(axis=0))
    centre = len(points) - 1
    triangles.extend((ids[i], ids[(i + 1) % len(ids)], centre) for i in range(len(ids)))


class ConvexModel:
    """Ordered boolean model; later steps act on everything before them."""

    def __init__(self) -> None:
        self.steps: list[tuple[str, ConvexSolid]] = []
        self.patches: list[tuple[np.ndarray, np.ndarray]] = []

    def add(self, *solids: ConvexSolid) -> "ConvexModel":
        self.steps += [("add", s) for s in solids]
        return self

    def cut(self, *solids: ConvexSolid) -> "ConvexModel":
        self.steps += [("cut", s) for s in solids]
        return self

    def keep(self, solid: ConvexSolid) -> "ConvexModel":
        """Intersect everything so far with ``solid``."""
        self.steps.append(("keep", solid))
        return self

    def patch(self, vertices: np.ndarray, triangles: np.ndarray) -> "ConvexModel":
        """Surface that replaces the open sides of a cut (a printed thread)."""
        self.patches.append((np.asarray(vertices, dtype=float), np.asarray(triangles)))
        return self

    def contains(self, points: np.ndarray) -> np.ndarray:
        state = np.zeros(len(points), dtype=bool)
        for op, solid in self.steps:
            inside = solid.contains(points)
            if op == "add":
                state |= inside
            elif op == "cut":
                state &= ~inside
            else:
                state &= inside
        return state

    def _fragments(self) -> list[np.ndarray]:
        solids = [s for _, s in self.steps]
        lows, highs = [s.low for s in solids], [s.high for s in solids]
        found, normals, owners, opened = [], [], [], []
        for i, solid in enumerate(solids):
            for f, face in enumerate(solid.faces):
                pieces = [face]
                lo, hi = face.min(axis=0) - 1e-6, face.max(axis=0) + 1e-6
                for j, other in enumerate(solids):
                    if j == i or np.any(lows[j] > hi) or np.any(highs[j] < lo):
                        continue
                    pieces = [q for p in pieces for q in _split_by_solid(p, other)]
                found += pieces
                normals += [solid.normals[f]] * len(pieces)
                owners += [i] * len(pieces)
                opened += [f in solid.open_faces] * len(pieces)
        normals = np.array(normals)
        owners = np.array(owners)
        centres = np.array([p.mean(axis=0) for p in found])
        front = self.contains(centres + _PROBE * normals)
        back = self.contains(centres - _PROBE * normals)
        keep = (front != back) & ~np.array(opened)
        # Coplanar faces of two solids give identical fragments: the first owns it.
        for j, solid in enumerate(solids):
            distance = centres @ solid.normals.T - solid.offsets
            on_face = np.all(distance <= 1e-6, axis=1) & np.any(np.abs(distance) <= 1e-6, axis=1)
            keep &= ~(on_face & (owners > j))
        return [found[i] if back[i] else found[i][::-1] for i in np.flatnonzero(keep)]

    def mesh(self) -> tuple[np.ndarray, np.ndarray]:
        """Closed triangle mesh as (vertices, faces)."""
        polygons = self._fragments()
        solid_count = len(polygons)
        inner_faces = []
        offset = 0
        for vertices, patch in self.patches:
            # Only triangles on the rim meet the rest of the part.
            edges = np.sort(np.concatenate((patch[:, [0, 1]], patch[:, [1, 2]], patch[:, [2, 0]])), axis=1)
            unique, counts = np.unique(edges, axis=0, return_counts=True)
            rim = np.isin(patch, unique[counts == 1]).any(axis=1)
            polygons += [vertices[t] for t in patch[rim]]
            inner_faces.append(patch[~rim] + offset)
            offset += len(vertices)
        sizes = [len(p) for p in polygons]
        raw = np.concatenate(polygons + [vertices for vertices, _ in self.patches])
        index = _weld(raw)
        starts = np.concatenate(([0], np.cumsum(sizes)))
        points = list(raw)
        used = np.unique(index[: starts[solid_count]])
        coords = raw[used]
        cache: dict[tuple[int, int], list[int]] = {}

        def between(a: int, b: int) -> list[int]:
            key = (a, b) if a < b else (b, a)
            if key not in cache:
                p, q = raw[key[0]], raw[key[1]]
                d = q - p
                length = np.linalg.norm(d)
                d = d / length
                box = np.all((coords >= np.minimum(p, q) - _WELD)
                             & (coords <= np.maximum(p, q) + _WELD), axis=1)
                near = np.flatnonzero(box)
                rel = coords[near] - p
                t = rel @ d
                off = np.linalg.norm(rel - t[:, None] * d, axis=1)
                hit = (off <= 2 * _WELD) & (t > _WELD) & (t < length - _WELD)
                hit &= (used[near] != key[0]) & (used[near] != key[1])
                cache[key] = [int(k) for k in used[near][hit][np.argsort(t[hit])]]
            return cache[key] if a < b else cache[key][::-1]

        triangles: list[tuple[int, int, int]] = []
        for n, start in enumerate(starts[:-1]):
            ids = [int(k) for k in index[start:starts[n + 1]]]
            ids = [k for i, k in enumerate(ids) if k != ids[i - 1]]
            if len(set(ids)) < 3:
                continue
            ring = []
            for i, a in enumerate(ids):
                ring += [a] + between(a, ids[(i + 1) % len(ids)])
            for loop in _simple_loops(ring):
                _triangulate(loop, points, triangles)
        first = int(starts[-1])
        faces = np.concatenate([np.array(triangles)] + [index[inner + first] for inner in inner_faces])
        kept, faces = np.unique(faces, return_inverse=True)
        faces = faces.reshape(-1, 3).astype(np.int32)
        a, b = (np.concatenate([faces[:, k] for k in order]).astype(np.int64)
                for order in ((0, 1, 2), (1, 2, 0)))
        forward = np.sort(a * len(kept) + b)
        if np.any(np.diff(forward) == 0) or not np.array_equal(forward, np.sort(b * len(kept) + a)):
            raise ValueError("The part did not close. Change one of its sizes slightly.")
        return np.array(points)[kept], faces
