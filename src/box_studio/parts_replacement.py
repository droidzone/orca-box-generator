"""Replacement parts: furniture feet, leg caps, tube and hole plugs, battery covers.

Every part is made to measured sizes and prints without supports in the orientation
it is built in; only the flat tab of a battery cover may need them.  Cross sections
are round or rounded rectangles, described by ``_section`` as a function of an offset.
"""

from __future__ import annotations

import math
from typing import Any, Callable, Sequence

from .parts_core import fp_item, fp_msg, fp_pose
from .parts_hardware import SCREWS, STRONG_SLICER
from .parts_solid import FpPiece, FpSolid, fp_arc, fp_circle_segments, fp_move, fp_strip

# across flats, head height, clearance hole (ISO 4014/4017; the M10 pocket also takes DIN 933 heads)
_BOLTS = {"M5": (8.0, 3.5, 5.5), "M6": (10.0, 4.0, 6.6), "M8": (13.0, 5.3, 9.0), "M10": (17.0, 6.4, 11.0)}
_SKIN = 0.8  # thickness of the cover where the clips of a hole plug are rooted, mm
Loop = list[tuple[float, float]]


def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _choice(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": options, **kw}


def _toggle(key, label, default, **kw):
    return {"key": key, "label": label, "type": "toggle", "default": default, **kw}


def _copies(default):
    return {"key": "quantity", "label": "Copies", "type": "integer", "default": default, "min": 1, "max": 50,
            "group": "Quantity"}


# Cross sections -------------------------------------------------------------------
def _section_fields(group, diameter, width, length, radius, labels=("Outer diameter", "Outer width", "Outer length"),
                    lo=8.0, hi=150.0, hint=""):
    more = {"group": group, **({"hint": hint} if hint else {})}
    return [
        _choice("shape", "Shape", "round", [["round", "Round"], ["rect", "Rectangle"]], group=group),
        _num("diameter", labels[0], diameter, lo, hi, 0.1, show_if={"shape": "round"}, **more),
        _num("width", labels[1], width, lo, hi, 0.1, show_if={"shape": "rect"}, **more),
        _num("length", labels[2], length, lo, hi, 0.1, show_if={"shape": "rect"}, group=group),
        _num("corner", "Corner radius", radius, 0.0, 40.0, 0.5, show_if={"shape": "rect"}, group=group),
    ]


def _size(p) -> tuple[float, float]:
    return (p["diameter"], p["diameter"]) if p["shape"] == "round" else (p["width"], p["length"])


def _section(p, inset: float = 0.0) -> Callable[[float], Loop]:
    """Outline of the section as a function of an outward offset.

    All outlines have matching corners and parallel edges, so any two of them span a
    convex solid with flat faces.  ``inset``: base section is this much smaller.
    """
    w, d = _size(p)
    if p["shape"] == "round":
        n = fp_circle_segments(w / 2 + 2)
        ring = [(math.cos(2 * math.pi * (i + 0.5) / n), math.sin(2 * math.pi * (i + 0.5) / n)) for i in range(n)]
        return lambda g: [((w / 2 - inset + g) * c, (w / 2 - inset + g) * s) for c, s in ring]
    w, d = w - 2 * inset, d - 2 * inset
    r = min(max(p["corner"] - inset, 0.3), min(w, d) / 2 - 0.3)
    m = max(3, fp_circle_segments(r) // 8)

    def outline(g: float) -> Loop:
        k = max(r + g, 0.3)
        x, y = w / 2 + g - k, d / 2 + g - k
        return [(cx + k * math.cos(math.radians(a + 90 * i / m)), cy + k * math.sin(math.radians(a + 90 * i / m)))
                for cx, cy, a in ((x, y, 0), (-x, y, 90), (-x, -y, 180), (x, -y, 270)) for i in range(m + 1)]
    return outline


def _sweep(bottom: Loop, lo: float | Sequence[float], top: Loop, hi: float) -> list[FpPiece]:
    """Convex solid between two matching outlines; ``lo`` may be a height per corner."""
    heights = [lo] * len(bottom) if isinstance(lo, (int, float)) else list(lo)
    a = [(x, y, z) for (x, y), z in zip(bottom, heights)]
    b = [(x, y, hi) for x, y in top]
    n = len(a)
    return [FpPiece([a[::-1], b] + [[a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]] for i in range(n)])]


def _overall(x: float, y: float, z: float, is_round: bool = False):
    return ("Overall size", f"Ø{x:.4g} × {z:.4g} mm" if is_round else f"{x:.4g} × {y:.4g} × {z:.4g} mm")


def _ribbed_insert(s: FpSolid, outline, z0: float, length: float, squeeze: float, half: float) -> float:
    """Core with ribs that bend when pushed into a bore (``outline(0)``); returns the core's offset."""
    rise = min(1.2, 0.25 * half)
    core, tip = -rise, -min(rise + 0.8, 0.6 * half)
    top = z0 + length
    s.add(_sweep(outline(core), z0 - 0.5, outline(core), top - 1), _sweep(outline(core), top - 1, outline(tip), top))
    reach = rise + squeeze
    slope = min(2 * reach, length - 2.4 - reach)
    rib = reach + 0.6 + slope  # 45 degree underside, edge, slope towards the tip
    room = length - 1.8 - rib
    count = 1 + max(0, int(room / (rib + 0.6)))
    for k in range(count):
        z = z0 + 0.8 + (room * k / (count - 1) if count > 1 else 0)
        s.add(_sweep(outline(core), z, outline(squeeze), z + reach),
              _sweep(outline(squeeze), z + reach, outline(squeeze), z + reach + 0.6),
              _sweep(outline(squeeze), z + reach + 0.6, outline(core), z + rib))
    return core


# Furniture and appliance foot -------------------------------------------------------
def _foot_layout(p):
    """Height taken by the fastener head and its radius (zero without a pocket)."""
    if p["fastening"] == "screw":
        hole, head = SCREWS[p["screw"]]
        return ((head - hole) / 2 if p["countersunk"] else 0.0) + 2.5, head / 2 + 0.3
    if p["fastening"] == "bolt":
        flats, height, _ = _BOLTS[p["bolt"]]
        return height + 0.5, (flats + 0.3) / 2 / math.cos(math.pi / 6)
    return 0.0, 0.0


def _pad_rim(p) -> float:
    """Inset of the pad recess: 1.6 mm of rim where the tapered foot is narrowest."""
    return 1.6 + p["taper"] * p["pad"] / max(p["height"] - 1, 1)


def _foot_check(p):
    errors, warnings = [], []
    w, d = _size(p)
    half, H = min(w, d) / 2, p["height"]
    pocket, r = _foot_layout(p)
    pad = p["pad"] if p["fastening"] != "peg" else 0.0
    if p["taper"] > H - 1:
        errors.append(fp_msg("The taper is too strong for this height. Use at most {n} mm.", n=H - 1))
    if half - p["taper"] < 4:
        errors.append("The foot becomes too narrow at the top. Use less taper.")
    if pocket:
        need = p["seat"] + pocket + pad
        if H < need:
            errors.append(fp_msg("Make the foot at least {n} mm high for this fastener.", n=math.ceil(need * 2) / 2))
        wall = half - p["taper"] * (1 - min(1, p["seat"] / H)) - r
        if wall < 2 or (pad and half - _pad_rim(p) - r < 0.8):
            errors.append("The foot is too narrow for this fastener.")
    if p["fastening"] == "peg" and p["peg"] / 2 > half - p["taper"] - 1:
        errors.append("The foot must be wider than the hole it plugs into.")
    if pad and H - pad < 2:
        errors.append("The pad recess is too deep for this foot.")
    if H > 1.5 * min(w, d):
        warnings.append("This foot is tall and narrow. It may tip or break when the furniture is pushed.")
    if H > 25:
        warnings.append("Test the part with a small load before you rely on it.")
    total = H + (p["peg_length"] if p["fastening"] == "peg" else 0)
    return {"errors": errors, "warnings": warnings, "facts": [_overall(w, d, total, p["shape"] == "round")]}


def _foot_build(p):
    """Printed mounting side down, so the screw pocket and pad recess open upwards.
    A foot with a peg stands on its floor side instead."""
    s, outline = FpSolid(), _section(p)
    H, taper, edge = p["height"], p["taper"], min(1.0, p["height"] / 4)
    if p["fastening"] == "peg":
        s.add(_sweep(outline(-edge), 0, outline(0), edge), _sweep(outline(0), edge, outline(-taper), H))
        peg = {"shape": "round", "diameter": p["peg"]}
        _ribbed_insert(s, _section(peg), H, p["peg_length"], p["squeeze"], p["peg"] / 2)
        return [fp_item("Foot", s.mesh("foot"), count=p["quantity"])]
    s.add(_sweep(outline(-taper), 0, outline(0), H - edge), _sweep(outline(0), H - edge, outline(-edge), H))
    if p["pad"] > 0:
        rim = outline(-_pad_rim(p))
        s.cut(_sweep(rim, H - p["pad"], rim, H + 1))
    seat = p["seat"]
    if p["fastening"] == "screw":
        hole, head = SCREWS[p["screw"]]
        sink = (head - hole) / 2 if p["countersunk"] else 0.0
        s.cut(s.cylinder("z", (0, 0), hole / 2, -1, H + 1))
        if sink:
            s.cut(s.cone("z", (0, 0), hole / 2, head / 2 + 0.3, seat, seat + sink))
        s.cut(s.cylinder("z", (0, 0), head / 2 + 0.3, seat + sink, H + 1))
    elif p["fastening"] == "bolt":
        r, hole = _foot_layout(p)[1], _BOLTS[p["bolt"]][2]
        hexagon = [(r * math.cos(k * math.pi / 3), r * math.sin(k * math.pi / 3)) for k in range(6)]
        s.cut(s.cylinder("z", (0, 0), hole / 2, -1, H + 1), s.prism("z", hexagon, seat, H + 1))
    return [fp_item("Foot", s.mesh("foot"), count=p["quantity"], assembled=fp_pose(ry=180, move=(0, 0, H)))]


# Leg cap ----------------------------------------------------------------------------
def _cap_layout(p):
    """Heights and the slanted outline: the leg leans towards +X as it goes up."""
    a = math.radians(p["tilt"])
    outline, half = _section(p), _size(p)[0] / 2 + p["clearance"]
    drop = 0.0 if p["level_cut"] else 2 * half * math.sin(a)  # end of a square-cut leg, high side

    def at(g: float, z: float) -> Loop:
        return [(x / math.cos(a) + z * math.tan(a), y) for x, y in outline(g)]

    def leg_end(g: float):
        """(outline, heights) where a leg with offset g ends inside the cap."""
        heights = [p["base"] + (0.0 if p["level_cut"] else (half - x) * math.sin(a)) for x, _ in outline(g)]
        return [(x / math.cos(a) + z * math.tan(a), y) for (x, y), z in zip(outline(g), heights)], heights

    return at, leg_end, p["base"] + drop + p["depth"] * math.cos(a)


def _cap_check(p):
    errors, warnings = [], []
    w, d = _size(p)
    height = _cap_layout(p)[2]
    if p["base"] + p["flare"] > height - 2:
        errors.append("The wider base is taller than the cap. Make it narrower or the cap taller.")
    if p["material"] == "rigid" and p["clearance"] < 0:
        warnings.append("A rigid cap cannot stretch. Use a clearance of 0 mm or more.")
    if p["material"] == "flexible" and p["clearance"] > 0.1:
        warnings.append("A flexible cap this loose will fall off. Use a clearance below 0 mm.")
    if p["depth"] < 0.5 * min(w, d) and p["depth"] < 15:
        warnings.append("A cap this short comes off easily. Make it reach further up the leg.")
    grow = 2 * (p["clearance"] + p["wall"] + p["flare"])
    a = math.radians(p["tilt"])
    length = (w + grow) / math.cos(a) + (height * math.tan(a) if not p["flare"] else 0)
    if p["tilt"] or p["shape"] == "rect":
        facts = [("Floor size", f"{(w + grow) / math.cos(a):.4g} × {d + grow:.4g} mm")]
    else:
        facts = [("Floor size", f"Ø{w + grow:.4g} mm")]
    if length > 250:
        warnings.append("This part may be too large for the printer.")
    return {"errors": errors, "warnings": warnings, "facts": facts + [("Total height", f"{height:.4g} mm")]}


def _cap_build(p):
    at, leg_end, H = _cap_layout(p)
    fit, sleeve = p["clearance"], p["clearance"] + p["wall"]
    foot, base, edge = sleeve + p["flare"], p["base"], min(0.6, p["base"] / 3)
    s = FpSolid()
    s.add(_sweep(at(foot - edge, 0), 0, at(foot, edge), edge))
    if p["flare"] > 0:
        s.add(_sweep(at(foot, edge), edge, at(foot, base), base),
              _sweep(at(foot, base), base, at(sleeve, base + p["flare"]), base + p["flare"]),
              _sweep(at(sleeve, base + p["flare"]), base + p["flare"], at(sleeve, H), H))
    else:
        s.add(_sweep(at(sleeve, edge), edge, at(sleeve, H), H))
    s.cut(_sweep(*leg_end(fit), at(fit, H + 1), H + 1))
    lead = min(0.8, p["wall"] * 0.4)
    s.cut(_sweep(at(fit, H - lead), H - lead, at(fit + 1.25 * lead, H + 0.25 * lead), H + 0.25 * lead))
    leg = FpSolid().add(_sweep(*leg_end(min(0.0, fit)), at(min(0.0, fit), H + 40), H + 40))
    return [fp_item("Leg cap", s.mesh("leg_cap"), count=p["quantity"]),
            fp_item("Leg", leg.mesh("leg"), reference=True, color="#a9885f")]


# Tube plug --------------------------------------------------------------------------
def _tube_check(p):
    errors, warnings = [], []
    w, d = _size(p)
    bore = min(w, d) - 2 * p["tube_wall"]
    if bore < 5:
        errors.append("The opening of the tube is under 5 mm. Check the wall thickness.")
    if p["squeeze"] > 0.06 * bore:
        warnings.append("This is a lot of squeeze for a small tube. The plug may not go in.")
    facts = [_overall(w + 2 * p["overlap"], d + 2 * p["overlap"], p["head"] + p["insert"], p["shape"] == "round")]
    inside = f"Ø{bore:.4g} mm" if p["shape"] == "round" else f"{w - 2 * p['tube_wall']:.4g} × {d - 2 * p['tube_wall']:.4g} mm"
    return {"errors": errors, "warnings": warnings, "facts": facts + [("Inside of the tube", inside)]}


def _tube_build(p):
    """Printed with the visible side on the bed."""
    s, outside, bore = FpSolid(), _section(p), _section(p, p["tube_wall"])
    w, d = _size(p)
    half, head, extra = min(w, d) / 2 - p["tube_wall"], p["head"], p["overlap"]
    top, edge = head + p["insert"], min(p["bevel"], head - 0.6)
    if edge > 0.05:
        s.add(_sweep(outside(extra - edge), 0, outside(extra), edge))
    s.add(_sweep(outside(extra), edge if edge > 0.05 else 0, outside(extra), head))
    core = _ribbed_insert(s, bore, head, p["insert"], p["squeeze"], half)
    if half + core > 5:  # hollow, so the ribs can give and the plug prints quickly
        s.cut(_sweep(bore(core - 2.4), head, bore(core - 2.4), top + 1))
    if p["slots"] and half + core > 3:
        reach = max(w, d)
        s.cut(s.box(-reach, reach, -0.75, 0.75, head + 1, top + 1), s.box(-0.75, 0.75, -reach, reach, head + 1, top + 1))
    tube = FpSolid().add(_sweep(outside(0), head, outside(0), top + 15))
    tube.cut(_sweep(bore(0), head - 1, bore(0), top + 16), tube.box(-200, 200, -200, 0, head - 1, top + 16))
    flip = fp_pose(rx=180, move=(0, 0, top + 15))
    return [fp_item("Tube plug", s.mesh("tube_plug"), count=p["quantity"], assembled=flip),
            fp_item("Tube, cut open", _on_bed(tube, head), reference=True, color="#8d99a6",
                    assembled=flip @ fp_pose(move=(0, 0, head)))]


def _on_bed(s: FpSolid, z: float):
    """Mesh of a solid whose lowest point is at height z, moved down to the bed."""
    moved = FpSolid()
    for solid, piece in s._pieces:
        (moved.add if solid else moved.cut)(fp_move([piece], fp_pose(move=(0, 0, -z))))
    return moved.mesh("reference")


# Hole plug --------------------------------------------------------------------------
def _hole_layout(p):
    gap, catch = p["clearance"], p["catch"]
    back = p["head"] + p["panel"] + 0.1         # where the clips start to spread
    apex = back + gap + catch                   # widest point, 45 degrees further
    top = apex + 0.4 + 1.6 * (gap + catch + 0.4)
    bend = 150 * p["clip"] * catch / (apex - _SKIN) ** 2  # outer fibre of a cantilever, percent
    return back, apex, top, bend


def _hole_check(p):
    errors, warnings = [], []
    w, d = _size(p)
    _, _, top, bend = _hole_layout(p)
    room = min(w, d) / 2 - p["clearance"] - p["clip"]
    if room < 1.5 + p["catch"] or (p["shape"] == "rect" and min(w, d) - 2 * _corner_cut(p) < 4):
        errors.append("The hole is too small for spring clips. Use the tube plug instead.")
    if bend > 3:
        warnings.append(fp_msg("The clips bend about {strain} %. Print them in TPU, or make them thinner or the catch smaller.",
                               strain=round(bend, 1)))
    grow = 2 * p["overlap"]
    return {"errors": errors, "warnings": warnings,
            "facts": [_overall(w + grow, d + grow, top, p["shape"] == "round"),
                      ("Room needed behind the panel", f"{top - p['head'] - p['panel']:.3g} mm")]}


def _corner_cut(p) -> float:
    return min(max(p["corner"], 0.3), min(_size(p)) / 2 - 0.3) + 1.5


def _hole_build(p):
    """Printed with the visible side on the bed.  The clips are rooted deep in the cover,
    inside a groove, which makes them longer and softer."""
    s, outline = FpSolid(), _section(p)
    w, d = _size(p)
    back, apex, top, _ = _hole_layout(p)
    head, gap, catch, inner = p["head"], p["clearance"], p["catch"], -p["clearance"] - p["clip"]
    edge = min(0.8, head / 3)
    s.add(_sweep(outline(p["overlap"] - edge), 0, outline(p["overlap"]), edge),
          _sweep(outline(p["overlap"]), edge, outline(p["overlap"]), head))
    s.cut(_sweep(outline(0.5), _SKIN, outline(0.5), head + 1))
    s.add(_sweep(outline(-gap), _SKIN - 0.4, outline(-gap), back),
          _sweep(outline(-gap), back, outline(catch), apex),
          _sweep(outline(catch), apex, outline(catch), apex + 0.4),
          _sweep(outline(catch), apex + 0.4, outline(-gap - 0.4), top))
    s.cut(_sweep(outline(inner), _SKIN, outline(inner), top + 1))
    for reach, z0, z1 in ((0.3, _SKIN, head + 0.01), (catch + 1, head, top + 1)):
        if p["shape"] == "round":
            for k in range(2 if w < 30 else 4):
                slit = s.box(-w / 2 - reach, w / 2 + reach, -0.75, 0.75, z0, z1)
                s.cut(fp_move(slit, fp_pose(rz=k * (90 if w < 30 else 45))))
        else:
            c = _corner_cut(p)
            for x in (-1, 1):
                for y in (-1, 1):
                    xs, ys = sorted((x * (w / 2 - c), x * (w / 2 + reach))), sorted((y * (d / 2 - c), y * (d / 2 + reach)))
                    s.cut(s.box(*xs, *ys, z0, z1))
    if min(w, d) / 2 + inner - 1.2 > 1.5:  # fill the middle of the cover again
        s.add(_sweep(outline(inner - 1.2), _SKIN - 0.4, outline(inner - 1.2), head))
    panel = FpSolid()
    x, y = w / 2 + p["overlap"] + 8, d / 2 + p["overlap"] + 8
    panel.add(panel.box(-x, x, 0, y, 0, p["panel"])).cut(_sweep(outline(0), -1, outline(0), p["panel"] + 1))
    flip = fp_pose(rx=180, move=(0, 0, top))
    return [fp_item("Hole plug", s.mesh("hole_plug"), count=p["quantity"], assembled=flip),
            fp_item("Panel, cut open", panel.mesh("panel"), reference=True, color="#8d99a6",
                    assembled=flip @ fp_pose(move=(0, 0, head)))]


# Battery cover ------------------------------------------------------------------------
def _cover_layout(p):
    t, gap = p["latch_thickness"], p["latch_gap"]
    centre = max(p["thickness"], p["edge"]) + p["latch_height"] - t - gap / 2  # of the U bend
    arm = max(1.0, centre - p["thickness"])
    bend = 75 * t * (p["catch"] + p["clearance"]) / arm ** 2  # both arms of the U share the travel, percent
    tab_under = p["edge"] + 0.2
    tab_top = tab_under + (p["tab_length"] if p["tab_slope"] else 0) + p["tab_thickness"]
    top = max(p["thickness"], tab_top)
    if p["fastening"] == "clip":
        top = max(top, centre + gap / 2 + t)
    elif p["fastening"] == "screw":
        top = max(top, _boss_height(p))
    return centre, bend, tab_under, tab_top, top


def _boss_height(p) -> float:
    return p["screw_diameter"] * 0.5 + 1.4  # 90 degree countersink of twice the hole, and its floor


def _tab_centres(p) -> list[float]:
    n, w = p["tabs"], p["width"]
    side = w / 2 - max(2.0, 0.12 * w) - p["tab_width"] / 2
    return [0.0] if n == 1 else [side * (2 * k / (n - 1) - 1) for k in range(n)]


def _cover_check(p):
    errors, warnings = [], []
    w, length = p["width"], p["length"]
    _, bend, _, _, top = _cover_layout(p)
    centres = _tab_centres(p)
    if (w - p["tab_width"]) / 2 < 0.5 or (len(centres) > 1 and centres[1] - centres[0] < p["tab_width"] + 1):
        errors.append("The tabs do not fit side by side. Use fewer or narrower tabs.")
    if p["fastening"] == "clip":
        if p["latch_width"] > w - 6:
            errors.append(fp_msg("The latch must be at least 6 mm narrower than the cover. Use at most {n} mm.", n=w - 6))
        if p["latch_height"] < 2 * p["latch_thickness"] + p["latch_gap"] + 2:
            errors.append(fp_msg("The latch needs a height of at least {n} mm to bend.",
                                 n=math.ceil(2 * p["latch_thickness"] + p["latch_gap"] + 2)))
        if p["latch_gap"] < p["catch"] + p["clearance"] + 0.3:
            errors.append("The latch gap is too small to press the latch in.")
        if bend > 2:
            warnings.append(fp_msg("The latch bends about {strain} % and may snap. Make it taller or thinner.",
                                   strain=round(bend, 1)))
    elif p["fastening"] == "screw" and 2 * p["screw_diameter"] + 4 > w:
        errors.append("The cover is too narrow for this screw.")
    if not p["tab_slope"]:
        warnings.append("Flat tabs hang in the air while printing. Turn on supports in the slicer.")
    size = f"{w - 2 * p['clearance']:.4g} × {length - 2 * p['clearance']:.4g} mm"
    return {"errors": errors, "warnings": warnings,
            "facts": [("Plate size", size), ("Room needed inside the case", f"{top - p['thickness']:.3g} mm")]}


def _cover_build(p):
    """Outside of the cover on the bed; Y runs from the tabs (0) to the latch."""
    s, gap, T = FpSolid(), p["clearance"], p["thickness"]
    W, L = p["width"] - 2 * gap, p["length"] - 2 * gap
    plate = _section({"shape": "rect", "width": W, "length": L, "corner": p["corner"]})(0)
    plate = [(x, y + L / 2) for x, y in plate]
    s.add(_sweep(plate, 0, plate, T))
    centre, _, under, tab_top, _ = _cover_layout(p)
    if p["grip"]:
        for k in range(4):
            y = L * 0.7 - 2.4 * k
            s.cut(s.box(-W * 0.2, W * 0.2, y - 0.6, y + 0.6, -1, 0.5))
    reach, tw = p["tab_length"] + gap, p["tab_width"]
    slope = p["tab_length"] if p["tab_slope"] else 0.0
    root = T - 0.4 if tab_top > T + 0.3 else under  # a tab behind a thin edge can sit inside a thick cover
    side = [(4, root), (4, tab_top), (-reach, tab_top), (-reach, under + slope), (-gap, under), (0, under), (0, root)]
    if abs(under - root) < 1e-3:
        side = side[:-1]
    for x in _tab_centres(p):
        s.add(s.prism("x", side, x - tw / 2, x + tw / 2))
    if p["fastening"] == "clip":
        t, slot, half = p["latch_thickness"], p["latch_gap"], p["latch_width"] / 2
        inner, outer, r = L - 1.5 * t - slot, L - t / 2, (t + slot) / 2
        s.cut(s.box(-half - 0.5, half + 0.5, L - t - slot, L + 1, -1, T + 1))
        path = [(inner, 0), (inner, centre)] + fp_arc((inner + outer) / 2, centre, r, 180, 0)[1:] + [(outer, 0)]
        s.add(s.prism("x", fp_strip(path, t, round_ends=False), -half, half))
        z, out = p["edge"] + 0.15, gap + p["catch"]
        s.add(s.prism("x", [(L - t / 2, z), (L, z), (L + out, z + out / 2), (L + out, z + out / 2 + 0.5),
                            (L, z + 1.5 * out + 1.2), (L - t / 2, z + 1.5 * out + 1.2)], -half, half))
    elif p["fastening"] == "screw":
        hole, boss = p["screw_diameter"] / 2 + 0.2, p["screw_diameter"] + 2
        y = L - boss
        s.add(s.cylinder("z", (0, y), boss, T - 0.4, max(T, _boss_height(p))))
        s.cut(s.cylinder("z", (0, y), hole, -1, 30),
              s.cone("z", (0, y), p["screw_diameter"] + 0.2 + 0.3, hole, -0.3, p["screw_diameter"] - hole + 0.2))
    case = FpSolid()
    x, far = p["width"] / 2 + 8, p["length"] - gap
    case.add(case.box(-x, x, -gap - 8, far + 8, 0, p["edge"]))
    case.cut(case.box(-p["width"] / 2, p["width"] / 2, -gap, far, -1, p["edge"] + 1))
    return [fp_item("Battery cover", s.mesh("battery_cover"), count=p["quantity"]),
            fp_item("Case around the opening", case.mesh("case"), reference=True, color="#8d99a6")]


# Definitions --------------------------------------------------------------------------
_FAMILY = "Replacement parts"
_SQUEEZE_HINT = "How much the ribs are wider than the opening on each side. Raise it if the part is loose."
_CLIP = {"show_if": {"fastening": "clip"}, "group": "Latch"}

REPLACEMENT_PARTS: list[dict[str, Any]] = [
    {
        "id": "furniture_foot", "family": _FAMILY, "name": "Furniture and appliance foot",
        "hint": "Foot for a cabinet, appliance or speaker: screwed, bolted, plugged in or glued.",
        "icon": '<path d="M14 10h20l4 24H10zM20 10v24M28 10v24M8 40h32"/>', "slicer": STRONG_SLICER,
        "fields": [
            *_section_fields("Size", 40.0, 40.0, 40.0, 4.0, ("Diameter at the floor", "Width at the floor", "Length at the floor"),
                             lo=12.0),
            _num("height", "Height", 20.0, 4.0, 100.0, 0.5, group="Size"),
            _num("taper", "Taper on each side", 3.0, 0.0, 30.0, 0.5, group="Size",
                 hint="How much narrower the foot is at the top than at the floor."),
            _choice("fastening", "Fastening", "screw", [
                ["screw", "Screw from below"], ["bolt", "Hexagon bolt from below"],
                ["peg", "Peg that plugs into a hole"], ["none", "Glue or tape"]], group="Fastening", wide=True),
            _choice("screw", "Screw size", "4", [[k, f"{k} mm"] for k in SCREWS], literal_options=True,
                    group="Fastening", show_if={"fastening": "screw"}),
            _toggle("countersunk", "Countersunk heads", True, group="Fastening", show_if={"fastening": "screw"}),
            _choice("bolt", "Bolt size", "M8", [[k, k] for k in _BOLTS], group="Fastening", show_if={"fastening": "bolt"},
                    hint="The bolt head sits in the foot and the thread points up. Turn the foot to level the furniture."),
            _num("seat", "Material above the head", 5.0, 2.0, 40.0, 0.5, group="Fastening",
                 show_if={"fastening": ["screw", "bolt"]}),
            _num("peg", "Hole diameter", 10.0, 5.0, 60.0, 0.1, group="Fastening", show_if={"fastening": "peg"}),
            _num("peg_length", "Peg length", 14.0, 6.0, 60.0, 0.5, group="Fastening", show_if={"fastening": "peg"}),
            _num("squeeze", "Rib squeeze", 0.2, 0.0, 1.0, 0.05, group="Fastening", show_if={"fastening": "peg"},
                 hint=_SQUEEZE_HINT),
            _num("pad", "Recess for a felt or rubber pad", 0.0, 0.0, 6.0, 0.5, group="Floor side",
                 show_if={"fastening": ["screw", "bolt", "none"]}, hint="0 leaves it out."),
            _copies(4),
        ],
        "presets": [
            {"name": "Cabinet foot", "params": {}},
            {"name": "Foot with felt pad", "params": {"pad": 1.5, "diameter": 35, "height": 15}},
            {"name": "Leveling foot M8", "params": {"fastening": "bolt", "diameter": 45, "height": 18}},
            {"name": "Push-in foot", "params": {"fastening": "peg", "diameter": 22, "height": 8, "taper": 1}},
        ],
        "check": _foot_check, "build": _foot_build,
    },
    {
        "id": "leg_cap", "family": _FAMILY, "name": "Chair leg cap",
        "hint": "Slides over the end of a chair or table leg to protect the floor.",
        "icon": '<path d="M18 6h12v18M18 6v18M13 20h22v20H13zM18 20v12h12V20"/>', "slicer": STRONG_SLICER,
        "fields": [
            *_section_fields("Leg", 25.0, 25.0, 25.0, 2.0, lo=6.0, hint="Measure the leg at its end."),
            _num("tilt", "Leg tilt", 0.0, 0.0, 25.0, 0.5, "°", group="Leg",
                 hint="0 for a leg that stands straight. The cap stays flat on the floor."),
            _toggle("level_cut", "The leg end is cut flat to the floor", False, group="Leg",
                    hint="Turn this off if a tilted leg is cut square to its own length."),
            _choice("material", "Material", "flexible", [["flexible", "Flexible (TPU)"], ["rigid", "Rigid (PLA, PETG)"]],
                    group="Fit", fills={"flexible": {"clearance": -0.2}, "rigid": {"clearance": 0.2}}),
            _num("clearance", "Clearance per side", -0.2, -1.0, 2.0, 0.05, group="Fit",
                 hint="Below 0 the cap is smaller than the leg and stretches over it."),
            _num("depth", "Height up the leg", 25.0, 6.0, 120.0, 1.0, group="Cap"),
            _num("wall", "Wall thickness", 2.4, 1.2, 10.0, 0.1, group="Cap"),
            _num("base", "Thickness under the leg", 4.0, 1.5, 60.0, 0.5, group="Cap"),
            _num("flare", "Wider base", 0.0, 0.0, 25.0, 0.5, group="Cap",
                 hint="Extra width on each side at the floor. It spreads the load on soft floors."),
            _copies(4),
        ],
        "presets": [
            {"name": "Round chair leg", "params": {}},
            {"name": "Square table leg", "params": {"shape": "rect", "width": 40, "length": 40, "corner": 2, "depth": 30}},
            {"name": "Tilted leg", "params": {"tilt": 10}},
            {"name": "Wide base for carpet", "params": {"flare": 8, "base": 5}},
        ],
        "check": _cap_check, "build": _cap_build,
    },
    {
        "id": "tube_plug", "family": _FAMILY, "name": "Tube end plug",
        "hint": "Closes the open end of a pipe, metal tube or hollow chair leg.",
        "icon": '<path d="M10 8h28v8H10zM15 16v24h18V16M12 22h24M12 28h24M12 34h24"/>', "slicer": STRONG_SLICER,
        "fields": [
            *_section_fields("Tube", 25.0, 30.0, 20.0, 2.0),
            _num("tube_wall", "Tube wall thickness", 1.5, 0.4, 20.0, 0.1, group="Tube"),
            _num("head", "Head thickness", 4.0, 1.0, 40.0, 0.5, group="Plug"),
            _num("bevel", "Edge bevel", 1.0, 0.0, 8.0, 0.1, group="Plug"),
            _num("overlap", "Head wider than the tube", 0.0, 0.0, 20.0, 0.5, group="Plug",
                 hint="Extra width on each side. 0 ends level with the tube."),
            _num("insert", "Length inside the tube", 15.0, 6.0, 80.0, 1.0, group="Plug"),
            _num("squeeze", "Rib squeeze", 0.2, 0.0, 1.0, 0.05, group="Fit", hint=_SQUEEZE_HINT),
            _toggle("slots", "Slots so the plug can give", True, group="Fit"),
            _copies(4),
        ],
        "presets": [
            {"name": "Round tube 25 mm", "params": {}},
            {"name": "Square tube 20 mm", "params": {"shape": "rect", "width": 20, "length": 20, "corner": 2}},
            {"name": "Rectangular tube 40 × 20 mm", "params": {"shape": "rect", "width": 40, "length": 20, "corner": 2}},
        ],
        "check": _tube_check, "build": _tube_build,
    },
    {
        "id": "hole_plug", "family": _FAMILY, "name": "Hole plug",
        "hint": "Snaps into a hole in a panel, desk or cabinet and covers it.",
        "icon": '<path d="M6 10h36v6H6zM14 16v18l4 6V16M34 16v18l-4 6V16M4 22h8M36 22h8"/>', "slicer": STRONG_SLICER,
        "fields": [
            *_section_fields("Hole", 25.0, 40.0, 25.0, 2.0, ("Hole diameter", "Hole width", "Hole length")),
            _num("panel", "Panel thickness", 3.0, 0.5, 40.0, 0.1, group="Hole"),
            _num("overlap", "Cover overlap", 4.0, 1.5, 30.0, 0.5, group="Cover",
                 hint="How far the cover reaches past the hole on each side."),
            _num("head", "Cover thickness", 2.4, 1.6, 10.0, 0.1, group="Cover"),
            _num("clip", "Clip thickness", 1.0, 0.8, 3.0, 0.1, group="Clips"),
            _num("catch", "Catch behind the panel", 0.5, 0.2, 2.0, 0.1, group="Clips"),
            _num("clearance", "Clearance per side", 0.2, 0.0, 1.0, 0.05, group="Clips"),
            _copies(2),
        ],
        "presets": [
            {"name": "Round hole 25 mm", "params": {}},
            {"name": "Desk cable hole 60 mm", "params": {"diameter": 60, "panel": 18, "clip": 2, "catch": 1}},
            {"name": "Rectangular hole", "params": {"shape": "rect"}},
        ],
        "check": _hole_check, "build": _hole_build,
    },
    {
        "id": "battery_cover", "family": _FAMILY, "name": "Battery cover",
        "hint": "Flat cover for a remote, toy or clock, with tabs on one end and a latch or screw on the other.",
        "icon": '<path d="M10 10h28v28H10zM15 10V6h5v4M28 10V6h5v4M20 38v4h8v-4M18 28h12M18 32h12"/>',
        "slicer": STRONG_SLICER,
        "fields": [
            _num("width", "Opening width", 45.0, 12.0, 200.0, 0.1, group="Opening", hint="Measure the opening in the case."),
            _num("length", "Opening length", 60.0, 25.0, 250.0, 0.1, group="Opening"),
            _num("corner", "Corner radius", 2.0, 0.0, 30.0, 0.5, group="Opening"),
            _num("edge", "Thickness of the case edge", 1.6, 0.6, 6.0, 0.1, group="Opening",
                 hint="The tabs and the latch reach behind this edge."),
            _num("clearance", "Clearance per side", 0.25, 0.0, 1.0, 0.05, group="Opening"),
            _num("thickness", "Cover thickness", 1.8, 1.2, 6.0, 0.1, group="Cover"),
            _toggle("grip", "Thumb grooves", True, group="Cover"),
            {"key": "tabs", "label": "Number of tabs", "type": "integer", "default": 2, "min": 1, "max": 4, "group": "Tabs"},
            _num("tab_width", "Tab width", 6.0, 2.0, 60.0, 0.5, group="Tabs"),
            _num("tab_length", "Tab reach", 1.6, 0.5, 8.0, 0.1, group="Tabs"),
            _num("tab_thickness", "Tab thickness", 1.2, 0.8, 4.0, 0.1, group="Tabs"),
            _toggle("tab_slope", "Sloped tabs, no supports needed", True, group="Tabs",
                    hint="Turn this off if the case has little room behind its edge."),
            _choice("fastening", "Fastening", "clip", [["clip", "Spring latch"], ["screw", "Screw"], ["none", "None"]],
                    group="Latch"),
            _num("latch_width", "Latch width", 10.0, 4.0, 60.0, 0.5, **_CLIP),
            _num("latch_height", "Latch height", 9.0, 5.0, 30.0, 0.5, **_CLIP),
            _num("latch_thickness", "Latch thickness", 1.2, 0.8, 2.4, 0.1, **_CLIP),
            _num("latch_gap", "Latch gap", 2.4, 1.2, 6.0, 0.1, **_CLIP,
                 hint="How far the latch can be pressed in."),
            _num("catch", "Catch behind the edge", 0.7, 0.2, 2.0, 0.1, **_CLIP),
            _num("screw_diameter", "Screw diameter", 2.5, 1.5, 5.0, 0.1, show_if={"fastening": "screw"}, group="Latch"),
            _copies(1),
        ],
        "presets": [
            {"name": "Cover with spring latch", "params": {}},
            {"name": "Cover with screw", "params": {"fastening": "screw"}},
            {"name": "Narrow remote cover", "params": {"width": 30, "length": 70, "tab_width": 5, "latch_width": 8}},
        ],
        "check": _cover_check, "build": _cover_build,
    },
]
