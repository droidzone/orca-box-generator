"""Mesh generation for the Miniature Drawer System.

Every part is one signed-distance solid meshed by the shared field mesher in
mesh_generator (the same path the box styles use), so the drawer parts get the
same closed, oriented, print-ready topology checks. Dimensions come from
drawer_system.drawer_layout, which is also what validation and the tests read.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .drawer_system import (
    KEY_DEPTH,
    KEY_DOVETAIL,
    KEY_FRONT_WIDTH,
    KEY_LEDGE,
    LUG_INWARD,
    LUG_LENGTH,
    drawer_layout,
)
from .mesh_generator import (
    _GEOMETRY_HINTS,
    MeshData,
    _box,
    _difference,
    _planes,
    _rect,
    _round2,
    _slab,
    _union,
    mesh_field,
)

SQRT2 = math.sqrt(2.0)


def key_clearance(p: dict[str, Any]) -> float:
    """Light friction fit so the stop keys stay put but lift out by hand."""
    return round(p["fit_clearance"] * 0.75, 3)


def _dense(lo: float, hi: float, step: float = 2.0) -> list[float]:
    count = max(2, int(math.ceil((hi - lo) / step)) + 1)
    return list(np.linspace(lo, hi, count))


def _rail_profile_field(x_root, engagement, z_center, height, grow, y0, y1, taper_rear=None):
    """Trapezoid rail (45-degree flanks) on both sides, x measured as |x|.

    ``grow`` offsets every face outward (the running clearance for channels).
    With ``taper_rear`` the rail's tip is chamfered at 45 degrees toward its
    rear end, which gives an entry chamfer when the drawer is inserted.
    """

    def field(v):
        ax = np.abs(v[:, 0])
        u = ax - x_root
        flank = (np.abs(v[:, 2] - z_center) + u - height / 2 - grow * SQRT2) / SQRT2
        tip = u - engagement - grow
        root = (x_root - 0.6) - ax
        result = np.maximum.reduce((flank, tip, root, _slab(v[:, 1], y0, y1)))
        if taper_rear is not None:
            chamfer = (u - (taper_rear - v[:, 1]) - 0.3 * engagement) / SQRT2
            result = np.maximum(result, chamfer)
        return result

    return field


def _flared_channel_field(x_root, engagement, z_center, height, clearance, front, end, flare):
    """Channel = rail offset by the clearance, plus a 45-degree entry flare."""

    def field(v):
        ax = np.abs(v[:, 0])
        u = ax - x_root
        grow = clearance + np.clip(front + flare - v[:, 1], 0.0, flare)
        flank = (np.abs(v[:, 2] - z_center) + u - height / 2 - grow * SQRT2) / SQRT2
        tip = u - engagement - grow
        root = (x_root - 1.0) - ax
        return np.maximum.reduce((flank, tip, root, _slab(v[:, 1], front - 1.0, end)))

    return field


def _dovetail_field(key_x, half_front, widen, y0, depth, z0, z1, y_open=None):
    """Prism with a trapezoid XY section, widening toward +Y, at x=+-key_x."""
    slope = widen / depth
    norm = math.sqrt(1 + slope * slope)
    y_lo = y0 if y_open is None else y_open

    def field(v):
        dx = np.abs(np.abs(v[:, 0]) - key_x)
        side = (dx - half_front - slope * (v[:, 1] - y0)) / norm
        return np.maximum.reduce(
            (side, _slab(v[:, 1], y_lo, y0 + depth), _slab(v[:, 2], z0, z1))
        )

    return field


def _hints(p, registry, levels, sx, sy, sz):
    base = dict(p)
    base["dividers_x"] = []
    base["dividers_y"] = []
    return {
        "circles": registry["circles"],
        "rectangles": registry["rectangles"],
        "levels": levels,
        "planes": registry["planes"],
        "params": base,
        "sample_x": sx,
        "sample_y": sy,
        "sample_z": sz,
    }


def cabinet_field(p: dict[str, Any]):
    L = drawer_layout(p)
    cab, dr, rail = L["cabinet"], L["drawer"], L["rail"]
    c, e, rh = L["clearance"], L["engagement"], L["rail_height"]
    W, D, H = cab["width"], cab["depth"], cab["height"]
    registry = {"planes": [[], [], []], "circles": [], "rectangles": []}
    token = _GEOMETRY_HINTS.set(registry)
    try:
        # Rounded back corners, square front so the front panel overlays it.
        outer = _union(
            _rect(W, D, 0.0, H, cab["radius"]),
            _box(-W / 2, W / 2, -D / 2, 0.0, 0.0, H),
        )
        bay = _box(-cab["inner_x"], cab["inner_x"], cab["front_y"] - 1.0,
                   cab["back_y"], cab["floor"], cab["ceiling"])
        x_root = dr["half_width"]
        flare = min(1.0, e)
        channel = _flared_channel_field(
            x_root, e, rail["z_center"], rh, c, cab["front_y"], rail["channel_end"], flare
        )
        _planes(1, rail["channel_end"], cab["front_y"] + flare)
        _planes(0, x_root + e + c, -x_root - e - c, x_root + e + c + flare, -x_root - e - c - flare)
        zc0, g = rail["z_center"], c * SQRT2
        _planes(2, *[zc0 + s * (rh / 2 + g - c - k) for s in (-1, 1) for k in (0.0, e)])
        cuts = [bay, channel]
        sx = _dense(x_root - 0.2, x_root + e + c + flare + 0.2)
        sy = _dense(cab["front_y"], cab["front_y"] + flare + 0.2)
        zc, zh = rail["z_center"], rh / 2 + c * SQRT2 + flare * SQRT2
        sz = _dense(zc - zh - 0.2, zc + zh + 0.2)
        levels = [0.0, cab["floor"], cab["ceiling"], H]
        if L["retained"]:
            st = L["stop"]
            kc = key_clearance(p)
            pocket = _dovetail_field(
                st["key_x"], KEY_FRONT_WIDTH / 2 + kc, KEY_DOVETAIL,
                cab["front_y"], KEY_DEPTH + kc, cab["ceiling"] + KEY_LEDGE, H + 1.0,
                y_open=cab["front_y"] - 1.0,
            )
            slot = _box(-st["key_x"] - KEY_FRONT_WIDTH / 2 - kc, -st["key_x"] + KEY_FRONT_WIDTH / 2 + kc,
                        cab["front_y"] - 1.0, st["key_rear"] + kc, cab["ceiling"] - 1.0,
                        cab["ceiling"] + KEY_LEDGE + 0.05)
            slot_r = _box(st["key_x"] - KEY_FRONT_WIDTH / 2 - kc, st["key_x"] + KEY_FRONT_WIDTH / 2 + kc,
                          cab["front_y"] - 1.0, st["key_rear"] + kc, cab["ceiling"] - 1.0,
                          cab["ceiling"] + KEY_LEDGE + 0.05)
            cuts += [pocket, slot, slot_r]
            for sign in (-1, 1):
                kx = sign * st["key_x"]
                sx += _dense(kx - KEY_FRONT_WIDTH / 2 - KEY_DOVETAIL - 0.4,
                             kx + KEY_FRONT_WIDTH / 2 + KEY_DOVETAIL + 0.4)
            sy += _dense(cab["front_y"], cab["front_y"] + KEY_DEPTH + kc + 0.2)
            levels += [cab["ceiling"] + KEY_LEDGE]
        sx += [-v for v in sx]
        field = _difference(outer, *cuts)
        bounds = (-W / 2 - 1.5, W / 2 + 1.5, -D / 2 - 1.5, D / 2 + 1.5, -1.5, H + 1.5)
        return field, bounds, _hints(p, registry, levels, sx, sy, sz)
    finally:
        _GEOMETRY_HINTS.reset(token)


def drawer_body_field(p: dict[str, Any]):
    L = drawer_layout(p)
    dr, rail, panel, hd, st = L["drawer"], L["rail"], L["panel"], L["handle"], L["stop"]
    e, rh = L["engagement"], L["rail_height"]
    bh, wt, br = dr["half_width"], dr["wall"], dr["radius"]
    z0, z1 = dr["z_bottom"], dr["z_rim"]
    yf, yb, yr = dr["y_panel_front"], dr["y_panel_back"], dr["y_rear"]
    registry = {"planes": [[], [], []], "circles": [], "rectangles": []}
    token = _GEOMETRY_HINTS.set(registry)
    try:
        length = yr - yf
        cy = (yr + yf) / 2
        body = _union(
            _rect(2 * bh, length, z0, z1, br, 0.0, cy),
            _box(-bh, bh, yf, cy, z0, z1),
        )
        inner_len = (yr - wt) - yb
        interior = _rect(2 * (bh - wt), inner_len, z0 + dr["floor"], z1 + 1.0,
                         max(0.3, br - wt), 0.0, (yr - wt + yb) / 2)
        panel_solid = _rect(2 * panel["half_width"], panel["thickness"], panel["z0"],
                            panel["z1"], panel["radius"], 0.0, (yf + yb) / 2)
        rails = _rail_profile_field(bh, e, rail["z_center"], rh, 0.0, rail["front"],
                                    rail["rear"], taper_rear=rail["rear"])
        _planes(1, rail["front"], rail["rear"], rail["rear"] - 0.7 * e)
        _planes(0, bh, -bh, bh + e, -bh - e)
        zc = rail["z_center"]
        _planes(2, zc - rh / 2, zc + rh / 2, zc - rh / 2 + e, zc + rh / 2 - e)
        solids = [body, panel_solid, rails]
        sx = _dense(bh - 0.3, bh + e + 0.2)
        sy = _dense(rail["rear"] - e - 0.2, rail["rear"] + 0.1, 0.25)
        sx += _dense(bh, bh + e, 0.25)
        sz = _dense(rail["z_center"] - rh / 2 - 0.2, rail["z_center"] + rh / 2 + 0.2)
        levels = [z0, z0 + dr["floor"], z1, panel["z0"], panel["z1"]]
        if L["retained"]:
            lug_y0, lug_y1 = st["lug_front"], st["lug_front"] + LUG_LENGTH
            top = st["lug_top"]
            inner = bh - wt

            def lug(v, inner=inner, top=top, lug_y0=lug_y0, lug_y1=lug_y1):
                ax = np.abs(v[:, 0])
                slab_y = _slab(v[:, 1], lug_y0, lug_y1)
                on_wall = np.maximum.reduce((_slab(ax, inner - 0.01, bh), _slab(v[:, 2], z1 - 1.0, top), slab_y))
                # Inward gusset with a 45-degree underside: prints without support.
                underside = ((z1 - LUG_INWARD) + (inner - ax) - v[:, 2]) / SQRT2
                gusset = np.maximum.reduce((_slab(ax, inner - LUG_INWARD, inner + 0.2), v[:, 2] - top, underside, slab_y))
                return np.minimum(on_wall, gusset)

            _planes(0, inner, inner - LUG_INWARD, -inner, -inner + LUG_INWARD)
            _planes(1, lug_y0, lug_y1)
            solids.append(lug)
            sx += _dense(inner - LUG_INWARD - 0.2, inner + 0.2)
            sz += _dense(z1 - LUG_INWARD - 0.2, top + 0.2)
            levels += [top]
        cuts = [interior]
        if hd["type"] == "recessed":
            hw, hh, depth, htop = hd["width"], hd["height"], hd["depth"], hd["top"]
            zlo = htop - hh
            zmid = htop - hh / 2
            radius = min(hh / 2, hw / 2)

            def pull(v, hw=hw, hh=hh, depth=depth, zlo=zlo, zmid=zmid, radius=radius):
                stadium = _round2(v[:, 0], v[:, 2] - zmid, hw / 2, hh / 2, radius)
                inward = v[:, 1] - yf
                floor = (zlo + inward - v[:, 2]) / SQRT2  # 45-degree scoop floor
                return np.maximum.reduce((stadium, floor, _slab(v[:, 1], yf - 1.0, yf + depth)))

            cuts.append(pull)
            for xc in (-hw / 2 + radius, hw / 2 - radius):
                registry["circles"].append((0, 2, xc, zmid, radius))
            _planes(1, yf + depth)
            _planes(0, -hw / 2, hw / 2)
            sy += _dense(yf - 0.1, yf + depth + 0.2)
            sz += _dense(zlo - 0.2, htop + 0.2)
            levels += [zlo, htop]
        elif hd["type"] == "notch":
            hw, hh = hd["width"], hd["height"]
            radius = min(hw / 2, hh)
            top = panel["z1"]

            def notch(v, hw=hw, hh=hh, radius=radius, top=top):
                u = _round2(v[:, 0], v[:, 2] - top, hw / 2, hh, radius)
                return np.maximum(u, _slab(v[:, 1], yf - 1.0, yb + 0.5))

            cuts.append(notch)
            for xc in (-hw / 2 + radius, hw / 2 - radius):
                registry["circles"].append((0, 2, xc, top, radius))
            levels += [top - hh]
        field = _difference(_union(*solids), *cuts)
        ph = panel["half_width"]
        bounds = (-ph - 1.5, ph + 1.5, yf - 1.5, yr + 1.5, z0 - 1.5, max(panel["z1"], st["lug_top"]) + 1.5)
        sx += [-v for v in sx]
        return field, bounds, _hints(p, registry, levels, sx, sy, sz)
    finally:
        _GEOMETRY_HINTS.reset(token)


def stop_keys_field(p: dict[str, Any]):
    L = drawer_layout(p)
    cab, st = L["cabinet"], L["stop"]
    registry = {"planes": [[], [], []], "circles": [], "rectangles": []}
    token = _GEOMETRY_HINTS.set(registry)
    try:
        H = cab["height"]
        top_of_ledge = cab["ceiling"] + KEY_LEDGE
        block = _dovetail_field(st["key_x"], KEY_FRONT_WIDTH / 2, KEY_DOVETAIL,
                                cab["front_y"], KEY_DEPTH, top_of_ledge, H)
        tongue_l = _box(-st["key_x"] - KEY_FRONT_WIDTH / 2, -st["key_x"] + KEY_FRONT_WIDTH / 2,
                        cab["front_y"], st["key_rear"], st["key_bottom"], top_of_ledge + 0.01)
        tongue_r = _box(st["key_x"] - KEY_FRONT_WIDTH / 2, st["key_x"] + KEY_FRONT_WIDTH / 2,
                        cab["front_y"], st["key_rear"], st["key_bottom"], top_of_ledge + 0.01)
        sx = []
        for sign in (-1, 1):
            kx = sign * st["key_x"]
            sx += _dense(kx - KEY_FRONT_WIDTH / 2 - KEY_DOVETAIL - 0.2,
                         kx + KEY_FRONT_WIDTH / 2 + KEY_DOVETAIL + 0.2)
        sy = _dense(cab["front_y"] - 0.1, st["key_rear"] + 0.1)
        levels = [st["key_bottom"], top_of_ledge, H]
        field = _union(block, tongue_l, tongue_r)
        kx = st["key_x"] + KEY_FRONT_WIDTH / 2 + KEY_DOVETAIL + 1.5
        bounds = (-kx, kx, cab["front_y"] - 1.5, st["key_rear"] + 1.5,
                  st["key_bottom"] - 1.5, H + 1.5)
        return field, bounds, _hints(p, registry, levels, sx, sy, [])
    finally:
        _GEOMETRY_HINTS.reset(token)


PART_FIELDS = {
    "drawer_cabinet": cabinet_field,
    "drawer_01_body": drawer_body_field,
    "drawer_01_stop": stop_keys_field,
}


def generate_drawer_part(p: dict[str, Any], part: str) -> MeshData:
    """Canonical (assembled, drawer closed) mesh of one drawer-system part."""
    if part not in PART_FIELDS:
        raise ValueError(f"Unknown part: {part}")
    field, bounds, hints = PART_FIELDS[part](p)
    return mesh_field(field, bounds, hints, part)


def orient_drawer_part(vertices: np.ndarray, triangles: np.ndarray, part: str):
    """Print pose: cabinet on its back (no bridges or overhangs at all),
    drawer on its floor, stop keys upside down (wide dovetail on the bed)."""
    v = vertices.copy()
    t = triangles
    if part == "drawer_cabinet":
        # Proper rotation about X by -90 degrees: +Y (back) faces the bed.
        v = np.column_stack((v[:, 0], v[:, 2], -v[:, 1]))
    elif part.endswith("_stop"):
        # Half turn about Y (proper rotation), then the two keys side by side.
        v[:, [0, 2]] *= -1
        span = float(np.abs(v[:, 0]).max())
        shift = max(0.0, span - (KEY_FRONT_WIDTH + 2 * KEY_DOVETAIL) - 3.0)
        v[:, 0] -= np.sign(v[:, 0]) * shift
    return v, t
