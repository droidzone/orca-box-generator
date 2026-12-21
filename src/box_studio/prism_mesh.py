"""Exact, light meshes for parts made of stacked vertical prisms.

A part is an ordered list of operations (add or cut a convex outline between two
heights). All outlines are cut into one shared set of cells in the XY plane, every
cell is classified per height band, and only the faces between full and empty cells
are kept. The result is closed and consistently oriented by construction, flat faces
are exact, and a typical part has thousands of triangles instead of millions.
"""

from __future__ import annotations

import math

import numpy as np

from .mesh_generator import MeshData

_TOL = 2e-4
PRISM_CHORD = 0.02  # largest distance between a curve and its outline


def prism_box(x0, x1, y0, y1):
    return np.array([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], dtype=float)


def prism_circle(cx, cy, r):
    n = max(24, 4 * int(math.ceil(math.pi / math.acos(1 - min(PRISM_CHORD / r, 0.5)) / 4)))
    a = np.arange(n) * 2 * math.pi / n
    return np.column_stack((cx + r * np.cos(a), cy + r * np.sin(a)))


def prism_rounded(w, d, r, cx=0.0, cy=0.0):
    r = min(r, w / 2, d / 2)
    if r < 0.05:
        return prism_box(cx - w / 2, cx + w / 2, cy - d / 2, cy + d / 2)
    n = max(4, int(math.ceil(math.pi / 4 / math.acos(1 - min(PRISM_CHORD / r, 0.5)))))
    a = np.arange(n + 1) * math.pi / 2 / n
    points = []
    for quarter, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        angle = a + quarter * math.pi / 2
        points.append(np.column_stack((cx + sx * (w / 2 - r) + r * np.cos(angle),
                                       cy + sy * (d / 2 - r) + r * np.sin(angle))))
    loop = np.concatenate(points)
    keep = np.linalg.norm(loop - np.roll(loop, 1, axis=0), axis=1) > 10 * _TOL
    return loop[keep]


class PrismStack:
    """``add``/``cut`` convex outlines in order; later operations win."""

    def __init__(self):
        self.ops = []

    def add(self, poly, z0, z1, within=None):
        """Fill ``poly`` (optionally only where it overlaps ``within``)."""
        self._op(True, poly, z0, z1, within)

    def cut(self, poly, z0, z1):
        self._op(False, poly, z0, z1, None)

    def _op(self, fill, poly, z0, z1, within):
        polys = [np.round(np.asarray(q, dtype=float), 5) for q in (poly, within) if q is not None]
        for q in polys:
            x, y = q[:, 0], q[:, 1]
            if np.sum(x * np.roll(y, -1) - y * np.roll(x, -1)) < 0:
                q[:] = q[::-1]
        if z1 - z0 > _TOL:
            self.ops.append((fill, polys, round(float(z0), 5), round(float(z1), 5)))

    def mesh(self, name="") -> MeshData:
        return _stack_mesh(self.ops, name)


def _merge(values):
    """Sorted representatives of values closer together than the tolerance."""
    values = np.unique(values)
    return values[np.r_[True, np.diff(values) > _TOL]] if len(values) else values


def _nearest(sorted_values, v):
    i = np.clip(np.searchsorted(sorted_values, v), 1, max(1, len(sorted_values) - 1))
    if len(sorted_values) == 1:
        return np.zeros(np.shape(v), dtype=int)
    return np.where(np.abs(sorted_values[i - 1] - v) <= np.abs(sorted_values[i] - v), i - 1, i)


def _crossings(a, b):
    """X of every proper crossing between edges a->b."""
    found = []
    d = b - a
    for start in range(0, len(a), 256):
        p, r = a[start:start + 256, None], d[start:start + 256, None]
        denom = r[..., 0] * d[None, :, 1] - r[..., 1] * d[None, :, 0]
        diff = a[None] - p
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (diff[..., 0] * d[None, :, 1] - diff[..., 1] * d[None, :, 0]) / denom
            u = (diff[..., 0] * r[..., 1] - diff[..., 1] * r[..., 0]) / denom
        hit = (np.abs(denom) > 1e-12) & (t > 0) & (t < 1) & (u > 0) & (u < 1)
        found.append((p[..., 0] + np.where(hit, t, 0) * r[..., 0])[hit])
    return np.concatenate(found)


def _stack_mesh(ops, name):
    polys = [q for _, group, _, _ in ops for q in group]
    a = np.concatenate(polys)
    b = np.concatenate([np.roll(q, -1, axis=0) for q in polys])
    xs = _merge(np.concatenate((a[:, 0], _crossings(a, b))))
    # Edges as functions of x; vertical ones only contribute their end points' x.
    swap = a[:, 0] > b[:, 0]
    lo, hi = np.where(swap[:, None], b, a), np.where(swap[:, None], a, b)
    ilo, ihi = _nearest(xs, lo[:, 0]), _nearest(xs, hi[:, 0])
    keep = ihi > ilo
    lo, hi, ilo, ihi = lo[keep], hi[keep], ilo[keep], ihi[keep]
    slope = (hi[:, 1] - lo[:, 1]) / (hi[:, 0] - lo[:, 0])

    def y_at(edges, i):
        y = lo[edges, 1] + (xs[i] - lo[edges, 0]) * slope[edges]
        y = np.where(ilo[edges] == i, lo[edges, 1], y)
        return np.where(ihi[edges] == i, hi[edges, 1], y)

    spans, columns = [], [[] for _ in xs]
    for s in range(len(xs) - 1):
        active = np.flatnonzero((ilo <= s) & (ihi >= s + 1))
        left, right = y_at(active, s), y_at(active, s + 1)
        spans.append((left, right))
        columns[s].append(left)
        columns[s + 1].append(right)
    columns = [_merge(np.concatenate(c)) if c else np.zeros(0) for c in columns]
    offset = np.r_[0, np.cumsum([len(c) for c in columns])]
    points = np.column_stack((np.repeat(xs, np.diff(offset)), np.concatenate(columns)))

    cells, centres = [], []
    for s, (left, right) in enumerate(spans):
        pairs = np.unique(np.column_stack((_nearest(columns[s], left), _nearest(columns[s + 1], right))), axis=0)
        # Edges only cross at slab borders, give or take the merging tolerance; the
        # running maximum removes such hair-thin crossings and keeps cells conforming.
        pairs = np.maximum.accumulate(pairs[np.argsort(pairs.sum(axis=1), kind="stable")], axis=0)
        for (l0, r0), (l1, r1) in zip(pairs[:-1].tolist(), pairs[1:].tolist()):
            if l0 == l1 and r0 == r1:
                continue
            cells.append((list(range(offset[s] + l0, offset[s] + l1 + 1)),
                          list(range(offset[s + 1] + r0, offset[s + 1] + r1 + 1))))
            centres.append(((xs[s] + xs[s + 1]) / 2,
                            (columns[s][l0] + columns[s][l1] + columns[s + 1][r0] + columns[s + 1][r1]) / 4))
    centres = np.asarray(centres)

    levels = _merge(np.array([z for op in ops for z in op[2:]]))
    full = np.zeros((len(cells), len(levels) - 1), dtype=bool)
    for fill, group, z0, z1 in ops:
        inside = np.ones(len(cells), dtype=bool)
        for q in group:
            for p0, p1 in zip(q, np.roll(q, -1, axis=0)):
                inside &= ((p1[0] - p0[0]) * (centres[:, 1] - p0[1])
                           - (p1[1] - p0[1]) * (centres[:, 0] - p0[0])) >= 0
        k0, k1 = _nearest(levels, z0), _nearest(levels, z1)
        full[inside, k0:k1] = fill
    if not full.any():
        raise ValueError("The geometry does not contain a solid.")

    # Cells as triangles (a strip between both sides) and as directed boundary segments.
    tri, tri_cell, seg, seg_cell = [], [], [], []
    for c, (left, right) in enumerate(cells):
        i = j = 0
        while i < len(left) - 1 or j < len(right) - 1:
            if j == len(right) - 1 or (i < len(left) - 1
                                       and points[left[i + 1], 1] <= points[right[j + 1], 1]):
                tri.append((left[i], right[j], left[i + 1]))
                i += 1
            else:
                tri.append((left[i], right[j], right[j + 1]))
                j += 1
            tri_cell.append(c)
        ring = [left[0], *right, *left[:0:-1]]
        seg += list(zip(ring, ring[1:] + ring[:1]))
        seg_cell += [c] * len(ring)
    tri, tri_cell = np.asarray(tri), np.asarray(tri_cell)
    seg, seg_cell = np.asarray(seg), np.asarray(seg_cell)
    n = len(points)
    code, back = seg[:, 0] * n + seg[:, 1], seg[:, 1] * n + seg[:, 0]
    order = np.argsort(code)
    at = np.clip(np.searchsorted(code[order], back), 0, len(code) - 1)
    match = code[order][at] == back
    other = np.where(match, seg_cell[order][at], -1)
    padded = np.vstack((full, np.zeros((1, full.shape[1]), dtype=bool)))  # index -1: outside

    faces = []
    for k in range(full.shape[1]):
        wall = full[seg_cell, k] & ~padded[other, k]
        p, q = seg[wall, 0] + k * n, seg[wall, 1] + k * n
        faces += [np.column_stack((p, q, q + n)), np.column_stack((p, q + n, p + n))]
    for k in range(full.shape[1] + 1):
        below = full[tri_cell, k - 1] if k else np.zeros(len(tri), dtype=bool)
        above = full[tri_cell, k] if k < full.shape[1] else np.zeros(len(tri), dtype=bool)
        faces.append(tri[below & ~above] + k * n)
        faces.append(tri[above & ~below][:, ::-1] + k * n)
    faces = np.concatenate(faces)
    vertices = np.column_stack((np.tile(points, (len(levels), 1)), np.repeat(levels, n)))
    used, faces = np.unique(faces, return_inverse=True)
    vertices = vertices[used].astype(np.float32)
    faces = faces.reshape(-1, 3).astype(np.int32)
    corners = vertices[faces].astype(float)
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-30)[:, None]
    volume = float(np.einsum("ij,ij->i", corners[:, 0], np.cross(corners[:, 1], corners[:, 2])).sum() / 6000)
    low, high = vertices.min(axis=0), vertices.max(axis=0)
    return MeshData(vertices, faces, normals.astype(np.float32),
                    {"min": low.tolist(), "max": high.tolist(), "size": (high - low).tolist()},
                    volume, name, PRISM_CHORD)
