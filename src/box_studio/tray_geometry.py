"""Meshes for Internal Organization: welded supports, trays and removable dividers.

The tray and its dividers are built with the generator's own implicit CSG
primitives and boundary mesher (one unified solid per printable part). The
supports are welded into the enclosure shell by :mod:`tray_weld`, so the base
stays a single closed solid and the preview shows exactly what is exported.
"""

from __future__ import annotations

import math
from typing import Any

from .holder_geometry import group_field, holder_holes, holder_solid
from .internal_trays import (
    active_trays,
    holder_layouts,
    removable_divider_parts,
    slot_clearance,
    tray_layouts,
)
from .mesh_generator import (
    MeshData,
    _GEOMETRY_HINTS,
    _box,
    _cylinder,
    _cylinder_x,
    _difference,
    _loft_rect_field,
    _planes,
    _rect,
    _union,
    combine_meshes,
    mesh_field,
    np,
)
from .stationery import insert_parts
from .tray_weld import WALL_FRAMES, WallPrism, WeldError, weld_prisms


def tray_prisms(lay: dict[str, Any]) -> list[WallPrism]:
    return [
        WallPrism(pr["wall"], pr["s0"], pr["s1"], tuple(pr["profile"]), pr["kind"])
        for pr in lay["prisms"]
    ]


def weld_tray_supports(mesh: MeshData, p: dict[str, Any]) -> MeshData:
    """Weld every active tray's supports into the enclosure base shell."""
    for lay in tray_layouts(p):
        try:
            mesh = weld_prisms(mesh, tray_prisms(lay), mesh.part)
        except WeldError as exc:
            raise ValueError(
                f"Tray {lay['index'] + 1}: a support does not sit on a flat inner wall; "
                "move the tray or choose other support walls."
            ) from exc
    return mesh


def _cylinder_y(y0: float, y1: float, cx: float, cz: float, r: float):
    registry = _GEOMETRY_HINTS.get()
    if registry is not None:
        registry["circles"].append((0, 2, cx, cz, r))
    _planes(1, y0, y1)
    return lambda v: np.maximum(
        np.hypot(v[:, 0] - cx, v[:, 2] - cz) - r,
        np.maximum(y0 - v[:, 1], v[:, 1] - y1),
    )


def _notch_radius(div: dict[str, Any]) -> float:
    return max(1.5, min(8.0, 0.4 * div["height"], (div["hi"] - div["lo"]) / 4))


def _divider_solid(div: dict[str, Any], into_wall: float, levels: list[float]):
    """A fixed divider: wall-to-wall (embedded in the walls) or with rounded free ends."""
    pos, half = div["position"], div["thickness"] / 2
    z0, z1 = div["top"] - div["height"] - 0.2, div["top"]
    lo = div["lo"] + half if div["free_lo"] else div["lo"] - into_wall
    hi = div["hi"] - half if div["free_hi"] else div["hi"] + into_wall
    if div["axis"] == "x":
        pieces = [_box(pos - half, pos + half, lo, hi, z0, z1)]
        if div["free_lo"]:
            pieces.append(_cylinder(pos, lo, half, z0, z1))
        if div["free_hi"]:
            pieces.append(_cylinder(pos, hi, half, z0, z1))
    else:
        pieces = [_box(lo, hi, pos - half, pos + half, z0, z1)]
        if div["free_lo"]:
            pieces.append(_cylinder(lo, pos, half, z0, z1))
        if div["free_hi"]:
            pieces.append(_cylinder(hi, pos, half, z0, z1))
    solid = _union(*pieces)
    levels.extend([z1])
    if div["finger_notch"]:
        solid = _difference(solid, _notch(div, levels))
    return solid


def _notch(div, levels):
    r = _notch_radius(div)
    mid = (div["lo"] + div["hi"]) / 2
    pos, t = div["position"], div["thickness"]
    levels.append(div["top"] - r)
    if div["axis"] == "x":
        return _cylinder_x(pos - t, pos + t, mid, div["top"], r)
    return _cylinder_y(pos - t, pos + t, mid, div["top"], r)


def _hint_params(p):
    params = dict(p)
    params["dividers_x"] = []
    params["dividers_y"] = []
    return params


_LATTICE = 0.5  # mm: refinement pitch around holder holes (sagitta < 0.02 mm at r = 4)


def _mesh(field_builder, bounds, p, part):
    registry = {"planes": [[], [], []], "circles": [], "rectangles": [], "lattice": []}
    token = _GEOMETRY_HINTS.set(registry)
    try:
        levels: list[float] = []
        field = field_builder(levels)
    finally:
        _GEOMETRY_HINTS.reset(token)
    samples: list[set[float]] = [set(), set(), set()]
    for axis, lo, hi in registry["lattice"]:
        k0, k1 = math.floor(lo / _LATTICE), math.ceil(hi / _LATTICE)
        samples[axis].update(round(k * _LATTICE, 4) for k in range(k0, k1 + 1))
    hints = {
        "circles": registry["circles"],
        "rectangles": registry["rectangles"],
        "levels": levels,
        "planes": registry["planes"],
        "params": _hint_params(p),
        "sample_x": sorted(samples[0]),
        "sample_y": sorted(samples[1]),
        "sample_z": sorted(samples[2]),
    }
    return mesh_field(field, bounds, hints, part)


def tray_field(p: dict[str, Any], lay: dict[str, Any], levels: list[float]):
    tray = lay["tray"]
    fx, fy, bx, by, ix, iy = (lay[k] for k in ("fx", "fy", "bx", "by", "ix", "iy"))
    z0, zf, rim, fb, g = (lay[k] for k in ("z_bottom", "z_floor", "rim", "flange_bottom", "gusset"))
    rb, rf, ri = lay["body_radius"], lay["flange_radius"], lay["inner_radius"]
    solids = [
        _rect(2 * bx, 2 * by, z0, rim, rb),
        _rect(2 * fx, 2 * fy, fb, rim, rf),
    ]
    levels.extend([z0, zf, fb, rim])
    if g > 0:
        solids.append(_loft_rect_field((fb - g, 2 * bx, 2 * by, rb), (fb + 0.01, 2 * (bx + g), 2 * (by + g), rb + g)))
        levels.extend([fb - g])
    cuts = [_rect(2 * ix, 2 * iy, zf, rim + 1, ri)]
    sc = slot_clearance(p)
    depth = tray["wall"] * 0.5
    for div in lay["dividers"]:
        if not div["removable"]:
            continue
        pos, half = div["position"], div["thickness"] / 2 + sc
        for sign in (-1, 1):
            if div["axis"] == "x":
                y0, y1 = sorted((sign * (iy - 0.5), sign * (iy + depth)))
                cuts.append(_box(pos - half, pos + half, y0, y1, zf, rim + 1))
            else:
                x0, x1 = sorted((sign * (ix - 0.5), sign * (ix + depth)))
                cuts.append(_box(x0, x1, pos - half, pos + half, zf, rim + 1))
    # Snap supports: relief slots make a flexible flange tongue over each tab.
    for wall, s0, s1 in lay["tabs"]:
        axis, sign, s_axis = WALL_FRAMES[wall]
        n0, n1 = (by, fy + 1) if axis == 1 else (bx, fx + 1)
        lo_n, hi_n = (n0, n1) if sign > 0 else (-n1, -n0)
        for s in (s0 - 1.5, s1 + 1.5):
            if axis == 1:
                cuts.append(_box(s - 0.6, s + 0.6, lo_n, hi_n, fb - g - 0.1, rim + 1))
            else:
                cuts.append(_box(lo_n, hi_n, s - 0.6, s + 0.6, fb - g - 0.1, rim + 1))
    solid = _difference(_union(*solids), *cuts)
    fixed = [_divider_solid(div, tray["wall"] * 0.5, levels) for div in lay["dividers"] if not div["removable"]]
    if fixed:
        solid = _union(solid, *fixed)
    groups = [g for g in tray_groups(p, lay["index"]) if not g["insert"]]
    if groups:
        # Integrated pen & stationery holders: fused into the tray floor, then drilled.
        solid = _union(solid, *[holder_solid(g, levels, embed=0.2) for g in groups])
        holes = [h for g in groups for h in holder_holes(g, levels)]
        solid = _difference(solid, *holes)
    return solid


def tray_groups(p: dict[str, Any], index: int) -> list[dict[str, Any]]:
    for parent, groups in holder_layouts(p):
        if parent["kind"] == "tray" and parent["index"] == index:
            return groups
    return []


def generate_insert_mesh(p: dict[str, Any], lay: dict[str, Any], part: str) -> MeshData:
    bounds = (lay["x0"] - 1, lay["x1"] + 1, lay["y0"] - 1, lay["y1"] + 1, lay["floor"] - 1, lay["top"] + 1)
    return _mesh(lambda levels: group_field(lay, levels), bounds, p, part)


def generate_tray_mesh(p: dict[str, Any], lay: dict[str, Any]) -> MeshData:
    bounds = (-lay["fx"] - 1, lay["fx"] + 1, -lay["fy"] - 1, lay["fy"] + 1, lay["z_bottom"] - 1, lay["rim"] + 1)
    return _mesh(lambda levels: tray_field(p, lay, levels), bounds, p, lay["part"])


def removable_divider_box(p: dict[str, Any], lay: dict[str, Any], div: dict[str, Any]):
    """Plate that slides into the tray's wall slots, short of the slot bottom."""
    sc = slot_clearance(p)
    reach = (lay["iy"] if div["axis"] == "x" else lay["ix"]) + lay["tray"]["wall"] * 0.5 - sc
    half = div["thickness"] / 2
    pos = div["position"]
    if div["axis"] == "x":
        return (pos - half, pos + half, -reach, reach, lay["z_floor"], div["top"])
    return (-reach, reach, pos - half, pos + half, lay["z_floor"], div["top"])


def generate_divider_mesh(p, lay, div, part) -> MeshData:
    x0, x1, y0, y1, z0, z1 = removable_divider_box(p, lay, div)

    def build(levels):
        solid = _box(x0, x1, y0, y1, z0, z1)
        levels.extend([z0, z1])
        if div["finger_notch"]:
            solid = _difference(solid, _notch(div, levels))
        return solid

    bounds = (x0 - 1, x1 + 1, y0 - 1, y1 + 1, z0 - 1, z1 + 1)
    return _mesh(build, bounds, p, part)


def generate_tray_part(p: dict[str, Any], part: str) -> MeshData:
    for lay in tray_layouts(p):
        if part == lay["part"]:
            return generate_tray_mesh(p, lay)
        for divider_part, _, div in removable_divider_parts(lay):
            if part == divider_part:
                return generate_divider_mesh(p, lay, div, part)
    for parent, groups in holder_layouts(p):
        for insert_part, _, group in insert_parts(parent, groups):
            if part == insert_part:
                return generate_insert_mesh(p, group, part)
    raise ValueError(f"Unknown export target: {part}")


def support_overlay_mesh(p: dict[str, Any]) -> MeshData | None:
    """Preview-only highlight of the welded supports (slightly proud, never exported)."""
    from .mesh_generator import _SurfaceBuilder

    layouts = tray_layouts(p)
    if not layouts:
        return None
    b = _SurfaceBuilder()
    cav = layouts[0]["cavity"]
    for lay in layouts:
        for pr in lay["prisms"]:
            axis, sign, s_axis = WALL_FRAMES[pr["wall"]]
            plane = (cav["ax"] if axis == 0 else cav["ay"]) * sign
            prof = pr["profile"]
            cu = sum(q[0] for q in prof) / len(prof)
            cz = sum(q[1] for q in prof) / len(prof)
            grown = [(cu + (u - cu) * 1.0 + (0.04 if u > 0 else -0.04), cz + (z - cz) * 1.0 + (0.04 if z > cz else -0.04)) for u, z in prof]

            def pt(s, u, z):
                q = [0.0, 0.0, z]
                q[s_axis] = s
                q[axis] = plane - sign * u
                return q

            s0, s1 = pr["s0"] - 0.04, pr["s1"] + 0.04
            ring0 = [pt(s0, u, z) for u, z in grown]
            ring1 = [pt(s1, u, z) for u, z in grown]
            for i in range(len(grown)):
                j = (i + 1) % len(grown)
                b.quad(ring0[i], ring0[j], ring1[j], ring1[i])
            for i in range(1, len(grown) - 1):
                b.triangle(ring0[0], ring0[i + 1], ring0[i])
                b.triangle(ring1[0], ring1[i], ring1[i + 1])
    if not b.faces:
        return None
    mesh = b.mesh("supports", 0.0)
    return mesh


def tray_meshes(p: dict[str, Any]) -> list[tuple[str, str, MeshData]]:
    from .internal_trays import tray_part_names

    return [(part, name, generate_tray_part(p, part)) for part, name in tray_part_names(p)]
