"""Gears, racks and belt pulleys.

Gears are involute gears by the usual rules (addendum 1 module, dedendum 1.25).  The
flank below the involute is the curve that a rack-shaped cutter with rounded corners
leaves, including the undercut of small tooth counts, so any two gears of the same
module and pressure angle run together at the calculated shaft distance.

Helical teeth keep module and pressure angle in the plane of rotation: the size and
the shaft distance do not depend on the helix angle.

Coordinates: axis on z, teeth from z = 0 to the width, hub above.  A tooth (gear) or a
groove (belt pulley) is centred on +x at z = 0.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_mesh, fp_msg, fp_pose, fp_transform
from .parts_solid import FpSolid, fp_circle_segments

GEAR_FAMILY = "Gears and pulleys"
_CORNER = 0.02        # largest distance between a tooth curve and its facets, mm
_BEARINGS = {         # inside, outside diameter and width
    "623": (3, 10, 4), "624": (4, 13, 5), "625": (5, 16, 5), "688": (8, 16, 5),
    "608": (8, 22, 7), "6000": (10, 26, 8),
}
_SCREWS = {"M3": (3.4, 5.8, 2.9), "M4": (4.4, 7.3, 3.7)}  # hole, nut slot width, nut slot thickness


# Tooth shape ----------------------------------------------------------------------
def gear_involute(angle: float) -> float:
    return math.tan(angle) - angle


def _thin_out(points, tolerance):
    """Fewest points of a curve that stay within the tolerance (Douglas-Peucker)."""
    if len(points) < 3:
        return points
    (ax, ay), (bx, by) = points[0], points[-1]
    size = math.hypot(bx - ax, by - ay) or 1e-9
    off = [abs((bx - ax) * (y - ay) - (by - ay) * (x - ax)) / size for x, y in points]
    k = max(range(len(points)), key=off.__getitem__)
    if off[k] <= tolerance:
        return [points[0], points[-1]]
    return _thin_out(points[: k + 1], tolerance)[:-1] + _thin_out(points[k:], tolerance)


def gear_sizes(teeth: int, module: float, pressure: float, shift: float = 0.0, play: float = 0.0) -> dict[str, Any]:
    """Radii and half tooth angles.  play: gap between the flanks of two such gears."""
    a = math.radians(pressure)
    g: dict[str, Any] = {"teeth": teeth, "module": module, "alpha": a, "shift": shift}
    g["r"] = module * teeth / 2
    g["base"] = g["r"] * math.cos(a)
    g["tip"] = g["r"] + module * (1 + shift)
    g["root"] = g["r"] - module * (1.25 - shift)
    thick = module * (math.pi / 2 + 2 * shift * math.tan(a)) - play / 2  # on the pitch circle
    g["half"] = thick / (2 * g["r"])
    g["tip_width"] = 2 * g["tip"] * _flank(g, g["tip"])
    # Cutter: straight flanks and corners of radius rho; the lengths are measured
    # from the pitch line and from the middle of the cutter's tooth.
    gap, depth = math.pi * module - thick, module * (1.25 - shift)
    land = gap / 2 - depth * math.tan(a)
    rho = max(0.0, min(0.3 * module, 0.9 * land * math.cos(a) / (1 - math.sin(a))))
    g["cutter"] = (depth - rho, gap / 2 - (depth - rho) * math.tan(a) - rho / math.cos(a), rho)
    return g


def _flank(g, r: float) -> float:
    """Half the tooth's angle at radius r on the involute (r at or above the base circle)."""
    return g["half"] + gear_involute(g["alpha"]) - gear_involute(math.acos(min(1.0, g["base"] / r)))


def gear_half_tooth(g: dict[str, Any]) -> list[tuple[float, float]]:
    """(radius, half angle) from the root to the tip."""
    n, r0 = g["teeth"], g["r"]
    yc, e, rho = g["cutter"]
    fillet_r, fillet_a = [], []
    for k in range(4000):
        x = 2.5 * g["module"] * (k / 1000) ** 1.5
        far = math.hypot(x, yc)
        reach = 1 + rho / far if far > 1e-9 else 1.0
        px, py = x * reach, r0 - (yc * reach if far > 1e-9 else rho)
        r = math.hypot(px, py)
        if fillet_r and r <= fillet_r[-1]:
            continue
        fillet_r.append(r)
        fillet_a.append(math.pi / n - (math.atan2(px, py) - (x - e) / r0))
        if r > g["tip"]:
            break
    out = []
    steps = 90
    for k in range(steps + 1):
        r = g["root"] + (g["tip"] - g["root"]) * (k / steps) ** 1.4
        half = float(np.interp(r, fillet_r, fillet_a))
        if r >= g["base"]:
            half = min(half, _flank(g, r))
        out.append((r, half))
    return out


def _gear_side(g) -> list[tuple[float, float]]:
    """Upper flank of the tooth on +x, from the root circle to the tip."""
    return _thin_out([(r * math.cos(a), r * math.sin(a)) for r, a in gear_half_tooth(g)], _CORNER / 2)


def _turned(polygon, angle: float):
    c, s = math.cos(angle), math.sin(angle)
    return [(x * c - y * s, x * s + y * c) for x, y in polygon]


def _convex_polygons(outline):
    return [[p[:2] for p in piece.faces[1]] for piece in FpSolid.prism("z", outline, 0, 1)]


def _layers(width: float, style: str, helix: float, r: float, tip: float) -> list[tuple[float, float, float, float]]:
    """(z0, z1, turn at z0, turn at z1) of the tooth layers."""
    if style == "straight" or abs(helix) < 1e-9:
        return [(0.0, width, 0.0, 0.0)]
    total = width * math.tan(math.radians(helix)) / r
    spans = [(0.0, width, 0.0, total)] if style == "helical" else [
        (0.0, width / 2, 0.0, total / 2), (width / 2, width, total / 2, 0.0)]
    most = 2.6 * math.sqrt(2 * _CORNER / tip)
    out = []
    for z0, z1, a0, a1 in spans:
        n = max(1, math.ceil(abs(a1 - a0) / most))
        out += [(z0 + (z1 - z0) * k / n, z0 + (z1 - z0) * (k + 1) / n,
                 a0 + (a1 - a0) * k / n, a0 + (a1 - a0) * (k + 1) / n) for k in range(n)]
    return out


def _add_gear(s: FpSolid, g, width: float, z: float = 0.0):
    """Gear with straight teeth."""
    n = g["teeth"]
    segments = n * max(1, math.ceil(fp_circle_segments(g["root"]) / n))
    # Around the root circle, so that no gap opens between a facet and the teeth.
    body = g["root"] / math.cos(math.pi / segments) + 0.004
    s.add(s.cylinder("z", (0, 0), body, z, z + width, segments))
    side = _gear_side(g)
    sink = 1 - min(0.6 * g["module"], 0.4 * g["root"]) / g["root"]
    side = [(side[0][0] * sink, side[0][1] * sink)] + side
    polygons = _convex_polygons([(x, -y) for x, y in side] + side[::-1])
    for k in range(n):
        for q in polygons:
            s.add(s.prism("z", _turned(q, 2 * math.pi * k / n), z, z + width))


def _core_radius(g) -> float:
    """Slanted teeth form a ring around a plain core of this radius."""
    return min(g["root"] - 0.5, g["root"] * math.cos(gear_half_tooth(g)[0][1]) - 0.15)


def _slanted_ring(core, g, width: float, style: str, helix: float):
    """Replace the outer wall of the core by a ring of slanted teeth."""
    v = np.asarray(core.vertices, dtype=float)
    t = np.asarray(core.triangles)
    core_r = _core_radius(g)  # the middle of a facet lies a little further in
    wall = np.hypot(v[:, 0], v[:, 1]) > core_r * math.cos(math.pi / fp_circle_segments(core_r)) - 0.01
    level = np.ptp(v[t][:, :, 2], axis=1) < 1e-4
    t = t[~(wall[t].all(axis=1) & ~level)]
    edges = {(int(a), int(b)) for q in t for a, b in zip(q, np.roll(q, -1))}
    rim = sorted({a for a, b in edges if (b, a) not in edges})
    inner = [[k for k in rim if (v[k, 2] > width / 2) == top] for top in (False, True)]

    n, side = g["teeth"], _gear_side(g)
    m = len(side)
    low = math.atan2(side[0][1], side[0][0])
    lands = max(1, math.ceil((2 * math.pi / n - 2 * low) / (2 * math.pi / fp_circle_segments(g["root"]))))
    tooth = [(x, -y) for x, y in side] + side[::-1]
    tooth += [(g["root"] * math.cos(a), g["root"] * math.sin(a))
              for a in np.linspace(low, 2 * math.pi / n - low, lands + 1)[1:-1]]
    size = len(tooth)
    loop = np.array([q for k in range(n) for q in _turned(tooth, 2 * math.pi * k / n)])
    layers = _layers(width, style, helix, g["r"], g["tip"])
    heights = [(layers[0][0], layers[0][2])] + [(z1, a1) for _, z1, _, a1 in layers]
    rings = [np.column_stack((np.array(_turned(loop, a)), np.full(len(loop), z))) for z, a in heights]
    start, count = len(v), len(loop)
    out = [t]
    i = np.arange(count)
    j = (i + 1) % count
    for k in range(len(rings) - 1):
        a, b = start + k * count, start + (k + 1) * count
        out += [np.column_stack((a + i, a + j, b + j)), np.column_stack((a + i, b + j, b + i))]
    for top in (False, True):
        base = start + (len(rings) - 1) * count * top
        faces = []
        for k in range(n):
            at = base + k * size
            for q in range(m - 1):  # rungs between the two flanks
                a, b, c, d = at + q, at + q + 1, at + 2 * m - 2 - q, at + 2 * m - 1 - q
                faces += [(a, b, c), (a, c, d)]
        outer = [base + k * size + q for k in range(n) for q in [0, *range(2 * m - 1, size)]]
        points = np.concatenate((v, *rings))
        faces += _between_circles(points, inner[top], outer)
        out.append(np.array(faces)[:, :: 1 if top else -1])
    return fp_mesh(np.concatenate((v, *rings)), np.concatenate(out), "gear", _CORNER)


def _between_circles(points, inner, outer):
    """Triangles, seen from above, between two loops around the origin."""
    turn = [sorted((math.atan2(points[k][1], points[k][0]) % (2 * math.pi), k) for k in loop) for loop in (inner, outer)]
    a, b = turn
    i = j = 0
    out = []
    while i < len(a) or j < len(b):
        p, q = a[i % len(a)][1], b[j % len(b)][1]
        next_a = a[i + 1][0] if i + 1 < len(a) else a[0][0] + 2 * math.pi if i < len(a) else math.inf
        next_b = b[j + 1][0] if j + 1 < len(b) else b[0][0] + 2 * math.pi if j < len(b) else math.inf
        if next_a < next_b:
            out.append((p, q, a[(i + 1) % len(a)][1]))
            i += 1
        else:
            out.append((p, q, b[(j + 1) % len(b)][1]))
            j += 1
    return out


# Shaft hole, hub ------------------------------------------------------------------
def _bore(p, size: float | None = None) -> dict[str, Any]:
    """How far the shaft hole reaches: all around, and towards +x where the screw sits."""
    kind, c = p["shaft"], p["shaft_fit"]
    d = (p["shaft_d"] if size is None else size) + c
    b = {"kind": kind, "d": d, "reach": d / 2, "screw": d / 2}
    if kind == "none":
        b.update(d=0.0, reach=0.0, screw=0.0)
    elif kind == "d":
        b["flat"] = b["screw"] = min(p["flat"], p["shaft_d"]) / p["shaft_d"] * (d - c) - (d - c) / 2 + c / 2
    elif kind == "flats":
        b["flat"] = b["screw"] = (min(p["flat"], p["shaft_d"]) / p["shaft_d"] * (d - c) + c) / 2
    elif kind == "hex":
        b["reach"] = d / 2 / math.cos(math.pi / 6)
    elif kind == "square":
        b["reach"] = d / 2 * math.sqrt(2)
    elif kind == "key":
        b["reach"] = b["screw"] = d / 2 + p["key_depth"] + c / 2
    elif kind == "bearing":
        inner, outer, width = _BEARINGS[p["bearing"]]
        b.update(d=(inner + outer) / 2 + 0.5, reach=(outer + c) / 2, screw=(outer + c) / 2, pocket=(outer + c) / 2,
                 depth=width + 0.1)
    return b


def _cut_bore(s: FpSolid, p, b, height: float, pocket_below: bool = False):
    lo, hi, d = -1.0, height + 1.0, b["d"]
    kind = b["kind"]
    if kind == "none":
        return
    if kind in ("d", "flats"):
        r, n = d / 2, fp_circle_segments(d / 2)
        ring = [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)]
        flat = b["flat"]
        if flat < r - 0.02:
            y = math.sqrt(max(0.0, r * r - flat * flat))
            low = -flat if kind == "flats" else -math.inf
            ring = [q for q in ring if low + 0.02 < q[0] < flat - 0.02] + [(flat, y), (flat, -y)]
            if kind == "flats":
                ring += [(-flat, y), (-flat, -y)]
            ring.sort(key=lambda q: math.atan2(q[1], q[0]))
        s.cut(s.prism("z", ring, lo, hi))
    elif kind in ("hex", "square"):
        n = 6 if kind == "hex" else 4
        r = d / 2 / math.cos(math.pi / n)
        s.cut(s.prism("z", [(r * math.cos((2 * k + 1) * math.pi / n), r * math.sin((2 * k + 1) * math.pi / n))
                            for k in range(n)], lo, hi))
    else:
        s.cut(s.cylinder("z", (0, 0), d / 2, lo, hi))
        if kind == "key":
            w = (p["key_width"] + p["shaft_fit"]) / 2
            s.cut(s.box(0, b["reach"], -w, w, lo, hi))
        if kind == "bearing":
            z = (-1.0, b["depth"]) if pocket_below else (height - b["depth"], hi)
            s.cut(s.cylinder("z", (0, 0), b["pocket"], *z))


def _hub_needs(p, b) -> tuple[float, float]:
    """Smallest hub diameter and height."""
    if p["set_screw"] == "none" or b["kind"] in ("none", "bearing"):
        return 2 * (b["reach"] + 1.5), 0.0
    _, wide, thick = _SCREWS[p["set_screw"]]
    corner = math.hypot(b["screw"] + 1.2 + thick, wide / 2)
    return 2 * max(b["reach"] + 1.5, corner + 1.2), wide / math.cos(math.pi / 6) + 1.0


def _up(value: float, step: float = 0.5) -> float:
    return math.ceil(value / step - 1e-9) * step


def _check_body(p, b, root: float, width: float, errors, warnings, thinnest: float):
    """Shaft hole, hub and holes; root: radius of the solid body."""
    hub = p["hub_d"] > 0
    height = width + (p["hub_h"] if hub else 0)
    if b["reach"] + thinnest > root:
        errors.append(fp_msg("The shaft hole is too large for this size. The body is only {n} mm wide.", n=f"{2 * root:.1f}"))
    if b["kind"] == "bearing" and height < b["depth"] + 1.2:
        errors.append(fp_msg("Width and hub together must be at least {n} mm for this bearing.", n=_up(b["depth"] + 1.2)))
    if b["kind"] in ("d", "flats") and not 0.5 * p["shaft_d"] < p["flat"] <= p["shaft_d"]:
        errors.append(fp_msg("The size across the flat must be between {a} and {b} mm.",
                             a=0.5 * p["shaft_d"] + 0.1, b=p["shaft_d"]))
    if b["kind"] == "key" and p["key_width"] > 0.7 * p["shaft_d"]:
        errors.append("The key is too wide for this shaft.")
    if hub:
        need_d, need_h = _hub_needs(p, b)
        if p["hub_d"] < need_d - 1e-9:
            errors.append(fp_msg("The hub must be at least {n} mm wide.", n=_up(need_d)))
        if p["hub_h"] < need_h - 1e-9:
            errors.append(fp_msg("The hub must be at least {n} mm high for this screw.", n=_up(need_h)))
    elif p["set_screw"] != "none" and b["kind"] not in ("none", "bearing"):
        errors.append(fp_msg("The set screw needs a hub of at least {n} mm.", n=_up(_hub_needs(p, b)[0])))
    if p["holes"] and not errors and not _hole_ring(p, b, root):
        warnings.append("There is no room for holes that save material.")


def _hole_ring(p, b, root: float):
    """(count, radius of the ring, radius of a hole), or None without room."""
    inner = max(b["reach"] + 3, p["hub_d"] / 2 + 1)
    outer = root - max(2.5, 0.08 * root)
    if outer - inner < 4:
        return None
    ring, r = (outer + inner) / 2, (outer - inner) / 2
    count = int(math.pi / math.asin(min(1.0, (r + max(1.5, 0.12 * r)) / ring)))
    if count < 4:  # few big holes would leave thin spokes: make them smaller
        count = 4
        r = min(r, ring * math.sin(math.pi / 4) / 1.12)
    return min(count, 12), ring, r


def _finish(s: FpSolid, p, b, root: float, outer: float, width: float, part: str):
    """Hub, shaft hole, screw and holes; returned as printed: on its larger side."""
    hub = p["hub_d"] > 0
    height = width + (p["hub_h"] if hub else 0)
    below = hub and p["hub_d"] / 2 > outer
    if hub:
        s.add(s.cylinder("z", (0, 0), p["hub_d"] / 2, 0 if p["hub_d"] / 2 < 0.9 * root else width, height))
    if p["holes"]:
        ring = _hole_ring(p, b, root)
        if ring:
            count, at, r = ring
            for k in range(count):
                a = 2 * math.pi * (k + 0.5) / count
                s.cut(s.cylinder("z", (at * math.cos(a), at * math.sin(a)), r, -1, width + 1))
    _cut_bore(s, p, b, height, below)
    if hub and p["set_screw"] != "none" and b["kind"] not in ("none", "bearing"):
        hole, wide, thick = _SCREWS[p["set_screw"]]
        z, x = width + p["hub_h"] / 2, b["screw"] + 1.2
        s.cut(s.cylinder("x", (0, z), hole / 2, 0, p["hub_d"] / 2 + 1))
        s.cut(s.box(x, x + thick, -wide / 2, wide / 2, z - wide / 2 / math.cos(math.pi / 6), height + 1))
    mesh = s.mesh(part)
    if below:
        return fp_transform(mesh, fp_pose(rx=180, move=(0, 0, height))), np.array(fp_pose(rx=180, move=(0, 0, height)))
    return mesh, np.eye(4)


# Gear and gear pair ---------------------------------------------------------------
def gear_pair(p) -> dict[str, Any]:
    """Module, both gears and the distance between their shafts."""
    n, m2, x, a = p["teeth"], p["mate_teeth"], p["shift"], math.radians(float(p["pressure"]))
    # Pressure angle at which two gears of this shift touch without play.
    target = gear_involute(a) + 2 * x / (n + m2) * math.tan(a)
    lo, hi = 0.0, 1.2
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if gear_involute(mid) < target else (lo, mid)
    stretch = math.cos(a) / math.cos(lo)
    if p["size_by"] == "outside":
        module = p["outside"] / (n + 2 + 2 * x)
    elif p["size_by"] == "distance":
        module = 2 * p["distance"] / (n + m2) / stretch
    else:
        module = p["module"]
    first = gear_sizes(n, module, float(p["pressure"]), x, p["play"])
    second = gear_sizes(m2, module, float(p["pressure"]), 0.0, p["play"])
    return {"module": module, "first": first, "second": second, "distance": module * (n + m2) / 2 * stretch}


def _check_teeth(g, errors, warnings):
    if g["module"] < 0.4 or g["module"] > 12:
        errors.append(fp_msg("These sizes give module {n}. It must be between 0.4 and 12.", n=f"{g['module']:.2f}"))
    elif g["tip_width"] < 0.12 * g["module"]:
        errors.append("The teeth end in a point. Reduce the profile shift.")
    elif g["module"] < 0.8:
        warnings.append("Teeth this fine need a 0.2 mm nozzle.")
    if g["tip"] > 125:
        warnings.append("The gear is larger than 250 mm. Check that it fits your print bed.")


def _once(messages):
    out = []
    for m in messages:
        if m not in out:
            out.append(m)
    return out


def _gear_check(p):
    errors, warnings, facts = [], [], []
    mate = p["mate"] != "none"
    if p["size_by"] == "distance" and not mate:
        errors.append("Choose a second gear to size it by the distance between the shafts.")
    q = gear_pair(p)
    g = q["first"]
    _check_teeth(g, errors, warnings)
    if not errors:
        slanted = p["style"] != "straight"

        def solid(gear):
            return _core_radius(gear) + 0.5 if slanted else gear["root"]

        _check_body(p, _bore(p), solid(g), p["width"], errors, warnings, 1.2)
        if slanted and not errors and p["hub_d"] / 2 > _core_radius(g) - 0.2:
            errors.append(fp_msg("With slanted teeth the hub can be at most {n} mm wide.",
                                 n=math.floor(4 * (_core_radius(g) - 0.2)) / 2))
        if p["mate"] == "print":
            _check_teeth(q["second"], errors, warnings)
            _check_body(_mate_params(p), _bore(p, p["mate_shaft_d"]), solid(q["second"]), p["width"], errors, warnings, 1.2)
    if g["teeth"] < 12 and g["shift"] < 0.2:
        warnings.append("Gears with fewer than 12 teeth run less smoothly.")
    if not errors:
        facts = [("Module", f"{q['module']:.3g} mm"), ("Outside diameter", f"{2 * g['tip']:.2f} mm"),
                 ("Pitch diameter", f"{2 * g['r']:.2f} mm")]
        if mate:
            facts += [("Distance between shafts", f"{q['distance']:.2f} mm"),
                      ("Gear ratio", f"1 : {p['mate_teeth'] / p['teeth']:.3g}"),
                      ("Outside diameter of the second gear", f"{2 * q['second']['tip']:.2f} mm")]
    return {"errors": errors, "warnings": _once(warnings), "facts": facts}


def _mate_params(p):
    """The second gear is a plain wheel: same teeth and kind of shaft hole, no hub."""
    return {**p, "hub_d": 0.0, "set_screw": "none", "shaft_d": p["mate_shaft_d"],
            "flat": p["flat"] / p["shaft_d"] * p["mate_shaft_d"]}


def _gear_build(p):
    q = gear_pair(p)
    items = []
    for key, name, r, hand in (("first", "Gear", p, 1), ("second", "Second gear", _mate_params(p), -1)):
        if key == "second" and p["mate"] == "none":
            continue
        if key == "second" and p["mate"] == "have":
            r = {**r, "shaft": "none"}  # only its teeth matter in the preview
        g, s = q[key], FpSolid()
        if p["style"] == "straight":
            _add_gear(s, g, p["width"])
            mesh, turned = _finish(s, r, _bore(r), g["root"], g["tip"], p["width"], "gear")
        else:
            core = _core_radius(g)
            s.add(s.cylinder("z", (0, 0), core, 0, p["width"]))
            mesh, turned = _finish(s, r, _bore(r), core + 0.5, g["tip"], p["width"], "gear")
            mesh = _slanted_ring(mesh, g, p["width"], p["style"], hand * p["helix"])
        pose, turn = np.linalg.inv(turned), 360.0
        if key == "second":
            n = p["mate_teeth"]
            # A gap has to face the tooth of the first gear.
            pose = fp_pose(rz=0 if n % 2 else 180 / n, move=(q["distance"], 0, 0)) @ pose
            turn = -360.0 * p["teeth"] / n
        centre = [q["distance"] if key == "second" else 0, 0, 0]
        motion = {"type": "rotate", "origin": centre, "axis": [0, 0, 1], "range": [0, turn], "start": 0}
        items.append(fp_item(name, mesh, assembled=pose, motion=motion if p["mate"] != "none" else None,
                             reference=key == "second" and p["mate"] == "have"))
    return items


# Double gear ----------------------------------------------------------------------
def _double_gears(p):
    out = []
    for a in ("large", "small"):
        n = p[a + "_teeth"]
        module = p[a + "_outside"] / (n + 2) if p["size_by"] == "outside" else p[a + "_module"]
        out.append(gear_sizes(n, module, float(p["pressure"]), 0.0, p["play"]))
    return out


def _double_check(p):
    errors, warnings, facts = [], [], []
    large, small = _double_gears(p)
    for g in (large, small):
        _check_teeth(g, errors, warnings)
    if not errors and small["tip"] > large["root"]:
        errors.append(fp_msg("The small gear must be smaller than {n} mm outside.", n=f"{2 * large['root']:.1f}"))
    r = {**p, "hub_d": 0.0, "set_screw": "none", "holes": False}
    if not errors:
        _check_body(r, _bore(p), small["root"], p["large_width"] + p["small_width"], errors, warnings, 1.2)
    if small["teeth"] < 12:
        warnings.append("Gears with fewer than 12 teeth run less smoothly.")
    if not errors:
        facts = [("Large gear", f"{2 * large['tip']:.2f} mm · m {large['module']:.3g}"),
                 ("Small gear", f"{2 * small['tip']:.2f} mm · m {small['module']:.3g}"),
                 ("Total height", f"{p['large_width'] + p['small_width']:g} mm")]
    return {"errors": _once(errors), "warnings": _once(warnings), "facts": facts}


def _double_build(p):
    large, small = _double_gears(p)
    s = FpSolid()
    _add_gear(s, large, p["large_width"])
    _add_gear(s, small, p["small_width"] + 0.5, p["large_width"] - 0.5)
    height = p["large_width"] + p["small_width"]
    mesh, _ = _finish(s, {**p, "hub_d": 0.0, "set_screw": "none", "holes": False}, _bore(p), small["root"], large["tip"], height, "gear")
    return [fp_item("Double gear", mesh)]


# Rack -----------------------------------------------------------------------------
_RACK_HOLES = {"none": 0.0, "M3": 3.4, "M4": 4.5, "M5": 5.5}


def _rack_check(p):
    errors, warnings, facts = [], [], []
    g = gear_sizes(p["teeth"], p["module"], float(p["pressure"]), 0.0, p["play"])
    hole = _RACK_HOLES[p["rack_hole"]]
    if hole and p["base"] < hole + 3:
        errors.append(fp_msg("The strip under the teeth must be at least {n} mm high for these screws.", n=_up(hole + 3)))
    if p["pinion"]:
        _check_teeth(g, errors, warnings)
        _check_body({**p, "hub_d": 0.0, "set_screw": "none"}, _bore(p), g["root"], p["width"], errors, warnings, 1.2)
        if p["teeth"] < 12:
            warnings.append("Gears with fewer than 12 teeth run less smoothly.")
    elif p["module"] < 0.8:
        warnings.append("Teeth this fine need a 0.2 mm nozzle.")
    length = math.pi * p["module"] * p["rack_teeth"]
    if length > 250:
        warnings.append("The rack is longer than 250 mm. Check that it fits your print bed.")
    if not errors:
        facts = [("Rack length", f"{length:.1f} mm"), ("Rack height", f"{p['base'] + 2.25 * p['module']:.2f} mm"),
                 ("Travel per turn", f"{2 * math.pi * g['r']:.1f} mm"),
                 ("Shaft to back of the rack", f"{g['r'] + 1.25 * p['module'] + p['base']:.2f} mm")]
    return {"errors": errors, "warnings": _once(warnings), "facts": facts}


def rack_outline(p) -> list[tuple[float, float]]:
    """Teeth up, pitch line on y = 0.  A tooth (odd count) or a gap is centred on x = 0."""
    m, n, t = p["module"], p["rack_teeth"], math.tan(math.radians(float(p["pressure"])))
    pitch, half = math.pi * m, math.pi * m / 4 - p["play"] / 4
    end, back = n * pitch / 2, -1.25 * m - p["base"]
    out = [(-end, back), (end, back), (end, -1.25 * m)]
    for k in range(n)[::-1]:
        x = (k - (n - 1) / 2) * pitch
        out += [(x + half + 1.25 * m * t, -1.25 * m), (x + half - m * t, m), (x - half + m * t, m), (x - half - 1.25 * m * t, -1.25 * m)]
    return out + [(-end, -1.25 * m)]


def _rack_build(p):
    m, n, w = p["module"], p["rack_teeth"], p["width"]
    s = FpSolid()
    outline = rack_outline(p)
    end, back = outline[1]
    low = -1.25 * m
    s.add(s.box(-end, end, back, low, 0, w))
    teeth = outline[3:-1]
    for k in range(n):
        a, b, c, d = teeth[4 * k: 4 * k + 4]
        s.add(s.prism("z", [(a[0], low - 0.3 * p["base"]), a, b, c, d, (d[0], low - 0.3 * p["base"])], 0, w))
    hole = _RACK_HOLES[p["rack_hole"]]
    if hole:
        y, edge = (low + back) / 2, hole / 2 + max(2.0, 0.03 * end)
        count = max(2, 1 + round(2 * (end - edge) / 60)) if end - edge > hole else 1
        for x in np.linspace(edge - end, end - edge, count) if count > 1 else (0.0,):
            s.cut(s.cylinder("z", (float(x), y), hole / 2, -1, w + 1))
    g = gear_sizes(p["teeth"], m, float(p["pressure"]), 0.0, p["play"])
    travel = max(0.0, end - 1.5 * m)
    rack = fp_item("Rack", s.mesh("rack"), assembled=fp_pose(move=(0, -g["r"], 0)))
    if not p["pinion"]:
        return [rack]
    rack["motion"] = {"type": "slide", "origin": [0, 0, 0], "axis": [1, 0, 0], "range": [-travel, travel], "start": 0.5}
    s = FpSolid()
    _add_gear(s, g, w)
    mesh, _ = _finish(s, {**p, "hub_d": 0.0, "set_screw": "none"}, _bore(p), g["root"], g["tip"], w, "gear")
    face = -90 + (180 / g["teeth"] if n % 2 else 0)  # gap or tooth towards the rack's middle
    turn = math.degrees(travel / g["r"])
    return [rack, fp_item("Gear", mesh, assembled=fp_pose(rz=face), motion={
        "type": "rotate", "origin": [0, 0, 0], "axis": [0, 0, 1], "range": [-turn, turn], "start": 0.5})]


# Toothed belt pulley --------------------------------------------------------------
def _slanted(top: float, depth: float, angle: float, lip: float):
    """Straight sided groove with a small bevel at its edge."""
    t = math.tan(math.radians(angle / 2))
    return [(top / 2 + lip, 0.0), (top / 2 - lip * t, lip), (top / 2 - depth * t, depth)]


def _round_groove(top: float, depth: float, tip: float, side: float, offset: float):
    """Bottom arc of radius tip; sides of radius ``side`` centred ``offset`` across the
    middle (0: upright sides).  The edge is rounded out to the width ``top``."""
    low = depth - tip  # depth of the bottom arc's centre
    pts = [(tip * math.cos(a), low + tip * math.sin(a)) for a in np.linspace(0, math.pi / 2, 24)]
    if side:
        c = low - math.sqrt((side - tip) ** 2 - offset ** 2)  # both arcs touch
        meet = math.atan2(low - c, offset)
        pts = [(-offset + side * math.cos(a), c + side * math.sin(a)) for a in np.linspace(math.asin(max(-1, min(1, -c / side))), meet, 12)] + \
              [(tip * math.cos(a), low + tip * math.sin(a)) for a in np.linspace(meet, math.pi / 2, 24)][1:]
    else:
        pts = [(tip, 0.0)] + pts
    r = top / 2 - pts[0][0]  # rounding of the edge
    edge = [(top / 2 - r * math.sin(a), r - r * math.cos(a)) for a in np.linspace(0, math.pi / 2, 7)]
    return edge + [q for q in pts if q[1] > r]


# pitch, difference between pitch and outside diameter, groove (half width, depth), belt thickness above the pulley
BELT_PROFILES = {
    "GT2": ("GT2, 2 mm", 2.0, 0.508, _round_groove(1.494, 0.764, 0.555, 1.0, 0.40), 0.63),
    "GT3": ("GT2 / GT3, 3 mm", 3.0, 0.762, _round_groove(2.31, 1.169, 0.85, 1.52, 0.61), 1.27),
    "3M": ("HTD 3M", 3.0, 0.762, _round_groove(2.27, 1.289, 0.93, 0, 0), 1.2),
    "5M": ("HTD 5M", 5.0, 1.143, _round_groove(3.781, 2.199, 1.55, 0, 0), 1.7),
    "T2.5": ("T2.5", 2.5, 0.52, _slanted(1.80, 0.80, 50, 0.1), 0.6),
    "T5": ("T5", 5.0, 0.83, _slanted(3.10, 1.35, 50, 0.15), 1.0),
    "MXL": ("MXL", 2.032, 0.508, _slanted(1.321, 0.56, 40, 0.08), 0.63),
    "XL": ("XL", 5.08, 0.508, _slanted(3.051, 1.37, 50, 0.15), 1.0),
}
_BELT_SPARE = 1.0  # pulley face wider than the belt


def pulley_sizes(p) -> dict[str, Any]:
    _, pitch, less, groove, back = BELT_PROFILES[p["belt"]]
    d = {"pitch": pitch, "pd": pitch * p["teeth"] / math.pi}
    d["outer"] = d["pd"] / 2 - less / 2
    grow = p["groove_fit"] / 2
    d["groove"] = _thin_out([(x + grow, y + (grow if x < 0.3 * groove[0][0] else grow * y / groove[-1][1])) for x, y in groove], _CORNER / 2)
    d["depth"] = max(y for _, y in d["groove"])
    d["root"] = d["outer"] - d["depth"]
    d["flange"] = d["outer"] + back + 0.7
    edge = 0.8 + d["flange"] - d["outer"]  # rim, then 45 degrees down to the teeth
    d["z0"] = edge if p["flanges"] != "none" else 0.0
    d["z1"] = d["z0"] + p["belt_width"] + _BELT_SPARE
    d["width"] = d["z1"] + (edge if p["flanges"] == "both" else 0.0)
    return d


def belt_choice(pitch: float, n1: int, n2: int, distance: float) -> tuple[int, float]:
    """Closest whole number of belt teeth and the shaft distance it needs."""
    r1, r2 = sorted((pitch * n1 / (2 * math.pi), pitch * n2 / (2 * math.pi)))

    def length(c):
        a = math.asin(min(1.0, (r2 - r1) / c))
        return 2 * c * math.cos(a) + math.pi * (r1 + r2) + 2 * a * (r2 - r1)

    teeth = max(1, round(length(distance) / pitch))
    lo, hi = r2 - r1 + 1e-6, distance * 3 + pitch * 4
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if length(mid) < teeth * pitch else (lo, mid)
    return teeth, lo


def _pulley_check(p):
    errors, warnings, facts = [], [], []
    d = pulley_sizes(p)
    if d["groove"][0][0] * 2 > 0.94 * math.pi * 2 * d["outer"] / p["teeth"]:
        errors.append("The grooves run into each other. Use more teeth or a smaller groove clearance.")
    else:
        _check_body(p, _bore(p), d["root"], d["width"], errors, warnings, 1.0)
    if p["other"]:
        d2 = pulley_sizes({**p, "teeth": p["other_teeth"]})
        if p["distance"] < d["flange"] + d2["flange"] + 1:
            errors.append(fp_msg("The shafts must be at least {n} mm apart.", n=_up(d["flange"] + d2["flange"] + 1)))
    if p["teeth"] < 14:
        warnings.append("Belts wear faster on pulleys with fewer than 14 teeth.")
    if p["belt"] in ("GT2", "T2.5", "MXL"):
        warnings.append("These grooves are fine. Use a 0.4 mm nozzle or smaller.")
    if not errors:
        facts = [("Pitch diameter", f"{d['pd']:.2f} mm"), ("Outside diameter", f"{2 * d['outer']:.2f} mm"),
                 ("Belt travel per turn", f"{d['pitch'] * p['teeth']:g} mm")]
        if p["other"]:
            teeth, c = belt_choice(d["pitch"], p["teeth"], p["other_teeth"], p["distance"])
            facts += [("Gear ratio", f"1 : {p['other_teeth'] / p['teeth']:.3g}"),
                      ("Belt to buy", f"{teeth * d['pitch']:g} mm ({teeth} × {d['pitch']:g} mm)"),
                      ("Shaft distance with this belt", f"{c:.2f} mm")]
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _pulley_build(p):
    d = pulley_sizes(p)
    n, s = p["teeth"], FpSolid()
    h, low, high = d["width"], p["flanges"] != "none", p["flanges"] == "both"
    profile = [(d["flange"], 0), (d["flange"], 0.8)] if low else [(d["outer"], 0)]
    profile += [(d["outer"], d["z0"]), (d["outer"], d["z1"])]
    profile += [(d["flange"], h - 0.8), (d["flange"], h)] if high else []
    s.add(s.revolve("z", (0, 0), profile, n * max(1, math.ceil(fp_circle_segments(d["flange"]) / n))))
    side = [(d["outer"] - y, x) for x, y in d["groove"]]
    side = [(d["outer"] + (0.6 if low else 1), side[0][1])] + side
    outline = [(x, -y) for x, y in side] + [(x, y) for x, y in side[::-1] if y > 1e-6]
    polygons = _convex_polygons(outline)
    for k in range(n):
        for q in polygons:
            s.cut(s.prism("z", _turned(q, 2 * math.pi * k / n), d["z0"] if low else -1, d["z1"] if high else h + 1))
    widest = d["flange"] if p["flanges"] != "none" else d["outer"]
    mesh, _ = _finish(s, p, _bore(p), d["root"], widest, d["width"], "pulley")
    return [fp_item("Pulley", mesh)]


# Pulley for round, flat and V belts -------------------------------------------------
# DIN 2211: datum width, height above it, groove depth, middle of the groove to the edge,
# largest datum diameter for the 34 degree groove (38 degrees above)
V_BELTS = {
    "Z": ("Z / SPZ (10 mm)", 8.5, 2.0, 11.0, 8.0, 80),
    "A": ("A / SPA (13 mm)", 11.0, 2.8, 13.8, 10.0, 118),
    "B": ("B / SPB (17 mm)", 14.0, 3.5, 17.5, 12.5, 190),
}
_BOLT = (3.4, 6.2, 5.8, 3.2)  # M3: hole, head pocket, nut across flats, pocket depth


def belt_wheel_sizes(p) -> dict[str, Any]:
    r = p["outside"] / 2
    if p["groove"] == "v":
        _, wide, above, depth, edge, limit = V_BELTS[p["section"]]
        datum = p["outside"] - 2 * above
        t = math.tan(math.radians(17 if datum <= limit else 19))
        bottom = wide / 2 - (depth - above) * t
        profile = [(r, 0.0), (r, edge - wide / 2 - above * t), (r - depth, edge - bottom), (r - depth, edge)]
        return {"outer": r, "root": r - depth, "width": 2 * edge, "run": datum, "half": profile, "angle": 34 if datum <= limit else 38}
    if p["groove"] == "round":
        q, depth = p["cord"] / 2 * 1.04, p["cord"] + 0.5
        # 45 degree walls that touch a round bottom, so it prints without supports.
        mid = p["rim"] + depth - q + q * math.sqrt(2)
        profile = [(r, 0.0), (r, p["rim"])]
        profile += [(r - (depth - q) - q * math.sin(a), mid - q * math.cos(a)) for a in np.linspace(math.pi / 4, math.pi / 2, 9)]
        return {"outer": r, "root": r - depth, "width": 2 * mid, "run": 2 * (r - depth + q), "half": profile}
    crown = min(1.0, max(0.3, 0.015 * p["face"]))
    return {"outer": r, "root": r - crown, "width": p["face"], "run": p["outside"],
            "half": [(r - crown * (1 - k / 6) ** 2, p["face"] / 2 * k / 6) for k in range(7)]}


def _wheel_params(p):
    """The halves of a V-belt pulley have no hub and no set screw."""
    return {**p, "hub_d": 0.0, "set_screw": "none", "holes": False} if p["groove"] == "v" else p


def _bolts(p, d, b):
    """(count, radius) of the bolts that join the two halves."""
    inner, outer = b["reach"] + 1.5 + _BOLT[2] / 2 / math.cos(math.pi / 6), d["root"] - 1.5 - _BOLT[1] / 2
    ring = (inner + outer) / 2
    return (3 if ring < 25 else 6), ring, outer - inner


def _wheel_check(p):
    errors, warnings, facts = [], [], []
    d, q = belt_wheel_sizes(p), _wheel_params(p)
    b = _bore(q)
    if d["root"] < 3:
        errors.append("The pulley is too small for this groove.")
    else:
        _check_body(q, b, d["root"], d["width"], errors, warnings, 1.5)
        if p["groove"] == "v" and not errors:
            if _bolts(p, d, b)[2] < 0:
                errors.append(fp_msg("There is no room for the bolts. Use at least {n} mm outside.",
                                     n=_up(p["outside"] - 2 * _bolts(p, d, b)[2], 1)))
            if b["kind"] == "bearing" and b["depth"] > d["width"] / 2 - 1.2:
                errors.append("This bearing is too wide for one half of the pulley.")
    if p["outside"] > 250:
        warnings.append("The pulley is larger than 250 mm. Check that it fits your print bed.")
    if not errors:
        facts = [("Belt runs at diameter", f"{d['run']:.1f} mm"), ("Pulley width", f"{d['width']:.1f} mm")]
        if p["groove"] == "v":
            facts += [("Groove angle", f"{d['angle']}°"),
                      ("Bolts and nuts", f"{_bolts(p, d, b)[0]} × M3 × {d['width'] - 4:g} mm")]
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _wheel_build(p):
    d, q = belt_wheel_sizes(p), _wheel_params(p)
    b, w = _bore(q), d["width"]
    if p["groove"] != "v":
        s = FpSolid()
        s.add(s.revolve("z", (0, 0), d["half"] + [(r, w - z) for r, z in d["half"][::-1][1:]], fp_circle_segments(d["outer"])))
        mesh, _ = _finish(s, q, b, d["root"], d["outer"], w, "pulley")
        return [fp_item("Pulley", mesh)]
    items, half = [], w / 2
    count, ring, _ = _bolts(p, d, b)
    for k, name in enumerate(("Half for the nuts", "Half for the screw heads")):
        s = FpSolid()
        s.add(s.revolve("z", (0, 0), d["half"], fp_circle_segments(d["outer"])))
        # Printed on its outer face.  The bearing sits in the second half, against the first.
        if b["kind"] == "bearing" and k == 0:
            s.cut(s.cylinder("z", (0, 0), b["d"] / 2, -1, half + 1))
        else:
            _cut_bore(s, q, b, half)
        for i in range(count):
            # The second half is turned over about the x axis in the assembled pulley.
            a = 2 * math.pi * (i + 0.5) / count * (-1 if k else 1)
            at = (ring * math.cos(a), ring * math.sin(a))
            s.cut(s.cylinder("z", at, _BOLT[0] / 2, -1, half + 1))
            if k:
                s.cut(s.cylinder("z", at, _BOLT[1] / 2, -1, _BOLT[3]))
            else:
                h = _BOLT[2] / 2 / math.cos(math.pi / 6)
                s.cut(s.prism("z", [(at[0] + h * math.cos(j * math.pi / 3), at[1] + h * math.sin(j * math.pi / 3))
                                    for j in range(6)], -1, _BOLT[3]))
        items.append(fp_item(name, s.mesh("pulley"), assembled=fp_pose(rx=180, move=(0, 0, w)) if k else np.eye(4)))
    return items


# Definitions ----------------------------------------------------------------------
def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _count(key, label, default, lo, hi, **kw):
    return {"key": key, "label": label, "type": "integer", "default": default, "min": lo, "max": hi, "step": 1, **kw}


def _pick(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": [list(o) for o in options], **kw}


def _shaft_fields(d: float, kind: str = "round"):
    g = {"group": "Shaft hole"}
    return [
        _pick("shaft", "Shape of the shaft", kind, (
            ("round", "Round"), ("d", "Round with one flat (D)"), ("flats", "Round with two flats"),
            ("hex", "Hexagon"), ("square", "Square"), ("key", "Round with keyway"),
            ("bearing", "Ball bearing (turns freely)"), ("none", "No hole")), wide=True, **g),
        _num("shaft_d", "Shaft size", d, 1, 60, 0.1, show_if={"shaft": ["round", "d", "flats", "hex", "square", "key"]},
             hint="Hexagon and square: across the flat sides.", **g),
        _num("flat", "Size across the flat", round(0.9 * d, 1), 0.6, 60, 0.1, show_if={"shaft": ["d", "flats"]},
             hint="Shaft thickness measured at the flat.", **g),
        _num("key_width", "Key width", 3, 1, 20, 0.1, show_if={"shaft": "key"}, **g),
        _num("key_depth", "Keyway depth", 1.4, 0.5, 8, 0.1, show_if={"shaft": "key"}, **g),
        _pick("bearing", "Bearing", "608", [(k, f"{k} ({a} × {b} × {c} mm)") for k, (a, b, c) in _BEARINGS.items()],
              literal_options=True, show_if={"shaft": "bearing"}, **g),
        _num("shaft_fit", "Hole clearance", 0.2, 0, 0.6, 0.05, hint="Added to the shaft size. Smaller for a press fit.", **g),
    ]


def _hub_fields(**kw):
    g = {"group": "Hub", **kw}
    return [
        _num("hub_d", "Hub diameter", 0, 0, 120, 0.5, hint="0 = no hub", **g),
        _num("hub_h", "Hub height", 8, 1, 60, 0.5, **g),
        _pick("set_screw", "Set screw with nut", "none", (("none", "None"), ("M3", "M3"), ("M4", "M4")), **g),
    ]


_HOLES = {"key": "holes", "label": "Holes to save material", "type": "toggle", "default": False}
_ANGLE = (("20", "20° (usual)"), ("14.5", "14.5° (older gears)"), ("25", "25°"))
_PLAY_HINT = "Gap between the teeth, so that printed gears do not jam."
_STRONG = {"spiral_mode": "0", "wall_loops": "4"}

GEAR = {
    "id": "gear", "family": GEAR_FAMILY, "name": "Gear",
    "hint": "One gear or a matching pair. For a repair, count the teeth and measure the outside diameter.",
    "icon": '<circle cx="24" cy="24" r="12"/><circle cx="24" cy="24" r="4"/><path d="M24 12V6M24 42v-6M12 24H6M42 24h-6M15.5 15.5l-4-4M36.5 36.5l-4-4M15.5 32.5l-4 4M36.5 11.5l-4 4"/>',
    "fields": [
        _count("teeth", "Number of teeth", 24, 6, 120, group="Teeth"),
        _pick("size_by", "Size from", "module", (("module", "Module"), ("outside", "Outside diameter"),
              ("distance", "Distance between shafts")), group="Teeth", wide=True),
        _num("module", "Module", 1.5, 0.4, 10, 0.05, group="Teeth", show_if={"size_by": "module"},
             hint="Tooth size. Gears that run together need the same module."),
        _num("outside", "Outside diameter", 39, 4, 300, 0.05, group="Teeth", show_if={"size_by": "outside"},
             hint="Measured over the tips of the teeth."),
        _num("distance", "Distance between shafts", 54, 5, 300, 0.05, group="Teeth", show_if={"size_by": "distance"}),
        _num("width", "Gear width", 8, 1.5, 60, 0.5, group="Teeth"),
        _pick("style", "Tooth direction", "straight", (("straight", "Straight"), ("helical", "Slanted (helical)"),
              ("herringbone", "V-shaped (herringbone)")), group="Teeth", wide=True),
        _num("helix", "Slant angle", 20, 5, 35, 1, "°", group="Teeth", show_if={"style": ["helical", "herringbone"]}),
        _pick("pressure", "Pressure angle", "20", _ANGLE, group="Teeth"),
        _num("shift", "Profile shift", 0, 0, 0.6, 0.05, "", group="Teeth",
             hint="Makes gears with few teeth stronger. 0 for a normal gear."),
        _num("play", "Play between teeth", 0.15, 0, 0.6, 0.05, group="Teeth", hint=_PLAY_HINT),
        _pick("mate", "Second gear", "none", (("none", "None"), ("print", "Print it too"),
              ("have", "I already have it (preview only)")), group="Second gear", wide=True),
        _count("mate_teeth", "Teeth of the second gear", 48, 6, 120, group="Second gear", show_if={"mate": ["print", "have"]}),
        _num("mate_shaft_d", "Shaft size of the second gear", 5, 1, 60, 0.1, group="Second gear", show_if={"mate": "print"},
             hint="Same shape of shaft as the first gear."),
        *_shaft_fields(5), *_hub_fields(), {**_HOLES, "group": "Hub"},
    ],
    "presets": [
        {"name": "Gear pair 1 : 2", "params": {"mate": "print"}},
        {"name": "Quiet pair, V-shaped teeth", "params": {"mate": "print", "teeth": 16, "mate_teeth": 48, "style": "herringbone", "width": 12}},
        {"name": "Motor gear, 5 mm D shaft", "params": {"teeth": 16, "shaft": "d", "hub_d": 20, "hub_h": 9, "set_screw": "M3"}},
        {"name": "Free-running gear with bearing", "params": {"teeth": 40, "width": 9, "shaft": "bearing", "holes": True}},
    ],
    "check": _gear_check, "build": _gear_build, "slicer": _STRONG,
}

DOUBLE_GEAR = {
    "id": "double_gear", "family": GEAR_FAMILY, "name": "Double gear",
    "hint": "A large and a small gear in one piece, as in toys, printers and kitchen appliances.",
    "icon": '<circle cx="24" cy="24" r="17" stroke-dasharray="4 3"/><circle cx="24" cy="24" r="8" stroke-dasharray="3 2"/><circle cx="24" cy="24" r="3"/>',
    "fields": [
        _pick("size_by", "Size from", "outside", (("module", "Module"), ("outside", "Outside diameter")), group="Teeth", wide=True),
        _pick("pressure", "Pressure angle", "20", _ANGLE, group="Teeth"),
        _num("play", "Play between teeth", 0.15, 0, 0.6, 0.05, group="Teeth", hint=_PLAY_HINT),
        _count("large_teeth", "Number of teeth", 48, 8, 120, group="Large gear"),
        _num("large_module", "Module", 1, 0.4, 10, 0.05, group="Large gear", show_if={"size_by": "module"}),
        _num("large_outside", "Outside diameter", 50, 6, 300, 0.05, group="Large gear", show_if={"size_by": "outside"}),
        _num("large_width", "Gear width", 6, 1.5, 60, 0.5, group="Large gear"),
        _count("small_teeth", "Number of teeth", 14, 6, 100, group="Small gear"),
        _num("small_module", "Module", 1, 0.4, 10, 0.05, group="Small gear", show_if={"size_by": "module"}),
        _num("small_outside", "Outside diameter", 16, 4, 250, 0.05, group="Small gear", show_if={"size_by": "outside"}),
        _num("small_width", "Gear width", 10, 1.5, 60, 0.5, group="Small gear"),
        *_shaft_fields(4),
    ],
    "presets": [], "check": _double_check, "build": _double_build, "slicer": _STRONG,
}

RACK = {
    "id": "gear_rack", "family": GEAR_FAMILY, "name": "Gear rack",
    "hint": "A toothed bar that turns rotation into a straight movement, with a gear to match.",
    "icon": '<path d="M4 42V34h4l2-5h3l2 5h5l2-5h3l2 5h5l2-5h3l2 5h5v8z"/><circle cx="24" cy="16" r="9"/><circle cx="24" cy="16" r="3"/>',
    "fields": [
        _num("module", "Module", 1.5, 0.4, 10, 0.05, group="Teeth",
             hint="Tooth size. Gears that run together need the same module."),
        _count("rack_teeth", "Teeth on the rack", 24, 3, 150, group="Teeth"),
        _num("width", "Gear width", 10, 1.5, 60, 0.5, group="Teeth"),
        _pick("pressure", "Pressure angle", "20", _ANGLE, group="Teeth"),
        _num("play", "Play between teeth", 0.15, 0, 0.6, 0.05, group="Teeth", hint=_PLAY_HINT),
        _num("base", "Height under the teeth", 8, 1.5, 60, 0.5, group="Toothed bar"),
        _pick("rack_hole", "Screw holes", "M4", (("none", "None"), ("M3", "M3"), ("M4", "M4"), ("M5", "M5")), group="Toothed bar"),
        {"key": "pinion", "label": "Print the gear too", "type": "toggle", "default": True, "group": "Gear"},
        _count("teeth", "Teeth on the gear", 20, 6, 120, group="Gear"),
        {**_HOLES, "group": "Gear", "show_if": {"pinion": True}},
        *_shaft_fields(5),
    ],
    "presets": [], "check": _rack_check, "build": _rack_build, "slicer": _STRONG,
}

BELT_PULLEY = {
    "id": "timing_pulley", "family": GEAR_FAMILY, "name": "Toothed belt pulley",
    "hint": "For GT2, HTD, T and inch timing belts. Also works out which belt to buy.",
    "icon": '<circle cx="24" cy="24" r="16"/><circle cx="24" cy="24" r="12" stroke-dasharray="3 3"/><circle cx="24" cy="24" r="4"/>',
    "fields": [
        _pick("belt", "Belt", "GT2", [(k, v[0]) for k, v in BELT_PROFILES.items()], group="Belt", literal_options=True),
        _num("belt_width", "Belt width", 6, 3, 50, 0.5, group="Belt"),
        _count("teeth", "Number of teeth", 36, 10, 120, group="Belt"),
        _pick("flanges", "Edges that hold the belt", "both", (("both", "Both sides"), ("one", "One side"), ("none", "None")), group="Belt"),
        _num("groove_fit", "Groove clearance", 0.1, 0, 0.3, 0.05, group="Belt", hint="Larger if the belt does not sink into the grooves."),
        *_shaft_fields(5), *_hub_fields(), {**_HOLES, "group": "Hub"},
        {"key": "other", "label": "Work out the belt length", "type": "toggle", "default": False, "group": "Belt length"},
        _count("other_teeth", "Teeth of the other pulley", 20, 10, 200, group="Belt length", show_if={"other": True}),
        _num("distance", "Distance between shafts", 100, 10, 2000, 0.5, group="Belt length", show_if={"other": True}),
    ],
    "presets": [
        {"name": "Motor pulley, 5 mm D shaft", "params": {"teeth": 20, "shaft": "d", "hub_d": 20, "hub_h": 8, "set_screw": "M3"}},
        {"name": "Idler with 608 bearing", "params": {"teeth": 50, "shaft": "bearing"}},
        {"name": "HTD 5M, 15 mm belt", "params": {"belt": "5M", "belt_width": 15, "teeth": 30, "shaft_d": 10, "shaft": "key"}},
    ],
    "check": _pulley_check, "build": _pulley_build, "slicer": _STRONG,
}

BELT_WHEEL = {
    "id": "belt_pulley", "family": GEAR_FAMILY, "name": "Pulley for cords and smooth belts",
    "hint": "For cords, round belts, flat belts and V-belts. The V-belt pulley is two halves held by bolts.",
    "icon": '<path d="M10 8h28v6l-6 6v8l6 6v6H10v-6l6-6v-8l-6-6z"/><path d="M20 8v32M28 8v32"/>',
    "fields": [
        _pick("groove", "Kind of belt", "round", (("round", "Cord or round belt"), ("flat", "Flat belt"), ("v", "V-belt")), group="Belt", wide=True),
        _pick("section", "V-belt size", "Z", [(k, v[0]) for k, v in V_BELTS.items()], group="Belt", literal_options=True, show_if={"groove": "v"}),
        _num("cord", "Cord or belt thickness", 5, 1, 20, 0.5, group="Belt", show_if={"groove": "round"}),
        _num("rim", "Edge thickness", 1.5, 0.8, 10, 0.1, group="Belt", show_if={"groove": "round"}),
        _num("face", "Pulley width", 20, 4, 100, 0.5, group="Belt", show_if={"groove": "flat"}, hint="A little wider than the belt."),
        _num("outside", "Outside diameter", 60, 10, 300, 0.5, group="Belt"),
        *_shaft_fields(8), *_hub_fields(show_if={"groove": ["round", "flat"]}),
        {**_HOLES, "group": "Hub", "show_if": {"groove": ["round", "flat"]}},
    ],
    "presets": [
        {"name": "Cord wheel with 608 bearing", "params": {"shaft": "bearing", "outside": 45, "cord": 4}},
        {"name": "V-belt pulley, 80 mm", "params": {"groove": "v", "outside": 84, "shaft": "key", "shaft_d": 14, "key_width": 5, "key_depth": 2.3}},
    ],
    "check": _wheel_check, "build": _wheel_build, "slicer": _STRONG,
}

GEAR_PARTS: list[dict[str, Any]] = [GEAR, DOUBLE_GEAR, RACK, BELT_PULLEY, BELT_WHEEL]
