"""Text on curved surfaces: wrap around cylinders, project onto anything else.

Flat faces are handled exactly by ``typography_geometry.merge_artwork_into_face``.
Where the surface under the text is not one flat area (a jar's side, a
rounded edge, a dome), the text is built as its own closed solid that
follows the surface instead:

* the surface near the anchor is classified as a cylinder (normals share one
  perpendicular axis) or as a general surface;
* a cylinder wraps the text around its axis (arc length = text x or y);
  other surfaces get the text projected along the anchor normal;
* the ink triangulation is refined until no edge is longer than about
  1.5 mm, mapped onto the surface (sampled on a 0.5 mm grid by ray casting)
  and extruded along the local outward direction.

No mesh boolean is needed: raised text is a solid sunk slightly into the
wall, an inlay is a solid that ends flush with the surface (a later part
takes the overlap in the slicer), and engraving is a negative volume.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .typography_geometry import ArtworkError, face_basis, triangulate

SINK_MM = 0.3          # raised text reaches this far into the wall (no gap)
ENGRAVE_LIFT_MM = 0.3  # negative volume pokes out of the surface by this much
GRID_MM = 0.5
MAX_EDGE_MM = 1.5


# ---------------------------------------------------------------------------
# ray casting


def raycast(V, T, origins, dirs, pick="first", target=None, chunk=None):
    """Hit distance and triangle per ray (nan / -1 when the ray misses).

    ``pick`` is "first" (smallest positive t) or "near" (t closest to
    ``target``, one value per ray).
    """
    V = np.asarray(V, dtype=float)
    T = np.asarray(T, dtype=np.int64)
    origins = np.asarray(origins, dtype=float)
    dirs = np.asarray(dirs, dtype=float)
    n = len(origins)
    t_out = np.full(n, np.nan)
    tri_out = np.full(n, -1, dtype=np.int64)
    if not len(T) or not n:
        return t_out, tri_out
    if chunk is None:
        chunk = int(min(512, max(1, 2_000_000 // len(T))))
    A = V[T[:, 0]]
    E1 = V[T[:, 1]] - A
    E2 = V[T[:, 2]] - A
    for s in range(0, n, chunk):
        O = origins[s:s + chunk, None, :]
        D = dirs[s:s + chunk, None, :]
        P = np.cross(D, E2[None])
        det = np.einsum("rtk,tk->rt", P, E1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        Tv = O - A[None]
        u = np.einsum("rtk,rtk->rt", Tv, P) * inv
        Q = np.cross(Tv, E1[None])
        v = np.einsum("rtk,rtk->rt", np.broadcast_to(D, Q.shape), Q) * inv
        t = np.einsum("rtk,tk->rt", Q, E2) * inv
        hit = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-6)
        if pick == "near":
            score = np.where(hit, np.abs(t - np.asarray(target)[s:s + chunk, None]), np.inf)
        else:
            score = np.where(hit, t, np.inf)
        best = np.argmin(score, axis=1)
        rows = np.arange(len(best))
        good = np.isfinite(score[rows, best])
        t_out[s:s + chunk][good] = t[rows, best][good]
        tri_out[s:s + chunk][good] = best[good]
    return t_out, tri_out


def _text_coords(surf, P):
    """Text coordinates (x, y) of 3D points, for binning rays and triangles."""
    if surf.kind == "projection":
        q = P - surf.origin
        return np.stack((q @ surf.u, q @ surf.v), axis=-1)
    q = P - surf.center
    a = q @ surf.axis
    w = surf.u if surf.wrap == "x" else surf.v
    t = np.arctan2(q @ w, q @ surf.n) * surf.radius
    return np.stack((t, a), axis=-1) if surf.wrap == "x" else np.stack((a, t), axis=-1)


def binned_raycast(surf, V, T, ray_xy, origins, dirs, pick="first", target=None, bin_mm=1.0):
    """``raycast`` that only tests triangles overlapping each ray's band of text y."""
    T = np.asarray(T, dtype=np.int64)
    n = len(origins)
    t_out = np.full(n, np.nan)
    tri_out = np.full(n, -1, dtype=np.int64)
    if not len(T) or not n:
        return t_out, tri_out
    txy = _text_coords(surf, np.asarray(V, dtype=float)[T])  # (m, 3, 2)
    y_lo, y_hi = txy[:, :, 1].min(axis=1), txy[:, :, 1].max(axis=1)
    if surf.kind == "cylinder":
        x_span = np.ptp(txy[:, :, 0], axis=1)
        seam = x_span > math.pi * surf.radius  # straddles the far side: keep everywhere
        if surf.wrap == "y":
            y_lo = np.where(np.ptp(txy[:, :, 1], axis=1) > math.pi * surf.radius, -np.inf, y_lo)
            y_hi = np.where(np.ptp(txy[:, :, 1], axis=1) > math.pi * surf.radius, np.inf, y_hi)
        del seam
    ry = np.asarray(ray_xy, dtype=float)[:, 1]
    bins = np.floor((ry - ry.min()) / bin_mm).astype(int)
    target = None if target is None else np.asarray(target, dtype=float)
    for b in np.unique(bins):
        rows = np.nonzero(bins == b)[0]
        lo = ry.min() + b * bin_mm - 1e-6
        hi = lo + bin_mm + 2e-6
        tris = np.nonzero((y_hi >= lo) & (y_lo <= hi))[0]
        if not len(tris):
            continue
        t, k = raycast(V, T[tris], origins[rows], dirs[rows], pick=pick,
                       target=None if target is None else target[rows])
        t_out[rows] = t
        good = k >= 0
        tri_out[rows[good]] = tris[k[good]]
    return t_out, tri_out


def _unit(a):
    a = np.asarray(a, dtype=float)
    length = np.linalg.norm(a, axis=-1, keepdims=True)
    return a / np.where(length > 0, length, 1.0)


# ---------------------------------------------------------------------------
# surface model


@dataclass
class SurfaceMap:
    kind: str               # "cylinder" or "projection"
    origin: np.ndarray      # surface point at the text anchor
    n: np.ndarray           # outward normal at the anchor
    u: np.ndarray           # text x direction at the anchor
    v: np.ndarray           # text y direction at the anchor
    axis: np.ndarray | None = None    # cylinder: unit axis, along the unwrapped coordinate
    center: np.ndarray | None = None  # cylinder: axis point level with the anchor
    radius: float = 0.0
    wrap: str = "x"                   # cylinder: which text coordinate wraps

    def as_dict(self):
        out = {"kind": self.kind, "origin": self.origin.tolist(), "n": self.n.tolist(),
               "u": self.u.tolist(), "v": self.v.tolist()}
        if self.kind == "cylinder":
            out.update(axis=self.axis.tolist(), center=self.center.tolist(),
                       radius=round(float(self.radius), 4), wrap=self.wrap,
                       w=(self.u if self.wrap == "x" else self.v).tolist())
        return out

    def rays(self, xy, lift):
        """Ray origin, direction and the expected hit distance for text points."""
        xy = np.asarray(xy, dtype=float)
        if self.kind == "projection":
            o = self.origin + xy[:, :1] * self.u + xy[:, 1:2] * self.v + lift * self.n
            d = np.broadcast_to(-self.n, o.shape).copy()
            return o, d, np.full(len(xy), lift), np.broadcast_to(self.n, o.shape).copy()
        t, a = (xy[:, 0], xy[:, 1]) if self.wrap == "x" else (xy[:, 1], xy[:, 0])
        w = self.u if self.wrap == "x" else self.v
        theta = t / self.radius
        radial = np.cos(theta)[:, None] * self.n + np.sin(theta)[:, None] * w
        o = self.center + a[:, None] * self.axis
        return o, radial, np.full(len(xy), self.radius), radial


def surface_frame(V, T, N, anchor, normal, reach):
    """Classify the surface around ``anchor`` and build the text frame."""
    V = np.asarray(V, dtype=float)
    T = np.asarray(T, dtype=np.int64)
    N = np.asarray(N, dtype=float)
    anchor = np.asarray(anchor, dtype=float)
    n_hint = _unit(normal)
    tri = V[T]
    cen = tri.mean(axis=1)
    area = 0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    # Snap the anchor onto the surface it came from (the pick may be rounded).
    o = anchor + n_hint * 2.0
    t, k = raycast(V, T, o[None], -n_hint[None])
    if not np.isfinite(t[0]):
        raise ArtworkError("off_surface", "Part of the text falls off the edge of the surface here.")
    p0 = o - t[0] * n_hint
    # Classify from the neighbourhood only: a long text's full reach can take in
    # the far side of a thin wall (an inner surface facing the same way).
    near = (np.linalg.norm(cen - p0, axis=1) < min(max(reach, 3.0), 20.0)) & (N @ n_hint > 0.2) & (area > 1e-9)
    if near.sum() < 3:
        near = np.zeros(len(T), dtype=bool)
        near[k[0]] = True
    w = area[near]
    nn = N[near]
    M = (nn * w[:, None]).T @ nn / w.sum()
    evals, evecs = np.linalg.eigh(M)
    local = np.linalg.norm(cen - p0, axis=1) < 1.0
    local &= N @ n_hint > 0.5
    n0 = _unit((N[local] * area[local, None]).sum(axis=0)) if local.any() else N[k[0]]
    u0, v0, n0 = face_basis(n0)
    cyl = None
    if evals[1] > 0.004 * evals[2] and evals[0] < 0.08 * evals[1]:
        axis = evecs[:, 0]
        # Fit p_i = c + R n_i in the plane across the axis.
        pts = cen[near] - np.outer(cen[near] @ axis, axis)
        nrm = _unit(nn - np.outer(nn @ axis, axis))
        e1 = _unit(np.cross(axis, [1.0, 0.0, 0.0] if abs(axis[0]) < 0.9 else [0.0, 1.0, 0.0]))
        e2 = np.cross(axis, e1)
        A = np.zeros((2 * len(pts), 3))
        b = np.zeros(2 * len(pts))
        A[0::2, 0] = 1.0
        A[1::2, 1] = 1.0
        A[0::2, 2] = nrm @ e1
        A[1::2, 2] = nrm @ e2
        b[0::2] = pts @ e1
        b[1::2] = pts @ e2
        sol, *_ = np.linalg.lstsq(A * np.repeat(np.sqrt(w), 2)[:, None], b * np.repeat(np.sqrt(w), 2), rcond=None)
        R = float(sol[2])
        res = A @ sol - b
        if 0.5 < R < 2000 and float(np.sqrt(np.mean(res ** 2))) < 0.05 * R + 0.3:
            c = sol[0] * e1 + sol[1] * e2
            center = c + float(p0 @ axis) * axis
            radial = p0 - center
            radial -= (radial @ axis) * axis
            rad = float(np.linalg.norm(radial))
            if rad > 0.5:
                cyl = (axis, center, rad, _unit(radial))
    if cyl is not None:
        axis, center, rad, n_r = cyl
        if abs(axis @ v0) >= abs(axis @ u0):
            wrap = "x"
            axis = axis if axis @ v0 >= 0 else -axis
            v = axis
            u = _unit(np.cross(v, n_r))
        else:
            wrap = "y"
            axis = axis if axis @ u0 >= 0 else -axis
            u = axis
            v = _unit(np.cross(n_r, u))
        return SurfaceMap("cylinder", center + rad * n_r, n_r, u, v, axis, center, rad, wrap)
    return SurfaceMap("projection", p0, n0, u0, v0)


# ---------------------------------------------------------------------------
# mesh building


def _ink_mesh(artwork):
    """Triangulated ink (regions with holes) in text coordinates."""
    pts, tris = [], []
    base = 0
    for region in artwork.regions:
        loops = [np.asarray(region.outer, float)] + [np.asarray(h, float) for h in region.holes]
        P = np.vstack(loops)
        idx, cursor = [], 0
        for l in loops:
            idx.append(list(range(cursor, cursor + len(l))))
            cursor += len(l)
        for a, b, c in triangulate(P, idx[0], idx[1:]):
            tris.append((a + base, b + base, c + base))
        pts.append(P)
        base += len(P)
    if not tris:
        raise ArtworkError("triangulate", "Could not triangulate the artwork outline.")
    return np.vstack(pts), np.array(tris, dtype=np.int64)


def refine(P, T, max_edge=MAX_EDGE_MM, rounds=8):
    """Split edges longer than ``max_edge`` (conforming: shared midpoints)."""
    P = [tuple(p) for p in np.asarray(P, float)]
    T = [tuple(t) for t in np.asarray(T, np.int64)]
    limit2 = max_edge * max_edge
    for _ in range(rounds):
        pts = np.array(P)
        mids = {}
        for t in T:
            for k in range(3):
                a, b = t[k], t[(k + 1) % 3]
                key = (a, b) if a < b else (b, a)
                if key in mids:
                    continue
                d = pts[a] - pts[b]
                if d @ d > limit2:
                    mids[key] = len(P)
                    P.append(tuple((pts[a] + pts[b]) / 2))
        if not mids:
            break
        out = []
        for a, b, c in T:
            m = [mids.get((min(x, y), max(x, y))) for x, y in ((a, b), (b, c), (c, a))]
            ab, bc, ca = m
            count = sum(x is not None for x in m)
            if count == 0:
                out.append((a, b, c))
            elif count == 3:
                out += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
            elif count == 1:
                if ab is not None:
                    out += [(a, ab, c), (ab, b, c)]
                elif bc is not None:
                    out += [(a, b, bc), (a, bc, c)]
                else:
                    out += [(a, b, ca), (ca, b, c)]
            else:
                if ca is None:      # ab, bc
                    out += [(a, ab, c), (ab, b, bc), (ab, bc, c)]
                elif ab is None:    # bc, ca
                    out += [(a, b, ca), (b, bc, ca), (ca, bc, c)]
                else:               # ab, ca
                    out += [(a, ab, ca), (ab, b, c), (ab, c, ca)]
        T = out
    return np.array(P), np.array(T, dtype=np.int64)


def boundary_edges(T):
    """Directed edges used by one triangle only (the cap's outline)."""
    E = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    key = np.sort(E, axis=1)
    _, inv, counts = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    return E[counts[inv.ravel()] == 1]


def _interp_grid(gx, gy, values, xy):
    """Bilinear interpolation of grid ``values`` (ny, nx, k) at points xy."""
    fx = np.clip((xy[:, 0] - gx[0]) / (gx[1] - gx[0]), 0, len(gx) - 1.000001)
    fy = np.clip((xy[:, 1] - gy[0]) / (gy[1] - gy[0]), 0, len(gy) - 1.000001)
    ix, iy = np.floor(fx).astype(int), np.floor(fy).astype(int)
    tx, ty = (fx - ix)[:, None], (fy - iy)[:, None]
    v00 = values[iy, ix]
    v10 = values[iy, ix + 1]
    v01 = values[iy + 1, ix]
    v11 = values[iy + 1, ix + 1]
    return (v00 * (1 - tx) + v10 * tx) * (1 - ty) + (v01 * (1 - tx) + v11 * tx) * ty


@dataclass
class CurvedText:
    surface: SurfaceMap
    points: np.ndarray      # refined 2D vertices (text coordinates)
    triangles: np.ndarray   # cap triangles (CCW seen from outside)
    base: np.ndarray        # surface point per vertex
    out: np.ndarray         # unit outward direction per vertex
    thickness: float        # thinnest wall measured under the text

    def solid(self, top, bottom):
        """Closed solid between offsets ``bottom`` < ``top`` along the outward direction."""
        n = len(self.points)
        Vt = self.base + top * self.out
        Vb = self.base + bottom * self.out
        tris = [self.triangles + n, self.triangles[:, [0, 2, 1]]]
        e = boundary_edges(self.triangles)
        a, b = e[:, 0], e[:, 1]
        tris.append(np.column_stack((a, b, b + n)))
        tris.append(np.column_stack((a, b + n, a + n)))
        return np.vstack((Vb, Vt)), np.vstack(tris)

    def skin(self, lift=0.04):
        """Open top surface just above the wall, for preview colouring."""
        return self.base + lift * self.out, self.triangles.copy()


def map_text(V, T, N, artwork, anchor, normal, measure_thickness=False):
    """Fit ``artwork`` (text coordinates, mm) onto the surface at ``anchor``."""
    V = np.asarray(V, dtype=float)
    T = np.asarray(T, dtype=np.int64)
    x0, y0, x1, y1 = artwork.bounds
    reach = 0.5 * math.hypot(x1 - x0, y1 - y0) + 2.0
    surf = surface_frame(V, T, N, anchor, normal, reach)
    if surf.kind == "cylinder":
        span = (x1 - x0) if surf.wrap == "x" else (y1 - y0)
        if span > 2 * math.pi * surf.radius * 0.9:
            raise ArtworkError("wraps_around", "The text is longer than the way around this surface.")
    # Candidate triangles near the text.
    # Candidate triangles near the text, by bounding box (faces can be huge;
    # a cylinder's text can wrap beyond any box around the anchor).
    tri = V[T]
    if surf.kind == "cylinder":
        rel = tri - surf.center
        along = rel @ surf.axis
        a_lo, a_hi = ((y0, y1) if surf.wrap == "x" else (x0, x1))
        radial = np.linalg.norm(rel - along[..., None] * surf.axis, axis=2)
        band = max(3.0, 0.2 * surf.radius)
        cand = np.nonzero((along.max(axis=1) > a_lo - 3) & (along.min(axis=1) < a_hi + 3) &
                          (radial.max(axis=1) > surf.radius - band) &
                          (radial.min(axis=1) < surf.radius + band))[0]
    else:
        lo, hi = tri.min(axis=1), tri.max(axis=1)
        box = reach + 4.0
        cand = np.nonzero(((lo <= surf.origin + box) & (hi >= surf.origin - box)).all(axis=1))[0]
    # Only surfaces facing the text can carry it.
    tri_c = V[T[cand]].mean(axis=1)
    out_dir = _unit(tri_c - surf.center - np.outer((tri_c - surf.center) @ surf.axis, surf.axis)) \
        if surf.kind == "cylinder" else surf.n
    facing_c = np.einsum("ij,ij->i", np.asarray(N, dtype=float)[cand], np.broadcast_to(out_dir, (len(cand), 3)))
    near_T = T[cand]
    cand = cand[facing_c > 0.05]
    sub_T = T[cand]
    # Sample the surface on a grid covering the text.
    m = 1.0
    nx = max(2, int(math.ceil((x1 - x0 + 2 * m) / GRID_MM)) + 1)
    ny = max(2, int(math.ceil((y1 - y0 + 2 * m) / GRID_MM)) + 1)
    gx = np.linspace(x0 - m, x1 + m, nx)
    gy = np.linspace(y0 - m, y1 + m, ny)
    G = np.array(np.meshgrid(gx, gy)).reshape(2, -1).T
    lift = 0.5 * reach + 5.0
    o, d, expect, outward = surf.rays(G, lift)
    if surf.kind == "cylinder":
        t, k = binned_raycast(surf, V, sub_T, G, o, d, pick="near", target=expect)
    else:
        t, k = binned_raycast(surf, V, sub_T, G, o, d, pick="first")
    hit_p = o + t[:, None] * d
    # Which grid cells does the ink actually touch? Misses elsewhere are fine.
    P2, Tc = _ink_mesh(artwork)
    P2, Tc = refine(P2, Tc)
    ix = np.clip(np.rint((P2[:, 0] - gx[0]) / (gx[1] - gx[0])).astype(int), 0, nx - 1)
    iy = np.clip(np.rint((P2[:, 1] - gy[0]) / (gy[1] - gy[0])).astype(int), 0, ny - 1)
    need = np.zeros((ny, nx), dtype=bool)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            need[np.clip(iy + dy, 0, ny - 1), np.clip(ix + dx, 0, nx - 1)] = True
    ok = np.isfinite(t).reshape(ny, nx)
    if (need & ~ok).any():
        raise ArtworkError("off_surface", "Part of the text falls off the edge of the surface here.")
    # Steps, holes and edges under the text: neighbouring samples must stay close.
    tg = np.where(ok, t.reshape(ny, nx), np.nan)
    jump = 0.6 + 2.0 * GRID_MM
    for dt, pair in ((np.abs(np.diff(tg, axis=1)), need[:, 1:] & need[:, :-1]),
                     (np.abs(np.diff(tg, axis=0)), need[1:, :] & need[:-1, :])):
        if (pair & (dt > jump)).any():
            raise ArtworkError("surface_step", "The text crosses a step, hole or edge in the surface here.")
    # Steep or back-facing areas would smear the letters.
    tri_n = np.asarray(N, dtype=float)[cand]
    facing = np.full(len(G), 1.0)
    good = np.isfinite(t)
    facing[good] = np.einsum("ij,ij->i", tri_n[k[good]], outward[good])
    if ((facing.reshape(ny, nx) < 0.3) & need).any():
        raise ArtworkError("too_steep", "The surface turns too sharply under the text. Make it smaller or move it.")
    hit_p[~good] = (o + expect[:, None] * d)[~good]  # filled, never used by the ink
    grid_p = hit_p.reshape(ny, nx, 3)
    grid_o = outward.reshape(ny, nx, 3)
    base = _interp_grid(gx, gy, grid_p, P2)
    out = _unit(_interp_grid(gx, gy, grid_o, P2))
    thickness = math.inf
    if measure_thickness:
        step = max(1, len(base) // 1500)
        sample = base[::step]
        so = _unit(out[::step])
        tt, _ = binned_raycast(surf, V, near_T, P2[::step], sample - 0.01 * so, -so, pick="first")
        if np.isfinite(tt).any():
            thickness = float(np.nanmin(tt)) + 0.01
    return CurvedText(surf, P2, Tc, base, out, thickness)
