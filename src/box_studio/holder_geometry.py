"""Implicit solids for pen & stationery holder groups.

Each group is a block (or, for clips, a base plate and two clip bars) minus its
holes. Integrated groups are fused into their tray's field; inserts are meshed on
their own. Rotations are quarter turns, so every primitive stays axis aligned and
the boundary mesher keeps flat faces exact.
"""

from __future__ import annotations

from typing import Any

from .mesh_generator import _GEOMETRY_HINTS, _box, _planes, _rect, _union, _difference, np
from .stationery import CLIP_OPENING, CLIP_WIDTH


def _circle_hint(axis_a: int, axis_b: int, a: float, b: float, r: float) -> None:
    """Refine around a round feature on a shared lattice (see tray_geometry._mesh).

    Many holes side by side would otherwise each add their own sample lines and
    multiply the grid; lattice lines are shared between neighbouring holes.
    """
    registry = _GEOMETRY_HINTS.get()
    if registry is None:
        return
    lattice = registry.get("lattice")
    if lattice is None:
        registry["circles"].append((axis_a, axis_b, a, b, r))
        return
    lattice.append((axis_a, a - r, a + r))
    lattice.append((axis_b, b - r, b + r))


def _holder_cylinder_y(y0: float, y1: float, cx: float, cz: float, r: float):
    _circle_hint(0, 2, cx, cz, r)
    _planes(1, y0, y1)
    return lambda v: np.maximum(
        np.hypot(v[:, 0] - cx, v[:, 2] - cz) - r,
        np.maximum(y0 - v[:, 1], v[:, 1] - y1),
    )


def _holder_cylinder_x(x0: float, x1: float, cy: float, cz: float, r: float):
    _circle_hint(1, 2, cy, cz, r)
    _planes(0, x0, x1)
    return lambda v: np.maximum(
        np.hypot(v[:, 1] - cy, v[:, 2] - cz) - r,
        np.maximum(x0 - v[:, 0], v[:, 0] - x1),
    )


def _flared_socket(cx, cy, r, z0, top, taper, chamfer, bottom_shape, levels):
    """Vertical hole: radius r at z0 growing by ``taper`` to the top, plus a 45° entry chamfer."""
    height = max(top - z0, 1e-6)
    _circle_hint(0, 1, cx, cy, r + taper + chamfer)
    levels.extend([z0, top - chamfer, top])
    _planes(2, z0)

    def field(v):
        z = v[:, 2]
        radius = r + taper * np.clip((z - z0) / height, 0, 1) + np.maximum(0.0, chamfer - (top - z))
        side = np.hypot(v[:, 0] - cx, v[:, 1] - cy) - radius
        return np.maximum(side, np.maximum(z0 - z, z - top - 5.0))

    pieces = [field]
    if bottom_shape in ("round", "cone"):
        _circle_hint(0, 2, cx, z0, r)
    if bottom_shape == "round":
        levels.append(z0 - r)

        def sphere(v):
            return np.sqrt((v[:, 0] - cx) ** 2 + (v[:, 1] - cy) ** 2 + (v[:, 2] - z0) ** 2) - r

        pieces.append(sphere)
    elif bottom_shape == "cone":
        levels.append(z0 - r)

        def cone(v):
            # 45° point below the cylinder: radius r at z0 down to 0 at z0 - r.
            rad = np.hypot(v[:, 0] - cx, v[:, 1] - cy)
            return np.maximum((rad - (v[:, 2] - (z0 - r))) * 0.7071, v[:, 2] - z0 - 1e-3)

        pieces.append(cone)
    return _union(*pieces)


def _flared_slot(x0, x1, y0, y1, z0, top, chamfer, levels):
    _planes(0, x0, x1)
    _planes(1, y0, y1)
    _planes(2, z0)
    levels.extend([z0, top - chamfer, top])

    def field(v):
        e = np.maximum(0.0, chamfer - (top - v[:, 2]))
        return np.maximum.reduce((
            np.maximum(x0 - e - v[:, 0], v[:, 0] - x1 - e),
            np.maximum(y0 - e - v[:, 1], v[:, 1] - y1 - e),
            np.maximum(z0 - v[:, 2], v[:, 2] - top - 5.0),
        ))

    return field


def holder_solid(lay: dict[str, Any], levels: list[float], embed: float = 0.0):
    """Block (or clip bars and plate) of one group; ``embed`` sinks it into a tray floor."""
    g = lay["group"]
    x0, x1, y0, y1 = lay["x0"], lay["x1"], lay["y0"], lay["y1"]
    z0, top = lay["floor"] - embed, lay["top"]
    w, d = x1 - x0, y1 - y0
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = min(g["corner_radius"], w / 2 - 0.05, d / 2 - 0.05)
    levels.extend([lay["floor"], top])
    if lay["type"] != "clip":
        return _rect(w, d, z0, top, max(0.0, r), cx, cy)
    plate_top = lay["floor"] + g["bottom"]
    levels.append(plate_top)
    pieces = [_rect(w, d, z0, plate_top, max(0.0, r), cx, cy)]
    cw = min(CLIP_WIDTH, lay["length"] / 3)
    if lay["v_axis"] == "y":
        pieces.append(_box(x0, x1, y0, y0 + cw, z0, top))
        pieces.append(_box(x0, x1, y1 - cw, y1, z0, top))
    else:
        pieces.append(_box(x0, x0 + cw, y0, y1, z0, top))
        pieces.append(_box(x1 - cw, x1, y0, y1, z0, top))
    return _union(*pieces)


def holder_holes(lay: dict[str, Any], levels: list[float]):
    g = lay["group"]
    kind = lay["type"]
    holes = []
    top = lay["top"]
    for it in lay["items"]:
        r = it["hole"] / 2
        if kind == "round":
            z0 = lay["hole_bottom"] + (r if g["bottom_shape"] != "flat" else 0.0)
            holes.append(_flared_socket(it["x"], it["y"], r, z0, top, g["taper"], g["chamfer"], g["bottom_shape"], levels))
        elif kind == "slot":
            hu, hv = it["hole"] / 2, it["slot"] / 2
            ex, ey = (hu, hv) if lay["u_axis"] == "x" else (hv, hu)
            holes.append(_flared_slot(it["x"] - ex, it["x"] + ex, it["y"] - ey, it["y"] + ey, lay["hole_bottom"], top, g["chamfer"], levels))
        elif kind == "channel":
            half = lay["channel_length"] / 2
            levels.append(top - r)
            if lay["v_axis"] == "y":
                holes.append(_holder_cylinder_y(it["y"] - half, it["y"] + half, it["x"], top, r))
            else:
                holes.append(_holder_cylinder_x(it["x"] - half, it["x"] + half, it["y"], top, r))
        else:  # clip: the bore dips 0.3 mm into the plate so the surfaces never touch
            axis_z = lay["hole_bottom"] + r - 0.3
            half = lay["length"] / 2 + 1
            levels.extend([axis_z, axis_z - r])
            if lay["v_axis"] == "y":
                holes.append(_holder_cylinder_y(it["y"] - half, it["y"] + half, it["x"], axis_z, r))
            else:
                holes.append(_holder_cylinder_x(it["x"] - half, it["x"] + half, it["y"], axis_z, r))
    return holes


def group_field(lay: dict[str, Any], levels: list[float], embed: float = 0.0):
    return _difference(holder_solid(lay, levels, embed), *holder_holes(lay, levels))
