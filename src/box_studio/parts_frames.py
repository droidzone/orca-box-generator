"""Photo frame with a stand whose lean can be changed after printing.

Four printed parts, all without supports:

* frame      printed face down; the photo (and glass) drop in from the back
* back panel slides in from the side under 45 degree edges, over a small click bump
* stand      a leg between two ears on the back panel, folds flat against it
* hinge pin  toothed, locks the leg to the ears.  Pull it out, move the leg to
             another position and push it back.  An M4 bolt and nut can replace it.

The leg is about as long as its hinge is high, so the frame leans by about half
the angle between leg and back: 24 teeth give 7.5 degree steps, 36 give 5.

Print coordinates of frame and panel: front face at z = 0, back up, y up.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_msg, fp_pose
from .parts_solid import FpSolid, fp_rounded

FRAME_FAMILY = "Photo frames"
# (width, height) in mm, upright
PHOTO_SIZES = {
    "instax": ("Instax Mini (54 × 86 mm)", 54, 86),
    "3.5x5": ("3.5 × 5 in (9 × 13 cm)", 89, 127),
    "4x6": ("4 × 6 in (10 × 15 cm)", 102, 152),
    "5x7": ("5 × 7 in (13 × 18 cm)", 127, 178),
    "a5": ("A5 (148 × 210 mm)", 148, 210),
    "8x10": ("8 × 10 in (20 × 25 cm)", 203, 254),
}
_PHOTO_GAP = 0.5      # around the photo
_PANEL = 3.2          # thickness of the back panel
_LAND = 0.6           # upright part of the panel edge below its 45 degree slope
_EAR = 6.0            # thickness of each hinge ear
_EAR_GAP = 0.4        # between ear and leg
_LEG = 6.0            # thickness of the leg
_FOOT = 4.0           # radius of the foot
_HEAD = 5.0           # thickness of the pin's grip
_TOOTH = 1.1          # tooth depth
_M4_HOLE, _M4_NUT, _M4_NUT_DEPTH = 4.5, 7.25, 3.5
_M4_LENGTHS = (20, 25, 30, 35, 40, 45, 50, 55, 60, 70, 80, 90, 100)
_LEAN = (4.0, 38.0)   # useful range, degrees


def frame_layout(p: dict[str, Any]) -> dict[str, Any]:
    """Every derived dimension.  Lengths in mm, y measured from the frame's middle."""
    if p["size"] == "custom":
        w, h = p["photo_width"], p["photo_height"]
    else:
        _, w, h = PHOTO_SIZES[p["size"]]
        if p["landscape"]:
            w, h = h, w
    d: dict[str, Any] = {"photo": (w, h)}
    d["pocket"] = (w + 2 * _PHOTO_GAP, h + 2 * _PHOTO_GAP)
    d["window"] = (w - 2 * p["overlap"], h - 2 * p["overlap"])
    d["outer"] = (d["window"][0] + 2 * p["rail"], d["window"][1] + 2 * p["rail"])
    d["ledge"] = p["front"] + p["glass"] + p["photo_thickness"] + 0.2
    d["depth"] = d["ledge"] + _PANEL
    d["slope"] = _PANEL - _LAND
    d["wall"] = p["rail"] - p["overlap"] - _PHOTO_GAP - d["slope"]
    d["bevel"] = min(p["front"] - 1.2, p["rail"] / 3)
    d["edge"] = d["bevel"] if p["edges"] == "both" else 0.6  # bevel around the outside
    # A round corner has to be larger than the bevel that runs around it.
    d["corner"] = max(p["corner"], d["edge"] + 0.5) if p["corner"] > 0 else 0.0

    d["teeth"] = {"5": 36, "7.5": 24}[p["step"]] if p["lock"] == "pin" else 0
    d["pin_r"] = d["teeth"] / math.pi if d["teeth"] else _M4_HOLE / 2  # 2 mm per tooth
    d["hub_r"] = d["pin_r"] + 3.5 if d["teeth"] else 8.0
    d["axis"] = d["hub_r"] + 2.5  # height of the hinge axis above the panel
    d["base"] = d["hub_r"] + 5.0  # half length of an ear where it meets the panel
    d["hinge_y"] = min(0.12 * d["outer"][1], d["pocket"][1] / 2 - 1 - d["base"])
    d["hinge_h"] = d["hinge_y"] + d["outer"][1] / 2
    d["leg"] = d["hinge_h"] - _FOOT - 1  # hinge to centre of the foot
    d["ear_x"] = p["stand_width"] / 2 + _EAR_GAP
    d["hinge_width"] = 2 * (d["ear_x"] + _EAR)
    return d


def frame_lean(d: dict[str, Any], leg_angle: float) -> float:
    """Lean of the frame from upright, for an angle between leg and back (degrees)."""
    a = math.radians(leg_angle)
    up, back = d["hinge_h"] - d["leg"] * math.cos(a), d["axis"] + d["leg"] * math.sin(a)
    return math.degrees(math.atan2(up, back) - math.asin(_FOOT / math.hypot(up, back)))


def frame_positions(d: dict[str, Any]) -> list[tuple[float, float]]:
    """Usable (leg angle, lean) pairs; for the bolt a fine series of samples."""
    step = 360 / d["teeth"] if d["teeth"] else 1.0
    pairs = [(k * step, frame_lean(d, k * step)) for k in range(1, int(100 / step))]
    return [q for q in pairs if _LEAN[0] <= q[1] <= _LEAN[1]]


def _bolt_length(d: dict[str, Any]) -> int:
    return next((n for n in _M4_LENGTHS if n >= d["hinge_width"]), 0)


def _frame_check(p):
    d = frame_layout(p)
    errors, warnings = [], []
    if min(d["window"]) < 15:
        errors.append("The border covers too much of the photo. Reduce the overlap.")
    if d["wall"] < 2:
        errors.append(fp_msg("The border is too narrow for the back panel. Use at least {n} mm.",
                             n=math.ceil((p["rail"] + 2 - d["wall"]) * 2) / 2))
    if d["leg"] < 1.8 * d["hub_r"] + _FOOT:
        errors.append("The frame is too low for this hinge. Use bigger angle steps, the bolt or a taller photo.")
    room = d["pocket"][0] - 2 - (d["hinge_width"] - p["stand_width"])
    if p["stand_width"] > room:
        errors.append(fp_msg("The stand is too wide for this photo. Use at most {n} mm.", n=math.floor(room))
                      if room >= 12 else "The photo is too narrow for the stand.")
    if d["corner"] > min(d["outer"]) / 3:
        errors.append("The corners are too round for this frame.")
    facts = []
    if not errors:
        leans = [lean for _, lean in frame_positions(d)]
        w, h = d["outer"]
        if max(w, h) > 250:
            warnings.append("The frame is larger than 250 mm. Check that it fits your print bed.")
        facts = [("Overall size", f"{w:g} × {h:g} × {d['depth']:.1f} mm"),
                 ("Lean angles", " · ".join(f"{x:.0f}°" for x in leans) if d["teeth"]
                  else f"{min(leans):.0f}°–{max(leans):.0f}°"),
                 ("Depth when folded", f"{d['depth'] + d['axis'] + d['hub_r']:.0f} mm")]
        if not d["teeth"]:
            facts.append(("Bolt and nut", f"M4 × {_bolt_length(d)} mm"))
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _rect(w: float, h: float, grow: float = 0.0):
    x, y = w / 2 + grow, h / 2 + grow
    return [(-x, -y), (x, -y), (x, y), (-x, y)]


def _panel_slab(s: FpSolid, d, z0: float, extra: float, gap: float, right: float):
    """The panel's shape, or (with extra height) the space it slides in."""
    w, h = d["pocket"]
    x, y = w / 2 + d["slope"] - gap, h / 2 + d["slope"] - gap
    end = right + d["slope"] + extra + 1  # plain end: the slope there is cut off or outside
    return s.bevelled("z", [(-x, -y), (end, -y), (end, y), (-x, y)], z0, z0 + _PANEL + extra,
                      bevel_hi=d["slope"] + extra)


def _bump(s: FpSolid, d, z: float, grow: float, low: float):
    x = (d["pocket"][0] / 2 + d["outer"][0] / 2) / 2
    half = min(12.0, d["pocket"][1] / 5) + grow
    return s.prism("y", [(x - 1.6 - grow, z - low), (x + 1.6 + grow, z - low), (x + 1.6 + grow, z),
                         (x + 0.5 + grow, z + 0.4 + grow), (x - 0.5 - grow, z + 0.4 + grow), (x - 1.6 - grow, z)], -half, half)


def _frame_body(p, d):
    s = FpSolid()
    e = d["bevel"]
    outline = fp_rounded(_rect(*d["outer"]), d["corner"]) if d["corner"] else _rect(*d["outer"])
    s.add(s.bevelled("z", outline, 0, d["depth"], bevel_lo=d["edge"]))
    s.cut(s.prism("z", _rect(*d["window"]), -1, d["depth"] + 1))
    if p["edges"] != "flat":
        s.cut(s.bevelled("z", _rect(*d["window"], grow=e + 1), -1.5, e, bevel_hi=e + 1))
    s.cut(s.prism("z", _rect(*d["pocket"]), p["front"], d["depth"] + 1))
    s.cut(_panel_slab(s, d, d["ledge"], 1.0, 0.0, d["outer"][0] / 2))
    s.add(_bump(s, d, d["ledge"], 0.0, 0.5))
    return s.mesh("frame")


def _toothed(s: FpSolid, axis: str, center, d, lo: float, hi: float, gap: float):
    """Splined shaft (gap > 0) or hole.  One tooth points along the first coordinate."""
    n, root = d["teeth"], d["pin_r"] - _TOOTH
    pitch = 2 * math.pi / n
    wide, narrow = 0.42 * pitch * root, 0.17 * pitch * d["pin_r"]
    slope = (wide - narrow) / _TOOTH
    shift = gap * math.hypot(1, slope)  # sideways, for a gap measured across the flank
    r0, r1 = root - 0.8, d["pin_r"] - gap
    a, b = wide + slope * 0.8 - shift, wide - slope * (r1 - root) - shift
    shapes = s.cylinder(axis, center, root - gap, lo, hi, n)
    for k in range(n):
        c, q = math.cos(k * pitch), math.sin(k * pitch)
        shapes += s.prism(axis, [(center[0] + u * c - v * q, center[1] + u * q + v * c)
                                 for u, v in ((r0, -a), (r1, -b), (r1, b), (r0, a))], lo, hi)
    return shapes


def _panel_body(p, d):
    s = FpSolid()
    right = d["outer"][0] / 2
    s.add(_panel_slab(s, d, 0, 0.0, p["fit"], right))
    if d["corner"] > d["wall"]:  # stay behind the rounded corner of the frame
        right -= d["corner"] - math.sqrt(d["corner"] ** 2 - (d["corner"] - d["wall"]) ** 2)
    s.cut(s.box(right - 0.2, right + 50, -500, 500, -1, _PANEL + 1))
    s.cut(_bump(s, d, 0, 0.25, 1.0))
    y, z, r, b = d["hinge_y"], _PANEL + d["axis"], d["hub_r"], d["base"]
    s.add(s.box(-d["ear_x"] - _EAR, d["ear_x"] + _EAR, y - b, y + b, _PANEL - 1, _PANEL + 1.6))
    # Ear outline: the hub's circle and its tangents down to the panel.
    reach = math.hypot(b, d["axis"])
    turn = math.degrees(math.atan2(-d["axis"], b) + math.acos(r / reach))
    ear = [(y - b, _PANEL - 1), (y + b, _PANEL - 1), (y + b, _PANEL)]
    ear += [(y + r * math.cos(math.radians(a)), z + r * math.sin(math.radians(a)))
            for a in np.linspace(turn, 180 - turn, 40)] + [(y - b, _PANEL)]
    for lo in (-d["ear_x"] - _EAR, d["ear_x"]):
        s.add(s.prism("x", ear, lo, lo + _EAR))
    for lo, hi in ((-d["ear_x"] - _EAR - 1, -d["ear_x"] + 0.1), (d["ear_x"] - 0.1, d["ear_x"] + _EAR + 1)):
        if d["teeth"]:
            s.cut(_toothed(s, "x", (y, z), d, lo, hi, 0.0))
        else:
            s.cut(s.cylinder("x", (y, z), _M4_HOLE / 2, lo, hi))
    if not d["teeth"]:
        k = _M4_NUT / 2 / math.cos(math.pi / 6)
        nut = [(y + k * math.sin(i * math.pi / 3), z + k * math.cos(i * math.pi / 3)) for i in range(6)]
        s.cut(s.prism("x", nut, d["ear_x"] + _EAR - _M4_NUT_DEPTH, d["ear_x"] + _EAR + 1))
    return s.mesh("panel")


def _leg_body(p, d):
    """Hinge at the origin, leg along +x, printed on its side."""
    s = FpSolid()
    w = p["stand_width"]
    s.add(s.cylinder("z", (0, 0), d["hub_r"], 0, w), s.box(0, d["leg"], -_LEG / 2, _LEG / 2, 0, w),
          s.cylinder("z", (d["leg"], 0), _FOOT, 0, w))
    s.cut(_toothed(s, "z", (0, 0), d, -1, w + 1, 0.0) if d["teeth"]
          else s.cylinder("z", (0, 0), _M4_HOLE / 2, -1, w + 1))
    return s.mesh("stand")


def _pin_body(p, d):
    """Printed standing on its grip."""
    s = FpSolid()
    grip = d["pin_r"] + 2.5
    top = _HEAD + d["hinge_width"]
    for k in range(8):
        a = math.pi * k / 4
        s.add(s.revolve("z", (grip * 0.72 * math.cos(a), grip * 0.72 * math.sin(a)),
                        [(grip * 0.28 - 0.6, 0), (grip * 0.28, 0.6), (grip * 0.28, _HEAD)], 24))
    s.add(s.revolve("z", (0, 0), [(grip * 0.9 - 0.6, 0), (grip * 0.9, 0.6), (grip * 0.9, _HEAD)]))
    root = d["pin_r"] - _TOOTH - p["fit"]
    s.add(_toothed(s, "z", (0, 0), d, _HEAD - 1, top - 2, p["fit"]))
    # The last millimetres before the grip fit tightly and keep the pin in place.
    s.add(_toothed(s, "z", (0, 0), d, _HEAD - 1, _HEAD + 2.5, 0.03))
    s.add(s.cone("z", (0, 0), root - 0.1, root - 1, top - 2.5, top))
    return s.mesh("pin")


def _upright(d, lean: float) -> np.ndarray:
    """Frame print coordinates to the table: rear bottom edge on the origin, front to -y."""
    a = math.radians(lean)
    c, q = math.cos(a), math.sin(a)
    m = np.array([[-1, 0, 0, 0], [0, q, c, 0], [0, c, -q, 0], [0, 0, 0, 1.0]])
    return m @ fp_pose(move=(0, d["outer"][1] / 2, -d["depth"]))


def _on_hinge(d, leg_angle: float, x: float) -> np.ndarray:
    """Leg or pin print coordinates to frame print coordinates, starting at x."""
    a = math.radians(leg_angle)
    c, q = math.cos(a), math.sin(a)
    return np.array([[0, 0, 1, x], [-c, -q, 0, d["hinge_y"]], [q, -c, 0, d["depth"] + d["axis"]], [0, 0, 0, 1.0]])


def _frame_build(p):
    d = frame_layout(p)
    positions = frame_positions(d)
    start = min(range(len(positions)), key=lambda i: abs(positions[i][1] - 15)) / max(1, len(positions) - 1)

    def placed(local):
        """Pose per stand position; local gives the part's place on the frame."""
        poses = [_upright(d, lean) @ local(angle) for angle, lean in positions]
        back = np.linalg.inv(poses[0])
        return {"assembled": poses[0], "motion": {"type": "steps", "start": start,
                                                  "steps": [(q @ back).tolist() for q in poses]}}

    left = -p["stand_width"] / 2
    items = [
        fp_item("Frame", _frame_body(p, d), **placed(lambda a: np.eye(4))),
        fp_item("Back panel", _panel_body(p, d), **placed(lambda a: fp_pose(move=(0, 0, d["ledge"])))),
        fp_item("Stand", _leg_body(p, d), **placed(lambda a: _on_hinge(d, a, left))),
    ]
    if d["teeth"]:
        pin = _on_hinge(d, 0, -d["ear_x"] - _EAR - _HEAD)
        items.append(fp_item("Hinge pin", _pin_body(p, d), **placed(lambda a: pin)))
    photo = FpSolid()
    photo.add(photo.box(-d["photo"][0] / 2, d["photo"][0] / 2, -d["photo"][1] / 2, d["photo"][1] / 2,
                        p["front"], d["ledge"] - 0.2))
    items.append(fp_item("Photo", photo.mesh("photo"), reference=True, **placed(lambda a: np.eye(4))))
    return items


def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


PHOTO_FRAME = {
    "id": "photo_frame", "family": FRAME_FAMILY, "name": "Photo frame",
    "hint": "Stands on a desk or shelf. The lean can be changed at any time, and the stand folds flat.",
    "icon": '<path d="M8 6h26v34H8zM13 11h16v24H13zM34 16l8 24h-5"/>',
    "fields": [
        {"key": "size", "label": "Photo size", "type": "select", "default": "4x6", "group": "Photo", "wide": True,
         "options": [[k, v[0]] for k, v in PHOTO_SIZES.items()] + [["custom", "Custom"]]},
        {"key": "landscape", "label": "Landscape", "type": "toggle", "default": False, "group": "Photo",
         "show_if": {"size": list(PHOTO_SIZES)}},
        _num("photo_width", "Photo width", 100, 40, 350, group="Photo", show_if={"size": "custom"}),
        _num("photo_height", "Photo height", 100, 50, 350, group="Photo", show_if={"size": "custom"}),
        _num("glass", "Glass or acrylic thickness", 2, 0, 5, 0.1, group="Photo", hint="0 = no glass"),
        _num("photo_thickness", "Photo and card thickness", 0.6, 0.2, 5, 0.1, group="Photo"),
        _num("rail", "Border width", 18, 8, 60, group="Frame"),
        _num("overlap", "Overlap on the photo", 4, 2, 15, 0.5, group="Frame"),
        _num("front", "Front thickness", 4, 2, 10, 0.5, group="Frame"),
        _num("corner", "Corner radius", 4, 0, 40, group="Frame"),
        {"key": "edges", "label": "Front edges", "type": "select", "default": "inner", "group": "Frame", "wide": True,
         "options": [["flat", "Flat"], ["inner", "Sloping to the photo"], ["both", "Sloping on both sides"]]},
        {"key": "lock", "label": "Angle lock", "type": "select", "default": "pin", "group": "Adjustable stand", "wide": True,
         "options": [["pin", "Printed toothed pin (fixed steps)"], ["bolt", "M4 bolt and nut (any angle)"]]},
        {"key": "step", "label": "Angle steps", "type": "select", "default": "7.5", "group": "Adjustable stand",
         "options": [["7.5", "7.5°"], ["5", "5° (larger hinge)"]], "show_if": {"lock": "pin"}},
        _num("stand_width", "Stand width", 24, 12, 80, group="Adjustable stand"),
        _num("fit", "Fit clearance", 0.2, 0.1, 0.4, 0.05, group="Adjustable stand",
             hint="Larger if the pin or the back panel is too tight."),
    ],
    "presets": [
        {"name": "4 × 6 in, upright", "params": {}},
        {"name": "5 × 7 in, landscape", "params": {"size": "5x7", "landscape": True}},
        {"name": "Instax Mini", "params": {"size": "instax", "glass": 0, "rail": 12, "stand_width": 16, "front": 3}},
        {"name": "8 × 10 in, 5° steps", "params": {"size": "8x10", "rail": 22, "front": 5, "step": "5", "stand_width": 40}},
    ],
    "check": _frame_check, "build": _frame_build,
    "slicer": {"spiral_mode": "0", "wall_loops": "4"},
}

FRAME_PARTS: list[dict[str, Any]] = [PHOTO_FRAME]
