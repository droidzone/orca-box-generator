"""Planar artwork to printable geometry for the Typography & Graphics Studio.

Artwork (glyph outlines today, SVG/QR later) arrives as closed polylines in
millimetres. It is rasterised with the non-zero rule, so overlapping contours,
overlapping glyphs and self-intersections union correctly, then traced back to
clean, non-crossing loops with their holes. Those loops are merged into a flat
face of an existing closed mesh as an embossed, engraved or inlay region:
the face is re-triangulated only inside a small window, so the rest of the
canonical mesh keeps its exact vertices and the result stays one watertight
shell without a general Boolean engine.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np


class ArtworkError(ValueError):
    """A placement problem the user can fix; carries a translatable code."""

    def __init__(self, code: str, message: str, **values):
        super().__init__(message.format(**values) if values else message)
        self.code = code
        self.values = values
        self.template = message


# ---------------------------------------------------------------------------
# curves


def flatten_path(commands, transform, tolerance):
    """Path commands to closed polylines; ``transform(x, y) -> (X, Y)`` in mm.

    ``tolerance`` is in the path's own units.
    """
    loops = []
    current = None
    tol = max(tolerance, 1e-9)

    def close():
        if current is not None and len(current) >= 3:
            loops.append(current)

    for cmd in commands:
        op = cmd[0]
        if op == "M":
            close()
            current = [(cmd[1], cmd[2])]
        elif current is None:
            continue
        elif op == "L":
            current.append((cmd[1], cmd[2]))
        elif op == "Q":
            x0, y0 = current[-1]
            cx, cy, x, y = cmd[1:5]
            dd = math.hypot(x0 - 2 * cx + x, y0 - 2 * cy + y)
            n = max(1, min(64, int(math.ceil(math.sqrt(dd / (4 * tol))))))
            for k in range(1, n + 1):
                t = k / n
                a, b, c = (1 - t) ** 2, 2 * t * (1 - t), t * t
                current.append((a * x0 + b * cx + c * x, a * y0 + b * cy + c * y))
        elif op == "C":
            x0, y0 = current[-1]
            c1x, c1y, c2x, c2y, x, y = cmd[1:7]
            dd = max(math.hypot(x0 - 2 * c1x + c2x, y0 - 2 * c1y + c2y),
                     math.hypot(c1x - 2 * c2x + x, c1y - 2 * c2y + y))
            n = max(1, min(96, int(math.ceil(math.sqrt(0.75 * dd / tol)))))
            for k in range(1, n + 1):
                t = k / n
                a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
                current.append((a * x0 + b * c1x + c * c2x + d * x,
                                a * y0 + b * c1y + c * c2y + d * y))
        elif op == "Z":
            close()
            current = None
    close()
    out = []
    for loop in loops:
        pts = np.array([transform(x, y) for x, y in loop], dtype=float)
        if len(pts) > 1 and np.allclose(pts[0], pts[-1]):
            pts = pts[:-1]
        if len(pts) >= 3:
            out.append(pts)
    return out


# ---------------------------------------------------------------------------
# raster union and tracing


@dataclass
class Region:
    """One filled area: an outer loop (CCW) with hole loops (CW), in mm."""

    outer: np.ndarray
    holes: list[np.ndarray] = field(default_factory=list)


@dataclass
class Artwork:
    regions: list[Region]
    loops: list[np.ndarray]           # every traced loop, CCW outer / CW hole
    depth: list[int]                  # nesting depth of each loop (0 = outermost)
    parent: list[int]                 # parent loop index or -1
    bounds: tuple[float, float, float, float]
    area_mm2: float
    pixel_mm: float
    thin_area_fraction: float = 0.0


def signed_area(loop: np.ndarray) -> float:
    x, y = loop[:, 0], loop[:, 1]
    return 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y))


def rasterize_nonzero(loops, x0, y0, h, width, height):
    """Boolean mask of pixel centres inside the loops under the non-zero rule."""
    diff = np.zeros((height, width + 1), dtype=np.int32)
    for loop in loops:
        a = loop
        b = np.roll(loop, -1, axis=0)
        ya, yb = a[:, 1], b[:, 1]
        moving = ya != yb
        a, b, ya, yb = a[moving], b[moving], ya[moving], yb[moving]
        if not len(a):
            continue
        direction = np.where(yb > ya, 1, -1)
        lo, hi = np.minimum(ya, yb), np.maximum(ya, yb)
        # Rows whose centre y lies in [lo, hi).
        r0 = np.ceil((lo - y0) / h - 0.5).astype(np.int64)
        r1 = np.ceil((hi - y0) / h - 0.5).astype(np.int64)
        r0 = np.clip(r0, 0, height)
        r1 = np.clip(r1, 0, height)
        counts = np.maximum(r1 - r0, 0)
        total = int(counts.sum())
        if not total:
            continue
        edge = np.repeat(np.arange(len(a)), counts)
        start = np.repeat(r0, counts)
        offset = np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
        rows = start + offset
        yc = y0 + (rows + 0.5) * h
        ax, ay, bx, by = a[edge, 0], a[edge, 1], b[edge, 0], b[edge, 1]
        x = ax + (yc - ay) * (bx - ax) / (by - ay)
        cols = np.clip(np.ceil((x - x0) / h - 0.5).astype(np.int64), 0, width)
        np.add.at(diff, (rows, cols), direction[edge])
    winding = np.cumsum(diff[:, :width], axis=1)
    return winding != 0


def _erode(mask, steps):
    m = mask.copy()
    for k in range(steps):
        n = m.copy()
        n[1:, :] &= m[:-1, :]
        n[:-1, :] &= m[1:, :]
        n[:, 1:] &= m[:, :-1]
        n[:, :-1] &= m[:, 1:]
        if k % 2:  # alternate cross / square elements for a rounder footprint
            n[1:, 1:] &= m[:-1, :-1]
            n[1:, :-1] &= m[:-1, 1:]
            n[:-1, 1:] &= m[1:, :-1]
            n[:-1, :-1] &= m[1:, 1:]
        m = n
    return m


def _dilate(mask, steps):
    return ~_erode(~mask, steps)


def trace_mask(mask, x0, y0, h):
    """Crack-following contours, inside on the left (outer CCW, holes CW)."""
    m = np.pad(mask, 1).astype(np.int8)
    H, W = m.shape  # pixel (i, j) of the padded mask covers lattice (i..i+1, j..j+1)
    stride = W + 1
    starts, ends, dirs = [], [], []
    # Horizontal cracks on lattice row i (1..H-1) between pixel rows i-1 and i.
    dh = m[1:, :] - m[:-1, :]          # +1 inside above, -1 inside below
    ii, jj = np.nonzero(dh)
    i = ii + 1
    up = dh[ii, jj] > 0
    a = np.where(up, i * stride + jj, i * stride + jj + 1)
    b = np.where(up, i * stride + jj + 1, i * stride + jj)
    starts.append(a); ends.append(b); dirs.append(np.where(up, 0, 2))
    # Vertical cracks on lattice column j between pixel columns j-1 and j.
    dv = m[:, :-1] - m[:, 1:]          # +1 inside left, -1 inside right
    ii, jj = np.nonzero(dv)
    j = jj + 1
    left = dv[ii, jj] > 0
    a = np.where(left, ii * stride + j, (ii + 1) * stride + j)
    b = np.where(left, (ii + 1) * stride + j, ii * stride + j)
    starts.append(a); ends.append(b); dirs.append(np.where(left, 1, 3))
    start = np.concatenate(starts)
    end = np.concatenate(ends)
    direction = np.concatenate(dirs)
    n = len(start)
    if not n:
        return []
    order = np.argsort(start, kind="stable")
    sorted_start = start[order]
    first = np.searchsorted(sorted_start, end, "left")
    last = np.searchsorted(sorted_start, end, "right")
    nxt = order[np.minimum(first, n - 1)]
    saddle = np.nonzero(last - first == 2)[0]
    for c in saddle:  # turn left to keep diagonal inside pixels apart
        a1, a2 = order[first[c]], order[first[c] + 1]
        want = (direction[c] + 1) % 4
        nxt[c] = a1 if direction[a1] == want else a2
    mid_x = x0 + ((start % stride + end % stride) / 2.0 - 1.0) * h
    mid_y = y0 + ((start // stride + end // stride) / 2.0 - 1.0) * h
    visited = np.zeros(n, dtype=bool)
    loops = []
    nxt_list = nxt.tolist()
    for seed in range(n):
        if visited[seed]:
            continue
        cycle = []
        c = seed
        while not visited[c]:
            visited[c] = True
            cycle.append(c)
            c = nxt_list[c]
        if len(cycle) >= 4:
            idx = np.array(cycle)
            loops.append(np.column_stack((mid_x[idx], mid_y[idx])))
    return loops


def simplify_closed(loop, tol):
    """Douglas-Peucker on a closed loop; keeps at least a triangle."""
    n = len(loop)
    if n <= 4:
        return loop
    # Split at the vertex farthest from vertex 0.
    far = int(np.argmax(((loop - loop[0]) ** 2).sum(axis=1)))
    keep = np.zeros(n, dtype=bool)
    keep[0] = keep[far] = True
    closed = np.vstack((loop, loop[:1]))
    stack = [(0, far), (far, n)]
    while stack:
        i, j = stack.pop()
        if j - i < 2:
            continue
        a, b = closed[i], closed[j]
        seg = closed[i + 1:j]
        d = b - a
        length = math.hypot(d[0], d[1])
        if length < 1e-12:
            dist = np.hypot(seg[:, 0] - a[0], seg[:, 1] - a[1])
        else:
            dist = np.abs(d[0] * (seg[:, 1] - a[1]) - d[1] * (seg[:, 0] - a[0])) / length
        k = int(np.argmax(dist))
        if dist[k] > tol:
            m = i + 1 + k
            keep[m % n] = True
            stack.append((i, m))
            stack.append((m, j))
    out = loop[keep]
    return out if len(out) >= 3 else loop


def _point_in_loop(points, loop):
    x, y = points[:, 0][:, None], points[:, 1][:, None]
    ax, ay = loop[:, 0][None, :], loop[:, 1][None, :]
    b = np.roll(loop, -1, axis=0)
    bx, by = b[:, 0][None, :], b[:, 1][None, :]
    cond = (ay > y) != (by > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = ax + (y - ay) * (bx - ax) / (by - ay)
    return (np.count_nonzero(cond & (x < xi), axis=1) % 2) == 1


def build_artwork(loops, pixel_mm=None, simplify_mm=None, min_feature_mm=0.0):
    """Union arbitrary closed loops (non-zero) into clean regions with holes."""
    loops = [np.asarray(l, dtype=float) for l in loops if len(l) >= 3]
    if not loops:
        raise ArtworkError("empty", "Nothing to place: the text has no visible outlines.")
    allpts = np.vstack(loops)
    lo, hi = allpts.min(axis=0), allpts.max(axis=0)
    span = hi - lo
    if pixel_mm is None:
        pixel_mm = max(0.02, math.sqrt(max(span[0] * span[1], 1e-6) / 6.0e6), max(span) / 12000.0)
    h = float(pixel_mm)
    x0, y0 = lo[0] - 2 * h, lo[1] - 2 * h
    width = int(math.ceil((span[0] + 4 * h) / h)) + 1
    height = int(math.ceil((span[1] + 4 * h) / h)) + 1
    mask = rasterize_nonzero(loops, x0, y0, h, width, height)
    area = float(mask.sum()) * h * h
    if area <= 0:
        raise ArtworkError("empty", "Nothing to place: the text has no visible outlines.")
    thin_fraction = 0.0
    if min_feature_mm > 0:
        steps = max(1, int(round(min_feature_mm / 2 / h)))
        opened = _dilate(_erode(mask, steps), steps)
        thin_fraction = float((mask & ~opened).sum()) / max(1.0, float(mask.sum()))
    traced = trace_mask(mask, x0, y0, h)
    tol = simplify_mm if simplify_mm is not None else 0.45 * h
    clean = []
    for loop in traced:
        s = simplify_closed(loop, tol)
        if abs(signed_area(s)) > (h * h) * 0.5:
            clean.append(s)
    if not clean:
        raise ArtworkError("empty", "Nothing to place: the text has no visible outlines.")
    areas = np.array([signed_area(l) for l in clean])
    order = np.argsort(-np.abs(areas))
    parent = [-1] * len(clean)
    probes = np.array([l[0] for l in clean])
    for rank, i in enumerate(order):
        # The smallest larger loop of opposite orientation containing this one.
        for j in order[:rank][::-1]:
            if (areas[j] > 0) == (areas[i] > 0):
                continue
            box_lo, box_hi = clean[j].min(axis=0), clean[j].max(axis=0)
            p = probes[i]
            if not (box_lo[0] <= p[0] <= box_hi[0] and box_lo[1] <= p[1] <= box_hi[1]):
                continue
            if _point_in_loop(p[None, :], clean[j])[0]:
                parent[i] = int(j)
                break
    depth = []
    for i in range(len(clean)):
        d, k = 0, parent[i]
        while k >= 0:
            d += 1
            k = parent[k]
        depth.append(d)
    regions = []
    for i, loop in enumerate(clean):
        if areas[i] > 0:
            holes = [clean[k] for k in range(len(clean)) if parent[k] == i]
            regions.append(Region(loop, holes))
    return Artwork(regions, clean, depth, parent,
                   (float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])),
                   area, h, thin_fraction)


# ---------------------------------------------------------------------------
# triangulation of polygons with holes (ear clipping with hole bridges)


def _cross(ox, oy, ax, ay, bx, by):
    return (ax - ox) * (by - oy) - (ay - oy) * (bx - ox)


def _bridge_holes(P, outer, holes):
    loop = list(outer)
    for hole in sorted(holes, key=lambda h: -float(P[h, 0].max())):
        hole = list(hole)
        hx = P[hole, 0]
        k = int(np.argmax(hx))
        M = P[hole[k]]
        L = np.array(loop)
        A = P[L]
        B = P[np.roll(L, -1)]
        ay, by = A[:, 1], B[:, 1]
        # Cast the ray a hair above M so it never runs through a vertex or
        # along a horizontal edge (axis-aligned pixel fonts, window sides).
        span = float(np.ptp(P[L, 1])) + float(np.ptp(P[L, 0])) + 1.0
        ry = M[1] + 1e-9 * span
        crosses = ((ay <= ry) & (by > ry)) | ((by <= ry) & (ay > ry))
        with np.errstate(divide="ignore", invalid="ignore"):
            xi = A[:, 0] + (ry - ay) * (B[:, 0] - A[:, 0]) / (by - ay)
        valid = crosses & (xi >= M[0] - 1e-12)
        if not valid.any():
            raise ArtworkError("triangulation", "Could not triangulate the artwork outline.")
        e = int(np.argmin(np.where(valid, xi, np.inf)))
        Ix = float(xi[e])
        cand = e if A[e, 0] > B[e, 0] else (e + 1) % len(L)
        Pc = P[L[cand]]
        # Reflex/other loop vertices inside triangle (M, I, Pc) block the bridge.
        tri = np.array([M, (Ix, ry), Pc])
        pts = A
        sign = _cross(*tri[0], *tri[1], *tri[2])
        if abs(sign) > 1e-15:
            d1 = _cross(tri[0][0], tri[0][1], tri[1][0], tri[1][1], pts[:, 0], pts[:, 1])
            d2 = _cross(tri[1][0], tri[1][1], tri[2][0], tri[2][1], pts[:, 0], pts[:, 1])
            d3 = _cross(tri[2][0], tri[2][1], tri[0][0], tri[0][1], pts[:, 0], pts[:, 1])
            s = np.sign(sign)
            inside = (d1 * s >= 0) & (d2 * s >= 0) & (d3 * s >= 0)
            inside[cand] = False
            inside &= ~np.all(pts == Pc, axis=1)
            if inside.any():
                idx = np.nonzero(inside)[0]
                vec = pts[idx] - M
                ang = np.abs(np.arctan2(vec[:, 1], vec[:, 0]))
                dist = np.hypot(vec[:, 0], vec[:, 1])
                best = np.lexsort((dist, np.round(ang, 12)))[0]
                cand = int(idx[best])
        # A vertex that already carries a bridge appears several times; join
        # the occurrence whose interior angle actually faces M.
        same = np.nonzero(np.all(A == A[cand], axis=1))[0]
        if len(same) > 1:
            def faces_m(q):
                p_, r_ = A[(q - 1) % len(L)], A[(q + 1) % len(L)]
                c_ = A[q]
                l1 = _cross(p_[0], p_[1], c_[0], c_[1], M[0], M[1]) > 0
                l2 = _cross(c_[0], c_[1], r_[0], r_[1], M[0], M[1]) > 0
                convex_ = _cross(p_[0], p_[1], c_[0], c_[1], r_[0], r_[1]) >= 0
                return (l1 and l2) if convex_ else (l1 or l2)
            for q in same:
                if faces_m(int(q)):
                    cand = int(q)
                    break
        hole_seq = hole[k:] + hole[:k + 1]
        loop = loop[:cand + 1] + hole_seq + loop[cand:]
    return loop


def triangulate(P, outer, holes=()):
    """Triangles (global index triples, CCW) of a polygon with holes.

    ``outer`` is CCW, ``holes`` are CW, all indices into ``P`` (N x 2).
    No vertex is added or dropped, so neighbouring faces stay conforming.
    """
    loop = _bridge_holes(P, list(outer), [list(h) for h in holes]) if holes else list(outer)
    n = len(loop)
    if n < 3:
        return []
    gidx = list(loop)
    XA = np.asarray(P, dtype=float)[loop]
    X = XA[:, 0].tolist()
    Y = XA[:, 1].tolist()
    prev = [(k - 1) % n for k in range(n)]
    nxt = [(k + 1) % n for k in range(n)]
    scale = max(max(X) - min(X), max(Y) - min(Y), 1e-9)
    eps = 1e-12 * scale * scale

    def cross3(a, i, b):
        return (X[i] - X[a]) * (Y[b] - Y[a]) - (Y[i] - Y[a]) * (X[b] - X[a])

    def is_reflex(i):
        return cross3(prev[i], i, nxt[i]) <= eps

    reflex = set(k for k in range(n) if is_reflex(k))
    # Spatial bins of reflex vertices keep each ear test local.
    cell = scale / max(1.0, math.sqrt(n) * 0.5)
    bins: dict[tuple[int, int], set] = {}

    def bin_of(k):
        return (int(X[k] // cell), int(Y[k] // cell))

    for k in reflex:
        bins.setdefault(bin_of(k), set()).add(k)

    def set_reflex(k, value):
        if value and k not in reflex:
            reflex.add(k)
            bins.setdefault(bin_of(k), set()).add(k)
        elif not value and k in reflex:
            reflex.discard(k)
            bins[bin_of(k)].discard(k)

    def blocked(a, i, b, collect=None):
        xa, ya, xi, yi, xb, yb = X[a], Y[a], X[i], Y[i], X[b], Y[b]
        bx0, bx1 = int(min(xa, xi, xb) // cell), int(max(xa, xi, xb) // cell)
        by0, by1 = int(min(ya, yi, yb) // cell), int(max(ya, yi, yb) // cell)
        for gx in range(bx0, bx1 + 1):
            for gy in range(by0, by1 + 1):
                for c in bins.get((gx, gy), ()):
                    if c == a or c == i or c == b:
                        continue
                    xc, yc = X[c], Y[c]
                    if (xc == xa and yc == ya) or (xc == xi and yc == yi) or (xc == xb and yc == yb):
                        continue
                    if ((xi - xa) * (yc - ya) - (yi - ya) * (xc - xa) >= -eps and
                            (xb - xi) * (yc - yi) - (yb - yi) * (xc - xi) >= -eps and
                            (xa - xb) * (yc - yb) - (ya - yb) * (xc - xb) >= -eps):
                        if collect is None:
                            return True
                        collect.append(c)
        return bool(collect)

    tris = []
    remaining = n
    i = 0
    stall = 0
    while remaining > 3:
        a, b = prev[i], nxt[i]
        if i not in reflex and not blocked(a, i, b):
            if gidx[a] != gidx[i] and gidx[i] != gidx[b] and gidx[a] != gidx[b]:
                tris.append((gidx[a], gidx[i], gidx[b]))
            set_reflex(i, False)
            nxt[a], prev[b] = b, a
            remaining -= 1
            set_reflex(a, is_reflex(a))
            set_reflex(b, is_reflex(b))
            i = a
            stall = 0
            continue
        i = nxt[i]
        stall += 1
        if stall > remaining:
            # Collinear outlines (pixel fonts, aligned letters, window sides)
            # can leave every ear with a vertex lying exactly on its new
            # diagonal. Split such an ear at those vertices: the triangles
            # stay conforming and the vertex joins the remaining chain.
            removed = False
            j = i
            for _ in range(remaining):
                pa, pb = prev[j], nxt[j]
                if j in reflex:
                    j = nxt[j]
                    continue
                hits: list[int] = []
                blocked(pa, j, pb, hits)
                dx, dy = X[pb] - X[pa], Y[pb] - Y[pa]
                length2 = dx * dx + dy * dy
                on_diag = length2 > 0 and all(
                    abs(dx * (Y[c] - Y[pa]) - dy * (X[c] - X[pa])) <= eps * 4 and
                    0 < ((X[c] - X[pa]) * dx + (Y[c] - Y[pa]) * dy) < length2 for c in hits)
                if hits and on_diag:
                    order = sorted(set(hits), key=lambda c: (X[c] - X[pa]) * dx + (Y[c] - Y[pa]) * dy)
                    chain = [pa] + order + [pb]
                    for u_, w_ in zip(chain, chain[1:]):
                        if len({gidx[u_], gidx[j], gidx[w_]}) == 3:
                            tris.append((gidx[u_], gidx[j], gidx[w_]))
                    set_reflex(j, False)
                    last = pa
                    for c in order:
                        k = len(X)
                        X.append(X[c]); Y.append(Y[c]); gidx.append(gidx[c])
                        prev.append(last); nxt.append(-1)
                        nxt[last] = k
                        last = k
                    nxt[last] = pb
                    prev[pb] = last
                    remaining += len(order) - 1
                    for k in [pa, pb] + list(range(len(X) - len(order), len(X))):
                        set_reflex(k, is_reflex(k))
                    i = pa
                    removed = True
                    break
                j = nxt[j]
            if removed:
                stall = 0
                continue
            j = i
            for _ in range(remaining):
                pa, pb = prev[j], nxt[j]
                if abs(cross3(pa, j, pb)) <= eps and ((X[pa] == X[pb] and Y[pa] == Y[pb]) or gidx[pa] == gidx[pb]):
                    set_reflex(j, False)
                    nxt[pa], prev[pb] = pb, pa
                    remaining -= 1
                    set_reflex(pa, is_reflex(pa))
                    set_reflex(pb, is_reflex(pb))
                    i = pa
                    removed = True
                    break
                j = nxt[j]
            if not removed:
                raise ArtworkError("triangulation", "Could not triangulate the artwork outline.")
            stall = 0
    a = i
    b = nxt[a]
    c = nxt[b]
    if len({gidx[a], gidx[b], gidx[c]}) == 3 and cross3(a, b, c) > eps:
        tris.append((gidx[a], gidx[b], gidx[c]))
    return tris


# ---------------------------------------------------------------------------
# face merge


def face_basis(normal):
    n = np.asarray(normal, dtype=float)
    n = n / np.linalg.norm(n)
    up = np.array([0.0, 0.0, 1.0]) if abs(n[2]) < 0.95 else np.array([0.0, 1.0, 0.0])
    v = up - np.dot(up, n) * n
    v /= np.linalg.norm(v)
    u = np.cross(v, n)
    return u, v, n


@dataclass
class FacePlane:
    u: np.ndarray
    v: np.ndarray
    n: np.ndarray
    center: np.ndarray       # part bounds centre (uv origin)
    offset: float            # plane: dot(n, x) == offset
    triangles: np.ndarray    # coplanar triangle ids
    region_bounds: tuple     # uv bounds of the flat region containing the anchor

    def to3d(self, uv, w=0.0):
        uv = np.asarray(uv, dtype=float)
        base = self.center + (self.offset - float(np.dot(self.n, self.center))) * self.n
        return base + uv[:, :1] * self.u + uv[:, 1:2] * self.v + np.asarray(w, dtype=float).reshape(-1, 1) * self.n


def _project(mesh_vertices, plane_u, plane_v, center):
    rel = mesh_vertices - center
    return np.column_stack((rel @ plane_u, rel @ plane_v))


def find_face(vertices, triangles, face_normals, normal, anchor_uv, center=None):
    u, v, n = face_basis(normal)
    V = np.asarray(vertices, dtype=float)
    if center is None:
        center = (V.min(axis=0) + V.max(axis=0)) / 2
    fn = np.asarray(face_normals, dtype=float)
    cand = np.nonzero(fn @ n > 0.9995)[0]
    if not len(cand):
        raise ArtworkError("no_face", "There is no flat face facing that way on this part.")
    T = triangles[cand]
    UV = _project(V, u, v, center)
    W = V @ n
    a, b, c = UV[T[:, 0]], UV[T[:, 1]], UV[T[:, 2]]
    p = np.asarray(anchor_uv, dtype=float)
    d1 = _cross(a[:, 0], a[:, 1], b[:, 0], b[:, 1], p[0], p[1])
    d2 = _cross(b[:, 0], b[:, 1], c[:, 0], c[:, 1], p[0], p[1])
    d3 = _cross(c[:, 0], c[:, 1], a[:, 0], a[:, 1], p[0], p[1])
    hit = (d1 >= -1e-9) & (d2 >= -1e-9) & (d3 >= -1e-9)
    if not hit.any():
        raise ArtworkError("off_face", "The text anchor is not on a flat part of this face.")
    plane_w = W[T[:, 0]]
    offset = float(plane_w[hit].max())
    flat = np.abs(W[T] - offset).max(axis=1) < 2e-4
    coplanar = cand[flat]
    if not (hit & flat).any():
        raise ArtworkError("off_face", "The text anchor is not on a flat part of this face.")
    # The connected flat region around the anchor, for centring and snapping.
    region = _connected_region(triangles, coplanar, cand[hit & flat][np.argmax(plane_w[hit & flat])])
    pts = UV[triangles[region].ravel()]
    bounds = (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))
    return FacePlane(u, v, n, np.asarray(center, dtype=float), offset, coplanar, bounds), UV, W


def _connected_region(triangles, subset, seed):
    T = triangles[subset]
    edges = {}
    for local, tri in enumerate(T.tolist()):
        for e in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            edges.setdefault((min(e), max(e)), []).append(local)
    seed_local = int(np.nonzero(subset == seed)[0][0])
    seen = {seed_local}
    stack = [seed_local]
    while stack:
        t = stack.pop()
        tri = T[t].tolist()
        for e in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
            for other in edges.get((min(e), max(e)), ()):
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
    return subset[np.array(sorted(seen))]


def _clip_area_inside(tri_uv, rect):
    x0, y0, x1, y1 = rect
    total = 0.0
    for poly in tri_uv:
        pts = [tuple(p) for p in poly]
        for axis, value, keep_less in ((0, x0, False), (0, x1, True), (1, y0, False), (1, y1, True)):
            out = []
            for k in range(len(pts)):
                p, q = pts[k], pts[(k + 1) % len(pts)]
                pin = (p[axis] <= value) if keep_less else (p[axis] >= value)
                qin = (q[axis] <= value) if keep_less else (q[axis] >= value)
                if pin:
                    out.append(p)
                if pin != qin:
                    t = (value - p[axis]) / (q[axis] - p[axis])
                    out.append((p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])))
            pts = out
            if not pts:
                break
        if len(pts) >= 3:
            arr = np.array(pts)
            total += abs(signed_area(arr))
    return total


class _Window:
    """Rectangle window [x0, x1] x [y0, y1] on the face; clip lines X0, X1, Y0, Y1."""

    def __init__(self, rect):
        self.x0, self.y0, self.x1, self.y1 = rect
        self.lines = {"X0": (0, self.x0), "X1": (0, self.x1), "Y0": (1, self.y0), "Y1": (1, self.y1)}


def merge_artwork_into_face(vertices, triangles, face_normals, plane: FacePlane, UV, W,
                            artwork: Artwork, operation: str, depth: float,
                            margin: float = 0.6, emboss_check=True, separate=False):
    """Return (vertices, triangles, inlay (V, T) or None) with the artwork merged.

    The artwork is in face uv coordinates (mm). ``operation`` is emboss,
    engrave or inlay; ``depth`` is the emboss height or engraving depth.
    With ``separate`` (emboss only) the body is returned unchanged and the
    raised letters come back as their own closed solid standing on the face.
    """
    V = np.asarray(vertices, dtype=float)
    T = np.asarray(triangles, dtype=np.int64)
    bx0, by0, bx1, by1 = artwork.bounds
    # A slightly irrational offset keeps window lines off existing vertices.
    jitter = 1.234567e-4
    rect = (bx0 - margin - jitter, by0 - margin - jitter * 0.7, bx1 + margin + jitter * 0.9, by1 + margin + jitter * 1.1)
    x0, y0, x1, y1 = rect
    S = plane.triangles
    tuv = UV[T[S]]
    lo = tuv.min(axis=1)
    hi = tuv.max(axis=1)
    near = (hi[:, 0] > x0) & (lo[:, 0] < x1) & (hi[:, 1] > y0) & (lo[:, 1] < y1)
    S_near = S[near]
    covered = _clip_area_inside(UV[T[S_near]], rect)
    rect_area = (x1 - x0) * (y1 - y0)
    if abs(covered - rect_area) > max(1e-3, rect_area * 1e-5):
        raise ArtworkError("not_flat", "The text must sit on one flat area. Move it away from edges, openings and other objects.")
    # Things standing in front of the face where raised text would go.
    if operation == "emboss" and emboss_check:
        others = np.ones(len(T), dtype=bool)
        others[S] = False
        oid = np.nonzero(others)[0]
        ouv = UV[T[oid]]
        ow = W[T[oid]] - plane.offset
        hit = ((ouv[:, :, 0].max(axis=1) > x0) & (ouv[:, :, 0].min(axis=1) < x1) &
               (ouv[:, :, 1].max(axis=1) > y0) & (ouv[:, :, 1].min(axis=1) < y1) &
               (ow.max(axis=1) > 1e-3) & (ow.min(axis=1) < depth + 0.2))
        if hit.any():
            raise ArtworkError("blocked", "Part of the box is in the way of the raised text here.")

    window = _Window(rect)
    new_points: dict[tuple, int] = {}
    extra_uv: list[tuple[float, float]] = []
    point_line: dict[int, set] = {}

    def coord(key):
        kind = key[0]
        if kind == "v":
            return tuple(UV[key[1]])
        if kind == "e":
            i, j, line = key[1], key[2], key[3]
            axis, value = window.lines[line]
            p, q = UV[i], UV[j]
            t = (value - p[axis]) / (q[axis] - p[axis])
            pt = [p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])]
            pt[axis] = value
            return tuple(pt)
        a, b = window.lines[key[1]], window.lines[key[2]]
        pt = [0.0, 0.0]
        pt[a[0]] = a[1]
        pt[b[0]] = b[1]
        return tuple(pt)

    def index_of(key):
        if key[0] == "v":
            return key[1]
        if key not in new_points:
            new_points[key] = len(V) + len(extra_uv)
            extra_uv.append(coord(key))
        idx = new_points[key]
        lines = point_line.setdefault(idx, set())
        if key[0] == "e":
            lines.add(key[3])
        else:
            lines.update((key[1], key[2]))
        return idx

    regions = {
        "A": (("X0", True),),
        "B": (("X1", False),),
        "C": (("X0", False), ("X1", True), ("Y0", True)),
        "D": (("X0", False), ("X1", True), ("Y1", False)),
    }

    removed = []
    new_tris: list[tuple[int, int, int]] = []
    pieces_on_lines = []
    tri_list = T[S_near].tolist()
    for local, tri in enumerate(tri_list):
        t_uv = UV[tri]
        tlo, thi = t_uv.min(axis=0), t_uv.max(axis=0)
        if thi[0] <= x0 or tlo[0] >= x1 or thi[1] <= y0 or tlo[1] >= y1:
            continue
        removed.append(S_near[local])
        base = [("v", tri[0]), ("v", tri[1]), ("v", tri[2])]
        base_car = [("edge",) + tuple(sorted((tri[k], tri[(k + 1) % 3]))) for k in range(3)]
        for name, cuts in regions.items():
            poly, car = list(base), list(base_car)
            for line, keep_less in cuts:
                poly, car = _clip_poly(poly, car, line, keep_less, coord, window)
                if len(poly) < 3:
                    break
            if len(poly) >= 3:
                idx = [index_of(k) for k in poly]
                pieces_on_lines.append((idx, car))
    # Insert collinear window points on piece edges that run along clip lines.
    line_points: dict[str, list[int]] = {}
    for idx, lines in point_line.items():
        for line in lines:
            line_points.setdefault(line, []).append(idx)

    def pos(idx):
        if idx < len(V):
            return UV[idx]
        return extra_arr[idx - len(V)]

    extra_arr = np.array(extra_uv).reshape(-1, 2)
    # Points on each clip line, sorted along it, for collinear insertion.
    import bisect
    line_sorted: dict[str, tuple[list, list]] = {}
    for line, ids in line_points.items():
        other = 1 - window.lines[line][0]
        pairs = sorted((float(pos(c)[other]), c) for c in ids)
        line_sorted[line] = ([p for p, _ in pairs], [c for _, c in pairs])
    for idx, car in pieces_on_lines:
        poly = []
        m = len(idx)
        for k in range(m):
            a, b = idx[k], idx[(k + 1) % m]
            poly.append(a)
            if car[k][0] == "line" and car[k][1] in line_sorted:
                axis, value = window.lines[car[k][1]]
                other = 1 - axis
                pa, pb = float(pos(a)[other]), float(pos(b)[other])
                keys, ids = line_sorted[car[k][1]]
                lo_i = bisect.bisect_right(keys, min(pa, pb))
                hi_i = bisect.bisect_left(keys, max(pa, pb))
                inner = [ids[t] for t in range(lo_i, hi_i) if ids[t] not in (a, b)]
                if pb < pa:
                    inner.reverse()
                poly.extend(inner)
        if len(poly) == 3:
            new_tris.append(tuple(poly))
        else:
            P_local = np.array([pos(i) for i in poly])
            local_ids = list(range(len(poly)))
            if signed_area(P_local) < 0:
                local_ids.reverse()
            for a, b, c in triangulate(P_local, local_ids):
                new_tris.append((poly[a], poly[b], poly[c]))
    # Window boundary loop (CCW): bottom, right, top, left.
    corner = {
        "00": index_of(("c", "X0", "Y0")), "10": index_of(("c", "X1", "Y0")),
        "11": index_of(("c", "X1", "Y1")), "01": index_of(("c", "X0", "Y1")),
    }

    def on_side(line, lo_v, hi_v):
        axis, value = window.lines[line]
        other = 1 - axis
        out = []
        for c in line_points.get(line, ()):
            pc = pos(c)
            if lo_v < pc[other] < hi_v:
                out.append((pc[other], c))
        return [c for _, c in sorted(out)]

    loop = [corner["00"]] + on_side("Y0", x0, x1) + [corner["10"]] + on_side("X1", y0, y1) + \
           [corner["11"]] + on_side("Y1", x0, x1)[::-1] + [corner["01"]] + on_side("X0", y0, y1)[::-1]
    # Assemble 2D points: existing uv + window points + artwork loops.
    base_count = len(V) + len(extra_uv)
    art_loops = artwork.loops
    art_offsets = []
    cursor = base_count
    for l in art_loops:
        art_offsets.append(cursor)
        cursor += len(l)
    P2 = np.vstack([UV, np.array(extra_uv).reshape(-1, 2)] + [l for l in art_loops])
    art_idx = [list(range(o, o + len(l))) for o, l in zip(art_offsets, art_loops)]
    areas = [signed_area(l) for l in art_loops]
    parent = artwork.parent
    # Background: window minus top-level filled loops, plus islands in holes.
    patch_tris = triangulate(P2, loop, [art_idx[i][::-1] if areas[i] < 0 else art_idx[i][::-1]
                                        for i in range(len(art_loops)) if parent[i] == -1])
    for i in range(len(art_loops)):
        if areas[i] < 0:  # a hole in the ink is face background again
            outer = art_idx[i][::-1]
            holes = [art_idx[k][::-1] for k in range(len(art_loops)) if parent[k] == i]
            patch_tris += triangulate(P2, outer, holes)
    # Ink regions (cap / floor): filled loop with its holes.
    ink_tris = []
    for i in range(len(art_loops)):
        if areas[i] > 0:
            holes = [art_idx[k] for k in range(len(art_loops)) if parent[k] == i]
            ink_tris += triangulate(P2, art_idx[i], holes)
    # 3D vertices.
    n_art = cursor - base_count
    window_uv = np.array(extra_uv).reshape(-1, 2)
    verts = [V, plane.to3d(window_uv, np.zeros(len(window_uv)))]
    art_uv = P2[base_count:]
    verts.append(plane.to3d(art_uv, np.zeros(n_art)))
    sign = 1.0 if operation == "emboss" else -1.0
    shifted_base = cursor
    verts.append(plane.to3d(art_uv, np.full(n_art, sign * depth)))
    allV = np.vstack(verts)
    shift = shifted_base - base_count

    keep = np.ones(len(T), dtype=bool)
    keep[np.array(removed, dtype=np.int64)] = False
    # Points added on an original edge must also split the untouched
    # triangle across that edge, or the shell would get a T-junction.
    edge_points: dict[tuple[int, int], list[int]] = {}
    for key, idx in new_points.items():
        if key[0] == "e":
            edge_points.setdefault((key[1], key[2]), []).append(idx)
    split_tris = []
    if edge_points:
        kept_ids = np.nonzero(keep)[0]
        KT = T[kept_ids]
        lo_e = np.minimum(KT, np.roll(KT, -1, axis=1))
        hi_e = np.maximum(KT, np.roll(KT, -1, axis=1))
        stride = np.int64(len(V) + 1)
        codes = lo_e * stride + hi_e
        wanted = np.array([a * stride + b for a, b in edge_points], dtype=np.int64)
        rows = np.nonzero(np.isin(codes, wanted).any(axis=1))[0]
        all3d_window = plane.to3d(np.array(extra_uv).reshape(-1, 2), np.zeros(len(extra_uv)))

        def p3(idx):
            return V[idx] if idx < len(V) else all3d_window[idx - len(V)]

        for r in rows:
            tri = KT[r].tolist()
            poly = []
            for k in range(3):
                a, b = tri[k], tri[(k + 1) % 3]
                poly.append(a)
                pts = edge_points.get((min(a, b), max(a, b)), [])
                if pts:
                    pa, pb = p3(a), p3(b)
                    d = pb - pa
                    ordered = sorted(pts, key=lambda c: float(np.dot(p3(c) - pa, d)))
                    poly.extend(ordered)
            # Triangulate in the triangle's own plane.
            P3 = np.array([p3(i) for i in poly])
            tri3 = np.array([p3(i) for i in tri])
            nrm = np.cross(tri3[1] - tri3[0], tri3[2] - tri3[0])
            nrm /= np.linalg.norm(nrm)
            ax = tri3[1] - tri3[0]
            ax /= np.linalg.norm(ax)
            ay = np.cross(nrm, ax)
            P2l = np.column_stack(((P3 - tri3[0]) @ ax, (P3 - tri3[0]) @ ay))
            for a, b, c in triangulate(P2l, list(range(len(poly)))):
                split_tris.append((poly[a], poly[b], poly[c]))
            keep[kept_ids[r]] = False
    tris = [T[keep], np.array(split_tris, dtype=np.int64).reshape(-1, 3),
            np.array(new_tris, dtype=np.int64).reshape(-1, 3),
            np.array(patch_tris, dtype=np.int64).reshape(-1, 3)]
    ink = np.array(ink_tris, dtype=np.int64).reshape(-1, 3) + shift
    walls = []
    for l in art_idx:
        a = np.array(l)
        b = np.roll(a, -1)
        a2, b2 = a + shift, b + shift
        # Same winding for both: the far ring sits at +height or -depth.
        walls.append(np.column_stack((a, b, b2)))
        walls.append(np.column_stack((a, b2, a2)))
    tris.append(ink)
    tris.extend(walls)
    text_count = len(ink) + sum(len(w) for w in walls)
    allT = np.vstack(tris)
    affected = np.zeros(len(allV), dtype=bool)
    affected[len(V):] = True
    changed = ~keep
    affected[T[changed].ravel()] = True
    if not _locally_closed(allT, affected):
        raise ArtworkError("merge", "The text could not be merged into this face. Move or resize it slightly.")
    inlay = None
    if operation == "inlay" or (operation == "emboss" and separate):
        # Separate solid: filling the pocket flush with the face (inlay), or
        # standing on the untouched face (raised text on its own filament).
        top_w, bottom_w = (0.0, -depth) if operation == "inlay" else (depth, 0.0)
        art3_top = plane.to3d(art_uv, np.full(n_art, top_w))
        art3_bot = plane.to3d(art_uv, np.full(n_art, bottom_w))
        iv = np.vstack((art3_top, art3_bot))
        ink_local = np.array(ink_tris, dtype=np.int64).reshape(-1, 3) - base_count
        top = ink_local
        bottom = ink_local[:, [0, 2, 1]] + n_art
        side = []
        for l in art_idx:
            a = np.array(l) - base_count
            b = np.roll(a, -1)
            side.append(np.column_stack((a, b + n_art, b)))
            side.append(np.column_stack((a, a + n_art, b + n_art)))
        inlay = (iv, np.vstack([top, bottom] + side))
        if operation == "emboss":
            return V, T, inlay, 0
    return allV, allT, inlay, text_count


def _clip_poly(poly, carriers, line, keep_less, coord, window):
    axis, value = window.lines[line]
    out, out_car = [], []
    m = len(poly)
    coords = [coord(p) for p in poly]
    for k in range(m):
        p, q = poly[k], poly[(k + 1) % m]
        pc, qc = coords[k], coords[(k + 1) % m]
        car = carriers[k]
        pin = (pc[axis] <= value) if keep_less else (pc[axis] >= value)
        qin = (qc[axis] <= value) if keep_less else (qc[axis] >= value)
        if pin:
            out.append(p)
            out_car.append(car)
        if pin != qin:
            if car[0] == "edge":
                x = ("e", car[1], car[2], line)
            else:
                x = ("c",) + tuple(sorted((car[1], line)))
            out.append(x)
            # Entering: the new point continues the original carrier;
            # leaving: the edge from the exit point runs along the clip line.
            out_car.append(("line", line) if pin else car)
    # Fix carriers: when the polygon re-enters, the segment along the line
    # ends at the entry point. The construction above assigns the line
    # carrier to the exit point's outgoing edge, which is exactly that run.
    return out, out_car


def available_thickness(vertices, triangles, plane: FacePlane, UV, W, samples_uv):
    """Shortest distance from the face, inward along -n, to the part's far surface."""
    V = np.asarray(vertices, dtype=float)
    T = np.asarray(triangles, dtype=np.int64)
    samples = np.asarray(samples_uv, dtype=float)
    lo, hi = samples.min(axis=0), samples.max(axis=0)
    tuv = UV[T]
    tw = W[T] - plane.offset
    sel = ((tuv[:, :, 0].max(axis=1) >= lo[0]) & (tuv[:, :, 0].min(axis=1) <= hi[0]) &
           (tuv[:, :, 1].max(axis=1) >= lo[1]) & (tuv[:, :, 1].min(axis=1) <= hi[1]) &
           (tw.min(axis=1) < -1e-5))
    ids = np.nonzero(sel)[0]
    best = np.full(len(samples), np.inf)
    if not len(ids):
        return best
    a, b, c = tuv[ids, 0], tuv[ids, 1], tuv[ids, 2]
    wa, wb, wc = tw[ids, 0], tw[ids, 1], tw[ids, 2]
    det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    ok = np.abs(det) > 1e-12
    a, b, c, wa, wb, wc, det = a[ok], b[ok], c[ok], wa[ok], wb[ok], wc[ok], det[ok]
    chunk = max(1, 4_000_000 // max(1, len(samples)))
    for s in range(0, len(det), chunk):
        sl = slice(s, s + chunk)
        px = samples[:, 0][:, None]
        py = samples[:, 1][:, None]
        l1 = ((b[sl, 1] - c[sl, 1]) * (px - c[sl, 0]) + (c[sl, 0] - b[sl, 0]) * (py - c[sl, 1])) / det[sl]
        l2 = ((c[sl, 1] - a[sl, 1]) * (px - c[sl, 0]) + (a[sl, 0] - c[sl, 0]) * (py - c[sl, 1])) / det[sl]
        l3 = 1 - l1 - l2
        inside = (l1 >= -1e-9) & (l2 >= -1e-9) & (l3 >= -1e-9)
        w = l1 * wa[sl] + l2 * wb[sl] + l3 * wc[sl]
        w = np.where(inside & (w < -1e-5), -w, np.inf)
        best = np.minimum(best, w.min(axis=1))
    return best


def mesh_is_closed(triangles, vertex_count):
    t = np.asarray(triangles, dtype=np.int64)
    directed = np.concatenate((t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]))
    keys = directed[:, 0] * vertex_count + directed[:, 1]
    rev = directed[:, 1] * vertex_count + directed[:, 0]
    uniq, counts = np.unique(keys, return_counts=True)
    if (counts != 1).any():
        return False
    return bool(np.isin(rev, uniq, assume_unique=False).all())


def _locally_closed(triangles, affected):
    """Closedness of the edges whose two ends were touched by an edit.

    The input mesh was closed; an edge with an untouched end keeps all of its
    triangles, so only fully affected edges need checking.
    """
    t = triangles[affected[triangles].any(axis=1)]
    directed = np.concatenate((t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]))
    both = affected[directed[:, 0]] & affected[directed[:, 1]]
    directed = directed[both]
    if (directed[:, 0] == directed[:, 1]).any():
        return False
    count = int(triangles.max()) + 1
    keys = directed[:, 0] * count + directed[:, 1]
    rev = directed[:, 1] * count + directed[:, 0]
    uniq, counts = np.unique(keys, return_counts=True)
    if (counts != 1).any():
        return False
    return bool(np.isin(rev, uniq).all())
