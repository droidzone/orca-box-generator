"""Exact solid modeller for functional parts (pure numpy and Python).

    s = FpSolid()
    s.add(s.box(0, 40, 0, 20, 0, 4))
    s.cut(s.cylinder("z", (20, 10), 2.2, -1, 5))
    mesh = s.mesh("plate")

A solid is an ordered list of convex pieces that add or remove material, and the last
piece containing a point decides whether it is solid.  The surface therefore follows
by clipping every face against the other convex pieces: flat faces stay exact, meshes
stay small (thousands of triangles), and pieces may share faces or overlap freely.

Rules for callers: let cutters stick out past the surface they open, and do not let two
bodies touch along a single edge or point (that is not a printable solid).
Shapes are lists of pieces, so ``fp_move`` can rotate or move them before use.
"""

from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np

from .mesh_generator import MeshData
from .parts_core import fp_mesh

_EPS = 1e-6      # distance at which a point counts as lying on a plane, mm
# Vertices closer than this are the same vertex, mm.  Nearly coincident curves can
# leave slivers between two sizes; the next size then absorbs them.
_WELDS = (2e-5, 1e-4, 5e-4, 2e-3)


class FpPiece:
    """A convex polyhedron: outward faces as vertex loops, and their planes."""

    __slots__ = ("faces", "planes", "lo", "hi")

    def __init__(self, faces: list[list[tuple[float, float, float]]]):
        self.faces = [f for f in faces if len(f) >= 3]
        self.planes = [_plane_of(f) for f in self.faces]
        pts = [p for f in self.faces for p in f]
        self.lo = tuple(min(p[i] for p in pts) for i in range(3))
        self.hi = tuple(max(p[i] for p in pts) for i in range(3))


def _plane_of(face):
    # Newell's method: stable for polygons with nearly collinear corners.
    nx = ny = nz = cx = cy = cz = 0.0
    for (ax, ay, az), (bx, by, bz) in zip(face, face[1:] + face[:1]):
        nx += (ay - by) * (az + bz)
        ny += (az - bz) * (ax + bx)
        nz += (ax - bx) * (ay + by)
        cx, cy, cz = cx + ax, cy + ay, cz + az
    size = math.sqrt(nx * nx + ny * ny + nz * nz)
    if size < 1e-12:
        raise ValueError("Degenerate extraction; use a larger feature.")
    nx, ny, nz = nx / size, ny / size, nz / size
    n = len(face)
    return nx, ny, nz, (nx * cx + ny * cy + nz * cz) / n


def _split(poly, plane):
    """(part inside the half space, part outside).  A polygon in the plane is inside."""
    nx, ny, nz, d = plane
    dist = [nx * p[0] + ny * p[1] + nz * p[2] - d for p in poly]
    if max(dist) <= _EPS:
        return poly, None
    if min(dist) >= -_EPS:
        return None, poly
    inner, outer = [], []
    for i, p in enumerate(poly):
        q, a, b = poly[i - 1], dist[i - 1], dist[i]
        if (a > _EPS and b < -_EPS) or (a < -_EPS and b > _EPS):
            # Same operand order from both sides of an edge gives the same point.
            if q < p:
                t = a / (a - b)
                x = (q[0] + t * (p[0] - q[0]), q[1] + t * (p[1] - q[1]), q[2] + t * (p[2] - q[2]))
            else:
                t = b / (b - a)
                x = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]), p[2] + t * (q[2] - p[2]))
            inner.append(x)
            outer.append(x)
        if b <= _EPS:
            inner.append(p)
        if b >= -_EPS:
            outer.append(p)
    return (inner if len(inner) >= 3 else None), (outer if len(outer) >= 3 else None)


def _clip(poly, normal, piece, owner_later: bool):
    """Split a face fragment by a convex piece: (inside part or None, outside parts).

    A fragment lying in one of the piece's faces belongs to the later piece; seen from
    the later piece, an earlier piece only counts when it is on the outer side.
    """
    inside, outside = poly, []
    for plane in piece.planes:
        same = normal[0] * plane[0] + normal[1] * plane[1] + normal[2] * plane[2]
        if abs(same) > 1 - 1e-9:
            offset = max(abs(plane[0] * p[0] + plane[1] * p[1] + plane[2] * p[2] - plane[3]) for p in inside)
            if offset <= _EPS:
                if same > 0 and not owner_later:
                    return None, [poly]
                continue
        kept, out = _split(inside, plane)
        if out is not None:
            outside.append(out)
        if kept is None:
            return None, [poly]
        inside = kept
    return inside, outside


def _apart(lo, hi, piece):
    return any(lo[i] > piece.hi[i] + _EPS or hi[i] < piece.lo[i] - _EPS for i in range(3))


def _bounds(poly):
    xs, ys, zs = zip(*poly)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


# 2D helpers -----------------------------------------------------------------------
def _area2(pts) -> float:
    return sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(pts, pts[1:] + pts[:1]))


def _clean_loop(points) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for p in points:
        q = (float(p[0]), float(p[1]))
        if not pts or math.hypot(q[0] - pts[-1][0], q[1] - pts[-1][1]) > 1e-4:
            pts.append(q)
    while len(pts) > 1 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= 1e-4:
        pts.pop()
    changed = True
    while changed and len(pts) > 3:  # drop collinear corners
        changed = False
        for i in range(len(pts)):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            span = math.hypot(c[0] - a[0], c[1] - a[1])
            if span > 1e-9 and abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / span < 1e-6:
                del pts[i]
                changed = True
                break
    if len(pts) < 3:
        raise ValueError("Degenerate extraction; use a larger feature.")
    return pts if _area2(pts) > 0 else pts[::-1]


def _turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])


def _is_convex(pts) -> bool:
    return all(_turn(pts[i - 1], pts[i], pts[(i + 1) % len(pts)]) > 0 for i in range(len(pts)))


def _convex_parts(pts: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """Convex polygons covering a simple counter-clockwise polygon."""
    if _is_convex(pts):
        return [pts]
    index = list(range(len(pts)))
    parts: list[list[int]] = []
    while len(index) > 3:
        best = None
        for i in range(len(index)):
            a, b, c = index[i - 1], index[i], index[(i + 1) % len(index)]
            pa, pb, pc = pts[a], pts[b], pts[c]
            if _turn(pa, pb, pc) <= 1e-12:
                continue
            if any(_turn(pa, pb, pts[k]) >= -1e-12 and _turn(pb, pc, pts[k]) >= -1e-12 and _turn(pc, pa, pts[k]) >= -1e-12
                   for k in index if k not in (a, b, c)):
                continue
            sides = [math.dist(pa, pb), math.dist(pb, pc), math.dist(pc, pa)]
            quality = _turn(pa, pb, pc) / max(sides) ** 2
            if best is None or quality > best[0]:
                best = (quality, i, [a, b, c])
        if best is None:
            raise ValueError("The outline crosses itself. Change one of the sizes slightly.")
        parts.append(best[2])
        del index[best[1]]
    parts.append(index)
    # Merge neighbours across a shared edge while the result stays convex.
    merged = True
    while merged:
        merged = False
        owner = {(p[i - 1], p[i]): (n, i) for n, p in enumerate(parts) for i in range(len(p))}
        for (a, b), (n, i) in owner.items():
            other = owner.get((b, a))
            if other is None or other[0] == n:
                continue
            m, j = other
            p, q = parts[n], parts[m]
            joined = p[i:] + p[:i] + (q[j:] + q[:j])[1:-1]
            if _is_convex([pts[k] for k in joined]):
                parts[n] = joined
                del parts[m]
                merged = True
                break
    return [[pts[k] for k in p] for p in parts]


def fp_circle_segments(r: float) -> int:
    """Facets of a full circle: 0.02 mm chord error, between 24 and 160, multiple of 4."""
    n = math.pi / math.acos(max(0.0, 1 - 0.02 / max(r, 0.05)))
    return int(min(160, max(24, 4 * math.ceil(n / 4))))


def fp_arc(cx: float, cy: float, r: float, a0: float, a1: float) -> list[tuple[float, float]]:
    """Points on an arc from a0 to a1 degrees, both ends included."""
    n = max(2, int(math.ceil(abs(a1 - a0) / 360 * fp_circle_segments(r))))
    return [(cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))) for a in np.linspace(a0, a1, n + 1)]


def fp_rounded(points: Sequence[tuple[float, float]], radius: float | Sequence[float]) -> list[tuple[float, float]]:
    """Round the corners of a polygon (inner and outer).  radius: one, or one per corner."""
    pts = [(float(x), float(y)) for x, y in points]
    radii = [float(radius)] * len(pts) if isinstance(radius, (int, float)) else [float(r) for r in radius]
    out: list[tuple[float, float]] = []
    for i, b in enumerate(pts):
        a, c, r = pts[i - 1], pts[(i + 1) % len(pts)], radii[i]
        la, lc = math.dist(a, b), math.dist(b, c)
        if r <= 0.01 or la < 1e-9 or lc < 1e-9:
            out.append(b)
            continue
        u, w = ((a[0] - b[0]) / la, (a[1] - b[1]) / la), ((c[0] - b[0]) / lc, (c[1] - b[1]) / lc)
        half = math.acos(max(-1.0, min(1.0, u[0] * w[0] + u[1] * w[1]))) / 2
        if half < 0.02 or half > math.pi / 2 - 0.01:
            out.append(b)
            continue
        cut = min(r / math.tan(half), 0.499 * la, 0.499 * lc)
        r = cut * math.tan(half)
        k = r / math.sin(half) / math.hypot(u[0] + w[0], u[1] + w[1])
        cx, cy = b[0] + (u[0] + w[0]) * k, b[1] + (u[1] + w[1]) * k
        start = math.atan2(b[1] + u[1] * cut - cy, b[0] + u[0] * cut - cx)
        end = math.atan2(b[1] + w[1] * cut - cy, b[0] + w[0] * cut - cx)
        sweep = (end - start + math.pi) % (2 * math.pi) - math.pi
        out += fp_arc(cx, cy, r, math.degrees(start), math.degrees(start + sweep))
    return out


def fp_strip(path: Sequence[tuple[float, float]], thickness: float, round_ends: bool = True) -> list[tuple[float, float]]:
    """Outline of a band of constant thickness along a 2D path (bends wider than half
    the thickness; draw them with fp_arc or fp_rounded)."""
    pts = [(float(x), float(y)) for x, y in path]
    pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 1e-4]
    r = thickness / 2
    directions = [((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b)) for a, b in zip(pts, pts[1:])]
    left, right = [], []
    for i, p in enumerate(pts):
        d0, d1 = directions[max(0, i - 1)], directions[min(i, len(directions) - 1)]
        nx, ny = -(d0[1] + d1[1]), d0[0] + d1[0]
        size = math.hypot(nx, ny)
        nx, ny = nx / size, ny / size
        k = r / max(0.35, nx * -d0[1] + ny * d0[0])
        left.append((p[0] + nx * k, p[1] + ny * k))
        right.append((p[0] - nx * k, p[1] - ny * k))
    end, start = [], []
    if round_ends:
        a = math.degrees(math.atan2(directions[-1][1], directions[-1][0]))
        end = fp_arc(*pts[-1], r, a - 90, a + 90)[1:-1]
        a = math.degrees(math.atan2(directions[0][1], directions[0][0]))
        start = fp_arc(*pts[0], r, a + 90, a + 270)[1:-1]
    return right + end + left[::-1] + start


# Shapes ---------------------------------------------------------------------------
def _place(axis: str, u: float, w: float, k: float) -> tuple[float, float, float]:
    """2D coordinates are the two other axes in x, y, z order."""
    return (k, u, w) if axis == "x" else (u, k, w) if axis == "y" else (u, w, k)


def _frustum(axis: str, bottom, top, lo: float, hi: float) -> FpPiece:
    """Convex piece between two loops with matching corners (both counter-clockwise)."""
    n = len(bottom)
    a = [_place(axis, *p, lo) for p in bottom]
    b = [_place(axis, *p, hi) for p in top]
    faces = [a[::-1], b] + [[a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]] for i in range(n)]
    if axis == "y":  # (x, z) seen along y is left-handed
        faces = [f[::-1] for f in faces]
    return FpPiece(faces)


def fp_move(shape: list[FpPiece], matrix) -> list[FpPiece]:
    """Rotated and moved copy of a shape (4x4 matrix, e.g. from fp_pose)."""
    m = np.asarray(matrix, dtype=float)
    return [FpPiece([[tuple(q) for q in (np.asarray(f) @ m[:3, :3].T + m[:3, 3]).tolist()] for f in piece.faces])
            for piece in shape]


class FpSolid:
    def __init__(self):
        self._pieces: list[tuple[bool, FpPiece]] = []

    def add(self, *shapes) -> "FpSolid":
        self._pieces += [(True, piece) for shape in shapes for piece in shape]
        return self

    def cut(self, *shapes) -> "FpSolid":
        self._pieces += [(False, piece) for shape in shapes for piece in shape]
        return self

    # Shapes ------------------------------------------------------------------------
    @staticmethod
    def box(x0, x1, y0, y1, z0, z1):
        return [_frustum("z", [(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
                         [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)]

    @staticmethod
    def cylinder(axis: str, center: Sequence[float], r: float, lo: float, hi: float, segments: int | None = None):
        return FpSolid.cone(axis, center, r, r, lo, hi, segments)

    @staticmethod
    def cone(axis: str, center: Sequence[float], r0: float, r1: float, lo: float, hi: float,
             segments: int | None = None):
        """Cylinder or cone: radius r0 at ``lo``, r1 at ``hi``.  center: the two
        coordinates across the axis, in x, y, z order."""
        n = segments or fp_circle_segments(max(r0, r1))
        ring = [(math.cos(2 * math.pi * (i + 0.5) / n), math.sin(2 * math.pi * (i + 0.5) / n)) for i in range(n)]
        r0, r1 = max(r0, 0.01), max(r1, 0.01)
        return [_frustum(axis, [(center[0] + r0 * c, center[1] + r0 * s) for c, s in ring],
                         [(center[0] + r1 * c, center[1] + r1 * s) for c, s in ring], lo, hi)]

    @staticmethod
    def revolve(axis: str, center: Sequence[float], profile: Sequence[tuple[float, float]],
                segments: int | None = None):
        """Solid of revolution from (radius, position along the axis) points, position
        rising.  Good for domes, chamfers and grooves; radii must be above zero."""
        n = segments or fp_circle_segments(max(r for r, _ in profile))
        return [piece for (r0, a), (r1, b) in zip(profile, profile[1:]) if b - a > 1e-4
                for piece in FpSolid.cone(axis, center, r0, r1, a, b, n)]

    @staticmethod
    def sphere(center: Sequence[float], r: float):
        n = max(6, fp_circle_segments(r) // 4)
        angles = [math.pi * (i / (2 * n)) for i in range(2 * n + 1)]
        return FpSolid.revolve("z", center[:2], [(max(0.02, r * math.sin(a)), center[2] - r * math.cos(a)) for a in angles],
                               fp_circle_segments(r))

    @staticmethod
    def prism(axis: str, points: Sequence[tuple[float, float]], lo: float, hi: float):
        """Any simple polygon extruded along an axis."""
        return [_frustum(axis, part, part, lo, hi) for part in _convex_parts(_clean_loop(points))]

    @staticmethod
    def bevelled(axis: str, points: Sequence[tuple[float, float]], lo: float, hi: float,
                 bevel_lo: float = 0.0, bevel_hi: float = 0.0):
        """Convex polygon extruded along an axis with 45 degree edges at the ends."""
        pts = _clean_loop(points)
        if not _is_convex(pts):
            raise ValueError("bevelled() needs a convex outline.")

        def inset(d):
            out = []
            for i, b in enumerate(pts):
                a, c = pts[i - 1], pts[(i + 1) % len(pts)]
                n0 = ((b[1] - a[1]) / math.dist(a, b), (a[0] - b[0]) / math.dist(a, b))
                n1 = ((c[1] - b[1]) / math.dist(b, c), (b[0] - c[0]) / math.dist(b, c))
                k = d / (1 + n0[0] * n1[0] + n0[1] * n1[1])
                out.append((b[0] - (n0[0] + n1[0]) * k, b[1] - (n0[1] + n1[1]) * k))
            return out

        pieces = []
        if bevel_lo > 0:
            pieces.append(_frustum(axis, inset(bevel_lo), pts, lo, lo + bevel_lo))
        pieces.append(_frustum(axis, pts, pts, lo + bevel_lo, hi - bevel_hi))
        if bevel_hi > 0:
            pieces.append(_frustum(axis, pts, inset(bevel_hi), hi - bevel_hi, hi))
        return pieces

    # Result ----------------------------------------------------------------------
    def _surface(self) -> list[list[tuple[float, float, float]]]:
        pieces = self._pieces
        surface = []
        for i, (solid, piece) in enumerate(pieces):
            near = [(k, s, p) for k, (s, p) in enumerate(pieces) if k != i and not _apart(piece.lo, piece.hi, p)]
            later = [p for k, _, p in near if k > i]
            earlier = [(s, p) for k, s, p in reversed(near) if k < i]
            for face, normal in zip(piece.faces, piece.planes):
                fragments = [face]
                for other in later:  # a later piece decides everything it contains
                    out = []
                    for f in fragments:
                        out += [f] if _apart(*_bounds(f), other) else _clip(f, normal, other, True)[1]
                    fragments = out
                    if not fragments:
                        break
                for was_solid, other in earlier:  # what is just outside this face?
                    rest = []
                    for f in fragments:
                        if _apart(*_bounds(f), other):
                            rest.append(f)
                            continue
                        inside, outside = _clip(f, normal, other, False)
                        rest += outside
                        if inside is not None and was_solid != solid:
                            surface.append(inside if solid else inside[::-1])
                    fragments = rest
                if solid:
                    surface += fragments
        return surface

    def mesh(self, part: str = "") -> MeshData:
        """Closed, outward-facing triangle mesh."""
        surface = self._surface()
        if not surface:
            raise ValueError("The geometry does not contain a solid.")
        for weld in _WELDS:
            vertices, loops = _weld_loops(surface, weld)
            loops = _match_edges(vertices, loops, weld)
            triangles = _cancel_pairs([t for loop in loops for t in _triangles(vertices, loop, weld)])
            if _edges_pair_up(triangles, len(vertices)):
                break
        used, inverse = np.unique(triangles, return_inverse=True)
        return fp_mesh(vertices[used], inverse.reshape(-1, 3), part, 0.02)


def _cancel_pairs(triangles: list[tuple[int, int, int]]) -> np.ndarray:
    """Drop degenerate triangles and pairs that face each other."""
    seen: dict[tuple[int, ...], list[tuple[int, int, int]]] = {}
    for t in triangles:
        if len(set(t)) == 3:
            stack = seen.setdefault(tuple(sorted(t)), [])
            k = t.index(min(t))
            turned = (t[k], t[(k + 1) % 3], t[(k + 2) % 3])
            opposite = (turned[0], turned[2], turned[1])
            if opposite in stack:
                stack.remove(opposite)
            else:
                stack.append(turned)
    return np.array([t for stack in seen.values() for t in stack], dtype=np.int64).reshape(-1, 3)


def _edges_pair_up(t: np.ndarray, count: int) -> bool:
    if not len(t):
        return False
    edges = np.concatenate((t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]))
    ahead, back = np.sort(edges[:, 0] * count + edges[:, 1]), np.sort(edges[:, 1] * count + edges[:, 0])
    return bool(np.array_equal(ahead, back) and np.all(np.diff(ahead) > 0))


def _weld_loops(surface, weld: float) -> tuple[np.ndarray, list[list[int]]]:
    points = np.array([p for f in surface for p in f], dtype=float)
    # Cluster along a sweep: compare each point with the few before it in x.
    order = np.lexsort((points[:, 2], points[:, 1], np.round(points[:, 0], 6)))
    label = np.arange(len(points))
    cells: dict[tuple[int, int, int], list[int]] = {}
    size = weld * 4
    for i in order.tolist():
        x, y, z = points[i]
        fx, fy, fz = x / size, y / size, z / size
        found = None
        for cx in {math.floor(fx - 0.25), math.floor(fx + 0.25)}:
            for cy in {math.floor(fy - 0.25), math.floor(fy + 0.25)}:
                for cz in {math.floor(fz - 0.25), math.floor(fz + 0.25)}:
                    for j in cells.get((cx, cy, cz), ()):
                        q = points[j]
                        if abs(q[0] - x) < weld and abs(q[1] - y) < weld and abs(q[2] - z) < weld:
                            found = j
        if found is None:
            cells.setdefault((math.floor(fx), math.floor(fy), math.floor(fz)), []).append(i)
        else:
            label[i] = found
    used, inverse = np.unique(label, return_inverse=True)
    loops, at = [], 0
    ids = inverse.tolist()
    for f in surface:
        loop = ids[at:at + len(f)]
        at += len(f)
        loop = [a for i, a in enumerate(loop) if a != loop[i - 1]]
        if len(set(loop)) >= 3:
            loops.append(loop)
    return points[used], loops


def _match_edges(vertices: np.ndarray, loops: list[list[int]], weld: float) -> list[list[int]]:
    """Insert vertices of neighbouring faces that lie on an edge, so edges pair up."""
    directed = {(a, b) for loop in loops for a, b in zip(loop, loop[1:] + loop[:1])}
    open_edges = [e for e in directed if (e[1], e[0]) not in directed and e[0] < e[1]]
    open_edges += [(b, a) for a, b in directed if (b, a) not in directed and a > b]
    on_edge: dict[tuple[int, int], list[int]] = {}
    candidates = np.array(sorted({v for e in open_edges for v in e}), dtype=int)
    if not len(candidates):
        return loops
    pts = vertices[candidates]
    order = np.argsort(pts[:, 0], kind="stable")
    candidates, pts = candidates[order], pts[order]
    tol = weld * 1.5
    for a, b in set(open_edges):
        p, q = vertices[a], vertices[b]
        lo, hi = np.minimum(p, q) - tol, np.maximum(p, q) + tol
        i0, i1 = np.searchsorted(pts[:, 0], (lo[0], hi[0]))
        window = pts[i0:i1]
        near = np.flatnonzero((window[:, 1] >= lo[1]) & (window[:, 1] <= hi[1])
                              & (window[:, 2] >= lo[2]) & (window[:, 2] <= hi[2]))
        if len(near) <= 2:
            continue
        d = q - p
        length = float(np.linalg.norm(d))
        rel = window[near] - p
        t = rel @ d / length
        off = np.linalg.norm(rel - np.outer(t / length, d), axis=1)
        good = (off < tol) & (t > weld) & (t < length - weld)
        hits = [(tt, int(candidates[i0 + n])) for tt, n in zip(t[good], near[good]) if int(candidates[i0 + n]) not in (a, b)]
        if hits:
            on_edge[(a, b)] = [v for _, v in sorted(hits)]
    out = []
    for loop in loops:
        full = []
        for a, b in zip(loop, loop[1:] + loop[:1]):
            full.append(a)
            if a < b:
                full += on_edge.get((a, b), [])
            else:
                full += on_edge.get((b, a), [])[::-1]
        out.append(full)
    return out


def _triangles(vertices: np.ndarray, loop: list[int], weld: float) -> list[tuple[int, int, int]]:
    """Triangles of a convex loop that may have points along its straight edges."""
    if len(loop) == 3:
        return [tuple(loop)]
    pts = vertices[loop]
    normal = np.zeros(3)
    for i in range(1, len(loop) - 1):
        normal += np.cross(pts[i] - pts[0], pts[i + 1] - pts[0])
    size = float(np.linalg.norm(normal))
    if size < 1e-12:
        return _collapsed(loop)
    axis = int(np.argmax(np.abs(normal)))
    keep = [k for k in range(3) if k != axis]
    q = pts[:, keep].tolist()
    if (normal[axis] < 0) != (axis == 1):
        q = [(-x, y) for x, y in q]
    index = list(range(len(loop)))
    out = []
    while len(index) > 3:
        best = None
        for i in range(len(index)):
            a, b, c = q[index[i - 1]], q[index[i]], q[index[(i + 1) % len(index)]]
            area = _turn(a, b, c)
            longest = max(math.dist(a, b), math.dist(b, c), math.dist(a, c))
            height = area / longest if longest else 0.0
            if height <= weld / 4:
                continue
            # Never cut an ear whose removal would leave only collinear points.
            rest = index[:i] + index[i + 1:]
            if not any(abs(_turn(q[rest[0]], q[rest[1]], q[k])) > weld / 4 for k in rest[2:]):
                continue
            score = height / longest
            if best is None or score > best[0]:
                best = (score, i)
        if best is None:
            break
        i = best[1]
        out.append((loop[index[i - 1]], loop[index[i]], loop[index[(i + 1) % len(index)]]))
        del index[i]
    if len(index) == 3:
        out.append(tuple(loop[k] for k in index))
        return out
    return out + _collapsed([loop[k] for k in index])


def _collapsed(loop: list[int]) -> list[tuple[int, int, int]]:
    """A loop without area contributes edges that already cancel each other."""
    return [(loop[0], loop[i], loop[i + 1]) for i in range(1, len(loop) - 1)]
