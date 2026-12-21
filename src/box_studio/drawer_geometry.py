"""Mesh generation for the Miniature Drawer System.

Every part is one signed-distance solid meshed by the shared field mesher in
mesh_generator (the same path the box styles use), so the drawer parts get the
same closed, oriented, print-ready topology checks. Dimensions come from
drawer_system.drawer_layout, which is also what validation and the tests read.

Drawer parts are built around their bay centre (local X) and then moved to the
bay, so every drawer in a grid is the same well-tested construction.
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
    parse_part,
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


def _rail_profile_field(x_root, engagement, z_center, height, y0, y1, taper_rear):
    """Trapezoid rails (45-degree flanks) on both sides of a drawer centred at
    local x=0. The tip is chamfered at 45 degrees toward the rear end, which
    gives an entry chamfer when the drawer is inserted."""

    def field(v):
        ax = np.abs(v[:, 0])
        u = ax - x_root
        flank = (np.abs(v[:, 2] - z_center) + u - height / 2) / SQRT2
        tip = u - engagement
        root = (x_root - 0.6) - ax
        chamfer = (u - (taper_rear - v[:, 1]) - 0.3 * engagement) / SQRT2
        return np.maximum.reduce((flank, tip, root, chamfer, _slab(v[:, 1], y0, y1)))

    return field


def _flared_channel_field(xc, x_root, engagement, z_center, height, clearance, front, end, flare):
    """Channels for the bay centred at xc = the rails offset by the clearance,
    plus a 45-degree entry flare at the mouth."""

    def field(v):
        ax = np.abs(v[:, 0] - xc)
        u = ax - x_root
        grow = clearance + np.clip(front + flare - v[:, 1], 0.0, flare)
        flank = (np.abs(v[:, 2] - z_center) + u - height / 2 - grow * SQRT2) / SQRT2
        tip = u - engagement - grow
        root = (x_root - 1.0) - ax
        return np.maximum.reduce((flank, tip, root, _slab(v[:, 1], front - 1.0, end)))

    return field


def _dovetail_field(xc, key_x, half_front, widen, y0, depth, z0, z1, y_open=None):
    """Prisms with a trapezoid XY section widening toward +Y at x = xc +- key_x."""
    slope = widen / depth
    norm = math.sqrt(1 + slope * slope)
    y_lo = y0 if y_open is None else y_open

    def field(v):
        dx = np.abs(np.abs(v[:, 0] - xc) - key_x)
        side = (dx - half_front - slope * (v[:, 1] - y0)) / norm
        return np.maximum.reduce(
            (side, _slab(v[:, 1], y_lo, y0 + depth), _slab(v[:, 2], z0, z1))
        )

    return field


def _stack_rail_field(xr, base, height, z_top, y_front, y_back):
    """Dovetail rail on the cabinet top: base wide at the surface, flanks
    flaring out at 45 degrees, front end slanted to match the groove end."""

    def field(v):
        t = v[:, 2] - z_top  # height above the cabinet top
        flank = (np.abs(v[:, 0] - xr) - base / 2 - t) / SQRT2
        front = (y_front + t - v[:, 1]) / SQRT2
        return np.maximum.reduce((flank, front, t - height, -0.05 - t, v[:, 1] - y_back))

    return field


def _stack_groove_field(xr, base, clearance, depth, y_front, y_back):
    """Matching dovetail groove in the cabinet floor, open at the back. Its
    closed front end rises at 45 degrees (no bridge when printed on the back)."""

    def field(v):
        t = v[:, 2]  # depth into the floor from the underside
        # Flanks and front slope run on below the underside (outside the part)
        # so no kink of the field lies on the cabinet's bottom face.
        flank = (np.abs(v[:, 0] - xr) - base / 2 - clearance - t) / SQRT2
        # The slope stops 0.3 mm short of the groove roof so three faces never
        # meet in one lattice point (that corner meshed as a sliver); the 0.3 mm
        # step left there bridges trivially.
        front = (y_front + np.minimum(t, depth - 0.3) - v[:, 1]) / SQRT2
        return np.maximum.reduce((flank, front, t - depth, -2.0 - t, v[:, 1] - y_back))

    return field


def _pull_tab_field(hw, hh, projection, top, y_face):
    """Pull tab on the front panel: flat top, 45-degree underside rising to a
    vertical tip, rounded ends in plan. Prints without supports with the
    drawer standing on its floor."""
    radius = min(2.0, projection / 2, hw / 4)

    def field(v):
        u = y_face - v[:, 1]  # distance out from the front face
        plan = _round2(v[:, 0], u - projection / 2, hw / 2, projection / 2, radius)
        plan = np.maximum(plan, -1.0 - u)  # reaches 1 mm into the panel
        underside = ((top - hh) + np.maximum(u, 0.0) - v[:, 2]) / SQRT2
        return np.maximum.reduce((plan, v[:, 2] - top, underside))

    return field


def _new_registry():
    return {"planes": [[], [], []], "circles": [], "rectangles": []}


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


def _shift_x(field, bounds, hints, dx):
    """Move a part built around local x=0 to its bay (field and hints)."""
    if not dx:
        return field, bounds, hints
    moved = dict(hints)
    moved["planes"] = [[v + dx for v in hints["planes"][0]], hints["planes"][1], hints["planes"][2]]
    moved["sample_x"] = [v + dx for v in hints["sample_x"]]
    moved["rectangles"] = [
        (r[0], r[1], r[2], (r[3] if len(r) > 3 else 0.0) + dx, r[4] if len(r) > 4 else 0.0)
        for r in hints["rectangles"]
    ]
    moved["circles"] = [
        (a, b, ca + dx if a == 0 else ca, cb + dx if b == 0 else cb, r)
        for a, b, ca, cb, r in hints["circles"]
    ]
    offset = np.array([dx, 0.0, 0.0])

    def shifted(v):
        return field(v - offset)

    return shifted, (bounds[0] + dx, bounds[1] + dx, *bounds[2:]), moved


def cabinet_field(p: dict[str, Any]):
    L = drawer_layout(p)
    cab = L["cabinet"]
    c, e, rh = L["clearance"], L["engagement"], L["rail_height"]
    W, D, H = cab["width"], cab["depth"], cab["height"]
    flare = cab["flare"]
    registry = _new_registry()
    token = _GEOMETRY_HINTS.set(registry)
    try:
        # Rounded back corners, square front so the front panels overlay it.
        outer = _union(
            _rect(W, D, 0.0, H, cab["radius"]),
            _box(-W / 2, W / 2, -D / 2, 0.0, 0.0, H),
        )
        cuts = []
        sx, sy, sz = [], [], []
        levels = [0.0, cab["floor"], H]
        kc = key_clearance(p)
        for item in L["drawers"]:
            bay, rail, dr, st = item["bay"], item["rail"], item["drawer"], item["stop"]
            xc = item["x_center"]
            cuts.append(_box(bay["x0"], bay["x1"], cab["front_y"] - 1.0, cab["back_y"],
                             bay["floor"], bay["ceiling"]))
            x_root = dr["half_width"]
            cuts.append(_flared_channel_field(
                xc, x_root, e, rail["z_center"], rh, c, cab["front_y"], rail["channel_end"], flare
            ))
            _planes(1, rail["channel_end"], cab["front_y"] + flare)
            for s in (-1, 1):
                _planes(0, xc + s * (x_root + e + c), xc + s * (x_root + e + c + flare))
            g = c * SQRT2
            _planes(2, *[rail["z_center"] + s * (rh / 2 + g - c - k) for s in (-1, 1) for k in (0.0, e)])
            for s in (-1, 1):
                sx += _dense(xc + s * (x_root - 0.2), xc + s * (x_root + e + c + flare + 0.2))
            sy += _dense(cab["front_y"], cab["front_y"] + flare + 0.2)
            zh = rh / 2 + g + flare * SQRT2
            sz += _dense(rail["z_center"] - zh - 0.2, rail["z_center"] + zh + 0.2)
            levels += [bay["floor"], bay["ceiling"]]
            if L["retained"]:
                ledge = bay["ceiling"] + KEY_LEDGE
                cuts.append(_dovetail_field(
                    xc, st["key_x"], KEY_FRONT_WIDTH / 2 + kc, KEY_DOVETAIL,
                    cab["front_y"], KEY_DEPTH + kc, ledge, bay["ceiling"] + bay["frame_top"] + 1.0,
                    y_open=cab["front_y"] - 1.0,
                ))
                for s in (-1, 1):
                    kx = xc + s * st["key_x"]
                    cuts.append(_box(kx - KEY_FRONT_WIDTH / 2 - kc, kx + KEY_FRONT_WIDTH / 2 + kc,
                                     cab["front_y"] - 1.0, st["key_rear"] + kc, bay["ceiling"] - 1.0,
                                     ledge + 0.05))
                    sx += _dense(kx - KEY_FRONT_WIDTH / 2 - KEY_DOVETAIL - 0.4,
                                 kx + KEY_FRONT_WIDTH / 2 + KEY_DOVETAIL + 0.4)
                sy += _dense(cab["front_y"], cab["front_y"] + KEY_DEPTH + kc + 0.2)
                levels += [ledge]
        stack = L["stack"]
        z_max = H
        if stack:
            base, sh, sc, gd = stack["base"], stack["height"], stack["clearance"], stack["groove_depth"]
            rails = []
            for xr in stack["rails_x"]:
                rails.append(_stack_rail_field(xr, base, sh, H, stack["rail_front"], D / 2))
                cuts.append(_stack_groove_field(xr, base, sc, gd, stack["groove_front"], D / 2 + 1.0))
                for s in (-1, 1):
                    _planes(0, xr + s * (base / 2 + sh),
                            xr + s * (base / 2 + sc + gd))
                    sx += _dense(xr + s * (base / 2 - 0.2), xr + s * (base / 2 + sc + gd + 0.2), 0.6)
            _planes(1, stack["rail_front"], stack["rail_front"] + sh,
                    stack["groove_front"], stack["groove_front"] + gd)
            sy += _dense(stack["groove_front"] - 0.2, stack["rail_front"] + gd + 0.2, 0.6)
            sz += _dense(-0.1, gd + 0.2, 0.6) + _dense(H - 0.1, H + sh + 0.2, 0.6)
            levels += [gd, H + sh]
            outer = _union(outer, *rails)
            z_max = H + sh
        field = _difference(outer, *cuts)
        bounds = (-W / 2 - 1.5, W / 2 + 1.5, -D / 2 - 1.5, D / 2 + 1.5, -1.5, z_max + 1.5)
        return field, bounds, _hints(p, registry, levels, sx, sy, sz)
    finally:
        _GEOMETRY_HINTS.reset(token)


def drawer_body_field(p: dict[str, Any], index: int = 1):
    L = drawer_layout(p)
    item = L["drawers"][index - 1]
    dr, rail, panel, hd, st = item["drawer"], item["rail"], item["panel"], item["handle"], item["stop"]
    e, rh = L["engagement"], L["rail_height"]
    bh, wt, br = dr["half_width"], dr["wall"], dr["radius"]
    z0, z1 = dr["z_bottom"], dr["z_rim"]
    yf, yb, yr = dr["y_panel_front"], dr["y_panel_back"], dr["y_rear"]
    registry = _new_registry()
    token = _GEOMETRY_HINTS.set(registry)
    try:
        length = yr - yf
        cy = (yr + yf) / 2
        body = _union(
            _rect(2 * bh, length, z0, z1, max(br, 0.01), 0.0, cy),
            _box(-bh, bh, yf, cy, z0, z1),
        )
        inner_len = (yr - wt) - yb
        interior = _rect(2 * (bh - wt), inner_len, z0 + dr["floor"], z1 + 1.0,
                         max(0.3, br - wt), 0.0, (yr - wt + yb) / 2)
        pc = (panel["right"] - panel["left"]) / 2
        panel_solid = _rect(panel["left"] + panel["right"], panel["thickness"], panel["z0"],
                            panel["z1"], panel["radius"], pc, (yf + yb) / 2)
        rails = _rail_profile_field(bh, e, rail["z_center"], rh, rail["front"],
                                    rail["rear"], rail["rear"])
        _planes(1, rail["front"], rail["rear"], rail["rear"] - 0.7 * e)
        _planes(0, bh, -bh, bh + e, -bh - e)
        zc = rail["z_center"]
        _planes(2, zc - rh / 2, zc + rh / 2, zc - rh / 2 + e, zc + rh / 2 - e)
        solids = [body, panel_solid, rails]
        sx = _dense(bh - 0.3, bh + e + 0.2) + _dense(bh, bh + e, 0.25)
        sy = _dense(rail["rear"] - e - 0.2, rail["rear"] + 0.1, 0.25)
        sz = _dense(zc - rh / 2 - 0.2, zc + rh / 2 + 0.2)
        levels = [z0, z0 + dr["floor"], z1, panel["z0"], panel["z1"]]
        # Compartment dividers, slightly below the rim (added after the
        # interior is hollowed out).
        divider_top = z1 - 0.5
        dividers = []
        for x in dr["dividers_x"]:
            dividers.append(_box(x - wt / 2, x + wt / 2, yb - 0.01, yr - wt + 0.01, z0 + 0.1, divider_top))
        for y in dr["dividers_y"]:
            dividers.append(_box(-bh + wt - 0.01, bh - wt + 0.01, y - wt / 2, y + wt / 2, z0 + 0.1, divider_top))
        if dr["dividers_x"] or dr["dividers_y"]:
            levels.append(divider_top)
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
        reach = 0.0
        if hd["type"] == "pull" and hd["projection"] > 0:
            hw, hh, proj, htop = hd["width"], hd["height"], hd["projection"], hd["top"]
            solids.append(_pull_tab_field(hw, hh, proj, htop, yf))
            reach = proj
            radius = min(2.0, proj / 2, hw / 4)
            _planes(0, -hw / 2, hw / 2)
            _planes(1, yf - proj)
            for xc in (-hw / 2 + radius, hw / 2 - radius):
                sx += _dense(xc - radius, xc + radius, 0.6)
            sy += _dense(yf - proj - 0.2, yf + 0.1, 0.6)
            sz += _dense(htop - hh - 0.2, htop - hh + proj + 0.2, 0.6)
            levels += [htop - hh, htop - hh + proj, htop]
        elif hd["type"] == "recessed":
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
            # Coarse arc sampling: a 0.6 mm chord on these radii deviates by
            # well under the mesher tolerance, at a fraction of the triangles.
            for xc in (-hw / 2 + radius, hw / 2 - radius):
                sx += _dense(xc - radius, xc + radius, 0.6)
            _planes(1, yf + depth)
            _planes(0, -hw / 2, hw / 2)
            sy += _dense(yf - 0.1, yf + depth + 0.2)
            sz += _dense(zlo - 0.2, htop + 0.2, 0.6)
            levels += [zlo, htop]
        elif hd["type"] == "notch":
            hw, hh = hd["width"], hd["height"]
            radius = min(hw / 2, hh)
            ptop = panel["z1"]

            def notch(v, hw=hw, hh=hh, radius=radius, top=ptop):
                u = _round2(v[:, 0], v[:, 2] - top, hw / 2, hh, radius)
                return np.maximum(u, _slab(v[:, 1], yf - 1.0, yb + 0.5))

            cuts.append(notch)
            for xc in (-hw / 2 + radius, hw / 2 - radius):
                sx += _dense(xc - radius, xc + radius, 0.6)
            sz += _dense(ptop - hh - 0.2, ptop, 0.6)
            levels += [ptop - hh]
        field = _difference(_union(*solids), *cuts)
        if dividers:
            field = _union(field, *dividers)
        bounds = (-panel["left"] - 1.5, panel["right"] + 1.5, yf - reach - 1.5, yr + 1.5, z0 - 1.5,
                  max(panel["z1"], st["lug_top"]) + 1.5)
        sx += [-v for v in sx]
        hints = _hints(p, registry, levels, sx, sy, sz)
        return _shift_x(field, bounds, hints, item["x_center"])
    finally:
        _GEOMETRY_HINTS.reset(token)


def stop_keys_field(p: dict[str, Any], index: int = 1):
    L = drawer_layout(p)
    cab = L["cabinet"]
    item = L["drawers"][index - 1]
    st, bay = item["stop"], item["bay"]
    registry = _new_registry()
    token = _GEOMETRY_HINTS.set(registry)
    try:
        top = bay["ceiling"] + bay["frame_top"]
        ledge = bay["ceiling"] + KEY_LEDGE
        block = _dovetail_field(0.0, st["key_x"], KEY_FRONT_WIDTH / 2, KEY_DOVETAIL,
                                cab["front_y"], KEY_DEPTH, ledge, top)
        tongues = [
            _box(s * st["key_x"] - KEY_FRONT_WIDTH / 2, s * st["key_x"] + KEY_FRONT_WIDTH / 2,
                 cab["front_y"], st["key_rear"], st["key_bottom"], ledge + 0.01)
            for s in (-1, 1)
        ]
        sx = []
        for sign in (-1, 1):
            kx = sign * st["key_x"]
            sx += _dense(kx - KEY_FRONT_WIDTH / 2 - KEY_DOVETAIL - 0.2,
                         kx + KEY_FRONT_WIDTH / 2 + KEY_DOVETAIL + 0.2)
        sy = _dense(cab["front_y"] - 0.1, st["key_rear"] + 0.1)
        levels = [st["key_bottom"], ledge, top]
        field = _union(block, *tongues)
        kx = st["key_x"] + KEY_FRONT_WIDTH / 2 + KEY_DOVETAIL + 1.5
        bounds = (-kx, kx, cab["front_y"] - 1.5, st["key_rear"] + 1.5,
                  st["key_bottom"] - 1.5, top + 1.5)
        hints = _hints(p, registry, levels, sx, sy, [])
        return _shift_x(field, bounds, hints, item["x_center"])
    finally:
        _GEOMETRY_HINTS.reset(token)


def part_field(p: dict[str, Any], part: str):
    if part == "drawer_cabinet":
        return cabinet_field(p)
    parsed = parse_part(part)
    if parsed is not None:
        index, kind = parsed
        L = drawer_layout(p)
        if 1 <= index <= len(L["drawers"]):
            if kind == "body":
                return drawer_body_field(p, index)
            if kind == "stop" and L["retained"]:
                return stop_keys_field(p, index)
    raise ValueError(f"Unknown part: {part}")


# Single-drawer API used by tests and callers.
PART_FIELDS = {
    "drawer_cabinet": cabinet_field,
    "drawer_01_body": drawer_body_field,
    "drawer_01_stop": stop_keys_field,
}


def _float32_degenerate(v: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Triangles with zero area once stored as float32 (what the exporters check)."""
    p32 = v.astype(np.float32)
    tri = p32[t].astype(np.float64)
    a64 = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    t32 = p32[t]
    a32 = np.linalg.norm(np.cross(t32[:, 1] - t32[:, 0], t32[:, 2] - t32[:, 0]), axis=1)
    return np.flatnonzero((a64 <= 0) | (a32 <= 0) | ~np.isfinite(a64))


def _repair_float32_slivers(v: np.ndarray, t: np.ndarray):
    """Collapse the shortest edge of every triangle that degenerates in float32.

    Where many features share the global lattice, a sloped face can cross a
    lattice node almost exactly and leave a needle triangle with an edge of
    ~1e-6 mm. Which needles vanish in float32 depends on the pose, so this
    runs on the coordinates that are actually exported. An edge is collapsed
    only when its two vertices share exactly the two opposite neighbours (the
    link condition), so the surface stays a closed, oriented 2-manifold.
    Returns (vertices, triangles, changed)."""
    v = np.asarray(v, dtype=np.float64)
    t = np.asarray(t, dtype=np.int64).copy()
    changed_any = False
    for _ in range(6):
        bad = _float32_degenerate(v, t)
        if not len(bad):
            break
        order = np.argsort(t.ravel(), kind="stable")
        starts = np.searchsorted(t.ravel()[order], np.arange(len(v) + 1))
        incident: dict[int, set[int]] = {}

        def faces(vertex: int) -> set[int]:
            if vertex not in incident:
                incident[vertex] = set((order[starts[vertex]:starts[vertex + 1]] // 3).tolist())
            return incident[vertex]

        alive = np.ones(len(t), dtype=bool)
        changed = False
        for k in bad.tolist():
            if not alive[k]:
                continue
            tri = t[k]
            pairs = sorted(
                ((tri[i], tri[(i + 1) % 3]) for i in range(3)),
                key=lambda e: float(np.linalg.norm(v[e[0]] - v[e[1]])),
            )
            for a, b in pairs:
                a, b = int(a), int(b)
                fa, fb = faces(a), faces(b)
                shared = fa & fb
                if a == b or len(shared) != 2:
                    continue
                ring_a = {int(x) for f_ in fa for x in t[f_]} - {a, b}
                ring_b = {int(x) for f_ in fb for x in t[f_]} - {a, b}
                opposite = {int(x) for f_ in shared for x in t[f_]} - {a, b}
                if len(opposite) != 2 or ring_a & ring_b != opposite:
                    continue
                for f_ in shared:
                    alive[f_] = False
                for f_ in fb - shared:
                    t[f_][t[f_] == b] = a
                incident[a] = (fa | fb) - shared
                incident[b] = set()
                for o in opposite:
                    faces(o).difference_update(shared)
                changed = True
                break
        if not changed:
            break
        changed_any = True
        t = t[alive]
        used, t = np.unique(t, return_inverse=True)
        t = t.reshape(-1, 3)
        v = v[used]
    return v, t, changed_any


def _repair_mesh(mesh: MeshData) -> MeshData:
    v, t, changed = _repair_float32_slivers(mesh.vertices, mesh.triangles)
    if not changed:
        return mesh
    t = t.astype(np.asarray(mesh.triangles).dtype)
    tri = v[t]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    norm = np.linalg.norm(normal, axis=1)
    normals = (normal / np.maximum(norm, 1e-300)[:, None]).astype(np.float32)
    volume = float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6000)
    low, high = v.min(axis=0), v.max(axis=0)
    return MeshData(
        v.astype(np.asarray(mesh.vertices).dtype), t, normals,
        {"min": low.tolist(), "max": high.tolist(), "size": (high - low).tolist()},
        volume, mesh.part, mesh.interface_error_mm,
    )


def generate_drawer_part(p: dict[str, Any], part: str) -> MeshData:
    """Canonical (assembled, drawers closed) mesh of one drawer-system part."""
    field, bounds, hints = part_field(p, part)
    return _repair_mesh(mesh_field(field, bounds, hints, part))


def orient_drawer_part(vertices: np.ndarray, triangles: np.ndarray, part: str):
    """Print pose: cabinet on its back (no bridges or overhangs at all),
    drawers on their floor, stop keys upside down (wide dovetail on the bed)
    and side by side."""
    v = vertices.copy()
    t = triangles
    if part == "drawer_cabinet":
        # Proper rotation about X by -90 degrees: +Y (back) faces the bed.
        v = np.column_stack((v[:, 0], v[:, 2], -v[:, 1]))
    elif part.endswith("_stop"):
        v[:, 0] -= (v[:, 0].min() + v[:, 0].max()) / 2  # centre the pair
        # Half turn about Y (proper rotation), then the two keys side by side.
        v[:, [0, 2]] *= -1
        span = float(np.abs(v[:, 0]).max())
        shift = max(0.0, span - (KEY_FRONT_WIDTH + 2 * KEY_DOVETAIL) - 3.0)
        v[:, 0] -= np.sign(v[:, 0]) * shift
    elif part.endswith("_body"):
        v[:, 0] -= (v[:, 0].min() + v[:, 0].max()) / 2
    # Final placement on the bed (the caller's own shift is then a no-op), so
    # the float32 sliver repair sees exactly the coordinates that are exported.
    v[:, 2] -= v[:, 2].min()
    v, t, _ = _repair_float32_slivers(v, t)
    return v, t.astype(np.asarray(triangles).dtype)
