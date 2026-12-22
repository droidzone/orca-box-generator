"""Phone and tablet stands, and a phone clamp for a tripod.

Stands print upright; the clamp prints on its side so its layers follow the jaws.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from .parts_core import fp_item, fp_mesh, fp_msg
from .convex_csg import (
    ConvexModel, circle_outline, convex_box, convex_frustum, convex_prism, rounded_rectangle,
)


STAND_FAMILY = "Stands & mounts"


def _num(key, label, default, lo, hi, step=1.0, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _flag(key, label, default, **kw):
    return {"key": key, "label": label, "type": "toggle", "default": default, **kw}


def _pick(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": options, **kw}


# ---------------------------------------------------------------------------
# Phone and tablet stand
# ---------------------------------------------------------------------------
def _stand_fields(height, device_width, thickness, width, angle, lift, lip, wall, cable):
    return [
        _num("device_height", "Device height as it stands", height, 60, 400,
             hint="Used to size the back and to check that it will not tip over."),
        _num("device_width", "Device width as it stands", device_width, 50, 400),
        _num("device_thickness", "Device thickness with case", thickness, 4, 30, 0.5),
        _num("angle", "Screen angle", angle, 45, 80, 1, "°", hint="90° would be upright."),
        _num("width", "Stand width", width, 40, 300),
        _num("lift", "Height above the desk", lift, 6, 80, hint="Leave room here for the charging plug."),
        _num("lip", "Front lip height", lip, 4, 25, 0.5),
        _num("wall", "Material thickness", wall, 3, 10, 0.5),
        _flag("cable_slot", "Charging cable slot", cable),
        _num("cable_width", "Cable slot width", 14.0, 6, 40, 0.5, show_if={"cable_slot": True}),
        _flag("windows", "Openings in the back", True, hint="Saves filament and print time."),
        _flag("feet", "Recesses for rubber feet", False),
        _num("feet_diameter", "Rubber foot diameter", 10.0, 5, 20, 0.5, show_if={"feet": True}),
    ]


PHONE_STAND_FIELDS = _stand_fields(163.0, 78.0, 12.0, 74.0, 65.0, 26.0, 9.0, 4.5, True)
TABLET_STAND_FIELDS = _stand_fields(215.0, 282.0, 10.0, 160.0, 65.0, 26.0, 12.0, 6.0, True)

_GAP = 1.0  # play between the device and the lip


def stand_layout(p: dict[str, Any]) -> dict[str, Any]:
    """Side-view (Y, Z) layout: the front is -Y and the device leans to +Y."""
    a = math.radians(p["angle"])
    up = np.array([math.cos(a), math.sin(a)])  # along the screen
    out = np.array([-math.sin(a), math.cos(a)])  # out of the screen
    t = p["wall"]
    seat = np.array([0.0, p["lift"]])  # corner where the back meets the seat
    room = p["device_thickness"] + _GAP
    rest = max(0.55 * p["device_height"], p["lip"] + 25.0)
    centre = seat + up * p["device_height"] / 2 + out * p["device_thickness"] / 2
    rest_top = seat + up * rest - out * t
    front = seat + out * (room + t)
    front_foot = front - up * (front[1] / up[1])
    margin = max(18.0, 0.2 * p["device_height"])
    rear = max(centre[0] + margin, rest_top[0], 45.0)
    top = seat + up * p["device_height"] + out * p["device_thickness"]
    # A tap at the top pushes along -out; both lever arms are about the rear edge.
    lever_push = float((top[1] * math.sin(a)) - (rear - top[0]) * math.cos(a))
    push = (rear - centre[0]) / lever_push if lever_push > 0 else math.inf
    return {"a": a, "up": up, "out": out, "seat": seat, "room": room, "rest": rest,
            "centre": centre, "rear": float(rear), "front": float(front_foot[0]),
            "top": top, "push": float(push), "base": min(max(3.0, t * 0.8), p["lift"] - 1.0)}


def _stand_rib_centres(p) -> tuple[list[float], float]:
    """Symmetric ribs behind the back; none sits in the cable's way."""
    thick = max(p["wall"], 4.0)
    span = p["width"] - thick
    count = max(2, 2 * math.ceil(span / 55.0 / 2) if p["cable_slot"] else 1 + math.ceil(span / 55.0))
    return [float(x) for x in np.linspace(-span / 2, span / 2, count)], thick


def check_stand(p: dict[str, Any]) -> dict[str, Any]:
    errors, warnings = [], []
    lay = stand_layout(p)
    if p["cable_slot"]:
        side = (p["width"] - p["cable_width"]) / 2
        if side < 10:
            errors.append("The cable slot leaves too little of the front lip. "
                          "Make the stand wider or the slot narrower.")
        if p["cable_width"] / 2 > _stand_inner_half(p):
            errors.append("The cable slot runs into the ribs behind the back. "
                          "Make the stand wider or the slot narrower.")
        if p["lift"] < 22:
            warnings.append(fp_msg("Most straight charging plugs need about {n} mm under the device.", n=22))
    if p["feet"] and min(p["width"], lay["rear"] - lay["front"]) < 2 * p["feet_diameter"] + 10:
        errors.append("The rubber feet are too large for this stand.")
    if p["lip"] > 0.25 * p["device_height"]:
        warnings.append("The front lip covers a large part of the screen.")
    if p["width"] < 0.45 * p["device_width"]:
        warnings.append("The stand is narrow for this device and may rock sideways.")
    if lay["push"] < 0.12:
        warnings.append("Tapping near the top of the screen may tip the stand back.")
    facts = [
        ("Footprint", f"{p['width']:.0f} × {lay['rear'] - lay['front']:.0f} mm"),
        ("Back height", f"{(lay['seat'] + lay['up'] * lay['rest'])[1]:.0f} mm"),
    ]
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _stand_inner_half(p) -> float:
    ribs, thick = _stand_rib_centres(p)
    return min(abs(x) for x in ribs) - thick / 2


def _gable(x0, x1, s0, s1, slope=1.0):
    """Opening with a pointed top, so that it prints without support."""
    rise = min((x1 - x0) / 2 * slope, s1 - s0 - 1.0)
    return [(x0, s0), (x1, s0), (x1, s1 - rise), ((x0 + x1) / 2, s1), (x0, s1 - rise)]


def build_stand(p: dict[str, Any]) -> list[dict[str, Any]]:
    lay = stand_layout(p)
    up, out, seat, t = lay["up"], lay["out"], lay["seat"], p["wall"]
    half, room, rest, base = p["width"] / 2, lay["room"], lay["rest"], lay["base"]
    low = -8.0

    def yz(points, x0, x1):
        return convex_prism(points, x0, x1, u=(0, 1, 0), v=(0, 0, 1))

    def screen(points, d0, d1):
        """Prism drawn on the resting plane; depth is measured out of the screen."""
        return convex_prism(points, d0, d1, origin=(0, seat[0], seat[1]),
                            u=(1, 0, 0), v=(0, up[0], up[1]))

    # Solids run below the desk plane; one cut at Z = 0 then makes the flat bottom.
    def ground(point):
        return point - up * ((point[1] - low) / up[1])

    model = ConvexModel()
    # Back: its rounded top corners are drawn on the resting plane.
    foot = (low - seat[1]) / up[1]
    model.add(screen(rounded_rectangle(-half, half, foot, rest, 10.0,
                                       corners=(False, False, True, True)), -t, 0.0))
    # Seat block, then the lip in front of it.
    lip_out = seat + out * (room + t)
    model.add(yz([seat - out * t, lip_out, ground(lip_out), ground(seat - out * t)], -half, half))
    bevel = min(1.2, t / 3)
    lip = [out * room, out * (room + t), out * (room + t) + up * (p["lip"] - bevel),
           out * (room + t - bevel) + up * p["lip"], out * (room + bevel) + up * p["lip"],
           out * room + up * (p["lip"] - bevel)]
    lip = [seat + q for q in lip] + [lip_out - up * 2, seat + out * room - up * 2]
    model.add(yz(lip, -half, half))
    model.add(convex_box(-half, half, lay["front"] - 5, lay["rear"], low, base))
    # Ribs tie the back to the rear of the base.
    ribs, thick = _stand_rib_centres(p)
    tie = seat + up * rest * 0.78 - out * t / 2
    for x in ribs:
        model.add(yz([ground(seat - out * t / 2), tie, (lay["rear"], low),
                      (lay["rear"], base + 2.0)], x - thick / 2, x + thick / 2))
    c = p["cable_width"] / 2
    slot_top = 0.0
    if p["cable_slot"]:
        # Open at the front so the cable drops in; a pointed arch behind the plug.
        slot_top = min(p["device_thickness"], 14.0)
        model.cut(yz([ground(seat), (-400.0, low), (-400.0, 400.0),
                      seat + up * (400 - seat[1]) / up[1]], -c, c))
        model.cut(screen(_gable(-c, c, foot, slot_top), -t - 1.0, 1.0))
        model.add(convex_box(-c - 1, c + 1, lay["front"] - 5, lay["rear"], low, base))
    y1 = max(lay["rear"], float((seat + up * rest)[0]))
    model.keep(convex_prism(rounded_rectangle(-half, half, lay["front"], y1, 6.0), 0.0, 1000.0))
    if p["windows"]:
        edge = max(8.0, 1.6 * t)
        sill, high = max(slot_top, 0.0) + edge, rest - edge
        for x0, x1 in zip(ribs[:-1], ribs[1:]):
            x0, x1 = x0 + thick / 2 + edge / 2, x1 - thick / 2 - edge / 2
            if x1 - x0 >= 8 and high - sill >= (x1 - x0) / 2 + 6:
                model.cut(screen(_gable(x0, x1, sill, high), -t - 1.0, 1.0))
    if p["feet"]:
        r = p["feet_diameter"] / 2
        for x in (-half + r + 4, half - r - 4):
            for y in (lay["front"] + r + 4, lay["rear"] - r - 4):
                model.cut(convex_prism(circle_outline(r, 40, x, y), -1.0, 1.0))
    device = fp_mesh(*stand_device(p), "device")
    return [fp_item("Stand", fp_mesh(*model.mesh(), "stand")),
            fp_item("Device", device, assembled=np.eye(4), reference=True)]


# ---------------------------------------------------------------------------
# Phone clamp for a tripod
# ---------------------------------------------------------------------------
# Thread sizes from ISO 1222; nuts are the matching standard inch hex nuts.
TRIPOD_THREADS = {
    "1/4": {"major": 6.350, "minor": 4.975, "pitch": 1.270, "flats": 11.11, "nut": 5.56},
    "3/8": {"major": 9.525, "minor": 7.806, "pitch": 1.5875, "flats": 14.29, "nut": 8.33},
}
# Hex bolts: hole, head/nut flats, nut thickness, head height.
CLAMP_BOLTS = {
    "M4": (4.0, 7.0, 3.2, 2.8), "M5": (5.0, 8.0, 4.7, 3.5), "M6": (6.0, 10.0, 5.2, 4.0),
}
_BOLT_LENGTHS = (12, 16, 20, 25, 30, 35, 40)

TRIPOD_MOUNT_FIELDS = [
    _num("device_width", "Phone width with case", 80.0, 50, 130, 0.5,
         hint="Shown in the preview. The clamp slides to fit other phones."),
    _num("max_width", "Widest phone to fit", 95.0, 60, 130),
    _num("device_thickness", "Phone thickness with case", 12.0, 6, 25, 0.5),
    _num("lip", "Lip over the screen edge", 5.0, 2, 12, 0.5),
    _num("jaw_width", "Clamp width", 32.0, 26, 60),
    _num("pad", "Grip pad thickness", 0.0, 0, 3, 0.5,
         hint="Extra room for foam or rubber glued to both jaws."),
    _pick("tripod_thread", "Tripod screw", "1/4",
          [["1/4", '1/4"-20'], ["3/8", '3/8"-16']], literal_options=True,
          hint="Almost every tripod uses 1/4 inch. Large ones may use 3/8 inch."),
    _pick("thread_kind", "Tripod thread", "nut",
          [["nut", "Metal nut"], ["printed", "Printed thread"]]),
    _flag("portrait", "Second tripod hole on the side", True, hint="Holds the phone upright."),
    _pick("bolt", "Clamp bolt", "M5", [[k, k] for k in CLAMP_BOLTS], literal_options=True),
    _num("clearance", "Fit clearance", 0.3, 0.1, 0.8, 0.05,
         hint="Gap around the slider, nuts and threads."),
]

_JAW = 6.0  # jaw floor
_BAR = 8.0  # bar depth
_FRONT_WALL = 3.2  # slider wall between the phone and the bar
_SLEEVE = 24.0
_SIDE_WALL = 4.0
_NUT_FLOOR = 2.0
_PAD_HEIGHT = 12.0


def clamp_layout(p: dict[str, Any]) -> dict[str, Any]:
    """Coordinates: X across the jaws, -Y towards the screen, Z along the clamp."""
    thread = TRIPOD_THREADS[p["tripod_thread"]]
    bolt, flats, nut, head = CLAMP_BOLTS[p["bolt"]]
    c = p["clearance"]
    phone = -(_FRONT_WALL + c)  # plane of the back of the phone
    lip_in = phone - p["device_thickness"] - 0.5
    front = lip_in - 4.0
    if p["thread_kind"] == "nut":
        slot = thread["nut"] + 0.3
        depth = _NUT_FLOOR + slot + 2.0
        reach = thread["flats"] / 2 + c / 2
    else:
        slot, depth = 0.0, 10.0
        reach = thread["major"] / 2 + c / 2
    side_z = depth + 1.6 + reach
    block = max(depth + 2.0, side_z + reach + 3.0 if p["portrait"] else 0.0)
    rear_wall = nut + 0.3 + 3.0
    knob_floor = 5.0
    need = knob_floor + 3.0 + rear_wall + c + 1.0
    return {
        "thread": thread, "phone": phone, "lip_in": lip_in, "front": front, "slot": slot,
        "depth": depth, "reach": reach, "bottom": -block, "side_z": side_z - block,
        "top": p["max_width"] + 2 * p["pad"] + _JAW, "rear_wall": rear_wall,
        "grip": p["device_width"] + 2 * p["pad"], "bolt": (bolt, flats, nut, head),
        "knob_floor": knob_floor, "hole_y": (front + _BAR) / 2,
        "bolt_length": next((n for n in _BOLT_LENGTHS if n >= need), 40),
        "outer": p["jaw_width"] / 2 + c + _SIDE_WALL,
    }


def check_tripod_mount(p: dict[str, Any]) -> dict[str, Any]:
    errors, warnings = [], []
    lay = clamp_layout(p)
    if p["device_width"] > p["max_width"]:
        errors.append("The phone is wider than the widest phone the clamp fits.")
    if p["thread_kind"] == "printed":
        warnings.append("A printed tripod thread wears out. Use a metal nut for regular use.")
    facts = [
        ("Fits phones", f"{_SLEEVE + _PAD_HEIGHT + 1 - 2 * p['pad']:.0f}–{p['max_width']:.0f} mm"),
        ("Clamp bolt and nut", f"{p['bolt']} × {lay['bolt_length']} mm"),
    ]
    if p["thread_kind"] == "nut":
        count = 2 if p["portrait"] else 1
        size = '1/4"-20' if p["tripod_thread"] == "1/4" else '3/8"-16'
        facts.append(("Tripod nuts", f"{count} × {size}"))
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _hexagon(flats: float, phase: float = 0.0) -> np.ndarray:
    return circle_outline(flats / math.sqrt(3), 6, phase=phase)


def tapped_wall(thread, clearance: float, depth: float, origin, u, v, count: int = 48):
    """Right-handed internal 60 degree thread from ``origin`` along ``u x v``."""
    pitch = thread["pitch"]
    outer = (thread["major"] + clearance) / 2
    inner = (thread["minor"] + clearance) / 2
    rows = int(math.ceil(depth / (pitch / 16)))
    z = np.linspace(0.0, depth, rows + 1)[:, None]
    theta = 2 * math.pi * np.arange(count)[None, :] / count
    phase = np.mod(z / pitch - theta / (2 * math.pi), 1.0)
    crest = np.clip((np.minimum(phase, 1 - phase) - 1 / 16) / (5 / 16), 0, 1)
    fade = np.clip(np.minimum(z / (0.5 * pitch), (depth - z) / pitch), 0, 1)
    r = outer - (outer - inner) * crest * fade
    u, v, origin = (np.asarray(a, dtype=float) for a in (u, v, origin))
    points = (origin + (r * np.cos(theta))[..., None] * u + (r * np.sin(theta))[..., None] * v
              + np.broadcast_to(z, r.shape)[..., None] * np.cross(u, v)).reshape(-1, 3)
    i, j = np.meshgrid(np.arange(rows), np.arange(count), indexing="ij")
    k = (j + 1) % count
    a, b, c, d = i * count + j, i * count + k, (i + 1) * count + k, (i + 1) * count + j
    faces = np.concatenate((np.stack((a, c, b), -1).reshape(-1, 3),
                            np.stack((a, d, c), -1).reshape(-1, 3)))
    return points, faces


def _tripod_hole(model, p, lay, origin, u, v) -> None:
    """Hole into the block along ``u x v``; ``v`` points at the rear of the clamp."""
    thread, c = lay["thread"], p["clearance"]
    if p["thread_kind"] == "printed":
        ring = circle_outline((thread["major"] + c) / 2)
        model.cut(convex_prism(ring, -1.0, lay["depth"], origin, u, v, open_sides=True))
        model.patch(*tapped_wall(thread, c, lay["depth"], origin, u, v))
        return
    model.cut(convex_prism(circle_outline(thread["major"] / 2 + c), -1.0, lay["depth"], origin, u, v))
    # The nut slides in from the rear and sits behind a floor that takes the pull.
    nut = _hexagon(thread["flats"] + c, math.pi / 2)
    half = (thread["flats"] + c) / 2
    slot = np.concatenate((nut, [(-half, 60.0), (half, 60.0)]))
    model.cut(convex_prism(slot, _NUT_FLOOR, _NUT_FLOOR + lay["slot"], origin, u, v))


def _yz(points, half):
    return convex_prism(points, -half, half, u=(0, 1, 0), v=(0, 0, 1))


def _bevelled_lip(y0, y1, z0, z1, bevel=1.0):
    return [(y0, z0), (y1, z0), (y1, z1 - bevel), (y1 - bevel, z1), (y0 + bevel, z1),
            (y0, z1 - bevel)]


def _clamp_body(p, lay):
    half = p["jaw_width"] / 2
    model = ConvexModel()
    model.add(_yz(rounded_rectangle(lay["front"], _BAR, lay["bottom"], 0.0, 2.0,
                                    corners=(True, True, False, False)), half))
    model.add(_yz(_bevelled_lip(lay["front"], lay["lip_in"], -2.0, p["lip"] + p["pad"]), half))
    model.add(_yz([(lay["phone"], -2.0), (1.0, -2.0), (1.0, _PAD_HEIGHT),
                   (lay["phone"], _PAD_HEIGHT)], half))
    model.add(_yz(rounded_rectangle(0.0, _BAR, -2.0, lay["top"], 2.0,
                                    corners=(False, False, True, True)), half))
    _tripod_hole(model, p, lay, (0.0, lay["hole_y"], lay["bottom"]), (1, 0, 0), (0, 1, 0))
    if p["portrait"]:
        _tripod_hole(model, p, lay, (-half, lay["hole_y"], lay["side_z"]), (0, 0, -1), (0, 1, 0))
    return model.mesh()


def _clamp_slider(p, lay):
    """Upper jaw; its grip face is at Z = 0 and the sleeve hangs behind the phone."""
    c, outer = p["clearance"], lay["outer"]
    rear = _BAR + c + lay["rear_wall"]
    model = ConvexModel()
    model.add(_yz(rounded_rectangle(lay["phone"], rear, -_SLEEVE, _JAW, 2.0,
                                    corners=(False, True, True, False)), outer))
    model.add(_yz(rounded_rectangle(lay["front"], 0.0, 0.0, _JAW, 2.0,
                                    corners=(False, False, False, True)), outer))
    lip = [(y, -z) for y, z in _bevelled_lip(lay["front"], lay["lip_in"], -2.0, p["lip"] + p["pad"])]
    model.add(_yz(lip, outer))
    inner = p["jaw_width"] / 2 + c
    model.cut(convex_box(-inner, inner, -c, _BAR + c, -_SLEEVE - 1, _JAW + 1))
    bolt, flats, nut, _ = lay["bolt"]
    frame = {"origin": (0.0, _BAR + c, -_SLEEVE / 2), "u": (0, 0, 1), "v": (1, 0, 0)}
    model.cut(convex_prism(circle_outline(bolt / 2 + 0.25, 32), 0.5, lay["rear_wall"] + 1, **frame))
    # Open towards the bar, so tightening pulls the nut into its seat.
    model.cut(convex_prism(_hexagon(flats + c, math.pi / 2), -1.0, nut + 0.3, **frame))
    return model.mesh()


def _clamp_knob(p, lay):
    bolt, flats, _, head = lay["bolt"]
    radius, height = max(11.0, flats), lay["knob_floor"] + head + 0.5
    model = ConvexModel()
    model.add(convex_prism(circle_outline(radius, 48), 0.0, height))
    for k in range(6):
        a = k * math.pi / 3
        model.add(convex_prism(circle_outline(4.0, 24, radius * math.cos(a), radius * math.sin(a)),
                               0.0, height))
    model.cut(convex_prism(circle_outline(bolt / 2 + 0.2, 32), -1.0, height + 1))
    model.cut(convex_prism(_hexagon(flats + 0.2), lay["knob_floor"], height + 1))
    return model.mesh()


def _side_print(vertices, faces, part, lift=0.0):
    """Mesh lying on its side, and the pose that stands it up again."""
    turn = np.array([[0, 1, 0], [0, 0, 1], [1, 0, 0]], dtype=float)  # (x, y, z) -> (y, z, x)
    turned = vertices @ turn.T
    drop = np.array([0.0, 0.0, turned[:, 2].min()])
    pose = np.eye(4)
    pose[:3, :3] = turn.T
    pose[:3, 3] = turn.T @ drop + [0.0, 0.0, lift]
    return fp_mesh(turned - drop, faces, part), pose


def build_tripod_mount(p: dict[str, Any]) -> list[dict[str, Any]]:
    lay = clamp_layout(p)
    body, body_pose = _side_print(*_clamp_body(p, lay), "clamp_body")
    slider, slider_pose = _side_print(*_clamp_slider(p, lay), "clamp_slider", lay["grip"])
    knob_pose = np.eye(4)
    knob_pose[:3, :3] = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]  # knob axis towards the rear
    knob_pose[:3, 3] = [0.0, _BAR + p["clearance"] + lay["rear_wall"] + 3.0, lay["grip"] - _SLEEVE / 2]
    travel = p["max_width"] - p["device_width"]
    motion = {"type": "slide", "origin": [0, 0, 0], "axis": [0, 0, 1], "range": [0, travel]} if travel > 0 else None
    return [
        fp_item("Clamp body", body, assembled=body_pose),
        fp_item("Clamp slider", slider, assembled=slider_pose, color="#8aa0b8", motion=motion),
        fp_item("Clamp knob", fp_mesh(*_clamp_knob(p, lay), "clamp_knob"), assembled=knob_pose, motion=motion),
        fp_item("Phone", fp_mesh(*tripod_device(p), "phone"), assembled=np.eye(4), reference=True),
    ]


# ---------------------------------------------------------------------------
# Preview-only device
# ---------------------------------------------------------------------------
def _device(width, height, thickness):
    solid = convex_prism(rounded_rectangle(-width / 2, width / 2, 0.0, height, 9.0), 0.0, thickness)
    return ConvexModel().add(solid).mesh()


def stand_device(p: dict[str, Any]):
    """The device on the stand, for the preview only."""
    lay = stand_layout(p)
    vertices, faces = _device(p["device_width"], p["device_height"], p["device_thickness"])
    frame = np.array([[1, 0, 0], [0, *lay["up"]], [0, *lay["out"]]])
    return vertices @ frame + [0.0, lay["seat"][0], lay["seat"][1]], faces


def tripod_device(p: dict[str, Any]):
    """The phone in the clamp, held by its long edges, for the preview only."""
    lay = clamp_layout(p)
    vertices, faces = _device(2.05 * p["device_width"], p["device_width"], p["device_thickness"])
    frame = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    return vertices @ frame + [0.0, lay["phone"], p["pad"]], faces


# ---------------------------------------------------------------------------
# Adjustable phone stand: base with a hinge, tilting head, turning cradle
# ---------------------------------------------------------------------------
# Head and cradle share one frame: u across, v up the screen, n out of the screen,
# with the hinge axis at n = 0 and the turning axis through u = v = 0.
TILT_RANGE = (30, 85)
_BOLT_HOLE = 5.5
_NUT_FLATS, _NUT_SLOT = 8.0, 5.3  # M5, tall enough for a lock nut
_EAR, _KNUCKLE = 8.0, 16.0
_HINGE_R = 11.0
_DISC_BACK = 16.5  # behind it the hinge knob turns freely
_DISC, _DISC_R = 6.0, 24.0
_PLATE = 6.0
_FACE = _DISC_BACK + _DISC  # where head and cradle meet
_STOP_R, _STOP_ANGLE = 19.0, 225.0
_SNAP_R = 11.0

ADJUSTABLE_STAND_FIELDS = [
    _pick("shown_mode", "Position shown", "portrait",
          [["portrait", "Portrait"], ["landscape", "Landscape"]], group="Preview",
          hint="The printed stand turns between both. This only changes the preview."),
    _num("shown_angle", "Angle shown", 65.0, *TILT_RANGE, 1.0, "°", group="Preview",
         hint="The printed stand tilts from 30° to 85°. This only changes the preview."),
    _num("device_height", "Phone height", 163.0, 120, 200),
    _num("device_width", "Phone width with case", 80.0, 60, 110, 0.5),
    _num("device_thickness", "Phone thickness with case", 12.0, 6, 25, 0.5),
    _num("lip", "Lip over the screen edge", 4.0, 2, 12, 0.5),
    _num("wall", "Material thickness", 4.5, 3, 8, 0.5),
    _num("room", "Room under the phone", 25.0, 0, 60, hint="Leave room here for the charging plug."),
    _num("base_width", "Base width", 90.0, 60, 200),
    _flag("cable_slot", "Charging cable slot", True),
    _num("cable_width", "Cable slot width", 14.0, 6, 30, 0.5, show_if={"cable_slot": True}),
    _num("clearance", "Fit clearance", 0.3, 0.1, 0.8, 0.05, hint="Gap around the hinge and the nuts."),
]


def adjustable_layout(p: dict[str, Any]) -> dict[str, Any]:
    t = p["wall"]
    side = p["device_width"] / 2 + 0.5  # turning axis to the landscape shelf
    down = p["device_height"] / 3  # turning axis to the portrait shelf
    reach = math.hypot(side + t, down + t)
    base = 5.0
    hinge = base + max(reach + 3.0, down + t + p["room"])
    body = _FACE + _PLATE + p["device_thickness"] / 2
    above = p["device_height"] / 2 - down
    lean = [above * math.cos(a) - body * math.sin(a) for a in np.radians(np.linspace(*TILT_RANGE, 12))]
    top = hinge + p["device_height"] - down
    return {"side": side, "down": down, "base": base, "hinge": hinge, "above": above,
            "front": min(lean) - 18.0, "rear": max(max(lean) + 18.0, 0.27 * top),
            "depth": _PLATE + p["device_thickness"] + 0.5, "right": max(0.3 * p["device_width"], _DISC_R + 2),
            "top": 0.6 * p["device_height"] - down, "ear_in": _KNUCKLE / 2 + p["clearance"] / 2}


def check_adjustable_stand(p: dict[str, Any]) -> dict[str, Any]:
    errors, warnings = [], []
    lay = adjustable_layout(p)
    if p["cable_slot"] and lay["right"] - p["cable_width"] / 2 < 8:
        errors.append("The cable slot leaves too little of the front lip. "
                      "Make the stand wider or the slot narrower.")
    if p["base_width"] / 2 < lay["above"] + 12:
        warnings.append("The base is narrow and may tip sideways in landscape. Make it wider.")
    if p["cable_slot"] and lay["hinge"] - lay["base"] - lay["down"] - p["wall"] < 22:
        warnings.append(fp_msg("Most straight charging plugs need about {n} mm under the device.", n=22))
    facts = [
        ("Tilt range", f"{TILT_RANGE[0]}–{TILT_RANGE[1]}°"),
        ("Footprint", f"{p['base_width']:.0f} × {lay['rear'] - lay['front']:.0f} mm"),
        ("Hinge bolt and nut", "M5 × 40 mm"),
        ("Turning bolt and nut", "M5 × 20 mm"),
    ]
    return {"errors": errors, "warnings": warnings, "facts": facts}


def adjustable_base_model(p, lay) -> ConvexModel:
    half, h = p["base_width"] / 2, lay["hinge"]
    model = ConvexModel()
    model.add(convex_prism(rounded_rectangle(-half, half, lay["front"], lay["rear"], 10.0), 0.0, lay["base"]))
    # The ears are upright in front, so the cradle passes, and braced towards the rear.
    ear = np.concatenate((circle_outline(_HINGE_R, 48, 0.0, h),
                          [(-_HINGE_R, 1.0), (min(_HINGE_R + 24.0, lay["rear"] - 4.0), 1.0)]))
    x0, x1 = lay["ear_in"], lay["ear_in"] + _EAR
    for a, b in ((x0, x1), (-x1, -x0)):
        model.add(convex_prism(ear, a, b, u=(0, 1, 0), v=(0, 0, 1)))
    axis = {"origin": (0.0, 0.0, h), "u": (0, 1, 0), "v": (0, 0, 1)}
    model.cut(convex_prism(circle_outline(_BOLT_HOLE / 2, 32), -x1 - 1, x1 + 1, **axis))
    model.cut(convex_prism(_hexagon(_NUT_FLATS + p["clearance"], math.pi / 2), -x1 - 1, -x1 + 5.0, **axis))
    return model


def adjustable_head_model(p, lay) -> ConvexModel:
    model = ConvexModel()
    model.add(convex_prism(circle_outline(_DISC_R, 64), _DISC_BACK, _FACE))
    knuckle = np.concatenate((circle_outline(_HINGE_R, 48),
                              [(-_HINGE_R, _DISC_BACK + 1), (_HINGE_R, _DISC_BACK + 1)]))
    half = _KNUCKLE / 2
    model.add(convex_prism(knuckle, -half, half, u=(0, 1, 0), v=(0, 0, 1)))
    model.cut(convex_prism(circle_outline(_BOLT_HOLE / 2, 32), -half - 1, half + 1, u=(0, 1, 0), v=(0, 0, 1)))
    # Turning bolt, with its nut pushed in from the side of the knuckle.
    model.cut(convex_prism(circle_outline(_BOLT_HOLE / 2, 32), 0.0, _FACE + 1))
    flats = _NUT_FLATS + p["clearance"]
    nut = np.concatenate((_hexagon(flats), [(20.0, -flats / 2), (20.0, flats / 2)]))
    model.cut(convex_prism(nut, 8.0, 8.0 + _NUT_SLOT))
    # Quarter-turn groove for the stop pin, and four dimples that snap at both ends.
    angles = np.radians(np.linspace(_STOP_ANGLE, _STOP_ANGLE + 90, 10))
    centres = [(_STOP_R * math.cos(a), _STOP_R * math.sin(a)) for a in angles]
    for a, b in zip(centres[:-1], centres[1:]):
        model.cut(convex_prism(np.concatenate((circle_outline(2.3, 24, *a), circle_outline(2.3, 24, *b))),
                               _FACE - 2.6, _FACE + 1))
    for u, v in _snap_centres():
        model.cut(convex_frustum(0.7, 2.9, _FACE - 1.0, _FACE + 1.0, origin=(u, v, 0)))
    return model


def _snap_centres():
    return [(_SNAP_R * math.cos(a), _SNAP_R * math.sin(a)) for a in np.radians([45, 135, 225, 315])]


def adjustable_cradle_model(p, lay) -> ConvexModel:
    """Portrait shelf below, landscape shelf on the left; n is measured as for the head."""
    t, side, down = p["wall"], lay["side"], lay["down"]
    left, low = -side - t, -down - t
    front = _FACE + lay["depth"]
    model = ConvexModel()
    model.add(convex_prism(rounded_rectangle(left, lay["right"], low, lay["top"], 10.0,
                                             corners=(False, False, True, True)), _FACE, _FACE + _PLATE))
    model.add(convex_box(left, lay["right"], low, -down, _FACE, front + t))
    model.add(convex_box(left, -side, low, lay["top"] - 10.0, _FACE, front + t))
    model.add(convex_box(left, lay["right"], low, -down + p["lip"], front, front + t))
    model.add(convex_box(left, -side + p["lip"], low, lay["top"] - 10.0, front, front + t))
    if p["cable_slot"]:
        c = p["cable_width"] / 2
        model.cut(convex_box(-c, c, low - 1, -down + p["lip"] + 1, _FACE + _PLATE, front + t + 1),
                  convex_box(-c, c, low - 1, -down, _FACE - 1, front))
    model.cut(convex_prism(circle_outline(_BOLT_HOLE / 2, 32), _FACE - 1, front))
    model.cut(convex_prism(_hexagon(_NUT_FLATS + p["clearance"]), _FACE + _PLATE - 3.8, _FACE + _PLATE + 1))
    a = math.radians(_STOP_ANGLE)
    model.add(convex_prism(circle_outline(2.0, 24, _STOP_R * math.cos(a), _STOP_R * math.sin(a)),
                           _FACE - 2.2, _FACE + 1))
    for u, v in _snap_centres():
        model.add(convex_frustum(0.6, 2.4, _FACE - 0.8, _FACE + 1.0, origin=(u, v, 0)))
    return model


def adjustable_poses(p, lay, angle: float, turn: float) -> tuple[np.ndarray, np.ndarray]:
    """Head and cradle poses for a screen angle and a turn (0 portrait, 90 landscape)."""
    a, b = math.radians(angle), math.radians(turn)
    head = np.eye(4)
    head[:3, :3] = np.array([[1, 0, 0], [0, math.cos(a), math.sin(a)], [0, -math.sin(a), math.cos(a)]]).T
    head[:3, 3] = [0.0, 0.0, lay["hinge"]]
    spin = np.eye(4)
    spin[:2, :2] = [[math.cos(b), -math.sin(b)], [math.sin(b), math.cos(b)]]
    return head, head @ spin


def _laid(mesh, turn, pose, part):
    """Mesh turned for printing, and the pose that puts it back in the assembly."""
    vertices, faces = mesh
    turned = vertices @ np.asarray(turn, dtype=float).T
    drop = np.array([0.0, 0.0, turned[:, 2].min()])
    back = np.eye(4)
    back[:3, :3] = np.asarray(turn, dtype=float).T
    back[:3, 3] = back[:3, :3] @ drop
    return fp_mesh(turned - drop, faces, part), pose @ back


def build_adjustable_stand(p: dict[str, Any]) -> list[dict[str, Any]]:
    lay = adjustable_layout(p)
    turn = 90.0 if p["shown_mode"] == "landscape" else 0.0
    head_pose, cradle_pose = adjustable_poses(p, lay, p["shown_angle"], turn)
    head, head_at = _laid(adjustable_head_model(p, lay).mesh(), [[1, 0, 0], [0, -1, 0], [0, 0, -1]],
                          head_pose, "stand_head")
    cradle, cradle_at = _laid(adjustable_cradle_model(p, lay).mesh(), [[1, 0, 0], [0, 0, -1], [0, 1, 0]],
                              cradle_pose, "stand_cradle")
    knob = _clamp_knob(p, {"bolt": CLAMP_BOLTS["M5"], "knob_floor": 5.0})
    knob_at = np.eye(4)
    knob_at[:3, :3] = [[0, 0, 1], [1, 0, 0], [0, 1, 0]]  # knob axis along +X
    knob_at[:3, 3] = [lay["ear_in"] + _EAR + 0.2, 0.0, lay["hinge"]]
    phone_at = np.eye(4)
    phone_at[:3, 3] = [0.0, -lay["down"], _FACE + _PLATE + 0.05]
    phone = _device(p["device_width"], p["device_height"], p["device_thickness"])
    return [
        fp_item("Base", fp_mesh(*adjustable_base_model(p, lay).mesh(), "stand_base")),
        fp_item("Tilting head", head, assembled=head_at, color="#8aa0b8"),
        fp_item("Turning back", cradle, assembled=cradle_at),
        fp_item("Hinge knob", fp_mesh(*knob, "hinge_knob"), assembled=knob_at, color="#8aa0b8"),
        fp_item("Phone", fp_mesh(*phone, "phone"), assembled=cradle_pose @ phone_at, reference=True),
    ]


_STRONG = {"spiral_mode": "0", "wall_loops": "4"}
_LEANING = '<path d="M17 4h12l8 30H25zM8 32l3-6 28 14H6z"/>'

STAND_PARTS = [
    {"id": "adjustable_phone_stand", "family": STAND_FAMILY, "name": "Adjustable phone stand",
     "hint": "Tilts on a hinge, and the back turns between portrait and landscape. Needs two M5 bolts.",
     "icon": '<path d="M8 40h32v4H8zM22 40V26M14 8l16-4 6 22-16 4zM34 34a16 16 0 0 0 8-12M42 22l-4 2M42 22l2 4"/>',
     "fields": ADJUSTABLE_STAND_FIELDS, "check": check_adjustable_stand, "build": build_adjustable_stand,
     "slicer": _STRONG},
    {"id": "phone_stand", "family": STAND_FAMILY, "name": "Fixed phone stand",
     "hint": "One-piece desk stand at a set angle, with a slot for the charging cable.", "icon": _LEANING,
     "fields": PHONE_STAND_FIELDS, "check": check_stand, "build": build_stand, "slicer": _STRONG,
     "presets": [
         {"name": "Phone, upright", "params": {}},
         {"name": "Phone, sideways", "params": {"device_height": 78, "device_width": 163, "width": 100,
                                                "cable_slot": False, "lift": 12}},
     ]},
    {"id": "tablet_stand", "family": STAND_FAMILY, "name": "Tablet stand",
     "hint": "Wider and thicker desk stand, sized for a tablet.",
     "icon": '<path d="M6 6h36l3 26H9zM8 32l-2 10h36l3-10"/>',
     "fields": TABLET_STAND_FIELDS, "check": check_stand, "build": build_stand, "slicer": _STRONG,
     "presets": [
         {"name": "Tablet, sideways", "params": {}},
         {"name": "Tablet, upright", "params": {"device_height": 282, "device_width": 215, "width": 140}},
     ]},
    {"id": "tripod_phone_mount", "family": STAND_FAMILY, "name": "Phone mount for tripod",
     "hint": "Sliding clamp with a standard tripod thread. Needs a hex bolt and nuts.",
     "icon": '<path d="M18 4h12v6H18zM14 10h20v18H14zM18 28h12v5H18zM24 33v4M24 37L14 46M24 37l10 9M24 37v9"/>',
     "fields": TRIPOD_MOUNT_FIELDS, "check": check_tripod_mount, "build": build_tripod_mount,
     "slicer": _STRONG},
]
