"""Brackets, hooks, under-desk mounts, hinges, latches and knobs.

Every part prints without supports in the orientation it is built in.  Loads are
never promised: strength depends on the material, the print and the wall.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_msg, fp_on_bed, fp_pose, fp_transform
from .parts_solid import FpSolid, fp_arc

STRONG_SLICER = {"spiral_mode": "0", "wall_loops": "5", "top_shell_layers": "5",
                 "bottom_shell_layers": "5", "sparse_infill_density": "40%"}

# (clearance hole, countersunk head) diameters in mm; heads per ISO 10642 / common wood screws.
SCREWS = {
    "3": (3.4, 6.8), "3.5": (4.0, 7.6), "4": (4.5, 8.6), "4.5": (5.0, 9.4), "5": (5.5, 10.6), "6": (6.6, 12.8),
}
SCREW_FIELD = {"key": "screw", "label": "Screw size", "type": "select", "default": "4", "group": "Screws",
               "literal_options": True, "options": [[k, f"{k} mm"] for k in SCREWS]}
SINK_FIELD = {"key": "countersunk", "label": "Countersunk heads", "type": "toggle", "default": True,
              "group": "Screws"}


def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _count(key, label, default, lo, hi, **kw):
    return {"key": key, "label": label, "type": "integer", "default": default, "min": lo, "max": hi, **kw}


def _choice(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": options, **kw}


def _toggle(key, label, default, **kw):
    return {"key": key, "label": label, "type": "toggle", "default": default, **kw}


def _screw_hole(s: FpSolid, axis: str, center, p: dict[str, Any], lo: float, hi: float, head_at: str) -> None:
    """Through hole from lo to hi; the countersink opens at head_at ("lo" or "hi")."""
    hole, head = SCREWS[p["screw"]]
    s.cut(s.cylinder(axis, center, hole / 2, lo - 1, hi + 1))
    if not p.get("countersunk", True):
        return
    depth = (head - hole) / 2  # 90 degree screw heads
    if head_at == "hi":
        s.cut(s.cone(axis, center, hole / 2, head / 2 + 0.3, hi - depth, hi + 0.3))
    else:
        s.cut(s.cone(axis, center, head / 2 + 0.3, hole / 2, lo - 0.3, lo + depth))


def _screw_errors(p: dict[str, Any], thickness: float) -> list[Any]:
    hole, head = SCREWS[p["screw"]]
    if p.get("countersunk", True) and (head - hole) / 2 > thickness - 0.8:
        return [fp_msg("The plate is too thin for this countersunk head. Use at least {n} mm.",
                       n=math.ceil(((head - hole) / 2 + 0.8) * 2) / 2)]
    return []


def _spread(count: int, lo: float, hi: float) -> list[float]:
    return [(lo + hi) / 2] if count == 1 else np.linspace(lo, hi, count).tolist()


# Knob ---------------------------------------------------------------------------
_NUTS = {"M3": (5.5, 2.4, 3.4), "M4": (7.0, 3.2, 4.5), "M5": (8.0, 4.7, 5.5), "M6": (10.0, 5.2, 6.6),
         "M8": (13.0, 6.8, 9.0)}  # across flats, nut height, clearance hole


def _knob_check(p):
    errors, warnings = [], []
    nut_af, nut_h, hole = _NUTS[p["thread"]]
    bore = {"screw": hole, "nut": nut_af / math.cos(math.pi / 6) + 0.3, "shaft": p["shaft"]}[p["mount"]]
    if p["stem_diameter"] < bore + 4:
        errors.append(fp_msg("The stem needs to be at least {n} mm wide for this fastener.", n=math.ceil(bore + 4)))
    if p["stem_diameter"] > p["diameter"]:
        errors.append("The stem must not be wider than the grip.")
    if p["mount"] != "screw" and p["hole_depth"] > p["height"] - 2:
        errors.append(fp_msg("The hole must leave at least 2 mm of material. Use at most {n} mm.", n=p["height"] - 2))
    if p["mount"] == "nut" and p["hole_depth"] < nut_h + 2:
        errors.append(fp_msg("The nut needs a hole at least {n} mm deep.", n=math.ceil(nut_h + 2)))
    grip = p["height"] - p["stem_height"]
    if grip < 5:
        errors.append("The grip must be at least 5 mm high. Make the knob taller or the stem shorter.")
    return {"errors": errors, "warnings": warnings,
            "facts": [("Overall size", f"Ø{p['diameter']:g} × {p['height']:g} mm")]}


def _knob_build(p):
    """Printed grip down: z = 0 is the front of the knob, the stem points up."""
    s = FpSolid()
    R, H, stem = p["diameter"] / 2, p["height"], p["stem_height"]
    grip = H - stem
    edge = min(2.0, grip / 3)

    def bevelled_disc(center, r, segments=None):
        e = min(edge, r * 0.5)
        return s.revolve("z", center, [(r - e, 0), (r, e), (r, grip - e), (r - e, grip)], segments)

    if p["shape"] == "lobed":
        n = p["lobes"]
        lobe = R * min(0.34, 0.95 * math.sin(math.pi / n) / (1 + math.sin(math.pi / n)))
        s.add(bevelled_disc((0, 0), R - lobe * 0.9))
        for k in range(n):
            a = 2 * math.pi * k / n
            s.add(bevelled_disc(((R - lobe) * math.cos(a), (R - lobe) * math.sin(a)), lobe))
    elif p["shape"] == "ribbed":
        s.add(bevelled_disc((0, 0), R - 0.8))
        n = max(12, int(R * 1.6))
        for k in range(n):
            a = 2 * math.pi * (k + 0.25) / n
            s.add(s.cylinder("z", ((R - 0.9) * math.cos(a), (R - 0.9) * math.sin(a)), 0.9, edge, grip - edge, 12))
    else:
        s.add(bevelled_disc((0, 0), R))
    if stem > 0:
        s.add(s.cylinder("z", (0, 0), p["stem_diameter"] / 2, grip - 1, H))
    nut_af, nut_h, hole = _NUTS[p["thread"]]
    if p["mount"] == "screw":  # screw from the front, head hidden in the grip
        s.cut(s.cylinder("z", (0, 0), hole / 2, -1, H + 1),
              s.cylinder("z", (0, 0), hole + 0.3, -1, min(grip * 0.5, hole)))
    elif p["mount"] == "nut":
        r = (nut_af + 0.25) / 2 / math.cos(math.pi / 6)
        hexagon = [(r * math.cos(k * math.pi / 3), r * math.sin(k * math.pi / 3)) for k in range(6)]
        s.cut(s.prism("z", hexagon, H - nut_h - 0.2, H + 1), s.cylinder("z", (0, 0), hole / 2, H - p["hole_depth"], H + 1))
    else:
        r = p["shaft"] / 2 + 0.1
        flat = min(r * 0.98, p["shaft"] / 2 - p["shaft_flat"] + 0.1)
        half = math.degrees(math.acos(max(-0.9, flat / r)))
        s.cut(s.prism("z", fp_arc(0, 0, r, half, 360 - half), H - p["hole_depth"], H + 1))
    # Seen from the front, on its panel
    return [fp_item("Knob", s.mesh("knob"), count=p["quantity"], assembled=fp_pose(ry=180, move=(0, 0, H)))]


KNOB = {
    "id": "knob", "family": "Latches and knobs", "name": "Knob",
    "hint": "Cabinet knob, clamping star knob or dial for a shaft.",
    "icon": '<path d="M10 14h28l-3 12H13zM19 26v12h10V26"/>',
    "fields": [
        _choice("shape", "Grip shape", "round", [["round", "Round"], ["lobed", "Star"], ["ribbed", "Ribbed"]]),
        _num("diameter", "Grip diameter", 32, 10, 90),
        _count("lobes", "Points", 5, 3, 10, show_if={"shape": "lobed"}),
        _num("height", "Total height", 26, 8, 70),
        _num("stem_diameter", "Stem diameter", 16, 6, 60),
        _num("stem_height", "Stem height", 10, 0, 50),
        _choice("mount", "Fastening", "screw", [["screw", "Screw through the front"], ["nut", "Hexagon nut in the back"],
                                                ["shaft", "Round shaft with a flat"]], group="Fastening"),
        _choice("thread", "Screw or nut", "M4", [[k, k] for k in _NUTS], group="Fastening", literal_options=True,
                show_if={"mount": ["screw", "nut"]}),
        _num("shaft", "Shaft diameter", 6, 3, 12, 0.1, group="Fastening", show_if={"mount": "shaft"}),
        _num("shaft_flat", "Depth of the flat", 1.5, 0, 3, 0.1, group="Fastening", show_if={"mount": "shaft"}),
        _num("hole_depth", "Hole depth", 14, 4, 60, group="Fastening", show_if={"mount": ["nut", "shaft"]}),
        _count("quantity", "Copies", 1, 1, 24, group="Quantity"),
    ],
    "presets": [
        {"name": "Cabinet knob", "params": {}},
        {"name": "Star knob", "params": {"shape": "lobed", "diameter": 45, "height": 22, "stem_diameter": 20, "stem_height": 8,
                                         "mount": "nut", "thread": "M6", "hole_depth": 16}},
        {"name": "Dial", "params": {"shape": "ribbed", "diameter": 24, "height": 16, "stem_height": 0, "stem_diameter": 14,
                                    "mount": "shaft", "hole_depth": 12}},
    ],
    "check": _knob_check, "build": _knob_build, "slicer": STRONG_SLICER,
}

HARDWARE_PARTS: list[dict[str, Any]] = [KNOB]
