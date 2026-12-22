"""MacBook stands: vertical dock, riser, adjustable-angle stand and low wedges.

Side view coordinates are (Y, Z): the user sits at -Y, the hinge of the MacBook is
towards +Y.  Side panels print flat on their outer face, so every load runs along the
layers; crossbars slide down into dovetail slots and need no glue or screws.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .convex_csg import (
    ConvexModel, circle_outline, convex_box, convex_prism, rounded_rectangle,
)
from .parts_core import fp_item, fp_mesh

MACBOOK_FAMILY = "MacBook stands"

# Width, depth and closed height in mm, from Apple's technical specifications
# (support.apple.com 126320, 126321, 126322, 125405, 126318; apple.com/macbook-pro/specs)
# and, for models no longer sold, placedumac.com/en/content/160-macbook-size-dimensions.
MACBOOKS = {
    "air13": ("MacBook Air 13″ (M2–M5)", 304.1, 215.0, 11.3),
    "air15": ("MacBook Air 15″ (M2–M5)", 340.4, 237.6, 11.5),
    "neo": ("MacBook Neo", 297.5, 206.4, 12.7),
    "pro14": ("MacBook Pro 14″ (2021–2026)", 312.6, 221.2, 15.5),
    "pro16": ("MacBook Pro 16″ (2021–2026)", 355.7, 248.1, 16.8),
    "air13_old": ("MacBook Air 13″ (2018–2020)", 304.1, 212.4, 16.1),
    "pro13": ("MacBook Pro 13″ (2016–2022)", 304.1, 212.4, 15.6),
    "pro16_old": ("MacBook Pro 16″ (2019)", 357.9, 245.9, 16.2),
}


def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _flag(key, label, default, **kw):
    return {"key": key, "label": label, "type": "toggle", "default": default, **kw}


def _model_fields():
    own = {"show_if": {"model": "custom"}}
    options = [[k, row[0]] for k, row in MACBOOKS.items()] + [["custom", "Other laptop"]]
    return [
        {"key": "model", "label": "MacBook model", "type": "select", "default": "pro14", "options": options,
         "wide": True, "hint": "For a MacBook in a hard case, pick Other laptop and enter its size with the case."},
        _num("laptop_width", "Laptop width", 312.0, 250, 420, 0.5, **own),
        _num("laptop_depth", "Laptop depth", 221.0, 180, 300, 0.5, **own),
        _num("laptop_thickness", "Closed thickness", 16.0, 8, 35, 0.1, **own),
    ]


def macbook_size(p: dict[str, Any]) -> tuple[float, float, float]:
    """Width, depth and closed thickness of the chosen laptop."""
    if p["model"] == "custom":
        return p["laptop_width"], p["laptop_depth"], p["laptop_thickness"]
    return MACBOOKS[p["model"]][1:]


_LID_LEAN = math.radians(105.0)  # open screen against the desk, for the preview and balance
_LID_SHARE = 0.3  # assumed share of the weight in the screen


def open_balance(depth: float, angle: float) -> float:
    """Horizontal distance from the front edge to the centre of gravity, screen open."""
    base = depth * math.cos(angle)
    return (1 - _LID_SHARE) * base / 2 + _LID_SHARE * (base - math.cos(_LID_LEAN) * depth / 2)


# ---------------------------------------------------------------------------
# Shared shapes
# ---------------------------------------------------------------------------
def _rounded(points, radii) -> list[tuple[float, float]]:
    """Convex counter-clockwise outline with a radius per corner."""
    pts = [np.asarray(q, dtype=float) for q in points]
    radii = [radii] * len(pts) if isinstance(radii, (int, float)) else radii
    out: list[tuple[float, float]] = []
    for i, (corner, r) in enumerate(zip(pts, radii)):
        back, ahead = pts[i - 1] - corner, pts[(i + 1) % len(pts)] - corner
        la, lb = np.linalg.norm(back), np.linalg.norm(ahead)
        back, ahead = back / la, ahead / lb
        half = math.acos(float(np.clip(back @ ahead, -1, 1))) / 2
        r = min(r, 0.45 * min(la, lb) * math.tan(half))
        if r < 0.05:
            out.append((float(corner[0]), float(corner[1])))
            continue
        middle = back + ahead
        centre = corner + middle / np.linalg.norm(middle) * r / math.sin(half)
        a0 = math.atan2(*(corner + back * r / math.tan(half) - centre)[::-1])
        a1 = math.atan2(*(corner + ahead * r / math.tan(half) - centre)[::-1])
        sweep = (a1 - a0) % (2 * math.pi)
        for t in np.linspace(0, 1, max(3, int(math.degrees(sweep) / 9))):
            a = a0 + t * sweep
            out.append((float(centre[0] + r * math.cos(a)), float(centre[1] + r * math.sin(a))))
    return out


class _Panel:
    """A flat side part in print position: drawn in side view, inner face up."""

    def __init__(self, side: int, thickness: float) -> None:
        self.side, self.thick, self.model = side, thickness, ConvexModel()

    def shape(self, points, z0=0.0, z1=None):
        # The right-hand part is the mirror image, so its Y axis is flipped on the bed.
        return convex_prism([(-self.side * y, z) for y, z in points], z0, self.thick if z1 is None else z1)

    def slot(self, y, z0, z1, clearance):
        """Dovetail for a crossbar, open at the top."""
        n, f, d = _BAR / 2 + clearance / 2, _FLARE / 2 + clearance / 2, self.thick / 2
        c, t = -self.side * y, self.thick
        lean = (f - n) / d
        section = [(t - d, c - f), (t - d, c + f), (t + 1, c + n - lean), (t + 1, c - n + lean)]
        self.model.cut(convex_prism(section, z0, z1, u=(0, 0, 1), v=(1, 0, 0)))

    def item_mesh(self, name):
        return fp_mesh(*self.model.mesh(), name)

    def pose(self, outer):
        """Bed to assembly; ``outer`` is the distance of the outer face from the middle."""
        out = np.eye(4)
        out[:3, :3] = [[0, 0, -self.side], [-self.side, 0, 0], [0, 1, 0]]
        out[0, 3] = self.side * outer
        return out


_BAR, _FLARE = 6.0, 12.0


def crossbar_model(inner: float, height: float, depth: float) -> ConvexModel:
    """Upright bar between two inner faces ``inner`` apart, with dovetail ends."""
    model = ConvexModel().add(convex_box(-inner / 2, inner / 2, -_BAR / 2, _BAR / 2, 0.0, height))
    end = depth - 0.3
    flare = _BAR / 2 + (_FLARE - _BAR) / 2 * end / depth
    for s in (-1, 1):
        x = s * inner / 2
        model.add(convex_prism([(x, -_BAR / 2), (x, _BAR / 2), (x + s * end, flare), (x + s * end, -flare)],
                               0.0, height))
    return model


def _move(x=0.0, y=0.0, z=0.0):
    out = np.eye(4)
    out[:3, 3] = [x, y, z]
    return out


def _tilt(angle, y=0.0, z=0.0):
    """Rotation that raises +Y by ``angle``, then a move."""
    c, s = math.cos(angle), math.sin(angle)
    out = np.eye(4)
    out[1:3, 1:3] = [[c, -s], [s, c]]
    out[1:3, 3] = [y, z]
    return out


def _slab(width, depth, z0, z1):
    return fp_mesh(*ConvexModel().add(convex_prism(
        rounded_rectangle(-width / 2, width / 2, 0.0, depth, 11.0), z0, z1)).mesh(), "macbook")


def _open_macbook(size, poses) -> list[dict[str, Any]]:
    """Keyboard half and screen for the preview, one pose (front corner) per position."""
    width, depth, thick = size
    split = 0.65 * thick
    lids = []
    for pose in poses:
        hinge = pose @ np.array([0.0, depth, split + 0.5, 1.0])
        lids.append(_tilt(_LID_LEAN, hinge[1], hinge[2]))
    return [fp_item("MacBook", _slab(width, depth, 0.05, split), assembled=poses[0], reference=True,
                    motion=_steps(poses), color="#b9bec6"),
            fp_item("Screen", _slab(width, depth, 0.0, thick - split), assembled=lids[0], reference=True,
                    motion=_steps(lids), color="#b9bec6")]


def _steps(poses):
    if len(poses) < 2:
        return None
    first = np.linalg.inv(poses[0])
    return {"type": "steps", "steps": [(q @ first).tolist() for q in poses]}


_GAP = 0.5  # play between the MacBook and the lip


def _lip_outline(seat, up, out, thick, height):
    """Front lip standing on a sloped seat; its foot reaches into the part."""
    b = min(1.5, height / 3, thick / 3)
    back, front = -_GAP, -_GAP - thick
    pts = [(front, -3.0), (back, -3.0), (back, height - b), (back - b, height), (front + b, height),
           (front, height - b)]
    return [tuple(seat + up * a + out * c) for a, c in pts]


def _lip_warnings(p) -> list[Any]:
    if p["lip"] > 0.6 * macbook_size(p)[2]:
        return ["The front lip is taller than the keyboard half and may press on your wrists."]
    return []


def _width_checks(p, errors, warnings) -> None:
    width = macbook_size(p)[0]
    if p["width"] > width:
        errors.append("The stand is wider than the MacBook.")
    elif p["width"] < 0.5 * width:
        warnings.append("The stand is narrow for this MacBook and may rock sideways.")


# ---------------------------------------------------------------------------
# Vertical dock
# ---------------------------------------------------------------------------
DOCK_FIELDS = [
    *_model_fields(),
    {"key": "slots", "label": "Number of slots", "type": "select", "default": "1",
     "options": [["1", "1"], ["2", "2"], ["3", "3"]], "literal_options": True},
    _num("other_thickness", "Thickness of the other devices", 16.0, 5, 40, 0.5,
         show_if={"slots": ["2", "3"]}, hint="A second laptop or a tablet for the extra slots."),
    _num("liner", "Felt thickness", 1.0, 0, 4, 0.5,
         hint="Felt or thin foam glued inside the slots protects the finish. 0 for none."),
    _num("clearance", "Room in the slot", 2.0, 0.5, 6, 0.5,
         hint="Extra width so that the rubber feet of the MacBook pass."),
    _num("length", "Dock length", 130.0, 70, 240),
    _num("height", "Slot depth", 55.0, 30, 110),
    _num("foot", "Foot beyond the slots", 28.0, 12, 80, hint="A wider foot is harder to tip over."),
    _flag("windows", "Openings in the walls", True, hint="Lets air through and saves filament."),
    _flag("feet", "Recesses for rubber feet", False),
    _num("feet_diameter", "Rubber foot diameter", 10.0, 5, 20, 0.5, show_if={"feet": True}),
]
_DIVIDER, _WALL_TOP = 8.0, 5.0


def dock_layout(p: dict[str, Any]) -> dict[str, Any]:
    _, depth, thick = macbook_size(p)
    extra = 2 * p["liner"] + p["clearance"]
    widths = [thick + extra] + [p["other_thickness"] + extra] * (int(p["slots"]) - 1)
    total = sum(widths) + _DIVIDER * (len(widths) - 1)
    edges, y = [], -total / 2
    for w in widths:
        edges.append((y, y + w))
        y += w + _DIVIDER
    half = total / 2 + p["foot"]
    floor = 5.0 + p["liner"]
    # The MacBook is in the first slot, nearest to the -Y side of the foot.
    lean = math.degrees(math.atan2(p["foot"] + widths[0] / 2, floor + depth / 2))
    return {"slots": edges, "half": half, "floor": floor, "top": floor + p["height"], "lean": lean}


def check_dock(p: dict[str, Any]) -> dict[str, Any]:
    errors, warnings = [], []
    lay = dock_layout(p)
    width, depth, _ = macbook_size(p)
    if p["feet"] and p["feet_diameter"] + 8 > p["foot"]:
        errors.append("The rubber feet are too large for this stand.")
    if p["height"] > 0.45 * depth:
        warnings.append("The slot covers a large part of the MacBook and may block its ports and air vents.")
    if lay["lean"] < 10:
        warnings.append("The dock is narrow and may tip over. Make the foot wider.")
    if p["length"] < 0.3 * width:
        warnings.append("The dock is short for this MacBook. Make it longer.")
    facts = [("Slot width", f"{lay['slots'][0][1] - lay['slots'][0][0]:.1f} mm"),
             ("Footprint", f"{p['length']:.0f} × {2 * lay['half']:.0f} mm"),
             ("Leans this far before tipping", f"{lay['lean']:.0f}°")]
    return {"errors": errors, "warnings": warnings, "facts": facts}


def build_dock(p: dict[str, Any]) -> list[dict[str, Any]]:
    lay = dock_layout(p)
    x, half, floor, top = p["length"] / 2, lay["half"], lay["floor"], lay["top"]

    def yz(points):
        return convex_prism(points, -x, x, u=(0, 1, 0), v=(0, 0, 1))

    model = ConvexModel().add(convex_box(-x, x, -half, half, 0.0, floor))
    left, right = lay["slots"][0][0], lay["slots"][-1][1]
    spread = _WALL_TOP + 0.6 * max(p["foot"] - _WALL_TOP - 4.0, 0.0)
    for edge, s in ((left, -1), (right, 1)):
        model.add(yz([(edge, 1.0), (edge + s * spread, 1.0), (edge + s * spread, floor + 1.0),
                      (edge + s * _WALL_TOP, top - 1.5), (edge + s * (_WALL_TOP - 1.5), top),
                      (edge + s * 2.0, top), (edge, top - 3.0)]))
    for (_, a), (b, _) in zip(lay["slots"][:-1], lay["slots"][1:]):
        model.add(yz([(a, 1.0), (b, 1.0), (b, top - 3.0), (b - 2.0, top), (a + 2.0, top), (a, top - 3.0)]))
    if p["windows"]:
        count = max(1, round(p["length"] / 65.0))
        pitch = (p["length"] - 12.0) / count
        z0, z1 = floor + 8.0, top - 9.0
        for i in range(count):
            c, w = -x + 6.0 + pitch * (i + 0.5), (pitch - 12.0) / 2
            if z1 - z0 >= w + 6.0:
                model.cut(convex_prism([(c - w, z0), (c + w, z0), (c + w, z1 - w), (c, z1), (c - w, z1 - w)],
                                       -half - 1, half + 1, u=(1, 0, 0), v=(0, 0, 1)))
    if p["feet"]:
        r = p["feet_diameter"] / 2
        for a in (-x + r + 4, x - r - 4):
            for b in (-half + r + 4, half - r - 4):
                model.cut(convex_prism(circle_outline(r, 40, a, b), -1.0, 1.0))
    model.keep(convex_prism(rounded_rectangle(-x, x, -half, half, 8.0), -1.0, top + 1.0))
    width, depth, thick = macbook_size(p)
    stood = np.eye(4)
    stood[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    middle = sum(lay["slots"][0]) / 2
    stood[:3, 3] = [0.0, middle + thick / 2, floor]
    return [fp_item("Dock", fp_mesh(*model.mesh(), "macbook_dock")),
            fp_item("MacBook", _slab(width, depth, 0.0, thick), assembled=stood, reference=True, color="#b9bec6")]


# ---------------------------------------------------------------------------
# Fixed riser and low wedges: a sloped side panel
# ---------------------------------------------------------------------------
_PAD_FIELD = _num("pad", "Recess for grip strips", 1.0, 0, 3, 0.5,
                  hint="Shallow recesses for stick-on rubber or felt. 0 for none.")

RISER_FIELDS = [
    *_model_fields(),
    _num("lift", "Front edge height", 70.0, 28, 180, hint="Height of the keyboard's front edge above the desk."),
    _num("angle", "Tilt angle", 12.0, 0, 25, 1, "°"),
    _num("width", "Stand width", 210.0, 120, 340,
         hint="The crossbars are almost this long, so keep it within your print bed."),
    _num("thickness", "Side panel thickness", 12.0, 10, 20),
    _num("bar_height", "Crossbar height", 40.0, 15, 80),
    _num("lip", "Front lip height", 5.0, 2, 15, 0.5),
    _PAD_FIELD,
    _num("clearance", "Fit clearance", 0.3, 0.1, 0.8, 0.05, hint="Gap around the dovetail joints."),
]

WEDGE_FIELDS = [
    *_model_fields(),
    _num("angle", "Tilt angle", 8.0, 3, 15, 1, "°"),
    _num("lift", "Front edge height", 8.0, 6, 25, hint="Height of the keyboard's front edge above the desk."),
    _num("thickness", "Wedge width", 30.0, 20, 60),
    _num("lip", "Front lip height", 5.0, 2, 15, 0.5),
    _PAD_FIELD,
]
_POST, _LIP_THICK = 24.0, 6.0


def slope_layout(p: dict[str, Any]) -> dict[str, Any]:
    """Side view of a sloped panel; Y = 0 is the front edge of the MacBook."""
    depth = macbook_size(p)[1]
    a = math.radians(p["angle"])
    up, out = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
    balance = open_balance(depth, a)
    front = -(_GAP + _LIP_THICK) * math.cos(a)
    rear = max(0.8 * depth * math.cos(a), balance + 24.0)

    def top(y):
        return p["lift"] + y * math.tan(a)

    return {"a": a, "up": up, "out": out, "seat": np.array([0.0, p["lift"]]), "front": front, "rear": rear,
            "top": top, "balance": balance, "high": top(rear)}


def _slope_panel(p, lay, panel, post, beam) -> None:
    top, front, rear = lay["top"], lay["front"], lay["rear"]
    panel.model.add(panel.shape(_rounded([(front, 0), (rear, 0), (rear, top(rear)), (front, top(front))],
                                         [3.0, 3.0, 5.0, 0.0])))
    panel.model.add(panel.shape(_lip_outline(lay["seat"], lay["up"], lay["out"], _LIP_THICK, p["lip"])))
    y0, y1 = front + post, rear - post
    need = 2 * beam + 8.0
    if lay["a"] > 1e-6:
        y0 = max(y0, (need - p["lift"]) / math.tan(lay["a"]))
    if y1 - y0 >= 20 and top(y0) >= need - 1e-6:
        panel.model.cut(panel.shape(_rounded([(y0, beam), (y1, beam), (y1, top(y1) - beam), (y0, top(y0) - beam)],
                                             8.0), -1.0, panel.thick + 1))
    if p["pad"] > 0:
        for y in (front + post + 3.0, rear - post - 28.0):
            corners = [lay["seat"] + lay["up"] * s + lay["out"] * h
                       for s, h in ((y, -p["pad"]), (y + 25.0, -p["pad"]), (y + 25.0, 1.0), (y, 1.0))]
            panel.model.cut(panel.shape([tuple(q) for q in corners], -1.0, panel.thick + 1))


def riser_bars(p, lay) -> list[tuple[float, float, float]]:
    """(Y, bottom, height) of the front and the rear crossbar."""
    out = []
    for y in (lay["front"] + _POST / 2, lay["rear"] - _POST / 2):
        top = lay["top"](y - _FLARE / 2) - 1.0  # clear of the MacBook
        height = min(p["bar_height"], top - 5.0)
        out.append((y, top - height, height))
    return out


def check_riser(p: dict[str, Any]) -> dict[str, Any]:
    errors, warnings = [], _lip_warnings(p)
    lay = slope_layout(p)
    _width_checks(p, errors, warnings)
    if lay["high"] > 0.9 * p["width"]:
        warnings.append("The riser is tall and narrow and may sway. Make it wider or lower.")
    longest = max(p["width"] - p["thickness"], lay["rear"] - lay["front"])
    facts = [("Rear edge height", f"{lay['high']:.0f} mm"),
             ("Footprint", f"{p['width']:.0f} × {lay['rear'] - lay['front']:.0f} mm"),
             ("Longest printed part", f"{longest:.0f} mm")]
    return {"errors": errors, "warnings": warnings, "facts": facts}


def build_riser(p: dict[str, Any]) -> list[dict[str, Any]]:
    lay = slope_layout(p)
    bars = riser_bars(p, lay)
    items = []
    for side, name in ((-1, "Left side"), (1, "Right side")):
        panel = _Panel(side, p["thickness"])
        _slope_panel(p, lay, panel, _POST, 14.0)
        for y, z, _ in bars:
            panel.slot(y, z, lay["high"] + 20.0, p["clearance"])
        items.append(fp_item(name, panel.item_mesh("riser_side"), assembled=panel.pose(p["width"] / 2)))
    for (y, z, height), name in zip(bars, ("Front crossbar", "Rear crossbar")):
        bar = crossbar_model(p["width"] - 2 * p["thickness"], height, p["thickness"] / 2)
        items.append(fp_item(name, fp_mesh(*bar.mesh(), "crossbar"), assembled=_move(0, y, z), color="#8aa0b8"))
    return items + _open_macbook(macbook_size(p), [_tilt(lay["a"], 0.0, p["lift"])])


def check_wedges(p: dict[str, Any]) -> dict[str, Any]:
    lay = slope_layout(p)
    warnings = _lip_warnings(p)
    if lay["high"] > 2.2 * p["thickness"]:
        warnings.append("The wedges are tall and thin and may fall over. Make them wider or lower.")
    return {"errors": [], "warnings": warnings, "facts": [
        ("Rear edge height", f"{lay['high']:.0f} mm"),
        ("Longest printed part", f"{lay['rear'] - lay['front']:.0f} mm")]}


def build_wedges(p: dict[str, Any]) -> list[dict[str, Any]]:
    lay = slope_layout(p)
    panel = _Panel(-1, p["thickness"])
    _slope_panel(p, lay, panel, 10.0, 7.0)
    apart = 0.35 * macbook_size(p)[0] + p["thickness"] / 2
    poses = [panel.pose(apart), _move(2 * apart - p["thickness"]) @ panel.pose(apart)]
    return [fp_item("Wedge", panel.item_mesh("wedge"), count=2, assembled=poses)] + _open_macbook(
        macbook_size(p), [_tilt(lay["a"], 0.0, p["lift"])])


# ---------------------------------------------------------------------------
# Adjustable-angle stand
# ---------------------------------------------------------------------------
# From the outside in, each side has a rail on the desk, a prop and an arm.  The arm turns
# on a bolt at the front; a rod through both props drops into notches along the rails.
TILT_FIELDS = [
    *_model_fields(),
    _num("low_angle", "Lowest angle", 10.0, 5, 20, 1, "°"),
    _num("high_angle", "Steepest angle", 30.0, 15, 40, 1, "°"),
    {"key": "positions", "label": "Number of positions", "type": "integer", "default": 5, "min": 2, "max": 8,
     "step": 1, "unit": ""},
    _num("width", "Stand width", 210.0, 140, 340,
         hint="The crossbars are almost this long, so keep it within your print bed."),
    _num("lip", "Front lip height", 5.0, 2, 15, 0.5),
    _PAD_FIELD,
    _num("clearance", "Fit clearance", 0.3, 0.1, 0.8, 0.05, hint="Gap around the joints and the nuts."),
]
_SIDE = 10.0  # thickness of rails, props and arms
_AIR = 0.4  # between moving side parts
_RAIL_H, _HINGE_Z, _ROD_Z = 18.0, 26.0, 14.0
_BEAM = 11.0  # half height of an arm
_PIVOT_MAX, _ARM_MAX = 107.0, 206.0  # keep rails and arms printable on a 220 mm bed
_SEAT_U = -10.0  # front edge of the MacBook, measured from the hinge along the arm
_ROD = 8.0  # across the flats of the rod's eight-sided ends
_NOTCH_R = _ROD / 2 / math.cos(math.pi / 8) + 0.35
_PROP_R = 9.0
_BOLT_R = 2.75
_NUT_FLATS, _NUT_DEEP = 8.0, 5.3  # M5, deep enough for a lock nut


def tilt_layout(p: dict[str, Any]) -> dict[str, Any]:
    depth = macbook_size(p)[1]
    lo, hi = math.radians(p["low_angle"]), math.radians(max(p["high_angle"], p["low_angle"] + 1))
    pivot = min(0.5 * depth, _PIVOT_MAX)
    arm = min(0.85 * depth, _ARM_MAX) + _SEAT_U
    drop = _HINGE_Z - _ROD_Z
    prop = pivot * math.sin(hi) + drop + 4.0

    def foot(angle):
        return pivot * math.cos(angle) + math.sqrt(prop ** 2 - (pivot * math.sin(angle) + drop) ** 2)

    far, near = foot(lo), foot(hi)
    notches = np.linspace(far, near, int(p["positions"]))
    angles = []
    for y in notches:  # foot() falls steadily with the angle
        a, b = lo, hi
        for _ in range(50):
            m = (a + b) / 2
            a, b = (m, b) if foot(m) > y else (a, m)
        angles.append((a + b) / 2)
    balance = max(_SEAT_U * math.cos(a) + open_balance(depth, a) for a in angles)
    rear_bar = float(far) + 15.0
    return {"pivot": pivot, "prop": prop, "notches": [float(y) for y in notches], "angles": angles,
            "pitch": float(far - near) / (int(p["positions"]) - 1), "front": -18.0, "rear_bar": rear_bar,
            "rear": max(rear_bar + 12.0, balance + 24.0), "arm": arm, "front_bar": 28.0,
            "arm_bars": (22.0, arm - 12.0)}


def check_tilt(p: dict[str, Any]) -> dict[str, Any]:
    errors, warnings = [], _lip_warnings(p)
    lay = tilt_layout(p)
    _width_checks(p, errors, warnings)
    if p["high_angle"] < p["low_angle"] + 5:
        errors.append("The steepest angle must be at least 5° above the lowest angle.")
    elif lay["pitch"] < 2 * _NOTCH_R + 1.6:
        errors.append("Too many positions for this range of angles. Use fewer positions or a wider range.")
    longest = max(p["width"], lay["rear"] - lay["front"], lay["arm"] - _SEAT_U + 7)
    facts = [("Angles", ", ".join(f"{math.degrees(a):.0f}°" for a in lay["angles"])),
             ("Footprint", f"{p['width']:.0f} × {lay['rear'] - lay['front']:.0f} mm"),
             ("Longest printed part", f"{longest:.0f} mm"),
             ("Front hinge bolts and nuts", "2 × M5 × 30 mm"),
             ("Prop bolts and nuts", "2 × M5 × 20 mm")]
    return {"errors": errors, "warnings": warnings, "facts": facts}


def tilt_rail(p, lay, side) -> _Panel:
    panel = _Panel(side, _SIDE)
    model = panel.model
    model.add(panel.shape(_rounded([(lay["front"], 0), (lay["rear"], 0), (lay["rear"], _RAIL_H),
                                    (lay["front"], _RAIL_H)], [2.0, 2.0, 5.0, 5.0])))
    eye = circle_outline(_BEAM, 48, 0.0, _HINGE_Z)
    model.add(panel.shape(np.concatenate((eye, [(-15.0, 2.0), (15.0, 2.0)]))))
    # Spacer that leaves room for the prop between rail and arm.
    model.add(panel.shape(eye, 1.0, 2 * _SIDE + 2 * _AIR - 0.2))
    model.cut(panel.shape(circle_outline(_BOLT_R, 32, 0.0, _HINGE_Z), -1.0, 3 * _SIDE))
    for y in lay["notches"]:
        ring = circle_outline(_NOTCH_R, 32, y, _ROD_Z)
        model.cut(panel.shape(np.concatenate((ring, [(y - _NOTCH_R, _RAIL_H + 5), (y + _NOTCH_R, _RAIL_H + 5)])),
                              -1.0, _SIDE + 1))
    for y in (lay["front_bar"], lay["rear_bar"]):
        panel.slot(y, 3.0, _RAIL_H + 5.0, p["clearance"])
    return panel


def tilt_arm(p, lay, side) -> _Panel:
    """Arm in its own frame: the hinge is at (0, 0) and the MacBook lies on the top edge."""
    panel = _Panel(side, _SIDE)
    front, end = _SEAT_U - _GAP - _LIP_THICK, lay["arm"]
    panel.model.add(panel.shape(_rounded([(front, -_BEAM), (end, -_BEAM), (end, _BEAM), (front, _BEAM)],
                                         [9.0, 9.0, 4.0, 0.0])))
    panel.model.add(panel.shape(_lip_outline(np.array([_SEAT_U, _BEAM]), np.array([1.0, 0.0]),
                                             np.array([0.0, 1.0]), _LIP_THICK, p["lip"])))
    for u in (0.0, lay["pivot"]):
        panel.model.cut(panel.shape(circle_outline(_BOLT_R, 32, u, 0.0), -1.0, _SIDE + 1))
        nut = circle_outline((_NUT_FLATS + p["clearance"]) / math.sqrt(3), 6, u, 0.0)
        panel.model.cut(panel.shape(nut, _SIDE - _NUT_DEEP, _SIDE + 1))
    if p["pad"] > 0:
        for u in (34.0, end - 48.0):
            panel.model.cut(panel.shape([(u, _BEAM - p["pad"]), (u + 25, _BEAM - p["pad"]), (u + 25, _BEAM + 1),
                                         (u, _BEAM + 1)], -1.0, _SIDE + 1))
    for u in lay["arm_bars"]:
        panel.slot(u, -7.0, _BEAM + 5.0, p["clearance"])
    return panel


def tilt_prop_model(p, lay) -> ConvexModel:
    length = lay["prop"]
    model = ConvexModel().add(convex_prism(np.concatenate((
        circle_outline(_PROP_R, 48), circle_outline(_PROP_R, 48, length))), 0.0, _SIDE))
    model.cut(convex_prism(circle_outline(_BOLT_R, 32), -1.0, _SIDE + 1))
    model.cut(convex_prism(_octagon(_ROD + p["clearance"], length), -1.0, _SIDE + 1))
    return model


def _octagon(flats, cx=0.0, cy=0.0):
    return circle_outline(flats / 2 / math.cos(math.pi / 8), 8, cx, cy, phase=math.pi / 8)


def tilt_rod_model(p) -> ConvexModel:
    """Rod across both sides; its wide middle keeps the props apart."""
    half, shoulder = p["width"] / 2, p["width"] / 2 - 2 * _SIDE - 2 * _AIR
    model = ConvexModel().add(convex_prism(_octagon(_ROD, 0.0, _ROD / 2), -half, half, u=(0, 1, 0), v=(0, 0, 1)))
    return model.add(convex_box(-shoulder, shoulder, -7.0, 7.0, 0.0, _ROD))


def tilt_poses(p, lay, index: int) -> dict[str, np.ndarray]:
    """World poses of the arm frame, the prop frame and the rod for one notch."""
    angle, y = lay["angles"][index], lay["notches"][index]
    arm = _tilt(angle, 0.0, _HINGE_Z)
    top = (arm @ np.array([0.0, lay["pivot"], 0.0, 1.0]))[1:3]
    lean = math.atan2(_ROD_Z - top[1], y - top[0])
    return {"arm": arm, "prop": _tilt(lean, top[0], top[1]), "rod": _tilt(lean, y, _ROD_Z)}


def build_tilt(p: dict[str, Any]) -> list[dict[str, Any]]:
    lay = tilt_layout(p)
    poses = [tilt_poses(p, lay, i) for i in range(len(lay["notches"]))]
    half = p["width"] / 2
    items = []
    names = {-1: ("Left rail", "Left arm"), 1: ("Right rail", "Right arm")}
    for side in (-1, 1):
        rail = tilt_rail(p, lay, side)
        items.append(fp_item(names[side][0], rail.item_mesh("tilt_rail"), assembled=rail.pose(half)))
    arm_at = half - 2 * _SIDE - 2 * _AIR
    for side in (-1, 1):
        arm = tilt_arm(p, lay, side)
        mesh = arm.item_mesh("tilt_arm")
        places = [q["arm"] @ arm.pose(arm_at) for q in poses]
        items.append(fp_item(names[side][1], mesh, assembled=places[0], motion=_steps(places), color="#8aa0b8"))
    # A prop lies in the bed's XY plane; stand it up with its length along the prop frame's Y.
    stand = np.eye(4)
    stand[:3, :3] = [[0, 0, 1], [1, 0, 0], [0, 1, 0]]
    prop = fp_mesh(*tilt_prop_model(p, lay).mesh(), "tilt_prop")
    for x, name in ((-half + _SIDE + _AIR, "Left prop"), (half - 2 * _SIDE - _AIR, "Right prop")):
        places = [q["prop"] @ _move(x) @ stand for q in poses]
        items.append(fp_item(name, prop, assembled=places[0], motion=_steps(places)))
    places = [q["rod"] @ _move(0, 0, -_ROD / 2) for q in poses]
    items.append(fp_item("Prop rod", fp_mesh(*tilt_rod_model(p).mesh(), "prop_rod"), assembled=places[0],
                         motion=_steps(places), color="#8aa0b8"))
    rail_bar = fp_mesh(*crossbar_model(p["width"] - 2 * _SIDE, _ROD_Z - 3.0, _SIDE / 2).mesh(), "rail_bar")
    items.append(fp_item("Rail crossbar", rail_bar, count=2, assembled=[
        _move(0, y, 3.0) for y in (lay["front_bar"], lay["rear_bar"])]))
    arm_bar = fp_mesh(*crossbar_model(2 * (arm_at - _SIDE), 2 * _BEAM - 8.0, _SIDE / 2).mesh(), "arm_bar")
    for u, name in zip(lay["arm_bars"], ("Front arm crossbar", "Rear arm crossbar")):
        places = [q["arm"] @ _move(0, u, -7.0) for q in poses]
        items.append(fp_item(name, arm_bar, assembled=places[0], motion=_steps(places), color="#8aa0b8"))
    return items + _open_macbook(macbook_size(p), [q["arm"] @ _move(0, _SEAT_U, _BEAM) for q in poses])


_STRONG = {"spiral_mode": "0", "wall_loops": "4"}

MACBOOK_PARTS = [
    {"id": "macbook_dock", "family": MACBOOK_FAMILY, "name": "Vertical MacBook dock",
     "hint": "Holds a closed MacBook upright beside a monitor. Put the front edge down, so the hinge vents stay clear.",
     "icon": '<path d="M20 4h8v34h-8zM15 20v18M33 20v18M6 44h36v-6H6z"/>',
     "fields": DOCK_FIELDS, "check": check_dock, "build": build_dock, "slicer": _STRONG,
     "presets": [{"name": "MacBook only", "params": {}},
                 {"name": "MacBook and tablet", "params": {"slots": "2", "other_thickness": 8.0}}]},
    {"id": "macbook_riser", "family": MACBOOK_FAMILY, "name": "MacBook riser",
     "hint": "Raises an open MacBook at a fixed angle. Two sides and two crossbars slide together without screws.",
     "icon": '<path d="M6 42V26L42 16v26zM14 36h20V26l-20 5zM40 16L44 4M4 24l38-11"/>',
     "fields": RISER_FIELDS, "check": check_riser, "build": build_riser, "slicer": _STRONG,
     "presets": [{"name": "Typing on the MacBook", "params": {"lift": 30.0, "angle": 8.0}},
                 {"name": "Desk height", "params": {}},
                 {"name": "Eye level, separate keyboard", "params": {"lift": 140.0, "bar_height": 60.0}}]},
    {"id": "macbook_tilt_stand", "family": MACBOOK_FAMILY, "name": "Adjustable MacBook stand",
     "hint": "The angle changes in steps: lift the rod and drop it into another notch. Needs four M5 bolts.",
     "icon": '<path d="M4 42h40v-5H4zM6 36L40 18l3 5L9 40M28 26l8 12M40 18L42 4"/>',
     "fields": TILT_FIELDS, "check": check_tilt, "build": build_tilt, "slicer": _STRONG},
    {"id": "macbook_wedges", "family": MACBOOK_FAMILY, "name": "Low MacBook wedges",
     "hint": "Two small wedges tilt the keyboard and let air under the MacBook. No assembly.",
     "icon": '<path d="M6 38h36V24L6 34zM4 32l36-11M38 21L42 6"/>',
     "fields": WEDGE_FIELDS, "check": check_wedges, "build": build_wedges, "slicer": _STRONG},
]
