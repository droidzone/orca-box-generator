"""Geometry for wall mounting and label holders.

Features are lofts: a chain of outlines with matching points at increasing
height above a flat face. ``attach`` opens the face along the first outline
and joins the loft to it, so the part stays one closed shell and the rest of
its surface is untouched. The same lofts, closed at both ends, make the
separate parts (plates, cleat rail, connectors, label cards).

Local frame of a face: u to the right and v up when looking at the face from
outside, w outwards. Everything is sized to print without supports: boxes and
drawers stand on their floor, a cabinet lies on its back.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .mesh_cleanup import export_safe
from .mesh_generator import MeshData
from .mounting import (
    HEX_PLUG_FLATS,
    HEX_PLUG_LENGTH,
    HEX_ROW_PITCH,
    LABEL_LIP,
    LABEL_LIP_THICKNESS,
    LABEL_PLAY,
    LABEL_WALL,
    PAD_THICKNESS,
    PLATE_THICKNESS,
    SLOT_DEPTH,
    SLOT_FLARE,
    SLOT_FLOOR,
    SLOT_MIN_RUN,
    SLOT_NARROW,
    SLOT_PITCH,
    SLOT_STRAIGHT,
    SLOT_TOP_MARGIN,
    SLOT_WIDE,
    labels_active,
    mounting_part_key,
    wall_active,
)
from .typography import decorate_part, layout_text, normalize_design_objects
from .typography_geometry import (
    Artwork,
    ArtworkError,
    FacePlane,
    _project,
    face_basis,
    merge_artwork_into_face,
    triangulate,
)

FACE_NORMALS = {
    "front": (0.0, -1.0, 0.0),
    "back": (0.0, 1.0, 0.0),
    "left": (-1.0, 0.0, 0.0),
    "right": (1.0, 0.0, 0.0),
}
LABEL_MIN_SIDE = 3.5  # shortest sides that still hold a card
FACE_MARGIN = 0.3  # flat border needed around an attached outline


# --------------------------------------------------------------------------- shells

@dataclass
class Shell:
    """Mutable triangle shell while features are being attached."""

    V: np.ndarray
    T: np.ndarray

    @classmethod
    def of(cls, mesh: MeshData) -> "Shell":
        return cls(np.asarray(mesh.vertices, dtype=float), np.asarray(mesh.triangles, dtype=np.int64))

    def normals(self) -> np.ndarray:
        tri = self.V[self.T]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        length = np.linalg.norm(n, axis=1)
        return n / np.where(length > 0, length, 1.0)[:, None]

    def mesh(self, part: str, error: float = 0.0) -> MeshData:
        used, t = np.unique(self.T, return_inverse=True)
        v, t = export_safe(self.V[used], t.reshape(-1, 3))
        tri = v[t].astype(np.float64)
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        length = np.linalg.norm(n, axis=1)
        n = n / np.where(length > 0, length, 1.0)[:, None]
        volume = float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6000)
        lo, hi = v.min(axis=0), v.max(axis=0)
        return MeshData(v, t, n.astype(np.float32),
                        {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                        volume, part, error)


def _loft_faces(ids: list[list[int]]) -> list[tuple[int, int, int]]:
    """Side strips between consecutive loops of vertex ids (outward for CCW)."""
    faces = []
    for a, b in zip(ids, ids[1:]):
        n = len(a)
        for k in range(n):
            j = (k + 1) % n
            for tri in ((a[k], a[j], b[j]), (a[k], b[j], b[k])):
                if len(set(tri)) == 3:
                    faces.append(tri)
    return faces


def _compact(ids: list[int]) -> list[int]:
    """Drop consecutive repeats (points that a loft step folds together)."""
    out = [i for k, i in enumerate(ids) if i != ids[k - 1]]
    return out or ids[:1]


class _Builder:
    def __init__(self, base: int = 0):
        self.base = base
        self.points: list[tuple[float, float, float]] = []
        self.index: dict[tuple[float, float, float], int] = {}

    def level(self, loop, w) -> list[int]:
        out = []
        for u, v in loop:
            key = (round(float(u), 6), round(float(v), 6), round(float(w), 6))
            if key not in self.index:
                self.index[key] = self.base + len(self.points)
                self.points.append(key)
            out.append(self.index[key])
        return out

    def cap(self, ids: list[int], holes=()) -> list[tuple[int, int, int]]:
        loops = [_compact(ids)] + [_compact(h)[::-1] for h in holes]
        flat = [i for loop in loops for i in loop]
        P = np.array([self.points[i - self.base][:2] for i in flat])
        local, at = [], 0
        for loop in loops:
            local.append(list(range(at, at + len(loop))))
            at += len(loop)
        return [(flat[a], flat[b], flat[c]) for a, b, c in triangulate(P, local[0], local[1:])]


def loft_solid(levels, top=(), bottom=(), bores=()) -> Shell:
    """Closed solid from [(loop, w), ...] with w not decreasing; loops CCW.

    ``top`` and ``bottom`` are further lofts standing on the end caps, as
    [(loop, height), ...] with the first loop inside the cap. Loops are always
    given as seen from +w. ``bores`` are holes from the bottom to the top cap,
    as (index of the bottom loft it starts in or None, [(loop, w), ...]).
    """
    b = _Builder()
    tubes = [(start, [b.level(loop, w) for loop, w in chain]) for start, chain in bores]
    ids = [b.level(loop, w) for loop, w in levels]
    faces = _loft_faces(ids)
    for end, sign, extra in ((0, -1, bottom), (-1, 1, top)):
        w = levels[end][1]
        chains = [[b.level(loop, w + sign * h) for loop, h in chain] for chain in extra]
        mouths = {None: []}
        for start, tube in tubes:
            mouths.setdefault(start if sign < 0 else None, []).append(tube[end])
        out = b.cap(ids[end], [c[0] for c in chains] + mouths[None])
        for k, chain in enumerate(chains):
            out += _loft_faces(chain) + b.cap(chain[-1], mouths.get(k, []) if sign < 0 else [])
        faces += out if sign > 0 else [(x, z, y) for x, y, z in out]
    for _, tube in tubes:
        faces += [(x, z, y) for x, y, z in _loft_faces(tube)]
    return Shell(np.array(b.points, dtype=float), np.array(faces, dtype=np.int64))


# --------------------------------------------------------------------------- faces


@dataclass
class Face:
    plane: FacePlane
    UV: np.ndarray
    W: np.ndarray
    bounds: tuple[float, float, float, float]

    _edges: Any = None
    _front: Any = None

    def fits(self, shell: Shell, rect, height: float = 0.0) -> bool:
        """Is the rectangle completely flat, with ``height`` free in front?

        Flat means no edge of the flat area enters the rectangle and its
        centre lies inside the area, so a dense mesh costs no more than its
        outline.
        """
        x0, y0, x1, y1 = rect
        if self._edges is None:
            t = shell.T[self.plane.triangles]
            e = np.concatenate((t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]))
            key = np.minimum(e[:, 0], e[:, 1]) * len(shell.V) + np.maximum(e[:, 0], e[:, 1])
            _, first, count = np.unique(key, return_index=True, return_counts=True)
            self._edges = self.UV[e[first[count == 1]]]
            uv, w = self.UV[shell.T], self.W[shell.T] - self.plane.offset
            ahead = w.max(axis=1) > 1e-3
            self._front = (uv[ahead].min(axis=1), uv[ahead].max(axis=1), w[ahead].min(axis=1), w[ahead].max(axis=1))
        a, b = self._edges[:, 0], self._edges[:, 1]
        # Clip every outline edge to the rectangle (Liang-Barsky).
        t0, t1 = np.zeros(len(a)), np.ones(len(a))
        inside = np.ones(len(a), dtype=bool)
        for axis, lo, hi in ((0, x0, x1), (1, y0, y1)):
            d, p = b[:, axis] - a[:, axis], a[:, axis]
            still = np.abs(d) < 1e-12
            inside &= ~still | ((p > lo) & (p < hi))
            step = np.where(still, 1.0, d)
            ta, tb = (lo - p) / step, (hi - p) / step
            t0 = np.where(still, t0, np.maximum(t0, np.minimum(ta, tb)))
            t1 = np.where(still, t1, np.minimum(t1, np.maximum(ta, tb)))
        if (inside & (t0 < t1)).any():
            return False
        cx, cy = (x0 + x1) / 2 + 1.7e-5, (y0 + y1) / 2 + 2.3e-5
        spans = (a[:, 1] > cy) != (b[:, 1] > cy)
        a, b = a[spans], b[spans]
        crossing = a[:, 0] + (cy - a[:, 1]) / (b[:, 1] - a[:, 1]) * (b[:, 0] - a[:, 0])
        if not np.count_nonzero(crossing > cx) % 2:
            return False
        if height <= 0:
            return True
        lo, hi, near, _ = self._front
        hit = ((hi[:, 0] > x0) & (lo[:, 0] < x1) & (hi[:, 1] > y0) & (lo[:, 1] < y1) & (near < height + 0.2))
        return not hit.any()


    def obstacles(self, shell: Shell, x0, x1, y) -> float:
        """Lowest point above ``y`` that stands off the face between x0 and x1."""
        if self._edges is None:
            self.fits(shell, self.bounds)
        lo, hi, _, far = self._front
        hit = (hi[:, 0] > x0) & (lo[:, 0] < x1) & (hi[:, 1] > y) & (far > 0.2)
        return float(max(y, lo[hit, 1].min())) if hit.any() else float("inf")


def _face_at(shell: Shell, normal, offset: float, ids: np.ndarray) -> Face:
    u, v, n = face_basis(normal)
    center = np.zeros(3)
    UV = _project(shell.V, u, v, center)
    pts = UV[shell.T[ids].ravel()]
    bounds = tuple(float(c) for c in (*pts.min(axis=0), *pts.max(axis=0)))
    return Face(FacePlane(u, v, n, center, offset, ids, bounds), UV, shell.V @ n, bounds)


def _planes_facing(shell: Shell, normal) -> list[tuple[float, float, np.ndarray]]:
    """Flat levels facing ``normal``: (offset, area, triangle ids)."""
    n = np.asarray(normal, dtype=float)
    tri = shell.V[shell.T]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(cross, axis=1)
    facing = np.nonzero(cross @ n > 0.9995 * np.where(length > 0, length, np.inf))[0]
    if not len(facing):
        return []
    level = (tri[facing] @ n)
    order = np.argsort(level[:, 0])
    facing, level = facing[order], level[order]
    splits = np.nonzero(np.diff(level[:, 0]) > 2e-4)[0] + 1
    out = []
    for ids, lv in zip(np.split(facing, splits), np.split(level, splits)):
        offset = float(np.median(lv))
        flat = np.abs(lv - offset).max(axis=1) < 2e-4
        if flat.any():
            out.append((offset, float(length[ids[flat]].sum() / 2), ids[flat]))
    return out


def outer_face(shell: Shell, normal) -> Face:
    """The outermost large flat face on that side of the part."""
    planes = _planes_facing(shell, normal)
    if not planes:
        raise ValueError("This side of the box has no flat face. Choose another side.")
    largest = max(area for _, area, _ in planes)
    offset, _, ids = max((q for q in planes if q[1] >= 0.4 * largest), key=lambda q: q[0])
    return _face_at(shell, normal, offset, ids)


def _open_outline(shell: Shell, face: Face, loop, height: float) -> list[int]:
    """Cut the CCW outline out of the face; returns its vertex ids in order."""
    pts = np.asarray(loop, dtype=float)
    bounds = (*pts.min(axis=0), *pts.max(axis=0))
    art = Artwork([], [pts.copy()], [0], [-1], tuple(map(float, bounds)), 0.0, 0.0)
    V, T, _, count = merge_artwork_into_face(
        shell.V, shell.T, shell.normals(), face.plane, face.UV, face.W, art, "emboss",
        max(height, 0.01), margin=FACE_MARGIN, emboss_check=height > 0)
    n = len(pts)
    base = len(V) - 2 * n  # outline points, followed by their raised copies
    shell.V, shell.T = V[: base + n], T[:-count]
    return list(range(base, base + n))


def _join(shell: Shell, faces) -> None:
    shell.T = np.vstack((shell.T, np.asarray(faces, dtype=np.int64).reshape(-1, 3)))


def attach(shell: Shell, face: Face, levels) -> None:
    """Grow a loft out of the face. levels[0] lies on the face (w = 0)."""
    b = _Builder()
    ids = [b.level(loop, w) for loop, w in levels]
    first = _compact(ids[0])
    outline = [b.points[i][:2] for i in first]
    opened = _open_outline(shell, face, outline, max(w for _, w in levels))
    faces = _loft_faces(ids) + b.cap(ids[-1])
    table = np.empty(len(b.points), dtype=np.int64)
    table[:] = len(shell.V) + np.arange(len(b.points))
    table[first] = opened
    pts = np.array(b.points, dtype=float)
    shell.V = np.vstack((shell.V, face.plane.to3d(pts[:, :2], pts[:, 2])))
    _join(shell, table[np.asarray(faces, dtype=np.int64)])


def _circle(cu, cv, r, n=48):
    a = np.arange(n) * 2 * math.pi / n
    return np.column_stack((cu + r * np.cos(a), cv + r * np.sin(a)))


def pierce(shell: Shell, normal, center_uv, screw: float, head: float, face: Face | None = None) -> float:
    """Countersunk screw hole through the wall behind the face; returns wall."""
    face = face or outer_face(shell, normal)
    cu, cv = center_uv
    n = face.plane.n
    behind = []
    r_out = head / 2 + 2 * FACE_MARGIN
    rect = (cu - r_out, cv - r_out, cu + r_out, cv + r_out)
    for offset, _, ids in _planes_facing(shell, -n):
        level = -offset  # along +n
        if level < face.plane.offset - 0.3:
            far = _face_at(shell, -n, offset, ids)
            # The far side's u axis runs the other way.
            if far.fits(shell, (-rect[2], rect[1], -rect[0], rect[3])):
                behind.append((level, far))
    if not behind or not face.fits(shell, rect):
        raise ValueError("The screw holes do not land on a flat part of the wall. Use fewer screws or another side.")
    level, far = max(behind, key=lambda q: q[0])
    wall = face.plane.offset - level
    cone = min((head - screw) / 2, wall - 0.6)
    if cone < 0.2:
        cone = 0.0
    mouth = screw / 2 + cone
    front = _open_outline(shell, face, _circle(cu, cv, mouth), 0.0)
    back_pts = _circle(-cu, cv, screw / 2)  # CCW on the far side
    rear = _open_outline(shell, _face_at(shell, -n, -level, _ids_at(shell, -n, -level)), back_pts, 0.0)
    count = len(front)
    # Same physical direction on both rims: angle a in front is pi - a behind.
    rear_for = [rear[(count // 2 - k) % count] for k in range(count)]
    rings = [front]
    if cone:
        ring = _circle(cu, cv, screw / 2)
        start = len(shell.V)
        shell.V = np.vstack((shell.V, face.plane.to3d(ring, np.full(count, -cone))))
        rings.append(list(range(start, start + count)))
    rings.append(rear_for)
    _join(shell, _loft_faces(rings))
    return wall


def _ids_at(shell: Shell, normal, offset: float) -> np.ndarray:
    for level, _, ids in _planes_facing(shell, normal):
        if abs(level - offset) < 2e-4:
            return ids
    raise ValueError("The screw holes do not land on a flat part of the wall. Use fewer screws or another side.")


# --------------------------------------------------------------------------- outlines


def _rect_loop(u0, v0, u1, v1):
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def _slot_radius(clearance):
    """(height above the slot floor, slot radius) from floor to opening."""
    wide, narrow = SLOT_WIDE + clearance, SLOT_NARROW + clearance
    return [(0.0, wide), (SLOT_STRAIGHT, wide), (SLOT_STRAIGHT + SLOT_FLARE, narrow), (SLOT_DEPTH, narrow)]


ARC_STEPS = 32


def pad_levels(rect, slots, clearance, taper_all: bool):
    """Slotted backing pad. ``rect`` is its footprint on the box face."""
    u0, v0, u1, v1 = rect
    zc = slots["v"]

    def loop(w, radius=None):
        s = w if taper_all else 0.0
        a0, a1, b0, b1 = u0 + s, u1 - s, v0 + w, v1 - s
        pts = [(a0, b0)]
        for cu in slots["u"]:
            r = radius if radius is not None else slots["wide"]
            arc = [(cu - r * math.cos(math.pi * k / ARC_STEPS), zc + r * math.sin(math.pi * k / ARC_STEPS))
                   for k in range(ARC_STEPS + 1)]
            notch = [(cu - r, b0), *arc, (cu + r, b0)]
            pts += notch if radius is not None else [(x, b0) for x, _ in notch]
        return pts + [(a1, b0), (a1, b1), (a0, b1)]

    levels = [(loop(0.0), 0.0), (loop(SLOT_FLOOR), SLOT_FLOOR)]
    levels += [(loop(SLOT_FLOOR + h, r), SLOT_FLOOR + h) for h, r in _slot_radius(clearance)]
    return levels


def _rail_loop(cu, zc, r, length):
    """Slot rail outline. Its ends are three chords of the slot's arc, so it
    seats in the arc and still prints with either end down (45 degrees)."""
    x, y = r / 2, r * math.sqrt(3) / 2
    low = zc - length + y
    return [(cu - x, low - y), (cu + x, low - y), (cu + y, low - x), (cu + r, low),
            (cu + r, zc), (cu + y, zc + x), (cu + x, zc + y), (cu - x, zc + y), (cu - y, zc + x), (cu - r, zc),
            (cu - r, low), (cu - y, low - x)]


def _stud_heights(gap):
    """(distance from the plate, radius) of a rail or stud standing ``gap`` off the pad."""
    neck = SLOT_DEPTH - SLOT_STRAIGHT - SLOT_FLARE + gap
    return [(0.0, SLOT_NARROW), (neck, SLOT_NARROW), (neck + SLOT_FLARE, SLOT_WIDE),
            (gap + SLOT_DEPTH - 0.25, SLOT_WIDE)]


# --------------------------------------------------------------------------- wall mount


@dataclass
class MountInfo:
    """What the box ended up with; separate parts are built from it."""

    wall: dict[str, Any] | None = None
    label: dict[str, Any] | None = None
    notes: list[dict[str, Any]] = field(default_factory=list)


def _frame(face: Face, w: float = 0.0):
    pl = face.plane
    return {"o": (pl.offset + w) * pl.n, "u": pl.u, "v": pl.v, "n": pl.n}


def _place(shell: Shell, frame) -> Shell:
    M = np.column_stack((frame["u"], frame["v"], frame["n"]))
    return Shell(shell.V @ M.T + frame["o"], shell.T)


def _wall_slots(shell: Shell, settings, cabinet: bool) -> dict[str, Any]:
    face = outer_face(shell, FACE_NORMALS[settings["face"]])
    bu0, bv0, bu1, bv1 = face.bounds
    c = settings["slot_clearance"]
    pitch = SLOT_PITCH[settings["type"]]
    side = PAD_THICKNESS if cabinet else 0.0  # room lost to the tapered sides
    edge = SLOT_WIDE + c + 1.5
    centre = (bu0 + bu1) / 2
    usable = bu1 - bu0 - 2 * (FACE_MARGIN + 0.1)
    most = int((usable - 2 * (edge + side)) / pitch + 1e-6) + 1 if usable >= 2 * (edge + side) else 0
    if most < 1:
        raise ValueError("The wall mount needs a flat side at least 25 mm wide (35 mm on a drawer cabinet).")
    count = min(most, settings["slots"] or most)
    tall = SLOT_TOP_MARGIN + SLOT_MIN_RUN + PAD_THICKNESS + side
    if bv1 - bv0 - 2 * (FACE_MARGIN + 0.1) < tall:
        raise ValueError("The wall mount needs a flat side at least 30 mm high (36 mm on a drawer cabinet).")
    while count:
        # A cabinet lies on this pad to print, so the pad covers its whole back.
        half = usable / 2 if cabinet else (count - 1) * pitch / 2 + edge
        for inset in (0.1, 0.8, 2.0, 4.0, 7.0):
            v0, v1 = bv0 + FACE_MARGIN + inset, bv1 - FACE_MARGIN - inset
            h = min(half, usable / 2 - (inset if cabinet else 0.0))
            if v1 - v0 < tall:
                break
            m = FACE_MARGIN + 0.05
            if face.fits(shell, (centre - h - m, v0 - m, centre + h + m, v1 + m), PAD_THICKNESS):
                us = [centre + (k - (count - 1) / 2) * pitch for k in range(count)]
                return {
                    "face": face, "rect": (centre - h, v0, centre + h, v1),
                    "slots": {"u": us, "v": v1 - side - SLOT_TOP_MARGIN, "wide": SLOT_WIDE + c},
                    "bottom": v0 + PAD_THICKNESS,
                }
        count -= 1
    raise ValueError("This side of the box is not flat enough for a wall mount. Choose another side.")


def _add_wall(shell: Shell, settings, cabinet: bool, p) -> dict[str, Any]:
    if settings["type"] == "screw_holes":
        return _add_screw_holes(shell, settings, cabinet, p)
    plan = _wall_slots(shell, settings, cabinet)
    attach(shell, plan["face"], pad_levels(plan["rect"], plan["slots"], settings["slot_clearance"], cabinet))
    return {
        "type": settings["type"], "settings": settings, "frame": _frame(plan["face"], PAD_THICKNESS),
        "us": plan["slots"]["u"], "v": plan["slots"]["v"], "bottom": plan["bottom"], "rect": plan["rect"],
    }


def _add_screw_holes(shell: Shell, settings, cabinet: bool, p) -> dict[str, Any]:
    normal = np.array(FACE_NORMALS[settings["face"]])
    head, screw, count = settings["screw_head_diameter"], settings["screw_diameter"], settings["screw_count"]
    u_axis, v_axis, _ = face_basis(-normal)
    inner = None
    # The head sits inside the box: countersink the innermost side of the wall.
    outer = outer_face(shell, normal)
    room = head / 2 + 1.5
    if cabinet:
        from .drawer_system import drawer_layout

        rows = [d for d in drawer_layout(p)["drawers"] if d["bay"]["row"] == 0]
        spans = [(d["bay"]["x0"] + room, d["bay"]["x1"] - room) for d in rows]
        v = rows[0]["bay"]["ceiling"] - room - 2.0
        flip = float(u_axis[0])
        us = _spread(spans, count)
        us = [u * flip for u in us]
    else:
        lo, hi = sorted((-outer.bounds[0], -outer.bounds[2]))
        wall = p["wall_thickness"]
        us = _spread([(lo + wall + room, hi - wall - room)], count)
        v = outer.bounds[3] - max(room + 2.0, 0.2 * (outer.bounds[3] - outer.bounds[1]))
    for offset, _, ids in _planes_facing(shell, -normal):
        if -offset < outer.plane.offset - 0.3:
            candidate = _face_at(shell, -normal, offset, ids)
            m = head / 2 + 2 * FACE_MARGIN
            if all(candidate.fits(shell, (u - m, v - m, u + m, v + m)) for u in us):
                if inner is None or offset < inner:
                    inner = offset
    if inner is None:
        raise ValueError("The screw holes do not land on a flat part of the wall. Use fewer screws or another side.")
    thickness = 0.0
    for u in us:
        face = _face_at(shell, -normal, inner, _ids_at(shell, -normal, inner))
        thickness = pierce(shell, -normal, (u, v), screw, head, face)
    return {"type": "screw_holes", "settings": settings, "count": len(us), "wall": round(thickness, 2)}


def _spread(spans, count):
    """``count`` positions as far apart as the free spans allow, symmetric."""
    spans = [s for s in spans if s[1] >= s[0]]
    if not spans:
        raise ValueError("There is no room for the screw holes. Use a smaller screw head.")
    lo, hi = spans[0][0], spans[-1][1]
    targets = [(lo + hi) / 2] if count == 1 else [lo + (hi - lo) * k / (count - 1) for k in range(count)]
    out = []
    for t in targets:
        s = min(spans, key=lambda q: max(q[0] - t, t - q[1], 0.0))
        out.append(min(s[1], max(s[0], t)))
    if any(b - a < 10.0 for a, b in zip(out, out[1:])):
        raise ValueError("The screw holes are too close together. Use fewer screws.")
    return out


# --------------------------------------------------------------------------- label holder


def _channel(card_thickness: float) -> float:
    return card_thickness + LABEL_PLAY


def label_levels(cu, v0, card_w, side_h, card_thickness):
    """U-shaped frame, open at the top. v0 is the lower edge on the face.

    ``side_h`` is how far up the sides hold the card, up to its full height.
    """
    depth = _channel(card_thickness)
    total = depth + LABEL_LIP_THICKNESS
    wi = card_w / 2 + LABEL_PLAY / 2
    wo = wi + LABEL_WALL
    floor = v0 + total + LABEL_WALL  # the 45-degree underside leaves a full wall
    top = floor + side_h

    def loop(w, lip):
        i = wi - lip
        f = floor + lip
        b = v0 + w
        return [(cu - wo, b), (cu + wo, b), (cu + wo, top), (cu + wi, top), (cu + i, top), (cu + i, f),
                (cu - i, f), (cu - i, top), (cu - wi, top), (cu - wo, top)]

    return [(loop(0.0, 0.0), 0.0), (loop(depth, 0.0), depth), (loop(depth, LABEL_LIP), depth),
            (loop(total, LABEL_LIP), total)]


def _label_size(card_h, card_thickness):
    total = _channel(card_thickness) + LABEL_LIP_THICKNESS
    return total, total + LABEL_WALL + card_h  # projection, height on the face


def _plan_label(shell: Shell, settings, normal) -> dict[str, Any] | None:
    """Largest frame that fits, centred first; avoids handles and pulls."""
    face = outer_face(shell, normal)
    bu0, bv0, bu1, bv1 = face.bounds
    m = FACE_MARGIN + 0.05
    centre = (bu0 + bu1) / 2
    extra = 2 * LABEL_WALL + LABEL_PLAY
    widest = bu1 - bu0 - extra - 2 * m - 0.2
    wanted = min(settings["width"] or min(60.0, 0.75 * (bu1 - bu0)), widest)
    for scale in (1.0, 0.85, 0.7, 0.55, 0.4):
        for height in (settings["height"], 0.8 * settings["height"], 0.65 * settings["height"]):
            card_w, card_h = wanted * scale, height
            if card_w < 12 or card_h < 6:
                continue
            total, tall = _label_size(card_h, settings["card_thickness"])
            half = (card_w + extra) / 2
            lo, hi = bv0 + m + 0.1, bv1 - m - 0.1 - tall
            if hi < lo:
                continue
            steps = max(1, int((hi - lo) / 1.0))
            spots = sorted((lo + (hi - lo) * k / steps for k in range(steps + 1)),
                           key=lambda v: abs(v - (lo + hi) / 2))
            reach = (bu1 - bu0) / 2 - half - m - 0.1
            for du in (0.0, -reach, reach) if reach > 1 else (0.0,):
                x0, x1 = centre + du - half - m, centre + du + half + m
                # Under a pull the card is lifted just past the sides, then
                # tilted out, so the sides stay as low as that needs.
                sides = [(min(card_h, face.obstacles(shell, x0, x1, v + tall + m) - v - tall - m - 0.4), v) for v in spots]
                for side_h, v in sorted(sides, key=lambda s: -round(s[0], 1)):
                    if side_h < min(card_h, LABEL_MIN_SIDE):
                        break
                    if face.fits(shell, (x0, v - m, x1, v + tall + m), total):
                        return {"face": face, "u": centre + du, "v0": v, "width": card_w, "height": card_h,
                                "side": side_h}
    return None


def _add_label(shell: Shell, settings, normal) -> dict[str, Any] | None:
    plan = _plan_label(shell, settings, normal)
    if plan is None:
        return None
    t = settings["card_thickness"]
    attach(shell, plan["face"], label_levels(plan["u"], plan["v0"], plan["width"], plan["side"], t))
    total, _ = _label_size(plan["height"], t)
    return {
        "frame": _frame(plan["face"]), "u": plan["u"], "v": plan["v0"] + total + LABEL_WALL,
        "width": plan["width"], "height": plan["height"], "side": plan["side"], "thickness": t,
    }


# --------------------------------------------------------------------------- body entry point


def _label_number(part: str) -> int:
    digits = part.split("_")[1] if part.startswith("drawer_") else "1"
    return int(digits) if digits.isdigit() else 1


def mount_part(mesh: MeshData, p: dict[str, Any], part: str) -> MeshData:
    """The canonical part with its wall mount and label frame attached."""
    key = mounting_part_key(p, part)
    if not key:
        return mesh
    shell = Shell.of(mesh)
    info = MountInfo()
    try:
        if "wall" in key:
            info.wall = _add_wall(shell, key["wall"], part == "drawer_cabinet", p)
        if "labels" in key:
            info.label = _add_label(shell, key["labels"], FACE_NORMALS[key["labels"]["face"]])
            if info.label is None:
                if part == "base":
                    raise ValueError("There is no flat room for a label holder on this side. Make the label smaller or choose another side.")
                info.notes.append({"code": "label_skipped", "part": part})
    except ArtworkError as exc:
        raise ValueError("The mount does not fit on this side of the box. Choose another side or a larger box.") from exc
    out = shell.mesh(part, getattr(mesh, "interface_error_mm", 0.0))
    if info.label:
        info.label["number"] = _label_number(part)
    out.mount_info = info
    return out


# --------------------------------------------------------------------------- separate parts

# Print poses, as (x, y, z) rows in local (u, v, w).
_POSE_FACE_UP = ((1, 0, 0), (0, 1, 0), (0, 0, 1))  # w up
_POSE_BACK_DOWN = ((1, 0, 0), (0, -1, 0), (0, 0, -1))  # wall side on the bed
_POSE_INVERTED = ((1, 0, 0), (0, 0, 1), (0, -1, 0))  # top edge on the bed
_POSE_UPRIGHT = ((1, 0, 0), (0, 0, -1), (0, 1, 0))  # standing as mounted


def _part(name, part, local: Shell, frame, pose):
    """(name, assembled mesh, print-pose mesh)."""
    posed = Shell(local.V @ np.array(pose, dtype=float).T, local.T)
    posed.V[:, 2] -= posed.V[:, 2].min()
    posed.V[:, :2] -= (posed.V[:, :2].min(axis=0) + posed.V[:, :2].max(axis=0)) / 2
    return name, _place(local, frame).mesh(part), posed.mesh(part)


def _screw_bore(cu, cv, screw, head, w0, w1):
    """Hole from a countersink at w0 to the wall side at w1."""
    cone = max(0.0, min((head - screw) / 2, w1 - w0 - 0.6))
    return [(_circle(cu, cv, screw / 2 + cone), w0), (_circle(cu, cv, screw / 2), w0 + cone),
            (_circle(cu, cv, screw / 2), w1)]


def _plate_with_rails(info, plate_levels, screws=None):
    """Plate whose front (w = gap) carries one rail per slot."""
    gap = 0.3
    run = max(9.0, min(24.0, info["v"] - info["bottom"] - 2.0))
    rails = [[(_rail_loop(cu, info["v"], r, run), h) for h, r in _stud_heights(gap)] for cu in info["us"]]
    front = gap - _stud_heights(gap)[-1][0]
    bores = [(k, _screw_bore(cu, info["v"], *screws, front, plate_levels[-1][1]))
             for k, cu in enumerate(info["us"])] if screws else []
    return loft_solid(plate_levels, bottom=rails, bores=bores)


def _plate_extent(info):
    half = SLOT_WIDE + 1.0
    u0, u1 = info["us"][0] - half, info["us"][-1] + half
    # Level with the rail tops: a cleat plate prints standing on this edge.
    v_top = info["v"] + SLOT_WIDE * math.sqrt(3) / 2
    v_low = max(info["bottom"] + 1.0, v_top - 70.0)
    return u0, u1, v_low, v_top


def french_cleat_parts(info):
    t = info["settings"]["cleat_thickness"]
    gap, T = 0.3, PLATE_THICKNESS
    u0, u1, v_low, v_top = _plate_extent(info)
    a = v_top - 10.0  # where the 45-degree hook meets the plate
    v_low = min(v_low, a - 1.0)

    def loop(split, low):
        return [(u0, low), (u1, low), (u1, split), (u1, v_top), (u0, v_top), (u0, split)]

    w1 = gap + T
    plate = _plate_with_rails(info, [
        (loop(a, v_low), gap), (loop(a, v_low), w1), (loop(a, a), w1), (loop(a - t, a - t), w1 + t)])
    # Rail on the wall: its bevel carries the hook, 0.2 mm lower for the fit.
    hook = a - 0.2
    head = info["settings"]["screw_head_diameter"]
    rail_h = max(24.0, head + 12.0 + t)
    v = (hook - rail_h + hook - t) / 2
    margin = head / 2 + 4.0
    rail = loft_solid(
        [(_rect_loop(u0, hook - rail_h, u1, hook), w1 + 0.2),
         (_rect_loop(u0, hook - rail_h, u1, hook - t + 0.2), w1 + t)],
        bores=[(None, _screw_bore(u, v, info["settings"]["screw_diameter"], head, w1 + 0.2, w1 + t))
               for u in _rail_screws(u0 + margin, u1 - margin)])
    return [
        _part("Cleat plate", "mount_plate", plate, info["frame"], _POSE_INVERTED),
        _part("Wall cleat", "mount_wall_rail", rail, info["frame"], _POSE_BACK_DOWN),
    ]


def _rail_screws(lo, hi):
    if hi - lo < 16.0:
        return [(lo + hi) / 2]
    n = max(2, int((hi - lo) / 90.0) + 2)
    return list(np.linspace(lo, hi, n))


def screw_plate_parts(info):
    gap, T = 0.3, PLATE_THICKNESS
    u0, u1, v_low, v_top = _plate_extent(info)
    screw = min(info["settings"]["screw_diameter"], 5.0)
    # The head must fit inside the flat top of the rail.
    head = min(info["settings"]["screw_head_diameter"], 2 * SLOT_WIDE - 5.0)
    plate = _plate_with_rails(info, [(_rect_loop(u0, v_low, u1, v_top), gap),
                                     (_rect_loop(u0, v_low, u1, v_top), gap + T)], (screw, head))
    return [_part("Screw plate", "mount_plate", plate, info["frame"], _POSE_BACK_DOWN)]


HEX_FLANGE = 11.2


def honeycomb_connector() -> Shell:
    """Stud for the slot, 45-degree flange, and a hex plug with a snap tab.

    w = 0 is the pad surface; the stud points to -w and prints on its flat end.
    """
    gap = 0.3
    n = 48
    stud = [(gap - h, r) for h, r in reversed(_stud_heights(gap))]
    levels = [(_circle(0, 0, r, n), w) for w, r in stud]
    rise = HEX_FLANGE - SLOT_NARROW
    levels += [(_circle(0, 0, HEX_FLANGE, n), gap + rise), (_circle(0, 0, HEX_FLANGE, n), gap + rise + 0.8)]
    h = HEX_PLUG_FLATS / 2
    limit = HEX_FLANGE - 0.4  # plug corners stay on the flange
    tab, slit, half, bump = 1.2, 1.3, 4.0, 0.4
    cut = h - tab - slit

    def corner(v):
        """Half width of the hexagon at height v, clipped to the flange."""
        return min(2 * h / math.sqrt(3) - abs(v) / math.sqrt(3), math.sqrt(limit * limit - v * v))

    side = [(corner(v), v) for v in (-h, -0.75 * h, -0.5 * h, -0.25 * h, 0.0, 0.25 * h, 0.5 * h, cut)]
    outline = side + [(-x, v) for x, v in reversed(side)]
    plug = [(outline, 0.0), (outline, HEX_PLUG_LENGTH - 0.6),
            ([(x * 0.94, v * 0.94) for x, v in outline], HEX_PLUG_LENGTH)]
    snap = [(_rect_loop(-half, h - tab, half, h + rise), z)
            for rise, z in ((0.0, 0.0), (0.0, 4.9), (bump, 5.5), (bump, 6.0), (-0.4, HEX_PLUG_LENGTH))]
    return loft_solid(levels, top=[plug, snap])


def honeycomb_parts(info):
    parts = []
    rows = 1 + (info["v"] - HEX_ROW_PITCH - SLOT_WIDE - 1.0 >= info["bottom"])
    base = honeycomb_connector()
    number = 0
    for cu in info["us"]:
        for row in range(rows):
            number += 1
            shift = np.array([cu, info["v"] - row * HEX_ROW_PITCH, 0.0])
            parts.append(_part("Honeycomb connector %d" % number, "mount_connector_%d" % number, Shell(base.V + shift, base.T),
                               info["frame"], _POSE_FACE_UP))
    return parts


def wall_parts(info):
    if info is None:
        return []
    return {"french_cleat": french_cleat_parts, "screw_plate": screw_plate_parts,
            "honeycomb": honeycomb_parts}.get(info["type"], lambda _: [])(info)


CARD_PLAY = 0.4


def label_card(label, text: str, settings, number: int):
    """Card for one frame; text is a raised solid in the second filament."""
    w, h, t = label["width"] - CARD_PLAY + LABEL_PLAY / 2, label["height"] - 0.2, label["thickness"]
    cu, v = label["u"], label["v"] + 0.1
    r = min(1.0, h / 4)
    loop = [(-w / 2, 0), (w / 2, 0), (w / 2, h - r), (w / 2 - r, h), (-w / 2 + r, h), (-w / 2, h - r)]
    card = loft_solid([(loop, 0.0), (loop, t)])
    name = "Label %02d" % number
    part = "label_card_%02d" % number
    local = card.mesh(part)
    if text:
        room_w, room_h = w - 2 * LABEL_LIP - 1.6, h - LABEL_LIP - 1.4
        obj = {"id": "label%d" % number, "name": name, "text": text, "part": part, "normal": [0, 0, 1],
               "size": max(1.0, room_h), "depth": settings["text_depth"], "operation": "emboss",
               "color": "#1b1b1b", "bold": True}
        obj = normalize_design_objects([obj])[0]
        loops = layout_text(obj).loops
        if loops:
            pts = np.vstack(loops)
            span = np.ptp(pts, axis=0)
            obj["size"] = max(1.0, round(obj["size"] * min(1.0, room_w / span[0], room_h / span[1]), 3))
            obj["part"] = part
            # Text is placed from the card's centre; the visible window sits a lip higher.
            obj["v"] = round(LABEL_LIP / 2, 3)
            pts = np.vstack(layout_text(obj).loops)
            obj["v"] = round(obj["v"] - float(pts[:, 1].min() + pts[:, 1].max()) / 2, 3)
            obj["u"] = round(-float(pts[:, 0].min() + pts[:, 0].max()) / 2, 3)
            local = decorate_part(local, part, [obj])
    frame = dict(label["frame"])
    # 0.1 mm off the drawer front, inside the channel.
    frame["o"] = frame["o"] + cu * frame["u"] + v * frame["v"] + 0.1 * frame["n"]
    M = np.column_stack((frame["u"], frame["v"], frame["n"]))

    def placed(mesh, matrix, offset):
        return Shell(np.asarray(mesh.vertices, dtype=float) @ matrix.T + offset,
                     np.asarray(mesh.triangles, dtype=np.int64)).mesh(part)

    pieces = []
    for matrix, offset in ((M, frame["o"]), (np.eye(3), np.zeros(3))):
        out = placed(local, matrix, offset)
        out.inlays = [(n, placed(m, matrix, offset), o) for n, m, o in getattr(local, "inlays", [])]
        out.design_reports = []
        pieces.append(out)
    return name, pieces[0], pieces[1]


def clip_holder(p, settings):
    """Label frame on a U-shaped clip that slides over an open bin's front wall."""
    face_width = p["width_x"] - 2 * p["corner_radius"]
    extra = 2 * LABEL_WALL + LABEL_PLAY + 2 * (FACE_MARGIN + 0.2)
    card_w = min(settings["width"] or min(45.0, 0.6 * face_width), face_width - extra)
    card_h = settings["height"]
    total, tall = _label_size(card_h, settings["card_thickness"])
    if card_w < 12 or tall + 3 > p["height_z"] - p["floor_thickness"]:
        raise ValueError("The bin is too small for a clip-on label holder. Make the label smaller or the bin larger.")
    leg, play = 1.6, 0.1
    front = leg + play  # w of the clip's front face
    inside = -p["wall_thickness"] - play
    rim = p["height_z"] + 0.1
    top = rim + 1.6
    low = top - tall - 2 * (FACE_MARGIN + 0.2)
    half = (card_w + extra) / 2
    # Profile in (v, w), extruded along u: a right-handed (v, w, u) frame.
    profile = [(low, play), (rim, play), (rim, inside), (low, inside), (low, inside - leg), (top, inside - leg),
               (top, front), (low, front)]
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(profile, profile[1:] + profile[:1]))
    if area < 0:
        profile.reverse()
    solid = loft_solid([(profile, -half), (profile, half)])
    shell = Shell(solid.V[:, [2, 0, 1]], solid.T)
    face = outer_face(shell, (0.0, 0.0, 1.0))
    v0 = low + FACE_MARGIN + 0.2
    attach(shell, face, label_levels(0.0, v0, card_w, card_h, settings["card_thickness"]))
    u, v, n = face_basis(FACE_NORMALS["front"])
    frame = {"o": p["depth_y"] / 2 * n, "u": u, "v": v, "n": n}
    label = {"frame": {**frame, "o": frame["o"] + front * n}, "u": 0.0, "v": v0 + total + LABEL_WALL,
             "width": card_w, "height": card_h, "thickness": settings["card_thickness"], "number": 1}
    return _part("Label clip", "label_clip", shell, frame, _POSE_UPRIGHT), label


def mounting_parts(p: dict[str, Any], bodies: list[MeshData]):
    """Separate parts for a finished set: [(name, assembled, print pose)]."""
    m = p.get("mounting")
    parts = []
    labels = []
    for mesh in bodies:
        info = getattr(mesh, "mount_info", None)
        if info is None:
            continue
        parts += wall_parts(info.wall)
        if info.label:
            labels.append(info.label)
    if labels_active(m):
        settings = m["labels"]
        if settings["type"] == "clip_on":
            if p["style"] != "open_bin" or (p.get("drawer_system") or {}).get("enabled"):
                raise ValueError("Clip-on label holders fit open bins. Use the slide-in holder for this design.")
            clip, label = clip_holder(p, settings)
            parts.append(clip)
            labels.append(label)
        if settings["cards"]:
            for label in sorted(labels, key=lambda item: item["number"]):
                k = label["number"] - 1
                text = settings["texts"][k] if k < len(settings["texts"]) else ""
                parts.append(label_card(label, text, settings, k + 1))
    return parts


def mounting_summary(p: dict[str, Any], bodies: list[MeshData]) -> dict[str, Any] | None:
    """Facts for the panel: slots used, spacing, label size, skipped drawers."""
    if not (wall_active(p.get("mounting")) or labels_active(p.get("mounting"))):
        return None
    out: dict[str, Any] = {"wall": None, "labels": [], "skipped": []}
    for mesh in bodies:
        info = getattr(mesh, "mount_info", None)
        if info is None:
            continue
        w = info.wall
        if w and w["type"] == "screw_holes":
            out["wall"] = {"type": w["type"], "count": w["count"], "wall_mm": w["wall"]}
        elif w:
            out["wall"] = {"type": w["type"], "count": len(w["us"]), "pitch": SLOT_PITCH[w["type"]]}
        if info.label:
            out["labels"].append([round(info.label["width"], 1), round(info.label["height"], 1)])
        out["skipped"] += [_label_number(n["part"]) for n in info.notes if n["code"] == "label_skipped"]
    return out
