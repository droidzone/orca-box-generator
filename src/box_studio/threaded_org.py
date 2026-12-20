"""Internal organization for the Threaded Container Designer.

Separate printed parts that go into the jar, plus a measuring scale on the
container wall.  The parts follow the Internal Organization module's rules
(separate named parts, never merged with the container, each one a closed
shell), but they are round: everything that goes in must pass through the
threaded neck, so the neck opening sets their size.

* Trays: stackable round cups with a centre lifting post.
* Divider insert: a star of 2 to 8 walls that stands in the jar or a tray.
* Desiccant cup: a cup with slotted walls and a press-fit lid.
* Pour insert: a disk clamped between the rim and the cap, with a pour
  opening and/or shaker holes.
* Measuring scale: raised ticks on the container wall at equal volume steps.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .mesh_generator import MeshData
from .threaded_geometry import EDGE_CHAMFER, TcLayout, _chord_error, _RevolvedMesh

ORG_PART_NAMES = {
    "desiccant_cup": "Desiccant_Cup",
    "desiccant_lid": "Desiccant_Lid",
    "divider_insert": "Divider_Insert",
    "pour_insert": "Pour_Insert",
}
POUR_INSERTS = ("none", "pour", "shaker", "pour_and_shaker")
SCALE_TICK_HEIGHT = 0.8
SCALE_TICK_RAISE = 0.5
SCALE_RAMP = 0.3


def tray_name(index: int) -> str:
    return f"Tray_{index:02d}"


def org_part_ids(p: dict[str, Any]) -> list[str]:
    """Organization parts of a design, in stacking order (bottom first)."""
    ids = [f"tray_{i}" for i in range(1, int(p["org_trays"]) + 1)]
    if p["org_divider_walls"] >= 2:
        ids.append("divider_insert")
    if p["org_desiccant"]:
        ids += ["desiccant_cup", "desiccant_lid"]
    if p["pour_insert"] != "none":
        ids.append("pour_insert")
    return ids


def org_part_name(part: str) -> str:
    if part.startswith("tray_"):
        return tray_name(int(part.split("_")[1]))
    return ORG_PART_NAMES[part]


# ---------------------------------------------------------------------------
# Sizes and placement
# ---------------------------------------------------------------------------
def insert_radius(lay: TcLayout) -> float:
    """Largest outer radius that still passes through the neck."""
    return lay.r_neck_bore - lay.p["org_clearance"]


def pour_insert_radius(lay: TcLayout) -> float:
    return lay.spec.female_minor_radius - 0.3


def seat_lift(lay: TcLayout) -> float:
    """How much higher the cap seats because a pour insert sits on the rim."""
    return lay.p["pour_insert_thickness"] if lay.p["pour_insert"] != "none" else 0.0


def stack_plan(lay: TcLayout) -> list[tuple[str, float, float]]:
    """(part, z bottom, height) of the parts standing in the jar, bottom first."""
    p = lay.p
    z = lay.bottom
    out = []
    for i in range(1, int(p["org_trays"]) + 1):
        out.append((f"tray_{i}", z, p["tray_height"]))
        z += p["tray_height"]
    if p["org_divider_walls"] >= 2:
        floor = z if p["org_trays"] == 0 else z - p["tray_height"] + p["tray_floor"]
        if p["org_trays"]:
            # The divider stands in the top tray.
            out.append(("divider_insert", floor, p["divider_height"]))
            z = max(z, floor + p["divider_height"])
        else:
            out.append(("divider_insert", z, p["divider_height"]))
            z += p["divider_height"]
    if p["org_desiccant"]:
        out.append(("desiccant_cup", z, p["desiccant_height"]))
        out.append(("desiccant_lid", z + p["desiccant_height"] - p["desiccant_lid_plug"],
                    p["desiccant_lid_thickness"] + p["desiccant_lid_plug"]))
        z += p["desiccant_height"] + p["desiccant_lid_thickness"]
    return out


def validate_org(lay: TcLayout) -> tuple[list[str], list[str]]:
    p = lay.p
    errors: list[str] = []
    warnings: list[str] = []
    r_in = insert_radius(lay)
    parts = org_part_ids(p)
    if any(x != "pour_insert" for x in parts):
        if r_in < 5.0:
            errors.append("The neck opening is too small for internal parts.")
        plan = stack_plan(lay)
        if plan:
            top = max(z + h for _, z, h in plan)
            if top > lay.height + 1e-6:
                errors.append("The internal parts are taller than the inside of the jar.")
    if p["org_trays"]:
        if p["tray_floor"] < 0.8 or p["tray_wall"] < 0.8:
            errors.append("Tray walls and floors must be at least 0.8 mm thick.")
        if p["tray_height"] < p["tray_floor"] + 3:
            errors.append("Trays must be at least 3 mm deeper than their floor.")
    if p["org_divider_walls"] >= 2:
        r_div = r_in - (p["tray_wall"] + p["org_clearance"] if p["org_trays"] else 0.0)
        hub = (p["divider_thickness"] / 2) / math.sin(math.pi / p["org_divider_walls"])
        if p["divider_thickness"] < 0.8:
            errors.append("Divider walls must be at least 0.8 mm thick.")
        if r_div < hub + 3.0:
            errors.append("There is no room for the divider insert.")
    if p["org_desiccant"]:
        r_cup = p["desiccant_diameter"] / 2
        if r_cup > r_in + 1e-6:
            errors.append("The desiccant cup does not pass through the neck opening.")
        if r_cup - p["desiccant_wall"] < 4.0:
            errors.append("The desiccant cup is too small.")
        if p["desiccant_height"] < 8.0:
            errors.append("The desiccant cup must be at least 8 mm tall.")
    if p["pour_insert"] != "none":
        if lay.seal is not None and lay.seal.position == "rim":
            errors.append("A pour insert cannot be used with a seal on the rim.")
        if lay.effective_engagement - seat_lift(lay) < 2 * lay.spec.pitch:
            errors.append("The pour insert leaves too little thread engagement; lengthen the thread.")
        if pour_insert_radius(lay) < lay.r_neck_bore + 1.0:
            errors.append("The pour insert has no rim to rest on; increase the neck wall.")
    if p["scale_step_ml"] > 0 and not scale_ticks(lay):
        warnings.append("The measuring scale step is larger than the jar.")
    return errors, warnings


# ---------------------------------------------------------------------------
# Measuring scale
# ---------------------------------------------------------------------------
def volume_profile(lay: TcLayout, zs: np.ndarray) -> np.ndarray:
    """Cavity volume (ml) below each height in ``zs`` (one outline evaluation)."""
    theta = np.linspace(0, 2 * math.pi, 1025)
    r_in = lay.inner_outline.polar_radius(theta)
    r_nb = lay.r_neck_bore
    area = lay.inner_outline.area()
    h_cone = lay.z_cone_top - lay.z_cone_bottom
    t = np.linspace(0, 1, 129)
    sections = np.array([0.5 * np.trapezoid(((1 - x) * r_in + x * r_nb) ** 2, theta) for x in t])
    cone_cum = np.concatenate(([0.0], np.cumsum((sections[1:] + sections[:-1]) / 2 * np.diff(t)))) * h_cone
    zs = np.asarray(zs, dtype=float)
    v = area * np.clip(zs - lay.bottom, 0.0, max(lay.z_cone_bottom - lay.bottom, 0.0))
    if h_cone > 0:
        v = v + np.interp(np.clip((zs - lay.z_cone_bottom) / h_cone, 0.0, 1.0), t, cone_cum)
    v = v + math.pi * r_nb ** 2 * np.clip(zs - lay.z_cone_top, 0.0, max(lay.height - lay.z_cone_top, 0.0))
    return v / 1000.0


def scale_ticks(lay: TcLayout) -> list[tuple[float, float, bool]]:
    """(z, ml, major) for every tick that fits on the body wall."""
    p = lay.p
    step = p["scale_step_ml"]
    if step <= 0:
        return []
    z_lo = lay.bottom + SCALE_TICK_HEIGHT
    z_hi = min(lay.z_cone_bottom, lay.z_shoulder - 1.0) - SCALE_TICK_HEIGHT
    if z_hi <= z_lo:
        return []
    zs = np.linspace(lay.bottom, z_hi, 800)
    vs = volume_profile(lay, zs)
    ticks = []
    k = 1
    while k * step <= vs[-1]:
        z = float(np.interp(k * step, vs, zs))
        if z >= z_lo:
            ticks.append((z, k * step, k % max(1, int(p["scale_major_every"])) == 0))
        k += 1
    return ticks


def scale_windows(lay: TcLayout) -> list[tuple[float, float]]:
    """Angular windows (start, end) for minor and major ticks, centred on the front."""
    r = float(lay.outline.polar_radius(np.array([-math.pi / 2]))[0])
    out = []
    for length in (6.0, 12.0):
        half = (length / 2) / r
        out.append((-math.pi / 2 - half, -math.pi / 2 + half))
    return out


def scale_theta_samples(lay: TcLayout) -> np.ndarray:
    if not scale_ticks(lay):
        return np.zeros(0)
    r = float(lay.outline.polar_radius(np.array([-math.pi / 2]))[0])
    ramp = SCALE_RAMP / r
    pts = []
    for a, b in scale_windows(lay):
        pts += [a - ramp, a, b, b + ramp]
    return np.mod(np.array(pts), 2 * math.pi)


def scale_rings(lay: TcLayout, theta: np.ndarray) -> list[tuple[float, np.ndarray]]:
    """(z, radial offset per theta) rings for the ticks, bottom first."""
    ticks = scale_ticks(lay)
    if not ticks:
        return []
    r = float(lay.outline.polar_radius(np.array([-math.pi / 2]))[0])
    ramp = SCALE_RAMP / r
    rel = np.mod(theta + math.pi / 2 + math.pi, 2 * math.pi) - math.pi  # angle from the front
    profiles = []
    for a, b in scale_windows(lay):
        half = (b - a) / 2
        w = np.clip((half + ramp - np.abs(rel)) / ramp, 0.0, 1.0)
        profiles.append(SCALE_TICK_RAISE * w)
    rings = []
    for z, _, major in ticks:
        bump = profiles[1 if major else 0]
        z0, z1 = z - SCALE_TICK_HEIGHT / 2, z + SCALE_TICK_HEIGHT / 2
        zero = np.zeros_like(theta)
        rings += [(z0 - SCALE_RAMP, zero), (z0, bump), (z1, bump), (z1 + SCALE_RAMP, zero)]
    return rings


# ---------------------------------------------------------------------------
# Perforated sheet mesher
# ---------------------------------------------------------------------------
def _sheet_mesh(theta: np.ndarray, outer: list[tuple[float, float]], inner: list[tuple[float, float]],
                solid: np.ndarray, part: str, error: float) -> MeshData:
    """Closed shell between two revolved paths with holes cut through it.

    ``outer`` and ``inner`` are matching (r, z) paths, both starting next to the
    axis (closed there by fans) and ending at a free edge (closed by side
    faces).  ``solid[i, j]`` says whether cell (theta i, path step j) is
    material; holes get side walls.  Faces are oriented away from the material.
    """
    m, k = len(theta), len(outer) - 1
    assert solid.shape == (m, k) and len(inner) == len(outer)
    assert solid[:, 0].all()
    c, s = np.cos(theta), np.sin(theta)
    O = np.array([[(r * c[i], r * s[i], z) for r, z in outer] for i in range(m)])
    I = np.array([[(r * c[i], r * s[i], z) for r, z in inner] for i in range(m)])
    pts = np.concatenate([O.reshape(-1, 3), I.reshape(-1, 3),
                          [[0.0, 0.0, outer[0][1]], [0.0, 0.0, inner[0][1]]]])
    oi = lambda i, j: (i % m) * (k + 1) + j  # noqa: E731
    ii = lambda i, j: m * (k + 1) + (i % m) * (k + 1) + j  # noqa: E731
    co, ci = 2 * m * (k + 1), 2 * m * (k + 1) + 1
    faces: list[tuple[list[int], np.ndarray]] = []  # polygon, point away from material

    def cell_center(i, j):
        return (O[i % m, j] + O[(i + 1) % m, j + 1] + I[i % m, j] + I[(i + 1) % m, j + 1]) / 4

    for i in range(m):
        for j in range(k):
            if not solid[i, j]:
                continue
            ctr = cell_center(i, j)
            faces.append(([oi(i, j), oi(i + 1, j), oi(i + 1, j + 1), oi(i, j + 1)], ctr))
            faces.append(([ii(i, j), ii(i + 1, j), ii(i + 1, j + 1), ii(i, j + 1)], ctr))
            # Side walls toward holes and at the free edge.
            if not solid[(i + 1) % m, j]:
                faces.append(([oi(i + 1, j), oi(i + 1, j + 1), ii(i + 1, j + 1), ii(i + 1, j)], ctr))
            if not solid[(i - 1) % m, j]:
                faces.append(([oi(i, j), oi(i, j + 1), ii(i, j + 1), ii(i, j)], ctr))
            if j + 1 == k or not solid[i, j + 1]:
                faces.append(([oi(i, j + 1), oi(i + 1, j + 1), ii(i + 1, j + 1), ii(i, j + 1)], ctr))
            if j > 0 and not solid[i, j - 1]:
                faces.append(([oi(i, j), oi(i + 1, j), ii(i + 1, j), ii(i, j)], ctr))
        ctr0 = cell_center(i, 0)
        faces.append(([co, oi(i, 0), oi(i + 1, 0)], ctr0))
        faces.append(([ci, ii(i, 0), ii(i + 1, 0)], ctr0))
    tris = []
    for poly, inside in faces:
        for t in ([poly[0], poly[1], poly[2]], [poly[0], poly[2], poly[3]]) if len(poly) == 4 else [poly]:
            a, b, cc = pts[t[0]], pts[t[1]], pts[t[2]]
            n = np.cross(b - a, cc - a)
            if np.dot(n, (a + b + cc) / 3 - inside) < 0:
                t = [t[0], t[2], t[1]]
            tris.append(t)
    tri = np.asarray(tris, dtype=np.int64)
    # Drop degenerate triangles of squashed quads (none expected) and weld nothing:
    v = pts.astype(np.float32)
    p3 = v[tri].astype(float)
    normals = np.cross(p3[:, 1] - p3[:, 0], p3[:, 2] - p3[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-30)[:, None]
    volume = float(np.sum(p3[:, 0] * np.cross(p3[:, 1], p3[:, 2])) / 6 / 1000)
    lo, hi = v.min(axis=0), v.max(axis=0)
    return MeshData(v, tri.astype(np.int32), normals.astype(np.float32),
                    {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                    volume, part, error)


def _theta_count(r: float, fine: bool) -> int:
    n = int(math.ceil(2 * math.pi * r / (0.3 if fine else 0.5)))
    return max(96, min(720, n + n % 2))


# ---------------------------------------------------------------------------
# Part meshes (assembled pose, z from the jar's coordinate system)
# ---------------------------------------------------------------------------
def tray_mesh(lay: TcLayout, index: int, z0: float) -> MeshData:
    p = lay.p
    ro = insert_radius(lay)
    ri = ro - p["tray_wall"]
    h, f = p["tray_height"], p["tray_floor"]
    post = min(3.0, ri / 4)
    ch = min(0.5, p["tray_wall"] * 0.4)
    n = _theta_count(ro, p["quality"] == "fine")
    b = _RevolvedMesh(n)
    loop = [(ro - ch, z0), (ro, z0 + ch), (ro, z0 + h), (ri, z0 + h), (ri, z0 + f),
            (post, z0 + f), (post, z0 + h - 0.5), (post - 0.5, z0 + h)]
    c0 = b.point(z0)
    rings = [b.ring(r, z) for r, z in loop]
    b.fan(c0, rings[0], outward=True)
    for a, nxt in zip(rings, rings[1:]):
        b.join(a, nxt)
    b.fan(b.point(z0 + h), rings[-1], outward=False)
    return b.mesh(f"tray_{index}", _chord_error(ro, n))


def _star_polygon(walls: int, radius: float, thickness: float) -> list[tuple[float, float]]:
    t = thickness / 2
    if walls == 2:
        return [(-radius, -t), (radius, -t), (radius, t), (-radius, t)]
    pts = []
    for k in range(walls):
        a = 2 * math.pi * k / walls
        ca, sa = math.cos(a), math.sin(a)
        tip_len = math.sqrt(max(radius ** 2 - t ** 2, 0.0))
        pts.append((tip_len * ca + t * sa, tip_len * sa - t * ca))
        pts.append((tip_len * ca - t * sa, tip_len * sa + t * ca))
        # Inner corner between this wall and the next one.
        mid = a + math.pi / walls
        d = t / math.sin(math.pi / walls)
        pts.append((d * math.cos(mid), d * math.sin(mid)))
    return pts


def divider_mesh(lay: TcLayout, z0: float) -> MeshData:
    p = lay.p
    r = insert_radius(lay) - (p["tray_wall"] + p["org_clearance"] if p["org_trays"] else 0.0)
    poly = _star_polygon(int(p["org_divider_walls"]), r, p["divider_thickness"])
    h = p["divider_height"]
    n = len(poly)
    v = [(x, y, z0) for x, y in poly] + [(x, y, z0 + h) for x, y in poly] + [(0, 0, z0), (0, 0, z0 + h)]
    cb, ct = 2 * n, 2 * n + 1
    tris = []
    for i in range(n):
        j = (i + 1) % n
        tris += [(cb, j, i), (ct, n + i, n + j), (i, j, n + j), (i, n + j, n + i)]
    vv = np.asarray(v, dtype=np.float32)
    tri = np.asarray(tris, dtype=np.int32)
    p3 = vv[tri].astype(float)
    normals = np.cross(p3[:, 1] - p3[:, 0], p3[:, 2] - p3[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-30)[:, None]
    volume = float(np.sum(p3[:, 0] * np.cross(p3[:, 1], p3[:, 2])) / 6 / 1000)
    lo, hi = vv.min(axis=0), vv.max(axis=0)
    return MeshData(vv, tri, normals.astype(np.float32),
                    {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                    volume, "divider_insert", 0.0)


def desiccant_cup_mesh(lay: TcLayout, z0: float) -> MeshData:
    p = lay.p
    ro = p["desiccant_diameter"] / 2
    ri = ro - p["desiccant_wall"]
    h, f = p["desiccant_height"], 1.0
    fine = p["quality"] == "fine"
    m = _theta_count(ro, fine)
    theta = np.linspace(0, 2 * math.pi, m, endpoint=False)
    # Path: floor (centre -> edge), then up the wall in 0.5 mm rows.
    floor_r = np.linspace(0.6, ri - 0.5, max(4, int(ri / 1.5)))
    rows = np.linspace(f, h, max(4, int(math.ceil((h - f) / 0.5))) + 1)
    # The outer bottom corner pairs with the inner floor corner.
    outer = [(r, z0) for r in floor_r] + [(ro, z0)] + [(ro, z0 + z) for z in rows[1:]]
    inner = [(r, z0 + f) for r in floor_r] + [(ri, z0 + f)] + [(ri, z0 + z) for z in rows[1:]]
    k = len(outer) - 1
    solid = np.ones((m, k), dtype=bool)
    slots = int(p["desiccant_slots"])
    slot_cells = max(1, int(round(1.2 / (2 * math.pi * ro / m))))
    wall0 = len(floor_r)  # first wall cell index
    z_cells = np.array([(outer[j][1] + outer[j + 1][1]) / 2 - z0 for j in range(k)])
    rows_open = (np.arange(k) >= wall0) & (z_cells > f + 1.5) & (z_cells < h - 2.0)
    for s in range(slots):
        i0 = int(round(s * m / slots))
        for di in range(slot_cells):
            solid[(i0 + di) % m, rows_open] = False
    return _sheet_mesh(theta, outer, inner, solid, "desiccant_cup", _chord_error(ro, m))


def desiccant_lid_mesh(lay: TcLayout, z0: float) -> MeshData:
    """Lid at its installed pose: plug down into the cup, disk on top of the rim."""
    p = lay.p
    ro = p["desiccant_diameter"] / 2
    ri = ro - p["desiccant_wall"]
    t, plug = p["desiccant_lid_thickness"], p["desiccant_lid_plug"]
    plug_o = ri - 0.1  # light press fit after printing tolerances
    plug_i = plug_o - 1.2
    n = _theta_count(ro, p["quality"] == "fine")
    b = _RevolvedMesh(n)
    z_top = z0 + plug + t
    loop = [(plug_i, z0), (plug_o - 0.3, z0), (plug_o, z0 + 0.3), (plug_o, z0 + plug), (ro, z0 + plug),
            (ro, z_top), (0.0, z_top)]
    c_under = b.point(z0 + plug)
    first = b.ring(plug_i, z0 + plug)
    b.fan(c_under, first, outward=True)
    rings = [first] + [b.ring(r, z) for r, z in loop[:-1]]
    # first -> (plug_i, z0) goes down the plug's inner face
    for a, nxt in zip(rings, rings[1:]):
        b.join(a, nxt)
    b.fan(b.point(z_top), rings[-1], outward=False)
    return b.mesh("desiccant_lid", _chord_error(ro, n))


def pour_insert_mesh(lay: TcLayout) -> MeshData:
    """Disk on the rim with a locating ring in the neck bore."""
    p = lay.p
    kind = p["pour_insert"]
    R = pour_insert_radius(lay)
    t = p["pour_insert_thickness"]
    z0 = lay.height
    fine = p["quality"] == "fine"
    m = _theta_count(R, fine)
    m += (-m) % 24
    theta = np.linspace(0, 2 * math.pi, m, endpoint=False)
    rp_o = lay.r_neck_bore - 0.3  # locating ring outside
    rp_i = rp_o - 1.2
    plug = 2.0
    radii = list(np.linspace(0.8, rp_i, max(6, int(rp_i / 1.2))))
    bottom = [(r, z0) for r in radii] + [(rp_i, z0 - plug), (rp_o, z0 - plug), (rp_o, z0)]
    top = [(r, z0 + t) for r in radii] + [(rp_i + 0.1, z0 + t), (rp_o - 0.1, z0 + t), (rp_o, z0 + t)]
    for r in np.linspace(rp_o, R, max(2, int((R - rp_o) / 1.0)) + 1)[1:]:
        bottom.append((r, z0))
        top.append((r, z0 + t))
    k = len(bottom) - 1
    solid = np.ones((m, k), dtype=bool)
    r_cells = np.array([(bottom[j][0] + bottom[j + 1][0]) / 2 for j in range(k)])
    usable = (np.arange(k) < len(radii) - 1) & (r_cells > 3.0) & (r_cells < rp_i - 1.5)
    cell_arc = 2 * math.pi / m
    if kind in ("pour", "pour_and_shaker"):
        # A sector opening at the front.
        half = math.radians(p["pour_angle"]) / 2
        rel = np.mod(theta + cell_arc / 2 + math.pi / 2 + math.pi, 2 * math.pi) - math.pi
        solid[np.ix_(np.abs(rel) < half, usable & (r_cells > rp_i * 0.35))] = False
    if kind in ("shaker", "pour_and_shaker"):
        # Rings of small holes at the back: every other cell around, alternate rings.
        hole = p["shaker_hole"]
        rel = np.mod(theta + cell_arc / 2 - math.pi / 2 + math.pi, 2 * math.pi) - math.pi
        back = np.abs(rel) < (math.pi / 2 if kind == "pour_and_shaker" else math.pi + 1)
        js = [j for j in range(k) if usable[j]]
        for n_ring, j in enumerate(js[1::2]):
            arc = 2 * math.pi * r_cells[j] / m
            step = max(2, int(round(2 * hole / arc)))
            for i in range(m):
                if back[i] and (i + n_ring * (step // 2)) % step == 0:
                    solid[i, j] = False
    return _sheet_mesh(theta, bottom, top, solid, "pour_insert", _chord_error(R, m))


def org_mesh(lay: TcLayout, part: str) -> MeshData:
    plan = {name: z for name, z, _ in stack_plan(lay)}
    if part.startswith("tray_"):
        index = int(part.split("_")[1])
        return tray_mesh(lay, index, plan[part])
    if part == "divider_insert":
        return divider_mesh(lay, plan[part])
    if part == "desiccant_cup":
        return desiccant_cup_mesh(lay, plan[part])
    if part == "desiccant_lid":
        return desiccant_lid_mesh(lay, plan[part])
    if part == "pour_insert":
        return pour_insert_mesh(lay)
    raise ValueError("Unknown threaded container part.")


def org_print_flip(part: str) -> bool:
    """Parts printed upside down (their flat face on the bed)."""
    return part in ("desiccant_lid", "pour_insert")
