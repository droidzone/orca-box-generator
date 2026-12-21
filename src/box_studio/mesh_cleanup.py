"""Keep dense meshes valid after they are rounded to float32 for export.

The exporters refuse triangles without area. A mesh that is fine in its
assembled pose can still get some when its coordinates are rounded again in
the print pose. ``export_safe`` rounds once, to a grid that survives the shift.
"""

from __future__ import annotations

import numpy as np

GRID_PER_MM = 65536.0  # vertices per mm on the export grid


def _flat_triangles(v, t):
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    return np.nonzero(np.einsum("ij,ij->i", n, n) <= 0.0)[0]


def repair_flat_triangles(v, t):
    """Remove triangles without area, keeping the shell closed.

    Coincident corners are merged. A triangle whose third corner lies on its
    longest edge gives that edge's neighbour the corner (an edge flip). Both
    leave the surface where it was; a step that would pinch it is skipped.
    """
    whole = np.array(t, dtype=np.int64)
    for _ in range(12):
        flat = _flat_triangles(v, whole)
        if not len(flat):
            break
        changed = False
        # Every step below only touches triangles around a flat one's corners.
        corner = np.zeros(len(v), dtype=bool)
        corner[whole[flat]] = True
        near = np.nonzero(corner[whole].any(axis=1))[0]
        flat = np.searchsorted(near, flat)
        t = whole[near]
        alive = np.ones(len(t), dtype=bool)
        for k in flat:
            if not alive[k]:
                continue
            tri = t[k]
            if len(set(tri.tolist())) < 3:
                continue
            sides = v[tri] - v[np.roll(tri, -1)]
            length = np.einsum("ij,ij->i", sides, sides)
            short = int(np.argmin(length))
            a, b = int(tri[short]), int(tri[(short + 1) % 3])
            if length[short] <= 0.0:
                ta = np.nonzero((t == a).any(axis=1) & alive)[0]
                tb = np.nonzero((t == b).any(axis=1) & alive)[0]
                around_a = set(t[ta].ravel().tolist()) - {a, b}
                around_b = set(t[tb].ravel().tolist()) - {a, b}
                shared = np.intersect1d(ta, tb)
                opposite = set(t[shared].ravel().tolist()) - {a, b}
                if len(shared) != 2 or (around_a & around_b) != opposite:
                    continue
                t[tb] = np.where(t[tb] == b, a, t[tb])
                alive[shared] = False
                changed = True
                continue
            far = int(np.argmax(length))
            p, q, c = int(tri[far]), int(tri[(far + 1) % 3]), int(tri[(far + 2) % 3])
            both = np.nonzero((t == p).any(axis=1) & (t == q).any(axis=1) & alive)[0]
            other = both[both != k]
            if len(other) != 1:
                continue
            j = int(other[0])
            d = (set(t[j].tolist()) - {p, q}).pop()
            if ((t == c).any(axis=1) & (t == d).any(axis=1) & alive).any():
                continue
            t[k], t[j] = (p, d, c), (d, q, c)
            changed = True
        whole[near] = t
        whole = np.delete(whole, near[~alive], axis=0)
        if not changed:
            break
    return whole


def export_safe(vertices, triangles):
    """(float32 vertices, int32 triangles) of the same shell, safe to move.

    Below 256 mm float32 holds every point of the grid exactly, so shifting
    the part onto the bed rounds nothing and no triangle can collapse.
    """
    v = np.round(np.asarray(vertices, dtype=np.float64) * GRID_PER_MM) / GRID_PER_MM
    t = repair_flat_triangles(v, triangles)
    used, t = np.unique(t, return_inverse=True)
    return v[used].astype(np.float32), t.reshape(-1, 3).astype(np.int32)
