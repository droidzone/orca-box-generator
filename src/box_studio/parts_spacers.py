"""Spacers, washers, bushings and hose adapters for the Functional parts designer.

Every part is a solid of revolution built from one closed meridian loop, so the
mesh is closed and consistently oriented by construction (nothing is
boolean-merged).  Parts stand on Z = 0 in print orientation and need no supports:
every overhang is 45 degrees or steeper.

Sizes
-----
* Screw holes: ISO 273 medium clearance for metric screws, nominal diameter plus
  a normal clearance for US sizes.
* Washers: ISO 7089 (normal) and ISO 7093 / DIN 9021 (large) diameters.
* Hose ends: the diameters published for each hose or port.  Makers differ, so
  every end also takes a measured diameter.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .mesh_generator import MeshData
from .parts_core import fp_item, fp_mesh
from .thread_engine import ThreadSpec, ThreadSurface, validate_thread
from .threaded_geometry import _chord_error, _RevolvedMesh

# name: (nominal diameter, clearance hole)
SCREW_HOLES: dict[str, tuple[float, float]] = {
    "M2": (2.0, 2.4), "M2.5": (2.5, 2.9), "M3": (3.0, 3.4), "M4": (4.0, 4.5),
    "M5": (5.0, 5.5), "M6": (6.0, 6.6), "M8": (8.0, 9.0), "M10": (10.0, 11.0),
    "M12": (12.0, 13.5),
    "#4": (2.845, 3.25), "#6": (3.505, 3.95), "#8": (4.166, 4.6), "#10": (4.826, 5.3),
    "1/4 in": (6.35, 7.0), "5/16 in": (7.938, 8.7), "3/8 in": (9.525, 10.3),
}
# name: (hole, outer diameter, thickness of the metal washer)
WASHERS_NORMAL = {
    "M2": (2.2, 5.0, 0.3), "M2.5": (2.7, 6.0, 0.5), "M3": (3.2, 7.0, 0.5),
    "M4": (4.3, 9.0, 0.8), "M5": (5.3, 10.0, 1.0), "M6": (6.4, 12.0, 1.6),
    "M8": (8.4, 16.0, 1.6), "M10": (10.5, 20.0, 2.0), "M12": (13.0, 24.0, 2.5),
}
WASHERS_LARGE = {
    "M2.5": (2.7, 8.0, 0.8), "M3": (3.2, 9.0, 0.8), "M4": (4.3, 12.0, 1.0),
    "M5": (5.3, 15.0, 1.2), "M6": (6.4, 18.0, 1.6), "M8": (8.4, 24.0, 2.0),
    "M10": (10.5, 30.0, 2.5), "M12": (13.0, 37.0, 3.0),
}
# id: (label, fit, diameter).  "over" ends slide over a port whose outside
# measures the diameter; "inside" ends push into a hose whose inside measures it.
HOSE_ENDS: dict[str, tuple[str, str, float]] = {
    "shop_2_5_over": ("Shop vac 2-1/2 in hose end (over it)", "over", 57.2),
    "shop_2_5_inside": ("Shop vac 2-1/2 in hose end (inside it)", "inside", 52.4),
    "shop_1_25_over": ("Shop vac 1-1/4 in hose end (over it)", "over", 31.8),
    "tool_35_over": ("35 mm tool dust port (over it)", "over", 35.0),
    "house_32_over": ("Household 32 mm tube (over it)", "over", 32.0),
    "house_35_over": ("Household 35 mm tube (over it)", "over", 35.0),
    "festool_27_inside": ("Festool D 27 hose end (inside it)", "inside", 27.0),
    "makita_38_inside": ("Makita 38 mm hose cuff (inside it)", "inside", 38.1),
    "makita_38_over": ("Makita 38 mm hose cuff (over it)", "over", 44.45),
    "duct_4_inside": ("4 in dust collection hose (inside it)", "inside", 101.6),
    "pvc_3_over": ("3 in Schedule 40 PVC pipe (over it)", "over", 88.9),
    "pvc_4_over": ("4 in Schedule 40 PVC pipe (over it)", "over", 114.3),
}
_MIN_WALL = 0.8
_STOP_HEIGHT = 2.0  # how far a stop reaches in front of the inserted tube
_STOP_FLAT = 1.0
_RING_HEIGHT = 12.0


# ---------------------------------------------------------------------------
# Meridian helpers
# ---------------------------------------------------------------------------
def _segments(radius: float) -> int:
    """Even segment count divisible by six, so hexagon corners are sampled."""
    n = int(math.ceil(2 * math.pi * radius / 0.4))
    return 6 * int(math.ceil(min(480, max(96, n)) / 6))


def _solid(loop: list[tuple[Any, Any]], radius: float, part: str) -> MeshData:
    """Ring-shaped solid from a closed meridian loop (outer side going up)."""
    n = _segments(radius)
    b = _RevolvedMesh(n)
    rings = []
    for r, z in loop:
        rings.append(b.ring(r(b.theta) if callable(r) else r, z(b.theta) if callable(z) else z))
    for i, ring in enumerate(rings):
        b.join(ring, rings[(i + 1) % len(rings)])
    return b.mesh(part, _chord_error(radius, n))


def _hex(apothem: float):
    def radius(theta):
        return apothem / np.cos(np.mod(theta, math.pi / 3) - math.pi / 6)
    return radius


def _tube_loop(outer, hole: float, height: float, chamfer: float, shape: str = "round"):
    """Plain sleeve with chamfered edges."""
    c = chamfer
    wrap = _hex if shape == "hex" else (lambda r: r)
    ro, ri = outer / 2, hole / 2
    loop = [(wrap(ro - c), 0.0), (wrap(ro), c), (wrap(ro), height - c), (wrap(ro - c), height),
            (ri + c, height), (ri, height - c), (ri, c), (ri + c, 0.0)]
    if c <= 0:
        loop = [loop[1], loop[2], loop[5], loop[6]]
    return loop


def _chamfer(outer: float, hole: float, height: float, wish: float) -> float:
    return max(0.0, min(wish, (outer - hole) / 2 * 0.3, height * 0.3))


def _screw_hole(p: dict[str, Any], extra_key: str = "hole_extra") -> float:
    if p["screw"] == "custom":
        return p["hole"] + p[extra_key]
    return SCREW_HOLES[p["screw"]][1] + p[extra_key]


def _item(name: str, mesh: MeshData, p: dict[str, Any]) -> list[dict[str, Any]]:
    return [fp_item(name, mesh, count=p["quantity"])]


def _wall_check(outer: float, hole: float, errors: list[str], warnings: list[str]) -> None:
    wall = (outer - hole) / 2
    if wall < _MIN_WALL:
        errors.append("The outer diameter is too small for this hole; leave at least 0.8 mm of wall.")
    elif wall < 1.2:
        warnings.append("The wall is thinner than 1.2 mm; use a larger outer diameter for a stronger part.")


def _result(errors, warnings, facts=()) -> dict[str, Any]:
    return {"errors": errors, "warnings": warnings, "facts": list(facts)}


def _mm(*values: float) -> str:
    return " / ".join(f"{round(v, 2):g}" for v in values) + " mm"


def _ring_facts(hole: float, outer: float, height: float) -> list[tuple[str, str]]:
    return [("Overall size", f"Ø{round(outer, 2):g} × {round(height, 2):g} mm"), ("Hole diameter", _mm(hole))]


# ---------------------------------------------------------------------------
# Spacers and washers
# ---------------------------------------------------------------------------
def check_spacer(p: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    hole = _screw_hole(p)
    _wall_check(p["outer"], hole, errors, warnings)
    if p["length"] > 6 * p["outer"]:
        warnings.append("This spacer is tall and narrow; print it with a brim.")
    return _result(errors, warnings, _ring_facts(hole, p["outer"], p["length"]))


def build_spacer(p: dict[str, Any]) -> list[dict[str, Any]]:
    hole = _screw_hole(p)
    c = _chamfer(p["outer"], hole, p["length"], 0.5)
    radius = p["outer"] / 2 * (1.16 if p["shape"] == "hex" else 1.0)
    mesh = _solid(_tube_loop(p["outer"], hole, p["length"], c, p["shape"]), radius, "spacer")
    return _item("Spacer", mesh, p)


def washer_size(p: dict[str, Any]) -> tuple[float, float] | None:
    """(hole, outer) in mm, or None when the standard has no such washer."""
    if p["style"] == "custom":
        return p["hole"] + p["hole_extra"], p["outer"]
    row = (WASHERS_LARGE if p["style"] == "large" else WASHERS_NORMAL).get(p["washer_screw"])
    return None if row is None else (row[0] + p["hole_extra"], row[1])


def check_washer(p: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    size = washer_size(p)
    if size is None:
        return _result(["There is no standard large washer for M2; pick another size or Custom."], [])
    _wall_check(size[1], size[0], errors, warnings)
    if p["thickness"] < 0.6:
        warnings.append("Washers thinner than 0.6 mm are only two or three layers; print them slowly.")
    return _result(errors, warnings, _ring_facts(size[0], size[1], p["thickness"]))


def build_washer(p: dict[str, Any]) -> list[dict[str, Any]]:
    hole, outer = washer_size(p)
    c = _chamfer(outer, hole, p["thickness"], 0.3)
    mesh = _solid(_tube_loop(outer, hole, p["thickness"], c), outer / 2, "washer")
    return _item("Washer", mesh, p)


def check_angled(p: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    hole = _screw_hole(p)
    _wall_check(p["outer"], hole, errors, warnings)
    rise = p["outer"] * math.tan(math.radians(p["angle"]))
    return _result(errors, warnings, _ring_facts(hole, p["outer"], p["low_side"] + rise))


def build_angled(p: dict[str, Any]) -> list[dict[str, Any]]:
    ro, ri = p["outer"] / 2, _screw_hole(p) / 2
    slope = math.tan(math.radians(p["angle"]))

    def top(r):
        return lambda theta: p["low_side"] + slope * (ro + r * np.cos(theta))

    c = min(0.4, p["low_side"] * 0.3, (ro - ri) * 0.3)
    loop = [(ro - c, 0.0), (ro, c), (ro, top(ro)), (ri, top(ri)), (ri, c), (ri + c, 0.0)]
    return _item("Angled spacer", _solid(loop, ro, "angled_spacer"), p)


def cup_washer_size(p: dict[str, Any]) -> dict[str, float]:
    hole = _screw_hole(p)
    if p["screw"] == "custom":
        head = p["head"]
    else:
        # Sharp-edge head diameter of ISO 10642 screws; smaller heads sink deeper.
        head = 2.24 * SCREW_HOLES[p["screw"]][0]
    head += 0.4
    depth = max(0.0, (head - hole) / 2 / math.tan(math.radians(float(p["cone"]) / 2)))
    return {"hole": hole, "head": head, "depth": depth, "outer": head + 2 * p["rim"],
            "height": depth + p["floor"]}


def check_cup_washer(p: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    s = cup_washer_size(p)
    if s["head"] < s["hole"] + 1.0:
        errors.append("The screw head must be at least 1 mm wider than the hole.")
    return _result(errors, [], _ring_facts(s["hole"], s["outer"], s["height"]))


def build_cup_washer(p: dict[str, Any]) -> list[dict[str, Any]]:
    s = cup_washer_size(p)
    ro, ri, h = s["outer"] / 2, s["hole"] / 2, s["height"]
    c = min(0.6, p["rim"] * 0.5, h * 0.3)
    loop = [(ro, 0.0), (ro, h - c), (ro - c, h), (s["head"] / 2, h), (ri, p["floor"]), (ri, 0.0)]
    return _item("Countersunk washer", _solid(loop, ro, "cup_washer"), p)


def bushing_size(p: dict[str, Any]) -> tuple[float, float]:
    return p["fits_hole"] - p["clearance"], p["shaft"] + p["clearance"]


def check_bushing(p: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    outer, bore = bushing_size(p)
    _wall_check(outer, bore, errors, warnings)
    if p["flange"] and p["flange_diameter"] < p["fits_hole"] + 1.0:
        errors.append("The flange must be at least 1 mm wider than the hole it rests on.")
    height = p["length"] + (p["flange_thickness"] if p["flange"] else 0.0)
    return _result(errors, warnings, _ring_facts(bore, max(outer, p["flange_diameter"] if p["flange"] else 0), height))


def build_bushing(p: dict[str, Any]) -> list[dict[str, Any]]:
    outer, bore = bushing_size(p)
    ro, ri = outer / 2, bore / 2
    if not p["flange"]:
        c = _chamfer(outer, bore, p["length"], 0.5)
        mesh = _solid(_tube_loop(outer, bore, p["length"], c), ro, "bushing")
        return _item("Bushing", mesh, p)
    rf, t = p["flange_diameter"] / 2, p["flange_thickness"]
    top = t + p["length"]
    c = _chamfer(outer, bore, p["length"], 0.5)
    cf = min(0.4, t * 0.3)
    loop = [(rf - cf, 0.0), (rf, cf), (rf, t), (ro, t), (ro, top - c), (ro - c, top),
            (ri + c, top), (ri, top - c), (ri, c), (ri + c, 0.0)]
    return _item("Bushing", _solid(loop, rf, "bushing"), p)


# ---------------------------------------------------------------------------
# Hose adapters
# ---------------------------------------------------------------------------
def hose_end(p: dict[str, Any], side: str) -> tuple[str, float]:
    """(fit, diameter) of end "a" or "b"; fit is over, inside, thread_out or thread_in."""
    size = p[f"{side}_size"]
    if size == "custom":
        return p[f"{side}_fit"], p[f"{side}_diameter"]
    if size in ("thread_out", "thread_in"):
        return size, p["thread_diameter"]
    _, fit, diameter = HOSE_ENDS[size]
    return fit, diameter


def _thread_spec(p: dict[str, Any]) -> ThreadSpec:
    return ThreadSpec(major_diameter=p["thread_diameter"], pitch=p["thread_pitch"],
                      engagement=p["b_length"], radial_clearance=p["thread_clearance"])


def _end_radii(p: dict[str, Any], side: str) -> dict[str, float]:
    """Radii at the open tip and at the deep end (where the tube stops)."""
    fit, d = hose_end(p, side)
    w = p["wall"]
    if fit == "over":
        # The bore starts loose and closes by the taper, so it grips when pushed on.
        tip = (d + p["clearance"]) / 2
        deep = tip - p["taper"] / 2
        return {"in_tip": tip, "in_deep": deep, "out_tip": tip + w, "out_deep": tip + w}
    if fit == "inside":
        tip = (d - p["clearance"]) / 2
        deep = tip + p["taper"] / 2
        return {"in_tip": tip - w, "in_deep": tip - w, "out_tip": tip, "out_deep": deep}
    s = _thread_spec(p)
    if fit == "thread_in":
        r = s.female_bore_radius
        return {"in_tip": r, "in_deep": r, "out_tip": r + w, "out_deep": r + w}
    r = s.root_radius
    return {"in_tip": r - w, "in_deep": r - w, "out_tip": r, "out_deep": r}


def _stop_points(end: dict[str, float], other: dict[str, float], fit: str,
                 enabled: bool) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    """(inner, outer) junction points as (radius, distance from the deep end)."""
    inner, outer = [(end["in_deep"], 0.0)], [(end["out_deep"], 0.0)]
    h = _STOP_HEIGHT
    if enabled and fit in ("over", "thread_in") and other["in_deep"] > end["in_deep"] - h:
        r = end["in_deep"] - h
        inner += [(r, h), (r, h + _STOP_FLAT)]
    if enabled and fit in ("inside", "thread_out") and other["out_deep"] < end["out_deep"] + h:
        r = end["out_deep"] + h
        outer += [(r, h), (r, h + _STOP_FLAT)]
    return inner, outer


def adapter_layout(p: dict[str, Any]) -> dict[str, Any]:
    fit_a, fit_b = hose_end(p, "a")[0], hose_end(p, "b")[0]
    bottom, top = "a", "b"
    if fit_b == "thread_in":  # an internal thread prints best with its mouth on the bed
        bottom, top = "b", "a"
    lo, hi = _end_radii(p, bottom), _end_radii(p, top)
    fits = {"a": fit_a, "b": fit_b}
    in_lo, out_lo = _stop_points(lo, hi, fits[bottom], p["stop"])
    in_hi, out_hi = _stop_points(hi, lo, fits[top], p["stop"])
    height = p["transition"]
    for low, high in ((in_lo, in_hi), (out_lo, out_hi)):
        # Lean at most about 34 degrees from vertical between the junctions.
        height = max(height, low[-1][1] + high[-1][1] + 1.5 * abs(low[-1][0] - high[-1][0]))
    z1 = p[f"{bottom}_length"]
    z2 = z1 + height
    inner = [(r, z1 + d) for r, d in in_lo] + [(r, z2 - d) for r, d in reversed(in_hi)]
    outer = [(r, z1 + d) for r, d in out_lo] + [(r, z2 - d) for r, d in reversed(out_hi)]
    return {"bottom": bottom, "top": top, "fits": fits, "lo": lo, "hi": hi, "z1": z1, "z2": z2,
            "height": z2 + p[f"{top}_length"], "inner": inner, "outer": outer,
            "bore": 2 * min(r for r, _ in inner + [(lo["in_tip"], 0), (hi["in_tip"], 0)]),
            "widest": 2 * max(r for r, _ in outer + [(lo["out_tip"], 0), (hi["out_tip"], 0)])}


def check_adapter(p: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    fits = {side: hose_end(p, side)[0] for side in ("a", "b")}
    if "thread_out" in fits.values() or "thread_in" in fits.values():
        spec_errors, spec_warnings = validate_thread(_thread_spec(p))
        if spec_errors:
            return _result(spec_errors, spec_warnings)
        warnings += spec_warnings
        if "thread_in" in fits.values() and p["wall"] < _thread_spec(p).lead_in + 1.0:
            errors.append("An inside screw thread needs a wall of at least 1.8 mm.")
    lay = adapter_layout(p)
    if lay["bore"] < 4.0:
        errors.append("The air passage is under 4 mm; use a thinner wall or a larger end.")
    elif lay["bore"] < 0.6 * min(hose_end(p, side)[1] for side in ("a", "b")):
        warnings.append("The air passage is much narrower than the hose; a thinner wall keeps more suction.")
    if p["wall"] < 1.6:
        warnings.append("Walls under 1.6 mm can split when a hose is pushed on.")
    facts = [("Overall size", f"Ø{round(lay['widest'], 2):g} × {round(lay['height'], 2):g} mm"),
             ("Narrowest passage", _mm(lay["bore"]))]
    for side, label in (("a", "End A, opening / fully inserted"), ("b", "End B, opening / fully inserted")):
        if fits[side] in ("over", "inside"):
            r = lay["lo"] if side == lay["bottom"] else lay["hi"]
            key = "in" if fits[side] == "over" else "out"
            facts.append((label, _mm(2 * r[f"{key}_tip"], 2 * r[f"{key}_deep"])))
    return _result(errors, warnings, facts)


def _welded(mesh: MeshData) -> MeshData:
    """Merge thread samples that fall on the same float32 point and drop the empty triangles."""
    unique, inverse = np.unique(mesh.vertices, axis=0, return_inverse=True)
    if len(unique) == len(mesh.vertices):
        return mesh
    t = inverse.reshape(-1)[mesh.triangles]
    keep = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 2] != t[:, 0])
    return fp_mesh(unique, t[keep], mesh.part, mesh.interface_error_mm)


def _adapter_mesh(p: dict[str, Any]) -> MeshData:
    lay = adapter_layout(p)
    lo, hi, z1, z2, top = lay["lo"], lay["hi"], lay["z1"], lay["z2"], lay["height"]
    c = min(0.5, p["wall"] * 0.25)
    n = _segments(lay["widest"] / 2)
    b = _RevolvedMesh(n)
    density = 28
    thread_bottom = lay["fits"][lay["bottom"]] == "thread_in"
    thread_top = lay["fits"][lay["top"]] == "thread_out"

    # Outer side, going up.
    first = b.ring(lo["out_tip"] - c, 0.0)
    prev = b.ring(lo["out_tip"], c)
    b.join(first, prev)
    outer = lay["outer"]
    if thread_top:
        outer = outer[:-1]  # the threaded sheet brings its own first ring
    for r, z in outer:
        ring = b.ring(r, z)
        b.join(prev, ring)
        prev = ring
    if thread_top:
        s = _thread_spec(p)
        male = ThreadSurface(s, "male", z0=top, z_start=z2, z_end=top, lead_in_at="top")
        extra = [z2 + male.runout * f for f in (0.25, 0.5, 0.75, 1.0)]
        extra += [top - s.lead_in * f for f in (0.25, 0.5, 0.75, 1.0)]
        band_lo, band_hi = b.helical_band(male, z2, top, density, extra, upward=True)
        b.join(prev, band_lo)
        prev = band_hi
    else:
        for r, z in ((hi["out_tip"], top - c), (hi["out_tip"] - c, top)):
            ring = b.ring(r, z)
            b.join(prev, ring)
            prev = ring
    # Inner side, going down.
    points = [(hi["in_tip"] + c, top), (hi["in_tip"], top - c)] + list(reversed(lay["inner"]))
    if thread_top:
        points[:2] = [(hi["in_tip"], top)]
    if thread_bottom:
        points = points[:-1]
    for r, z in points:
        ring = b.ring(r, z)
        b.join(prev, ring)
        prev = ring
    if thread_bottom:
        s = _thread_spec(p)
        female = ThreadSurface(s, "female", z0=z1, z_start=0.0, z_end=z1, lead_in_at="bottom")
        extra = [s.lead_in * f for f in (0.25, 0.5, 0.75, 1.0)]
        extra += [z1 - female.runout * f for f in (0.25, 0.5, 0.75, 1.0)]
        band_lo, band_hi = b.helical_band(female, 0.0, z1, density, extra, upward=False)
        b.join(prev, band_hi)
        b.join(band_lo, first)
    else:
        for r, z in ((lo["in_tip"], c), (lo["in_tip"] + c, 0.0)):
            ring = b.ring(r, z)
            b.join(prev, ring)
            prev = ring
        b.join(prev, first)
    mesh = b.mesh("hose_adapter", _chord_error(lay["widest"] / 2, n))
    return _welded(mesh) if thread_bottom or thread_top else mesh


def _test_ring(p: dict[str, Any], side: str) -> MeshData | None:
    """Short ring with the same tip and deep diameters as one end."""
    fit = hose_end(p, side)[0]
    if fit not in ("over", "inside"):
        return None
    e = _end_radii(p, side)
    c = min(0.5, p["wall"] * 0.25)
    # Tip up: the tube is pushed in (or on) from the top.
    loop = [(e["out_deep"], 0.0), (e["out_tip"], _RING_HEIGHT - c), (e["out_tip"] - c, _RING_HEIGHT),
            (e["in_tip"] + c, _RING_HEIGHT), (e["in_tip"], _RING_HEIGHT - c), (e["in_deep"], 0.0)]
    return _solid(loop, e["out_deep"], f"test_ring_{side}")


def build_adapter(p: dict[str, Any]) -> list[dict[str, Any]]:
    parts = [fp_item("Hose adapter", _adapter_mesh(p), count=p["quantity"])]
    if p["test_rings"]:
        for side, name in (("a", "Test ring end A"), ("b", "Test ring end B")):
            ring = _test_ring(p, side)
            if ring is not None:
                parts.append(fp_item(name, ring))
    return parts


# ---------------------------------------------------------------------------
# Barbed tube joiner
# ---------------------------------------------------------------------------
def _barb(tube: float) -> tuple[float, float]:
    """(root radius, barb height) for a flexible tube with this inside diameter."""
    return tube / 2, min(1.5, max(0.35, 0.07 * tube))


def check_joiner(p: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings = ["Printed barbs are for air, drains and low-pressure water; do not use them on mains pressure."]
    bore = min(p["tube_a"], p["tube_b"]) - 2 * p["wall"]
    if bore < 1.0:
        errors.append("The passage is under 1 mm; use a thinner wall or a larger tube.")
    h = 2 * _joiner_end_length(p) + _joiner_middle(p)
    return _result(errors, warnings, [
        ("Overall size", f"Ø{round(2 * _joiner_flange(p), 2):g} × {round(h, 2):g} mm"),
        ("Narrowest passage", _mm(bore))])


def _joiner_end_length(p: dict[str, Any]) -> float:
    return p["barbs"] * p["barb_spacing"] + 1.5


def _joiner_flange(p: dict[str, Any]) -> float:
    return max(sum(_barb(p[k])) for k in ("tube_a", "tube_b")) + 1.5


def _joiner_middle(p: dict[str, Any]) -> float:
    flange = _joiner_flange(p)
    return 2.0 + sum(flange - _barb(p[k])[0] for k in ("tube_a", "tube_b"))


def build_joiner(p: dict[str, Any]) -> list[dict[str, Any]]:
    length, pitch, flange = _joiner_end_length(p), p["barb_spacing"], _joiner_flange(p)
    middle = _joiner_middle(p)
    total = 2 * length + middle

    def outer(tube: float) -> list[tuple[float, float]]:
        """Barbed profile from the tip (distance 0) to the flange root."""
        root, h = _barb(tube)
        tip = root - min(0.3, p["wall"] * 0.3)
        pts = [(tip, 0.0)]
        for i in range(int(p["barbs"])):
            z = (i + 1) * pitch
            pts += [(root + h, z - h), (root, z)]  # 45 degree back face, printable both ways
        pts.append((root, length))
        return pts

    a, b_ = outer(p["tube_a"]), outer(p["tube_b"])
    ra, rb = _barb(p["tube_a"])[0], _barb(p["tube_b"])[0]
    loop: list[tuple[Any, Any]] = list(a)
    loop += [(flange, length + flange - ra), (flange, length + flange - ra + 2.0)]
    loop += [(r, total - d) for r, d in reversed(b_)]
    ia, ib = p["tube_a"] / 2 - p["wall"], p["tube_b"] / 2 - p["wall"]
    loop += [(ib, total)]
    if abs(ia - ib) > 1e-6:
        # 45 degree bore step, centred in the flange.
        mid = total / 2
        half = min(abs(ia - ib), middle) / 2
        loop += [(ib, mid + half), (ia, mid - half)]
    loop += [(ia, 0.0)]
    return _item("Tube joiner", _solid(loop, flange, "tube_joiner"), p)


# ---------------------------------------------------------------------------
# Part definitions for the Functional parts designer
# ---------------------------------------------------------------------------
def _num(key: str, label: str, default: float, low: float, high: float, step: float,
         unit: str = "mm", **extra) -> dict[str, Any]:
    return {"key": key, "label": label, "type": "number", "default": default,
            "min": low, "max": high, "step": step, "unit": unit, **extra}


def _pick(key: str, label: str, default: str, options, **extra) -> dict[str, Any]:
    return {"key": key, "label": label, "type": "select", "default": default,
            "options": [list(o) if isinstance(o, tuple) else [o, o] for o in options], **extra}


def _flag(key: str, label: str, default: bool, **extra) -> dict[str, Any]:
    return {"key": key, "label": label, "type": "toggle", "default": default, **extra}


_COPIES = {"key": "quantity", "label": "Copies", "type": "integer", "default": 1, "min": 1, "max": 50,
           "group": "Quantity"}
_CUSTOM = ("custom", "Custom")
_SCREW = _pick("screw", "Screw size", "M4", [*SCREW_HOLES, _CUSTOM])
_HOLE = _num("hole", "Hole diameter", 4.5, 1.0, 100.0, 0.1, show_if={"screw": "custom"})
_EXTRA = _num("hole_extra", "Extra hole clearance", 0.2, 0.0, 2.0, 0.05,
              hint="Printed holes come out slightly small. Increase this if the screw is tight.")
_FITS = [("over", "Slides over it (measure the outside)"), ("inside", "Goes inside it (measure the inside)")]
_ENDS = [*((key, label) for key, (label, _, _) in HOSE_ENDS.items()), ("custom", "Custom (measured)")]
_THREADED = {"show_if": {"b_size": ["thread_out", "thread_in"]}, "group": "Screw thread"}
_SOLID_SLICER = {"spiral_mode": "0", "wall_loops": "5", "sparse_infill_density": "40%"}
_HOSE_SLICER = {"spiral_mode": "0", "wall_loops": "5"}

SPACER_PARTS: list[dict[str, Any]] = [
    {
        "id": "spacer", "family": "Spacers & washers", "name": "Spacer",
        "hint": "Round or hexagonal sleeve for a screw.",
        "icon": '<path d="M14 10h20v28H14zM20 10v28M28 10v28"/>', "slicer": _SOLID_SLICER,
        "fields": [
            _SCREW, _HOLE, _EXTRA,
            _pick("shape", "Shape", "round", [("round", "Round"), ("hex", "Hexagon")]),
            _num("outer", "Outer diameter", 10.0, 3.0, 150.0, 0.5),
            _num("length", "Length", 10.0, 1.0, 200.0, 0.5), _COPIES,
        ],
        "check": check_spacer, "build": build_spacer,
    },
    {
        "id": "washer", "family": "Spacers & washers", "name": "Washer",
        "hint": "Standard or custom flat washer.",
        "icon": '<path d="M24 10a14 14 0 1 0 .01 0zM24 18a6 6 0 1 0 .01 0z"/>', "slicer": _SOLID_SLICER,
        "fields": [
            _pick("style", "Washer type", "normal",
                  [("normal", "Normal (ISO 7089)"), ("large", "Large (ISO 7093)"), _CUSTOM]),
            _pick("washer_screw", "Screw size", "M4", list(WASHERS_NORMAL),
                  show_if={"style": ["normal", "large"]}),
            _num("hole", "Hole diameter", 4.3, 1.0, 150.0, 0.1, show_if={"style": "custom"}),
            _num("outer", "Outer diameter", 12.0, 3.0, 200.0, 0.5, show_if={"style": "custom"}),
            _EXTRA, _num("thickness", "Thickness", 1.6, 0.4, 20.0, 0.1), _COPIES,
        ],
        "check": check_washer, "build": build_washer,
    },
    {
        "id": "countersunk_washer", "family": "Spacers & washers", "name": "Countersunk washer",
        "hint": "Cup for a flat-head screw, so the head sits flush.",
        "icon": '<path d="M8 16h32v16H8zM12 16l8 10v6M36 16l-8 10v6"/>', "slicer": _SOLID_SLICER,
        "fields": [
            _SCREW, _HOLE,
            _num("head", "Screw head diameter", 9.0, 2.0, 60.0, 0.1, show_if={"screw": "custom"}),
            _pick("cone", "Head angle", "90", [("90", "90° (metric)"), ("82", "82° (US)")]), _EXTRA,
            _num("rim", "Rim around the head", 2.0, 0.8, 20.0, 0.1),
            _num("floor", "Material under the cone", 1.0, 0.4, 20.0, 0.1), _COPIES,
        ],
        "check": check_cup_washer, "build": build_cup_washer,
    },
    {
        "id": "angled_spacer", "family": "Spacers & washers", "name": "Angled spacer",
        "hint": "Wedge-shaped spacer for a sloped surface.",
        "icon": '<path d="M10 36V24l28-10v22zM20 36V20M28 36V18"/>', "slicer": _SOLID_SLICER,
        "fields": [
            _SCREW, _HOLE, _EXTRA, _num("outer", "Outer diameter", 14.0, 4.0, 150.0, 0.5),
            _num("low_side", "Height at the low side", 3.0, 0.8, 100.0, 0.1),
            _num("angle", "Slope", 10.0, 0.0, 45.0, 0.5, "°"), _COPIES,
        ],
        "check": check_angled, "build": build_angled,
    },
    {
        "id": "bushing", "family": "Spacers & washers", "name": "Bushing",
        "hint": "Makes a large hole fit a smaller shaft or bolt.",
        "icon": '<path d="M8 34h32v5H8zM15 34V10h18v24M20 39V10M28 39V10"/>', "slicer": _SOLID_SLICER,
        "fields": [
            _num("fits_hole", "Hole it goes into", 12.0, 3.0, 150.0, 0.1),
            _num("shaft", "Shaft that goes through", 8.0, 1.0, 145.0, 0.1),
            _num("clearance", "Clearance", 0.2, 0.0, 1.0, 0.05),
            _num("length", "Length", 10.0, 1.0, 200.0, 0.5),
            _flag("flange", "Flange", True),
            _num("flange_diameter", "Flange diameter", 18.0, 4.0, 200.0, 0.5, show_if={"flange": True}),
            _num("flange_thickness", "Flange thickness", 2.0, 0.6, 20.0, 0.1, show_if={"flange": True}),
            _COPIES,
        ],
        "check": check_bushing, "build": build_bushing,
    },
    {
        "id": "hose_adapter", "family": "Hose adapters", "name": "Hose and vacuum adapter",
        "hint": "Joins two hoses, tubes or tool ports of different diameters.",
        "icon": '<path d="M8 40V28l8-8V8h16v12l8 8v12zM8 28h32M16 20h16"/>', "slicer": _HOSE_SLICER,
        "fields": [
            _pick("a_size", "Connects to", "shop_2_5_over", _ENDS, group="End A", wide=True),
            _pick("a_fit", "Fit", "over", _FITS, group="End A", wide=True, show_if={"a_size": "custom"}),
            _num("a_diameter", "Measured diameter", 50.0, 8.0, 200.0, 0.1,
                 group="End A", show_if={"a_size": "custom"}),
            _num("a_length", "Length", 30.0, 10.0, 100.0, 1.0, group="End A"),
            _pick("b_size", "Connects to", "tool_35_over",
                  [*_ENDS, ("thread_out", "Screw thread, outside"), ("thread_in", "Screw thread, inside")],
                  group="End B", wide=True),
            _pick("b_fit", "Fit", "over", _FITS, group="End B", wide=True, show_if={"b_size": "custom"}),
            _num("b_diameter", "Measured diameter", 35.0, 8.0, 200.0, 0.1,
                 group="End B", show_if={"b_size": "custom"}),
            _num("b_length", "Length", 25.0, 10.0, 100.0, 1.0, group="End B"),
            _num("thread_diameter", "Thread diameter", 40.0, 16.0, 200.0, 0.5, **_THREADED),
            _num("thread_pitch", "Thread pitch", 4.0, 1.5, 10.0, 0.5, **_THREADED),
            _num("thread_clearance", "Thread clearance", 0.25, 0.05, 0.8, 0.05, **_THREADED),
            _num("wall", "Wall thickness", 2.4, 1.2, 8.0, 0.1, group="Fit"),
            _num("clearance", "Fit clearance", 0.4, 0.0, 2.0, 0.1, group="Fit",
                 hint="Increase this if the end won't start on the hose."),
            _num("taper", "Grip taper", 0.8, 0.0, 4.0, 0.1, group="Fit",
                 hint="Increase this if the hose is loose when fully pushed in."),
            _num("transition", "Shortest transition", 10.0, 2.0, 100.0, 1.0, group="Fit"),
            _flag("stop", "Stop ridge for the hose", True, group="Fit"),
            _flag("test_rings", "Add test rings", False, group="Fit",
                  hint="Short rings to try the fit before you print the whole adapter."),
            _COPIES,
        ],
        "presets": [
            {"name": "Shop vac to 35 mm tool port", "params": {}},
            {"name": "Shop vac to household tube", "params": {"b_size": "house_35_over"}},
            {"name": "Household 35 mm to 32 mm", "params": {"a_size": "house_35_over", "b_size": "house_32_over"}},
            {"name": "Shop vac to screw thread", "params": {"b_size": "thread_out"}},
        ],
        "check": check_adapter, "build": build_adapter,
    },
    {
        "id": "tube_joiner", "family": "Hose adapters", "name": "Barbed tube joiner",
        "hint": "Joins two soft tubes of the same or different sizes.",
        "icon": '<path d="M19 6h10l3 6h-3l3 6h-3v3h7v6h-7v3h3l-3 6 3 6H16l3-6-3-6h3v-3h-7v-6h7v-3h-3l3-6h-3z"/>', "slicer": _HOSE_SLICER,
        "fields": [
            _num("tube_a", "Tube A inside diameter", 8.0, 3.0, 60.0, 0.1),
            _num("tube_b", "Tube B inside diameter", 6.0, 3.0, 60.0, 0.1),
            _num("wall", "Wall thickness", 1.2, 0.8, 5.0, 0.1),
            {"key": "barbs", "label": "Barbs per side", "type": "integer", "default": 3, "min": 1, "max": 6},
            _num("barb_spacing", "Barb spacing", 4.0, 3.0, 12.0, 0.5), _COPIES,
        ],
        "check": check_joiner, "build": build_joiner,
    },
]
