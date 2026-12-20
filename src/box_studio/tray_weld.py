"""Weld wall-mounted prisms (tray ledges, rails, stops, snap bumps) into a shell.

The enclosure meshes of every box style are closed, oriented boundaries whose
straight inner walls are planar. A support is a convex profile in the wall's
(u = inward distance, z) plane, extruded along the wall between s0 and s1.
Welding imprints the support's footprint rectangle on the planar wall by exact
edge splits (neighbouring triangles are split on the shared edge, so no
T-junction is created), removes the footprint and closes the opening with the
prism's faces. The result is one closed shell: no overlapping solids, and the
enclosure geometry outside the footprints is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .mesh_generator import MeshData, np

# Wall name -> (normal axis, outward sign, tangent axis)
WALL_FRAMES = {
    "left": (0, -1, 1),
    "right": (0, 1, 1),
    "front": (1, -1, 0),
    "back": (1, 1, 0),
}
_PLANE_TOL = 2e-3
_SNAP = 1e-3


class WeldError(ValueError):
    """A support does not land completely on a flat inner wall."""

    def __init__(self, wall: str, message: str = "") -> None:
        super().__init__(message or f"support does not sit on a flat {wall} wall")
        self.wall = wall


@dataclass(frozen=True)
class WallPrism:
    wall: str
    s0: float
    s1: float
    # Convex profile (u, z): first and last points on the wall (u == 0), top first.
    profile: tuple[tuple[float, float], ...]
    kind: str = "ledge"

    @property
    def z_range(self) -> tuple[float, float]:
        zs = [self.profile[0][1], self.profile[-1][1]]
        return min(zs), max(zs)


def find_wall_plane(mesh: MeshData, wall: str, s: float, z: float) -> float | None:
    """Signed coordinate of the first inward-facing wall hit from the centre."""
    axis, sign, s_axis = WALL_FRAMES[wall]
    v = np.asarray(mesh.vertices, dtype=np.float64)
    t = np.asarray(mesh.triangles)
    tri = v[t]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1)
    ok = length > 0
    facing = np.zeros(len(t), dtype=bool)
    facing[ok] = (n[ok, axis] / length[ok]) * (-sign) > 0.9999
    cand = tri[facing]
    if not len(cand):
        return None
    a = cand[:, :, [s_axis, 2]]
    p = np.array([s, z])
    v0, v1 = a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]
    v2 = p - a[:, 0]
    den = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
    good = np.abs(den) > 1e-12
    den = np.where(good, den, 1.0)
    l1 = (v2[:, 0] * v1[:, 1] - v2[:, 1] * v1[:, 0]) / den
    l2 = (v0[:, 0] * v2[:, 1] - v0[:, 1] * v2[:, 0]) / den
    inside = good & (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9)
    if not inside.any():
        return None
    coords = cand[inside][:, :, axis].mean(axis=1)
    outward = coords * sign
    keep = outward > 0
    if not keep.any():
        return None
    return float(coords[keep][np.argmin(outward[keep])])


def _clean_profile(profile):
    pts = [tuple(map(float, q)) for q in profile]
    if len(pts) < 3 or abs(pts[0][0]) > 1e-9 or abs(pts[-1][0]) > 1e-9:
        raise ValueError("support profile must start and end on the wall")
    if pts[0][1] <= pts[-1][1]:
        raise ValueError("support profile must list the top wall point first")
    out = []
    for i, q in enumerate(pts):
        a, b = pts[i - 1], pts[(i + 1) % len(pts)]
        cross = (q[0] - a[0]) * (b[1] - q[1]) - (q[1] - a[1]) * (b[0] - q[0])
        if abs(cross) > 1e-9 or i in (0, len(pts) - 1):
            out.append(q)
    return out


def weld_prisms(mesh: MeshData, prisms: Sequence[WallPrism], part: str | None = None) -> MeshData:
    """Return a new closed shell with every prism welded to its wall."""
    vertices = np.asarray(mesh.vertices, dtype=np.float64).copy()
    triangles = np.asarray(mesh.triangles, dtype=np.int64).copy()
    for prism in prisms:
        vertices, triangles = _weld_one(vertices, triangles, prism)
    return finalize_mesh(vertices, triangles, part or mesh.part, mesh.interface_error_mm)


def finalize_mesh(vertices, triangles, part, error) -> MeshData:
    v = np.asarray(vertices, dtype=np.float32)
    t = np.asarray(triangles, dtype=np.int32)
    tri = v[t].astype(np.float64)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1)
    if np.any(length <= 0):
        raise ValueError("Degenerate support weld; adjust the support size by 0.1 mm.")
    volume = float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6000)
    lo, hi = v.min(axis=0), v.max(axis=0)
    return MeshData(
        v,
        t,
        (n / length[:, None]).astype(np.float32),
        {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
        volume,
        part,
        error,
    )


def _weld_one(vertices, triangles, prism: WallPrism):
    axis, sign, s_axis = WALL_FRAMES[prism.wall]
    profile = _clean_profile(prism.profile)
    zmin, zmax = profile[-1][1], profile[0][1]
    s0, s1 = sorted((float(prism.s0), float(prism.s1)))
    probe = MeshData(vertices, triangles, np.zeros((len(triangles), 3)), {}, 0.0)
    W = find_wall_plane(probe, prism.wall, (s0 + s1) / 2, (zmin + zmax) / 2)
    if W is None:
        raise WeldError(prism.wall)
    tri = vertices[triangles]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1)
    length = np.where(length > 0, length, 1.0)
    region = ((n[:, axis] / length) * (-sign) > 0.9999) & np.all(
        np.abs(tri[:, :, axis] - W) < _PLANE_TOL, axis=1
    )
    # Restrict to the wall band near the footprint (cheap superset).
    s_lo = tri[:, :, s_axis].min(axis=1)
    s_hi = tri[:, :, s_axis].max(axis=1)
    z_lo = tri[:, :, 2].min(axis=1)
    z_hi = tri[:, :, 2].max(axis=1)
    region &= (s_hi > s0 - 1e-6) & (s_lo < s1 + 1e-6)
    region_ids = np.flatnonzero(region)
    if not len(region_ids):
        raise WeldError(prism.wall)
    # Local set: region plus every triangle sharing an edge with it.
    nv = len(vertices)

    def keys(tris):
        e = np.concatenate((tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]))
        return np.minimum(e[:, 0], e[:, 1]) * nv + np.maximum(e[:, 0], e[:, 1])

    region_keys = np.unique(keys(triangles[region_ids]))
    all_keys = keys(triangles).reshape(3, -1).T
    touching = np.flatnonzero(np.isin(all_keys, region_keys).any(axis=1))
    local_ids = np.union1d(region_ids, touching)
    keep_mask = np.ones(len(triangles), dtype=bool)
    keep_mask[local_ids] = False
    local = [list(map(int, triangles[i])) for i in local_ids]
    in_region = [bool(region[i]) for i in local_ids]
    verts = [vertices[i] for i in range(nv)]  # lazily referenced list
    verts = list(vertices)

    def coord2(vid):
        q = verts[vid]
        return q[s_axis], q[2]

    def cut(which, c):
        splits = {}
        for t, reg in zip(local, in_region):
            if not reg:
                continue
            d = [coord2(x)[which] - c for x in t]
            side = [0 if abs(x) <= _SNAP else (1 if x > 0 else -1) for x in d]
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                if side[k] * side[(k + 1) % 3] < 0:
                    key = (min(a, b), max(a, b))
                    if key not in splits:
                        pa, pb = verts[a], verts[b]
                        da, db = d[k], d[(k + 1) % 3]
                        w = da / (da - db)
                        q = pa + (pb - pa) * w
                        q = q.copy()
                        if which == 0:
                            q[s_axis] = c
                        else:
                            q[2] = c
                        q[axis] = W if abs(pa[axis] - W) < _PLANE_TOL and abs(pb[axis] - W) < _PLANE_TOL else q[axis]
                        verts.append(q)
                        splits[key] = len(verts) - 1
        if not splits:
            return
        new_local, new_region = [], []
        found = {key: 0 for key in splits}
        for t, reg in zip(local, in_region):
            marks = []
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                key = (min(a, b), max(a, b))
                if key in splits:
                    found[key] += 1
                    marks.append(k)
            if not marks:
                new_local.append(t)
                new_region.append(reg)
                continue
            if len(marks) == 1:
                k = marks[0]
                a, b, c3 = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
                m = splits[(min(a, b), max(a, b))]
                pieces = [[a, m, c3], [m, b, c3]]
            elif len(marks) == 2:
                # Rotate so the unsplit edge is (c, a).
                unsplit = ({0, 1, 2} - set(marks)).pop()
                k = (unsplit + 1) % 3
                a, b, c3 = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
                m = splits[(min(a, b), max(a, b))]
                q = splits[(min(b, c3), max(b, c3))]
                pieces = [[m, b, q], [a, m, q], [a, q, c3]]
            else:
                raise WeldError(prism.wall, "support cut crosses a triangle three times")
            new_local.extend(pieces)
            new_region.extend([reg] * len(pieces))
        if any(count != 2 for count in found.values()):
            raise WeldError(prism.wall, "open wall edge near support")
        local[:] = new_local
        in_region[:] = new_region

    for which, c in ((0, s0), (0, s1), (1, zmin), (1, zmax)):
        cut(which, c)

    removed, remaining = [], []
    area = 0.0
    for t, reg in zip(local, in_region):
        if reg:
            pts = [coord2(x) for x in t]
            cs = sum(q[0] for q in pts) / 3
            cz = sum(q[1] for q in pts) / 3
            if s0 < cs < s1 and zmin < cz < zmax:
                removed.append(t)
                area += abs(
                    (pts[1][0] - pts[0][0]) * (pts[2][1] - pts[0][1])
                    - (pts[1][1] - pts[0][1]) * (pts[2][0] - pts[0][0])
                ) / 2
                continue
        remaining.append(t)
    target = (s1 - s0) * (zmax - zmin)
    if abs(area - target) > max(1e-3, target * 1e-5):
        raise WeldError(prism.wall)
    directed = {(t[k], t[(k + 1) % 3]) for t in removed for k in range(3)}
    boundary = [e for e in directed if (e[1], e[0]) not in directed]
    bverts = {x for e in boundary for x in e}
    tol = 2 * _SNAP

    def side(pred, key):
        return sorted((x for x in bverts if pred(coord2(x))), key=lambda x: key(coord2(x)))

    top = side(lambda q: abs(q[1] - zmax) < tol, lambda q: q[0])
    bottom = side(lambda q: abs(q[1] - zmin) < tol, lambda q: q[0])
    left = side(lambda q: abs(q[0] - s0) < tol, lambda q: q[1])
    right = side(lambda q: abs(q[0] - s1) < tol, lambda q: q[1])
    if len(set(top) | set(bottom) | set(left) | set(right)) != len(bverts) or min(
        len(top), len(bottom), len(left), len(right)
    ) < 2:
        raise WeldError(prism.wall, "support footprint is not a clean rectangle")

    def point(s, u, z):
        q = np.zeros(3)
        q[s_axis] = s
        q[axis] = W - sign * u
        q[2] = z
        return q

    def new_vertex(s, u, z):
        verts.append(point(s, u, z))
        return len(verts) - 1

    k = len(profile)
    at0 = {i: new_vertex(s0, *profile[i]) for i in range(1, k - 1)}
    at1 = {i: new_vertex(s1, *profile[i]) for i in range(1, k - 1)}
    cu = sum(q[0] for q in profile) / k
    cz = sum(q[1] for q in profile) / k
    interior = point((s0 + s1) / 2, cu, cz)
    faces = []
    for i in range(k - 1):
        if i == 0 or i == k - 2:
            wall_pts = top if i == 0 else bottom
            j = 1 if i == 0 else k - 2
            o0, o1 = at0[j], at1[j]
            for a, b in zip(wall_pts, wall_pts[1:]):
                faces.append([o0, a, b])
            faces.append([o0, wall_pts[-1], o1])
            if i == 0 and k == 3:
                continue
        else:
            faces.append([at0[i], at1[i], at1[i + 1]])
            faces.append([at0[i], at1[i + 1], at0[i + 1]])
    for ends, at in ((left, at0), (right, at1)):
        loop = list(ends) + [at[i] for i in range(1, k - 1)]
        pivot = loop.index(at[1])
        m = len(loop)
        for step in range(1, m - 1):
            a, b = loop[(pivot + step) % m], loop[(pivot + step + 1) % m]
            faces.append([at[1], a, b])
    oriented = []
    for f in faces:
        p0, p1, p2 = (verts[x] for x in f)
        nrm = np.cross(p1 - p0, p2 - p0)
        if np.linalg.norm(nrm) <= 1e-12:
            raise WeldError(prism.wall, "degenerate support face")
        centre = (p0 + p1 + p2) / 3
        oriented.append(f if np.dot(nrm, centre - interior) > 0 else [f[0], f[2], f[1]])
    new_tris = np.asarray(remaining + oriented, dtype=np.int64)
    out_v = np.asarray(verts, dtype=np.float64)
    out_t = np.concatenate((triangles[keep_mask], new_tris))
    return out_v, out_t
