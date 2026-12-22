"""Workshop jigs: drill guide, corner clamp, clamping square, center finders, sanding block.

Every part prints without supports in the orientation it is built in.
"""

from __future__ import annotations

import math
import re
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_msg, fp_pose
from .parts_solid import FpSolid, fp_move, fp_rounded, fp_strip

JIG_FAMILY = "Workshop jigs"
JIG_SLICER = {"spiral_mode": "0", "wall_loops": "5", "top_shell_layers": "5",
              "bottom_shell_layers": "5", "sparse_infill_density": "40%"}
# Hexagon nuts (ISO 4032): across flats, height, clearance hole
JIG_BOLTS = {"M5": (8.0, 4.7, 5.5), "M6": (10.0, 5.2, 6.6), "M8": (13.0, 6.8, 9.0)}


def _jig_num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _jig_count(key, label, default, lo, hi, **kw):
    return {"key": key, "label": label, "type": "integer", "default": default, "min": lo, "max": hi, **kw}


def _jig_choice(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": options, **kw}


def _jig_toggle(key, label, default, **kw):
    return {"key": key, "label": label, "type": "toggle", "default": default, **kw}


_JIG_COPIES = _jig_count("quantity", "Copies", 1, 1, 24, group="Quantity")


def _jig_size(*values: float) -> tuple[str, str]:
    return "Overall size", " × ".join(f"{v:.4g}" for v in values) + " mm"


def _jig_rect(x0, x1, y0, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _jig_hull(points):
    """Convex hull, counter-clockwise."""
    pts = sorted({(round(x, 6), round(y, 6)) for x, y in points})

    def chain(seq):
        out: list[tuple[float, float]] = []
        for p in seq:
            while len(out) > 1 and ((out[-1][0] - out[-2][0]) * (p[1] - out[-2][1])
                                    - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0])) <= 1e-9:
                out.pop()
            out.append(p)
        return out[:-1]
    return chain(pts) + chain(pts[::-1])


# Drill guide ----------------------------------------------------------------------
_DRILL_MAX_SIZES = 10
_DIGIT = (3.0, 5.0, 0.8)  # width, height and stroke of an engraved digit, mm
_DIGIT_STEP = 4.2
_POINT_STEP = 2.0
# Seven segments: a top, b upper right, c lower right, d bottom, e lower left, f upper left, g middle
_DIGIT_SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc",
                   "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "gfabcd"}


def jig_drill_sizes(p: dict[str, Any]) -> list[float] | None:
    """Drill sizes along the guide, or None when the list cannot be read."""
    if p["layout"] == "row":
        return [p["bit"]] * p["count"]
    try:
        sizes = [float(x) for x in re.split(r"[\s,;]+", p["sizes"].strip()) if x]
    except ValueError:
        return None
    if not 1 <= len(sizes) <= _DRILL_MAX_SIZES or not all(1 <= x <= 25 for x in sizes):
        return None
    return sizes


def _drill_label(size: float) -> str:
    return f"{round(size, 2):g}"


def _label_width(text: str) -> float:
    return sum(_POINT_STEP if c == "." else _DIGIT_STEP for c in text) - (_DIGIT_STEP - _DIGIT[0])


def _label_boxes(text: str, x: float, y: float):
    """Rectangles (x0, x1, y0, y1) of a text centred on x, standing on y."""
    w, h, t = _DIGIT
    x -= _label_width(text) / 2
    for c in text:
        if c == ".":
            yield x, x + t, y, y + t
            x += _POINT_STEP
            continue
        m = (h - t) / 2
        cells = {"a": (0, w, h - t, h), "b": (w - t, w, m, h), "c": (w - t, w, 0, m + t), "d": (0, w, 0, t),
                 "e": (0, t, 0, m + t), "f": (0, t, m, h), "g": (0, w, m, m + t)}
        for name in _DIGIT_SEGMENTS[c]:
            a, b, lo, hi = cells[name]
            yield x + a, x + b, y + lo, y + hi
        x += _DIGIT_STEP


def jig_drill_layout(p: dict[str, Any]) -> dict[str, Any]:
    """Holes and outline, seen from above with the board edge (or hole line) along x."""
    sizes = jig_drill_sizes(p) or []
    sleeve = 2 * p["sleeve_wall"] if p["sleeves"] else 0.0
    holes = [d + sleeve + p["clearance"] for d in sizes]
    labels = [""] * len(sizes)
    if p["labels"]:
        labels = [_drill_label(d) if p["layout"] == "set" or i == 0 else "" for i, d in enumerate(sizes)]
    wall = p["wall"]
    half = [max(h / 2, _label_width(t) / 2 if t else 0.0) for h, t in zip(holes, labels)]
    xs = [0.0]
    for i in range(1, len(holes)):
        xs.append(xs[-1] + (p["spacing"] if p["layout"] == "row" else
                            max((holes[i - 1] + holes[i]) / 2 + wall, half[i - 1] + half[i] + 2)))
    widest = max(holes, default=0.0)
    y = p["edge"] if p["fence"] else 0.0
    label_y = y + widest / 2 + 2.0
    front = max(y + widest / 2 + wall, label_y + _DIGIT[1] + 3.0 if p["labels"] else 0.0)
    back = -p["fence_thickness"] if p["fence"] else -widest / 2 - wall
    left = min((x - max(h / 2 + wall, s + 2) for x, h, s in zip(xs, holes, half)), default=0.0)
    right = max((x + max(h / 2 + wall, s + 2) for x, h, s in zip(xs, holes, half)), default=0.0)
    return {"sizes": sizes, "holes": holes, "labels": labels, "xs": xs, "y": y, "label_y": label_y,
            "left": left, "right": right, "back": back, "front": front}


def _drill_check(p):
    if jig_drill_sizes(p) is None:
        return {"errors": ["Enter 1 to 10 drill sizes between 1 and 25 mm, separated by spaces. Use a point for decimals."]}
    q = jig_drill_layout(p)
    errors = []
    widest = max(q["holes"])
    if p["layout"] == "row" and p["count"] > 1 and p["spacing"] < widest + 2.4:
        errors.append(fp_msg("The holes are too close together. Use a spacing of at least {n} mm.",
                             n=math.ceil((widest + 2.4) * 2) / 2))
    if p["fence"] and p["edge"] < widest / 2 + 1:
        errors.append(fp_msg("The holes run into the fence. Set the distance from the edge to at least {n} mm.",
                             n=math.ceil((widest / 2 + 1) * 2) / 2))
    warnings = ["Clamp the guide down and let the drill bit cool. A hot bit melts the plastic."]
    if not p["sleeves"] and p["height"] < 2 * max(q["sizes"]):
        warnings.append("A guide less than two bit diameters high does not keep the drill straight.")
    height = p["height"] + (p["fence_depth"] if p["fence"] else 0)
    return {"errors": errors, "warnings": warnings,
            "facts": [_jig_size(q["right"] - q["left"], q["front"] - q["back"], height),
                      ("Hole diameters", ", ".join(f"{h:.4g}" for h in dict.fromkeys(q["holes"])) + " mm")]}


def _drill_build(p):
    """Printed top down: z = 0 is the face the drill enters, y is mirrored."""
    q = jig_drill_layout(p)
    s, H = FpSolid(), p["height"]
    x0, x1 = q["left"], q["right"]
    s.add(s.bevelled("z", fp_rounded(_jig_rect(x0, x1, -q["front"], -q["back"]), 2.0), 0, H, 0.6, 0))
    if p["fence"]:
        s.add(s.box(x0 + 2, x1 - 2, 0, p["fence_thickness"], H - 1, H + p["fence_depth"]))
    for x, d, label in zip(q["xs"], q["holes"], q["labels"]):
        s.cut(s.cylinder("z", (x, -q["y"]), d / 2, -1, H + 1))
        if not p["sleeves"]:  # a lead-in for the bit; sleeves need the full height
            s.cut(s.cone("z", (x, -q["y"]), d / 2 + 1.0, d / 2, -0.2, 0.8))
        for a, b, lo, hi in _label_boxes(label, x, q["label_y"]) if label else ():
            s.cut(s.box(a, b, -hi, -lo, -1, 0.6))
        # Notches to line up with a pencil mark
        s.cut(s.prism("z", [(x - 1.2, -q["front"] - 0.01), (x + 1.2, -q["front"] - 0.01), (x, -q["front"] + 1.2)], -1, H + 1))
        if not p["fence"]:
            s.cut(s.prism("z", [(x + 1.2, -q["back"] + 0.01), (x - 1.2, -q["back"] + 0.01), (x, -q["back"] - 1.2)], -1, H + 1))
    for x, tip in ((x0 - 0.01, x0 + 1.2), (x1 + 0.01, x1 - 1.2)):
        s.cut(s.prism("z", [(x, -q["y"] - 1.2), (x, -q["y"] + 1.2), (tip, -q["y"])], -1, H + 1))
    board = FpSolid()
    y0 = 0.05 if p["fence"] else q["back"] - 15
    board.add(board.box(x0 - 25, x1 + 25, y0, q["front"] + 25, -max(18.0, p["fence_depth"] + 4 if p["fence"] else 0), -0.05))
    return [fp_item("Drill guide", s.mesh(), count=p["quantity"], assembled=fp_pose(rx=180, move=(0, 0, H))),
            fp_item("Board", board.mesh(), assembled=np.eye(4), reference=True)]


DRILL_GUIDE = {
    "id": "drill_guide", "family": JIG_FAMILY, "name": "Drill guide",
    "hint": "Keeps a hand drill straight: a row of holes or a set of sizes, with an optional edge fence.",
    "icon": '<path d="M6 20h36v16H6z"/><circle cx="14" cy="28" r="2.5"/><circle cx="24" cy="28" r="3.5"/><circle cx="35" cy="28" r="4.5"/><path d="M24 4v14M21 7l6 3M21 12l6 3"/>',
    "fields": [
        _jig_choice("layout", "Holes", "set", [["set", "One of each size"], ["row", "Row of equal holes"]]),
        {"key": "sizes", "label": "Drill sizes (mm)", "type": "text", "default": "3 4 5 6 8", "max_length": 80, "wide": True,
         "hint": "Separate the sizes with spaces. Use a point for decimals.", "show_if": {"layout": "set"}},
        _jig_num("bit", "Drill size", 5, 1, 25, 0.1, show_if={"layout": "row"}),
        _jig_count("count", "Number of holes", 3, 1, 20, show_if={"layout": "row"}),
        _jig_num("spacing", "Hole spacing", 32, 3, 150, 0.5, show_if={"layout": "row"}),
        _jig_num("height", "Guide height", 25, 8, 80), _jig_num("wall", "Wall around the holes", 5, 2.4, 20, 0.2),
        _jig_num("clearance", "Hole clearance", 0.2, 0, 1, 0.05,
                 hint="Added to the hole diameter. Print one and adjust until the bit turns freely."),
        _jig_toggle("labels", "Engrave the size", True),
        _jig_toggle("fence", "Edge fence", False, group="Edge fence"),
        _jig_num("edge", "Hole distance from the edge", 9, 2, 100, 0.5, group="Edge fence", show_if={"fence": True}),
        _jig_num("fence_depth", "Fence depth", 14, 4, 50, group="Edge fence", show_if={"fence": True}),
        _jig_num("fence_thickness", "Fence thickness", 6, 3, 20, 0.5, group="Edge fence", show_if={"fence": True}),
        _jig_toggle("sleeves", "Metal sleeves", False, group="Metal sleeves"),
        _jig_num("sleeve_wall", "Sleeve wall thickness", 1, 0.3, 5, 0.05, group="Metal sleeves", show_if={"sleeves": True}),
        _JIG_COPIES,
    ],
    "presets": [
        {"name": "Drill size set", "params": {}},
        {"name": "Shelf pin holes", "params": {"layout": "row", "bit": 5, "count": 5, "spacing": 32, "fence": True, "edge": 37}},
        {"name": "Dowel joint", "params": {"layout": "row", "bit": 8, "count": 2, "spacing": 32, "fence": True, "edge": 9, "height": 30}},
    ],
    "check": _drill_check, "build": _drill_build, "slicer": JIG_SLICER,
}


# Corner clamp ---------------------------------------------------------------------
_CLAMP_POCKET = 5.0  # depth of the bolt tip in the jaw
_CLAMP_LIFT = 0.3    # jaw clearance above the base


def jig_clamp_layout(p: dict[str, Any]) -> dict[str, Any]:
    """Boards run from the corner (0, 0) along x and along ``u``; they meet inside at P."""
    angle = math.radians(p["angle"])
    c, sn = math.cos(angle), math.sin(angle)
    a, b = p["board_a"], p["board_b"]
    along_a, along_b = (b + a * c) / sn, (a + b * c) / sn
    corner = (along_a, a)
    half = angle / 2
    gap = p["relief"]
    jaw = min(40.0, p["arm"] - max(along_a, along_b))
    depth = jaw * math.cos(half)
    nut_af, nut_h, hole = JIG_BOLTS[p["bolt"]]
    post_half = nut_af / 2 / math.cos(math.pi / 6) + 3.5
    post = max(depth + p["travel"] + 1, (1.5 + post_half * math.cos(half)) / math.sin(half))
    post_depth = max(nut_h + 9, p["height"] * 0.6)
    return {"u": (c, sn), "n": (sn, -c), "along_a": along_a, "along_b": along_b, "corner": corner, "half": half,
            "gap": gap, "jaw": jaw, "depth": depth, "post": post, "post_half": post_half, "post_depth": post_depth,
            "bolt": 5 * math.ceil((_CLAMP_POCKET + post - depth + post_depth + 8) / 5)}


def _clamp_outline(p, q):
    """Base plate: around both fences and the post."""
    (c, sn), L, edge = q["u"], p["arm"], max(p["wall"], q["gap"] + 4)
    m = edge / math.tan(q["half"])
    cb, sb = math.cos(q["half"]), math.sin(q["half"])
    far, h = q["post"] + q["post_depth"], q["post_half"] + 2
    points = [(-m, -edge), (L, -edge), (L, p["board_a"]),
              (L * c - edge * sn, L * sn + edge * c), (L * c + p["board_b"] * sn, L * sn - p["board_b"] * c)]
    for v in (-h, h):
        points.append((q["corner"][0] + far * cb - v * sb, q["corner"][1] + far * sb + v * cb))
    return _jig_hull(points)


def _clamp_check(p):
    q = jig_clamp_layout(p)
    errors = []
    if min(q["along_a"], q["along_b"]) < 0:
        return {"errors": ["The two boards are too different in thickness for this angle."]}
    need = max(q["gap"] + 14, (q["gap"] * math.cos(q["half"]) + _CLAMP_POCKET + 5) / math.cos(q["half"]))
    if q["jaw"] < need:
        if need > 40:
            errors.append("The gap for glue is too large for this angle.")
        else:
            errors.append(fp_msg("The arms are too short for these boards. Use at least {n} mm.",
                                 n=math.ceil(p["arm"] + need - q["jaw"])))
    low = math.ceil(2 * (q["post_half"] - 1))
    if p["height"] < low:
        errors.append(fp_msg("The fence must be at least {n} mm high for this bolt.", n=low))
    outline = np.array(_clamp_outline(p, q))
    return {"errors": errors, "warnings": ["Tighten the bolt gently. Too much force bends the clamp."],
            "facts": [_jig_size(*np.ptp(outline, axis=0), p["base"] + p["height"]),
                      ("Bolt and nut", f"{p['bolt']} × {q['bolt']} mm")]}


def _clamp_build(p):
    q = jig_clamp_layout(p)
    (c, sn), (nx, ny) = q["u"], q["n"]
    L, W, B, top, gap = p["arm"], p["wall"], p["base"], p["base"] + p["height"], q["gap"]
    px, py = q["corner"]
    nut_af, nut_h, hole = JIG_BOLTS[p["bolt"]]
    zc = B + p["height"] / 2
    place = fp_pose(rz=math.degrees(q["half"]), move=(px, py, 0))
    s = FpSolid()
    s.add(s.prism("z", fp_rounded(_clamp_outline(p, q), 2.0), 0, B))
    m = W / math.tan(q["half"])
    s.add(s.prism("z", [(-m, -W), (L, -W), (L, 0), (0, 0)], 0, top),
          s.prism("z", [(-m, -W), (0, 0), (L * c, L * sn), (L * c - W * nx, L * sn - W * ny)], 0, top))
    D, h, E = q["post"], q["post_half"], q["post"] + q["post_depth"]
    s.add(fp_move(s.box(D, E, -h, h, 0, top), place))
    r = (nut_af + 0.3) / 2 / math.cos(math.pi / 6)
    hexagon = [(r * math.sin(k * math.pi / 3), zc + r * math.cos(k * math.pi / 3)) for k in range(6)]
    s.cut(fp_move(s.cylinder("x", (0, zc), hole / 2, D - 1, E + 1), place),
          fp_move(s.prism("x", hexagon, D - 1, D + nut_h + 0.3), place))
    if gap > 0:  # glue and the corner itself stay clear of the clamp
        s.cut(s.prism("z", fp_strip([(0, 0), (px, py)], 2 * gap), -1, top + 1))
    # Jaw: x runs from the inner corner towards the bolt
    J, jaw_h = q["jaw"], p["height"] - 0.5
    cb, sb = math.cos(q["half"]), math.sin(q["half"])
    nose = max(gap, 1.0)
    jaw = FpSolid()
    outline = [(nose * cb, -nose * sb), (J * cb, -J * sb), (J * cb, J * sb), (nose * cb, nose * sb)]
    jaw.add(jaw.prism("z", fp_rounded(outline, [0.2, 1.5, 1.5, 0.2]), 0, jaw_h))
    jaw.cut(jaw.cylinder("x", (0, p["height"] / 2 - _CLAMP_LIFT), hole / 2 + 0.2, q["depth"] - _CLAMP_POCKET, q["depth"] + 1))
    a, b, M = p["board_a"], p["board_b"], L + 40
    ref_a, ref_b = FpSolid(), FpSolid()
    e, tall = 0.05, max(p["height"] + 10, 30.0)
    ref_a.add(ref_a.prism("z", [(e, e), (M, e), (M, a - e), (a * c / sn + e, a - e)], B + e, B + tall))
    inner, outer = (px + e * c - e * nx, py + e * sn - e * ny), (a / sn * c + e * c + e * nx, a + e * sn + e * ny)
    ref_b.add(ref_b.prism("z", [outer, inner, (inner[0] + M * c, inner[1] + M * sn), (outer[0] + M * c, outer[1] + M * sn)],
                          B + e, B + tall))
    return [
        fp_item("Corner clamp", s.mesh(), count=p["quantity"]),
        fp_item("Clamp jaw", jaw.mesh(), count=p["quantity"],
                assembled=fp_pose(rz=math.degrees(q["half"]), move=(px, py, B + _CLAMP_LIFT)),
                motion={"type": "slide", "axis": [cb, sb, 0], "range": [0, p["travel"]], "start": 0.0}),
        fp_item("Board", ref_a.mesh(), reference=True), fp_item("Board", ref_b.mesh(), reference=True),
    ]


CORNER_CLAMP = {
    "id": "corner_clamp", "family": JIG_FAMILY, "name": "Corner clamp",
    "hint": "Holds two boards at a right angle, or any other, while the glue dries. Needs one bolt and nut.",
    "icon": '<path d="M8 40V8h32v6H14v26z"/><path d="M20 20h14L20 34z"/><path d="M30 30l11 11"/>',
    "fields": [
        _jig_num("angle", "Angle", 90, 45, 135, 0.5, "°"),
        _jig_num("board_a", "First board thickness", 18, 3, 50, 0.5), _jig_num("board_b", "Second board thickness", 18, 3, 50, 0.5),
        _jig_num("travel", "Jaw travel", 10, 3, 40), _jig_num("relief", "Gap for glue", 6, 0, 15, 0.5),
        _jig_num("arm", "Arm length", 75, 30, 200), _jig_num("height", "Fence height", 28, 12, 80),
        _jig_num("wall", "Fence thickness", 8, 4, 25, 0.5), _jig_num("base", "Base thickness", 5, 3, 15, 0.5),
        _jig_choice("bolt", "Bolt size", "M6", [[k, k] for k in JIG_BOLTS], literal_options=True),
        _JIG_COPIES,
    ],
    "presets": [
        {"name": "Right angle", "params": {}},
        {"name": "Picture frame", "params": {"board_a": 12, "board_b": 12, "arm": 60, "height": 20, "wall": 6, "bolt": "M5", "quantity": 4}},
        {"name": "Eight-sided box", "params": {"angle": 135, "arm": 80}},
    ],
    "check": _clamp_check, "build": _clamp_build, "slicer": JIG_SLICER,
}


# Clamping square ------------------------------------------------------------------
def _square_window(p) -> tuple[float, float]:
    """Start and end of the clamp opening along an arm."""
    half = math.radians(p["angle"]) / 2
    return p["width"] / math.tan(half) + 2, p["arm"] - p["rim"]


def _square_check(p):
    errors = []
    a, b = _square_window(p)
    if p["width"] < 2 * p["rim"] + 8:
        errors.append(fp_msg("The arms must be at least {n} mm wide for the clamp openings.", n=math.ceil(2 * p["rim"] + 8)))
    if b - a < 12:
        errors.append(fp_msg("The arms are too short for the clamp openings. Use at least {n} mm.", n=math.ceil(p["arm"] + 12 - b + a)))
    pts = np.array(_square_outline(p))
    return {"errors": errors, "warnings": [], "facts": [_jig_size(*np.ptp(pts, axis=0), p["thickness"])]}


def _square_outline(p):
    t = math.radians(p["angle"])
    c, sn, L, w, g = math.cos(t), math.sin(t), p["arm"], p["width"], p["relief"]
    k = w / math.tan(t / 2)
    start = [(g, 0.0), (g * c, g * sn)] if g > 0 else [(0.0, 0.0)]
    return [start[0], (L, 0), (L, w), (k, w), (L * c + w * sn, L * sn - w * c), (L * c, L * sn), *start[1:]]


def _square_build(p):
    s, T = FpSolid(), p["thickness"]
    corners = [0.2 if p["relief"] > 0 else 0.0, 2, 4, 6, 4, 2] + ([0.2] if p["relief"] > 0 else [])
    s.add(s.prism("z", fp_rounded(_square_outline(p), corners), 0, T))
    a, b = _square_window(p)
    window = s.prism("z", fp_rounded(_jig_rect(a, b, p["rim"], p["width"] - p["rim"]), 3), -1, T + 1)
    t = math.radians(p["angle"])
    # The second arm is the first one mirrored on the line that halves the angle
    c, sn = math.cos(t), math.sin(t)
    mirrored = [(x * c + y * sn, x * sn - y * c) for x, y in fp_rounded(_jig_rect(a, b, p["rim"], p["width"] - p["rim"]), 3)]
    s.cut(window, s.prism("z", mirrored, -1, T + 1))
    return [fp_item("Clamping square", s.mesh(), count=p["quantity"])]


CLAMPING_SQUARE = {
    "id": "clamping_square", "family": JIG_FAMILY, "name": "Clamping square",
    "hint": "Sits inside a corner and holds two boards at an exact angle with your own clamps.",
    "icon": '<path d="M8 40V12l4-4h28v12H20v20z"/><path d="M24 12h10v4H24zM12 24h4v10h-4z"/>',
    "fields": [
        _jig_num("angle", "Angle", 90, 45, 135, 0.5, "°"),
        _jig_num("arm", "Arm length", 110, 40, 250), _jig_num("width", "Arm width", 40, 15, 80),
        _jig_num("thickness", "Thickness", 18, 6, 50), _jig_num("rim", "Rim around the openings", 9, 4, 25, 0.5),
        _jig_num("relief", "Gap for glue", 8, 0, 20, 0.5), {**_JIG_COPIES, "default": 2},
    ],
    "check": _square_check, "build": _square_build, "slicer": JIG_SLICER,
}


# Center finder for round stock ----------------------------------------------------
_FINDER_OPEN = 6.0  # the ruler edge starts this far from the corner of the V


def _finder_smallest() -> float:
    return math.ceil((_FINDER_OPEN + 2) * math.sqrt(2))


def _finder_reach(p) -> tuple[float, float]:
    """Length of the fences and of the ruler edge."""
    r = p["diameter"] / 2
    return r + 5, r * math.sqrt(2) + max(4.0, r * 0.35)


def _finder_check(p):
    F, edge = _finder_reach(p)
    k = math.sqrt(0.5)
    T = p["fence_thickness"]
    return {"errors": [], "warnings": [],
            "facts": [("Fits round stock", f"Ø{_finder_smallest():g} – {p['diameter']:g} mm"),
                      _jig_size(max(edge, F * k) + T / k, 2 * k * (F + T), p["plate"] + p["fence_height"])]}


def _finder_build(p):
    """Printed plate down.  The ruler edge is y = 0 and halves the V that opens towards +x."""
    s = FpSolid()
    F, edge = _finder_reach(p)
    k, T, plate, top = math.sqrt(0.5), p["fence_thickness"], p["plate"], p["plate"] + p["fence_height"]
    s.add(s.prism("z", [(0, 0), (F * k, -F * k), (edge, -min(12.0, F * k)), (edge, 0)], 0, plate),
          s.prism("z", [(0, 0), (_FINDER_OPEN, 0), (_FINDER_OPEN, _FINDER_OPEN)], 0, plate))
    for side in (-1, 1):
        s.add(s.prism("z", [(0, 0), (F * k, side * F * k), ((F - T) * k, side * (F + T) * k), (-T / k, 0)], 0, top))
    stock = FpSolid()
    r = p["diameter"] / 2
    stock.add(stock.cylinder("z", (r / k, 0), r - 0.05, plate + 0.05, top + 25))
    turn = fp_pose(rx=180, move=(0, 0, top + 25))
    return [fp_item("Center finder", s.mesh(), count=p["quantity"], assembled=turn),
            fp_item("Round stock", stock.mesh(), assembled=turn, reference=True)]


CENTER_FINDER = {
    "id": "center_finder", "family": JIG_FAMILY, "name": "Center finder",
    "hint": "Marks the center of round or square stock: draw a line, turn the stock and draw another.",
    "icon": '<circle cx="28" cy="24" r="13"/><path d="M8 24L28 4M8 24l20 20M8 24h34"/>',
    "fields": [
        _jig_num("diameter", "Largest diameter", 60, 15, 250), _jig_num("plate", "Plate thickness", 3, 1.6, 8, 0.2),
        _jig_num("fence_height", "Fence height", 12, 4, 40), _jig_num("fence_thickness", "Fence thickness", 6, 3, 15, 0.5),
        _JIG_COPIES,
    ],
    "check": _finder_check, "build": _finder_build, "slicer": JIG_SLICER,
}


# Center line marker ---------------------------------------------------------------
def _marker_check(p):
    errors = []
    if p["bar_width"] < max(p["pencil"], p["peg"]) + 4:
        errors.append(fp_msg("The bar must be at least {n} mm wide for these holes and pegs.",
                             n=math.ceil(max(p["pencil"], p["peg"]) + 4)))
    if p["board"] < p["pencil"] + 4:
        errors.append(fp_msg("The largest board must be at least {n} mm for this pencil hole.", n=math.ceil(p["pencil"] + 4)))
    return {"errors": errors, "warnings": [],
            "facts": [_jig_size(p["board"] + 2 * p["peg"] + 6, p["bar_width"], p["bar"] + p["peg_height"])]}


def _marker_build(p):
    s = FpSolid()
    r, W, T = p["peg"] / 2, p["bar_width"], p["bar"]
    x = p["board"] / 2 + r
    end = x + r + 3
    s.add(s.bevelled("z", fp_rounded(_jig_rect(-end, end, -W / 2, W / 2), min(W / 2 - 0.1, r + 3)), 0, T, 0.5, 0))
    for side in (-1, 1):
        s.add(s.revolve("z", (side * x, 0), [(r, T - 0.5), (r, T + p["peg_height"] - 0.8), (r - 0.8, T + p["peg_height"])]))
    s.cut(s.cylinder("z", (0, 0), p["pencil"] / 2, -1, T + 1))
    board = FpSolid()
    board.add(board.box(-p["board"] / 2 + 0.05, p["board"] / 2 - 0.05, -W / 2 - 60, W / 2 + 60, T + 0.05, T + max(18.0, p["peg_height"] + 5)))
    turn = fp_pose(rx=180, move=(0, 0, T + max(18.0, p["peg_height"] + 5)))
    return [fp_item("Center line marker", s.mesh(), count=p["quantity"], assembled=turn),
            fp_item("Board", board.mesh(), assembled=turn, reference=True)]


CENTER_LINE_MARKER = {
    "id": "center_line_marker", "family": JIG_FAMILY, "name": "Center line marker",
    "hint": "Twist it until both pegs touch the board, then slide it along: the pencil draws the center line.",
    "icon": '<path d="M4 18h40v10H4z"/><circle cx="24" cy="23" r="2.5"/><path d="M8 28v10h5V28M35 28v10h5V28"/>',
    "fields": [
        _jig_num("board", "Largest board width", 60, 10, 220), _jig_num("pencil", "Pencil hole diameter", 7.8, 1, 15, 0.1),
        _jig_num("bar", "Bar thickness", 6, 3, 20, 0.5), _jig_num("bar_width", "Bar width", 18, 8, 50),
        _jig_num("peg", "Peg diameter", 8, 4, 20, 0.5), _jig_num("peg_height", "Peg height", 12, 4, 40), _JIG_COPIES,
    ],
    "check": _marker_check, "build": _marker_build, "slicer": JIG_SLICER,
}


# Sanding block --------------------------------------------------------------------
_SLOT_DEPTH, _SLOT_WALL, _SLOT_PLAY = 12.0, 4.0, 0.1
_WEDGE_FROM, _WEDGE_TO = 1.5, 15.0  # wedge along the slot, measured from its floor


def _wedge_width(y: float) -> float:
    return 2.2 + y / 12


def _sand_arc(r: float, half: float, up: bool):
    """Shallow or deep arc from left to right through (0, height), ends on y = 0."""
    drop = math.sqrt(max(0.0, r * r - half * half))
    a = math.asin(min(1.0, half / r))
    n = max(4, min(120, math.ceil(a / math.acos(1 - 0.01 / r))))
    return [(r * math.sin(t), (r * math.cos(t) - drop) * (1 if up else -1)) for t in np.linspace(-a, a, n + 1)]


def jig_sand_layout(p: dict[str, Any]) -> dict[str, Any]:
    """The paper lies between block and work, so the block is cut for the paper's back."""
    W, t = p["width"], p["paper"]
    radius = {"flat": 0.0, "rod": p["radius"] + t, "cove": p["radius"] - t}[p["shape"]]
    half = min(W / 2, max(radius, 0.1) * math.sin(math.radians(75))) if radius else W / 2
    rise = radius - math.sqrt(max(0.0, radius * radius - half * half)) if radius else 0.0
    shoulder = p["body"] + (rise if p["shape"] == "rod" else 0.0)
    slot = W / 2 - _SLOT_WALL - (_wedge_width(_SLOT_DEPTH) + t + _SLOT_PLAY)  # inner wall of the slot
    grip = min(20.0, slot - 3) if p["hold"] == "wedge" else min(20.0, W * 0.36)
    face = 2 * radius * math.asin(min(1.0, half / radius)) + W - 2 * half if radius > 0 else W
    strip = face + 2 * (shoulder + _SLOT_WALL + _SLOT_DEPTH) if p["hold"] == "wedge" else face
    return {"radius": radius, "half": half, "rise": rise, "shoulder": shoulder, "slot": slot, "grip": grip, "strip": strip}


def _sand_check(p):
    q = jig_sand_layout(p)
    errors = []
    if p["shape"] == "cove" and q["radius"] < 2:
        errors.append(fp_msg("The radius is too small for this sandpaper. Use at least {n} mm.", n=math.ceil((p["paper"] + 2) * 10) / 10))
    if q["grip"] < 7:
        errors.append(fp_msg("The block is too narrow for paper wedges. Use at least {n} mm, or glue the paper on.",
                             n=math.ceil(p["width"] + 2 * (7 - q["grip"]))))
    if p["hold"] == "wedge" and p["body"] < _SLOT_DEPTH + 4:
        errors.append(fp_msg("Paper wedges need a body at least {n} mm high.", n=round(_SLOT_DEPTH + 4)))
    facts = [_jig_size(p["length"], p["width"], q["shoulder"] + p["grip"] + (q["rise"] if p["shape"] == "cove" else 0)),
             ("Sandpaper strip", f"{p['length']:.4g} × {math.floor(q['strip'])} mm")]
    if p["shape"] != "flat":
        facts.append(("Width of the curve", f"{2 * q['half']:.3g} mm"))
    return {"errors": errors, "warnings": [], "facts": facts}


def _sand_build(p):
    """Profile in XY with the sanding face down, printed standing on one end so the curve is smooth."""
    q = jig_sand_layout(p)
    s, W, L, top = FpSolid(), p["width"], p["length"], q["shoulder"]
    curve = _sand_arc(q["radius"], q["half"], p["shape"] == "rod") if q["radius"] else []
    flat = W / 2 - q["half"] if curve else W / 2
    corners = [(-W / 2, 0), *curve, (W / 2, 0)] if flat > 0.05 else curve
    edge = 1.0 if flat > 2 else 0.0  # paper folds over a slightly rounded edge
    radii = [edge] + [0.0] * (len(corners) - 2) + [edge, 1.5, 1.5]
    s.add(s.prism("z", fp_rounded([*corners, (W / 2, top), (-W / 2, top)], radii), 0, L))
    g = q["grip"]
    round_top = min(8.0, g - 1, p["grip"] * 0.45)
    s.add(s.prism("z", fp_rounded([(-g, top - 1), (g, top - 1), (g, top + p["grip"]), (-g, top + p["grip"])],
                                  [0.0, 0.0, round_top, round_top]), 0, L))
    lift = q["rise"] if p["shape"] == "cove" else 0.0
    items = []
    if p["hold"] == "wedge":
        x, floor = q["slot"], top - _SLOT_DEPTH
        gap = p["paper"] + _SLOT_PLAY
        for side in (-1, 1):
            s.cut(s.prism("z", [(side * x, floor), (side * (x + _wedge_width(0) + gap), floor),
                                (side * (x + _wedge_width(_SLOT_DEPTH + 1) + gap), top + 1), (side * x, top + 1)], -1, L + 1))
        w = FpSolid()
        w.add(w.prism("x", [(_WEDGE_FROM, 0), (_WEDGE_TO, 0), (_WEDGE_TO, _wedge_width(_WEDGE_TO)),
                            (_WEDGE_FROM, _wedge_width(_WEDGE_FROM))], 0, L))
        right, left = np.eye(4), np.eye(4)
        right[:3, :3] = [[0, 0, 1], [1, 0, 0], [0, 1, 0]]
        right[:3, 3] = (x, -L, floor + lift)
        left[:3, :3] = [[0, 0, -1], [-1, 0, 0], [0, 1, 0]]
        left[:3, 3] = (-x, 0, floor + lift)
        items.append(fp_item("Paper wedge", w.mesh(), count=2 * p["quantity"], assembled=[right, left]))
    stand = fp_pose(rx=90, move=(0, 0, lift))
    work, t = FpSolid(), p["paper"]
    if p["shape"] == "flat":
        outline = _jig_rect(-W / 2 - 15, W / 2 + 15, -t - 15, -t - 0.02)
    else:
        rod = p["shape"] == "rod"
        r = p["radius"] - 0.02 if rod else p["radius"] + 0.02
        a = r * math.sin(math.asin(q["half"] / q["radius"]))
        base = math.sqrt(q["radius"] ** 2 - q["half"] ** 2) - math.sqrt(r * r - a * a)
        arc = [(x, y + (-base if rod else base)) for x, y in _sand_arc(r, a, rod)]
        # A rod shows as its sanded cap, a hollow as a board with the groove in it
        low = min(y for _, y in arc)
        rim = arc[0][1]
        shown = [(-a - 8, rim - 0.0), *arc, (a + 8, rim)] if not rod else arc
        outline = [*shown, (shown[-1][0], low - 14), (shown[0][0], low - 14)]
    work.add(work.prism("z", outline, -20, L + 20))
    return [fp_item("Sanding block", s.mesh(), count=p["quantity"], assembled=stand), *items,
            fp_item("Workpiece", work.mesh(), assembled=stand, reference=True)]


SANDING_BLOCK = {
    "id": "sanding_block", "family": JIG_FAMILY, "name": "Sanding block",
    "hint": "Flat, or shaped to sand a round edge or a hollow of any radius.",
    "icon": '<path d="M6 36c8-10 28-10 36 0V22H6z"/><path d="M15 22v-8q0-4 4-4h10q4 0 4 4v8"/>',
    "fields": [
        _jig_choice("shape", "Sands", "flat", [["flat", "Flat surfaces"], ["rod", "Round edges and rods"], ["cove", "Hollows and grooves"]], wide=True),
        _jig_num("radius", "Radius of the workpiece", 25, 2, 1000, 0.5, show_if={"shape": ["rod", "cove"]}),
        _jig_num("length", "Length", 110, 25, 230), _jig_num("width", "Width", 55, 20, 120), _jig_num("body", "Body height", 18, 6, 50),
        _jig_num("grip", "Grip height", 22, 8, 60),
        _jig_choice("hold", "Hold the paper with", "wedge", [["wedge", "Two printed wedges"], ["glue", "Glue or hook-and-loop"]], group="Sandpaper", wide=True),
        _jig_num("paper", "Sandpaper thickness", 0.3, 0, 4, 0.05, group="Sandpaper",
                 hint="Include the hook-and-loop layer if you use one."),
        _JIG_COPIES,
    ],
    "presets": [
        {"name": "Flat block", "params": {}},
        {"name": "Handrail or rod", "params": {"shape": "rod", "radius": 20, "width": 50}},
        {"name": "Hollow molding", "params": {"shape": "cove", "radius": 15, "width": 24, "hold": "glue", "length": 90}},
    ],
    "check": _sand_check, "build": _sand_build, "slicer": JIG_SLICER,
}


JIG_PARTS = [DRILL_GUIDE, CORNER_CLAMP, CLAMPING_SQUARE, CENTER_FINDER, CENTER_LINE_MARKER, SANDING_BLOCK]
