"""Project boxes for electronics: a case and a screw-on lid around a circuit board.

The board drops straight in from above.  Connectors that stick out further than the
gap around the board need an opening that reaches the rim; the lid has a tongue that
closes the rest of it.  Everything prints without supports, the lid upside down.

Coordinates: board corner at x = y = 0 seen from above (the corner of the published
drawings), underside of the case at z = 0.  Sides: front y-, back y+, left x-, right x+.
"""

from __future__ import annotations

import math
from typing import Any

from .parts_core import fp_item, fp_msg, fp_pose, fp_transform
from .parts_solid import FpSolid, fp_rounded

ELECTRONICS_FAMILY = "Electronics"
PB_SIDES = ("front", "right", "back", "left")

# Boards: Raspberry Pi's mechanical drawings (5, 4 B, 3 B+, Zero 2 W, Pico 2 W datasheet),
# Espressif's DevKitC V4 dimensions, the Arduino Uno/Mega PCB outlines; the 30-pin ESP32
# board has no maker's drawing.
# Connector: opening width, opening bottom and top above the board's upper face (room for
# the plug's grip), then the connector itself: width, depth, height, overhang past the board.
PB_CONNECTORS = {
    "usb_c": (13.0, -2.2, 5.4, 9.0, 7.3, 3.2, 1.3),
    "micro_usb": (10.8, -2.6, 5.2, 8.0, 5.6, 2.7, 1.3),
    "mini_usb": (12.0, -2.3, 6.2, 7.7, 9.2, 4.0, 2.54),
    "usb_b": (12.8, -0.6, 11.6, 12.0, 16.0, 10.9, 6.35),
    "usb_a2": (15.6, -0.6, 16.8, 14.6, 17.5, 16.0, 3.0),
    "ethernet": (17.0, -0.6, 14.2, 16.0, 21.3, 13.5, 3.0),
    "hdmi": (22.0, -2.4, 9.2, 15.0, 11.5, 6.2, 1.4),
    "mini_hdmi": (14.0, -2.6, 5.9, 11.2, 7.5, 3.3, 1.0),
    "micro_hdmi": (11.4, -2.6, 5.6, 7.2, 8.0, 3.1, 1.3),
    "audio": (9.0, -0.9, 7.6, 7.0, 12.5, 6.0, 2.5),
    "dc_jack": (11.6, -0.6, 12.0, 9.0, 14.2, 11.0, 1.9),
    "button": (4.6, -0.3, 4.2, 3.2, 2.6, 3.0, 0.45),  # with the status light below it
    "led": (4.6, -0.3, 4.2, 1.6, 1.2, 1.0, 0.0),
    "sd_top": (14.0, -1.0, 3.2, 12.0, 11.5, 1.4, 0.0),
}
_PB_PI_HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
_PB_UNO_HOLES = [(13.97, 2.54), (15.24, 50.8), (66.04, 7.62), (66.04, 35.56)]
# size: length, width, thickness.  ports: (side, position along that side from 0, connector).
# sd: height of a card slot below the board on the left.  free: the end that extra length
# goes to.  post: largest standoff radius that clears the solder joints.
# pins: openings in the lid for the header pins (x0, x1, y0, y1).
# fill: standoff height, room above the board, board screw.
PB_BOARDS: dict[str, dict[str, Any]] = {
    "rpi5": {"name": "Raspberry Pi 5", "size": (85, 56, 1.6), "holes": _PB_PI_HOLES, "sd": 28.0, "free": "left",
             "ports": [("front", 11.2, "usb_c"), ("front", 25.8, "micro_hdmi"), ("front", 39.2, "micro_hdmi"),
                       ("right", 10.2, "ethernet"), ("right", 29.1, "usb_a2"), ("right", 47.0, "usb_a2"),
                       ("left", 18.4, "button"), ("left", 13.3, "led")],
             "pins": [(6, 59, 49, 56)], "fill": (5, 20, "2.5")},
    "rpi4": {"name": "Raspberry Pi 4 B", "size": (85, 56, 1.6), "holes": _PB_PI_HOLES, "sd": 28.0, "free": "left",
             "ports": [("front", 11.2, "usb_c"), ("front", 26.0, "micro_hdmi"), ("front", 39.5, "micro_hdmi"),
                       ("front", 54.0, "audio"), ("right", 45.75, "ethernet"), ("right", 27.0, "usb_a2"),
                       ("right", 9.0, "usb_a2")],
             "pins": [(6, 59, 49, 56)], "fill": (5, 20, "2.5")},
    "rpi3": {"name": "Raspberry Pi 3 B / 3 B+", "size": (85, 56, 1.6), "holes": _PB_PI_HOLES, "sd": 28.0, "free": "left",
             "ports": [("front", 10.6, "micro_usb"), ("front", 32.0, "hdmi"), ("front", 53.5, "audio"),
                       ("right", 10.25, "ethernet"), ("right", 29.0, "usb_a2"), ("right", 47.0, "usb_a2")],
             "pins": [(6, 59, 49, 56)], "fill": (5, 20, "2.5")},
    "rpizero": {"name": "Raspberry Pi Zero / Zero 2 W", "size": (65, 30, 1.4), "free": "right",
                "holes": [(3.5, 3.5), (61.5, 3.5), (3.5, 26.5), (61.5, 26.5)],
                "ports": [("front", 12.4, "mini_hdmi"), ("front", 41.4, "micro_usb"), ("front", 54.0, "micro_usb"),
                          ("left", 16.9, "sd_top")],
                "pins": [(6, 59, 23, 30)], "fill": (4, 12, "2.5")},
    "pico": {"name": "Raspberry Pi Pico / Pico 2", "size": (51, 21, 1.0), "free": "right", "post": 2.2,
             "holes": [(2, 4.8), (2, 16.2), (49, 4.8), (49, 16.2)], "ports": [("left", 10.5, "micro_usb")],
             "fill": (12, 8, "2")},
    "uno": {"name": "Arduino Uno R3", "size": (68.58, 53.34, 1.6), "holes": _PB_UNO_HOLES, "free": "right", "post": 2.7,
            "ports": [("left", 38.1, "usb_b"), ("left", 7.62, "dc_jack")],
            "pins": [(17, 65.3, 48.5, 53.1), (26.2, 65.3, 0.3, 4.9)], "fill": (5, 15, "2.5")},
    "mega": {"name": "Arduino Mega 2560", "size": (101.6, 53.34, 1.6), "free": "right", "post": 2.7,
             "holes": _PB_UNO_HOLES + [(90.17, 50.8), (96.52, 2.54)],
             "ports": [("left", 38.1, "usb_b"), ("left", 7.62, "dc_jack")],
             "pins": [(17, 88.2, 48.5, 53.1), (26.2, 93.2, 0.3, 4.9), (92.3, 98.3, 6.3, 52.6)], "fill": (5, 15, "2.5")},
    "nano": {"name": "Arduino Nano", "size": (43.18, 17.78, 1.6), "clip": True, "free": "right",
             "ports": [("left", 8.89, "mini_usb")], "fill": (12, 12, "2.5")},
    "esp32_devkitc": {"name": "ESP32-DevKitC V4 (38 pins)", "size": (48.26, 27.94, 1.6), "clip": True, "free": "right",
                      "ports": [("left", 13.97, "micro_usb")], "tail": 6.1, "fill": (12, 8, "2.5")},
    "esp32_30": {"name": "ESP32 DevKit V1 (30 pins)", "size": (51.8, 28.4, 1.6), "clip": True, "free": "right",
                 "ports": [("left", 14.2, "micro_usb")], "fill": (12, 8, "2.5")},
}
_PB_ADJUSTABLE = [k for k, b in PB_BOARDS.items() if b.get("clip")] + ["custom"]

# Screw: clearance hole, countersunk head, hole to cut its own thread, insert hole, insert depth.
BOX_SCREWS = {"2": (2.4, 3.8, 1.7, 3.2, 4.0), "2.5": (2.9, 4.7, 2.1, 4.0, 5.7), "3": (3.4, 5.5, 2.6, 4.0, 5.7),
              "4": (4.5, 8.4, 3.4, 5.6, 8.1)}
_PB_LENGTHS = (4, 5, 6, 8, 10, 12, 16, 20)
_PB_ARM = 1.4        # thickness of a clip
_PB_ARM_GAP = 0.2    # between board edge and clip or stop
_PB_HOOK = 0.7       # how far a clip has to bend
_PB_TONGUE_GAP = 0.25
_PB_RIB = 1.6        # thinner bars between two openings are left out
PB_OPENINGS_MAX = 24


def _pb_number(value, default, lo, hi) -> float:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return default
    return min(hi, max(lo, value)) if math.isfinite(value) else default


def box_openings(raw) -> list[dict[str, Any]]:
    """Checked rows of the "openings" control."""
    out = []
    for row in raw if isinstance(raw, list) else []:
        if isinstance(row, dict) and len(out) < PB_OPENINGS_MAX:
            w = _pb_number(row.get("w"), 6.0, 1.0, 200.0)
            round_ = row.get("shape") != "rect"
            out.append({"side": row.get("side") if row.get("side") in PB_SIDES else "back", "round": round_,
                        "x": _pb_number(row.get("x"), 20.0, 0.0, 400.0), "z": _pb_number(row.get("z"), 12.0, 0.0, 200.0),
                        "w": w, "h": w if round_ else _pb_number(row.get("h"), 6.0, 1.0, 200.0)})
    return out


def box_layout(p: dict[str, Any]) -> dict[str, Any]:
    """Every derived position in mm."""
    b = PB_BOARDS.get(p["board"])
    d: dict[str, Any] = {}
    if b is None:
        size = (p["board_length"], p["board_width"], p["board_thickness"])
        dx, dy = (size[0] - p["hole_length"]) / 2, (size[1] - p["hole_width"]) / 2
        b = {"free": "right", "clip": p["mount"] == "clips", "ports": [], "size": size,
             "holes": [(x, y) for x in (dx, size[0] - dx) for y in (dy, size[1] - dy)]}
    elif b.get("clip"):
        b = {**b, "size": (p["board_length"], p["board_width"], p["board_thickness"])}
        b["ports"] = [(side, b["size"][1] / 2, kind) for side, _, kind in b["ports"]]
    length, width, thick = b["size"]
    d["board"], d["size"], d["clip"] = b, b["size"], bool(b.get("clip"))
    d["holes"] = [] if d["clip"] else b["holes"]
    gap = p["gap"]
    side_gap = max(gap, _PB_ARM_GAP + _PB_ARM + _PB_HOOK + 0.4) if d["clip"] else gap
    tail = b.get("tail", 0.0)  # an antenna that sticks out over the end of the board
    d["in"] = (-gap - (p["extra_length"] if b["free"] == "left" else 0.0),
               length + tail + gap + (p["extra_length"] if b["free"] == "right" else 0.0),
               -side_gap, width + side_gap + p["extra_width"])
    x0, x1, y0, y1 = d["in"]
    w = p["wall"]
    d["out"] = (x0 - w, x1 + w, y0 - w, y1 + w)
    d["floor_top"] = p["floor"]
    d["board_z"] = p["floor"] + p["standoff"]
    d["top"] = d["board_z"] + thick
    d["rim"] = d["top"] + p["top_room"]

    screw, inserts = BOX_SCREWS[p["lid_screw"]], p["thread"] == "inserts"
    d["post_hole"] = screw[3 if inserts else 2]
    d["post_r"] = d["post_hole"] / 2 + (1.8 if inserts else 2.0)
    d["post_depth"] = min(12.0, d["rim"] - 1.0) if not inserts else screw[4] + 1.5
    k = 0.6 * d["post_r"]
    d["posts"] = [(x, y) for x in (x0 - k, x1 + k) for y in (y0 - k, y1 + k)]
    hold = BOX_SCREWS[p["board_screw"]]
    d["hold_hole"] = hold[3 if inserts else 2]
    d["hold_r"] = min(d["hold_hole"] / 2 + 1.4, b.get("post", 99.0))
    d["hold_depth"] = min(p["standoff"] + p["floor"] - 0.8, hold[4] + 1.0 if inserts else 8.0)

    ports = []
    gaps = {"left": -x0, "right": x1 - length, "front": -y0, "back": y1 - width}
    for side, at, kind in b["ports"]:
        if side == b["free"] and p["extra_length"] > 3:
            continue  # out of reach behind the extra space
        ow, lo, hi, *_, over = PB_CONNECTORS[kind]
        lo, hi = max(d["floor_top"], d["top"] + lo), d["top"] + hi
        ports.append({"side": side, "a": at - ow / 2, "b": at + ow / 2, "lo": lo, "hi": hi,
                      "open": over > gaps[side] - 0.2 or hi > d["rim"] - 1.5})
    merged: list[dict[str, Any]] = []
    for q in sorted(ports, key=lambda q: (q["side"], q["a"])):
        last = merged[-1] if merged else None
        if last and last["side"] == q["side"] and q["a"] - last["b"] < _PB_RIB:
            last.update(b=max(q["b"], last["b"]), lo=min(q["lo"], last["lo"]), hi=max(q["hi"], last["hi"]),
                        open=last["open"] or q["open"])
        else:
            merged.append(q)
    d["ports"] = merged
    d["sd"] = b.get("sd") if -x0 <= 3.5 else None

    # Own openings: position from the left end of the side, seen from outside.
    d["openings"] = []
    for o in box_openings(p["openings"]):
        ox0, ox1, oy0, oy1 = d["out"]
        c = {"front": ox0 + o["x"], "back": ox1 - o["x"], "right": oy0 + o["x"], "left": oy1 - o["x"]}[o["side"]]
        d["openings"].append({**o, "a": c - o["w"] / 2, "b": c + o["w"] / 2, "c": c,
                              "lo": o["z"] - o["h"] / 2, "hi": o["z"] + o["h"] / 2})
    return d


def _pb_screw_length(room: float) -> int:
    return max((n for n in _PB_LENGTHS if n <= room), default=0)


def _box_check(p):
    d = box_layout(p)
    errors, warnings = [], []
    length, width, _ = d["size"]
    inserts = p["thread"] == "inserts"
    if d["clip"]:
        if p["standoff"] < 6:
            errors.append(fp_msg("Clips need the board at least {n} mm above the floor.", n=6))
        if width < 14 or length < 24:
            errors.append(fp_msg("The board is too small for clips. It needs at least {a} × {b} mm.", a=24, b=14))
    else:
        if p["board"] == "custom":
            reach = d["hold_hole"] / 2 + 0.8
            if min(d["holes"][0]) < reach:
                errors.append("The mounting holes are too close to the edge of the board.")
            if min(p["hole_length"], p["hole_width"]) < 2 * d["hold_r"] + 1:
                errors.append("The mounting holes are too close together.")
        if d["hold_r"] - d["hold_hole"] / 2 < 1.2:
            errors.append("This board has no room for these inserts or screws. Use a smaller size or screws without inserts.")
        need = BOX_SCREWS[p["board_screw"]][4] + 1.0 if inserts else 4.0
        if d["hold_depth"] < need - 1e-6:
            errors.append(fp_msg("The board must sit higher for its screws. Use at least {n} mm.",
                                 n=math.ceil((need + 0.8 - p["floor"]) * 2) / 2))
    if d["rim"] < d["post_depth"] + 0.8:
        errors.append("The box is too low for the lid screws.")
    tall = max([q["hi"] for q in d["ports"]], default=0.0)
    if tall > d["rim"] + 1e-6:
        errors.append(fp_msg("The connectors need more space above the board. Use at least {n} mm.",
                             n=math.ceil((tall - d["top"]) * 2) / 2))
    head = BOX_SCREWS[p["lid_screw"]]
    if p["countersunk"] and (head[1] + 0.4 - head[0]) / 2 > p["lid"] - 0.6:
        errors.append(fp_msg("The lid is too thin for countersunk screws. Use at least {n} mm.",
                             n=math.ceil(((head[1] + 0.4 - head[0]) / 2 + 0.6) * 5) / 5))
    x0, x1, y0, y1 = d["in"]
    placed = []
    for i, o in enumerate(d["openings"], 1):
        lo, hi = (x0, x1) if o["side"] in ("front", "back") else (y0, y1)
        if o["a"] < lo + 0.8 or o["b"] > hi - 0.8 or o["lo"] < d["floor_top"] + 0.4 or o["hi"] > d["rim"] - 1.2:
            errors.append(fp_msg("Opening {i} does not fit on its side of the box.", i=i))
            continue
        near = [q for q in d["ports"] + placed if q["side"] == o["side"] and q["a"] - 1 < o["b"] and q["b"] + 1 > o["a"]
                and q["lo"] - 1 < o["hi"] and (d["rim"] if q.get("open") else q["hi"]) + 1 > o["lo"]]
        if o["side"] == "left" and d["sd"] and o["lo"] < d["board_z"] + 1 and abs(o["c"] - d["sd"]) < 9 + o["w"] / 2:
            near.append(o)
        if near:
            errors.append(fp_msg("Opening {i} overlaps another opening.", i=i))
        placed.append(o)
    facts = []
    if not errors:
        ex = [max(abs(c - e) for c in (q[i] for q in d["posts"]) for e in (d["posts"][0][i],)) + 2 * d["post_r"] for i in (0, 1)]
        if max(ex) > 250:
            warnings.append("The box is larger than 250 mm. Check that it fits your print bed.")
        if d["board"].get("sd") and d["sd"] is None:
            warnings.append("With extra length the memory card can only be reached with the lid off.")
        if d["clip"] and p["board"] != "custom":
            warnings.append("Measure your board first. Copies of this board differ by up to a millimeter.")
        facts = [("Outside size", f"{ex[0]:.1f} × {ex[1]:.1f} × {d['rim'] + p['lid']:.1f} mm"),
                 ("Inside size", f"{x1 - x0:.1f} × {y1 - y0:.1f} × {d['rim'] - p['floor']:.1f} mm")]
        if d["holes"]:
            n = _pb_screw_length(d["size"][2] + d["hold_depth"] - 0.5)
            facts.append(("Board screws", f"{len(d['holes'])} × M{p['board_screw']} × {n} mm"))
        facts.append(("Lid screws", f"4 × M{p['lid_screw']} × {_pb_screw_length(p['lid'] + d['post_depth'] - 0.5)} mm"))
    return {"errors": errors, "warnings": warnings, "facts": facts}


def _pb_wall_box(s: FpSolid, d, side: str, a: float, b: float, lo: float, hi: float, inward: float, outward: float = 1.0):
    """Box through one wall: a..b along the side, from outside to ``inward`` past the inner face."""
    x0, x1, y0, y1 = d["in"]
    ox0, ox1, oy0, oy1 = d["out"]
    return {"front": lambda: s.box(a, b, oy0 - outward, y0 + inward, lo, hi),
            "back": lambda: s.box(a, b, y1 - inward, oy1 + outward, lo, hi),
            "left": lambda: s.box(ox0 - outward, x0 + inward, a, b, lo, hi),
            "right": lambda: s.box(x1 - inward, ox1 + outward, a, b, lo, hi)}[side]()


def _pb_outline(s: FpSolid, d, lo: float, hi: float):
    x0, x1, y0, y1 = d["out"]
    shape = s.prism("z", fp_rounded([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 2.0), lo, hi)
    for c in d["posts"]:
        shape += s.cylinder("z", c, d["post_r"], lo, hi)
    return shape


def _pb_vents(s: FpSolid, p, area, blocked, lo: float, hi: float):
    """Air openings inside ``area``, none of them touching a blocked rectangle."""
    x0, x1, y0, y1 = area
    out = []

    def free(a0, a1, b0, b1):
        return all(a1 <= q[0] or a0 >= q[1] or b1 <= q[2] or b0 >= q[3] for q in blocked)

    if p["vent_shape"] == "hexagons":
        r, step = 2.6, 6.8
        rows, cols = int((y1 - y0 - 2 * r) / (step * 0.866)) + 1, int((x1 - x0 - 2 * r) / step) + 1
        for i in range(max(0, rows)):
            for j in range(max(0, cols - i % 2)):
                x = (x0 + x1) / 2 + (j - (cols - 1) / 2 + (i % 2) / 2) * step
                y = (y0 + y1) / 2 + (i - (rows - 1) / 2) * step * 0.866
                if free(x - r, x + r, y - r, y + r):
                    out += s.cylinder("z", (x, y), r, lo, hi, 6)
        return out
    slot, rib = 2.0, 2.4
    cols = max(1, round((x1 - x0) / 17))
    size = (x1 - x0 - (cols - 1) * 3) / cols
    rows = int((y1 - y0 + rib) / (slot + rib))
    if size < 4:
        return out
    for i in range(max(0, rows)):
        y = (y0 + y1) / 2 + (i - (rows - 1) / 2) * (slot + rib)
        for j in range(cols):
            x = x0 + j * (size + 3)
            if free(x, x + size, y - slot / 2, y + slot / 2):
                out += s.box(x, x + size, y - slot / 2, y + slot / 2, lo, hi)
    return out


def _pb_case(p, d):
    s = FpSolid()
    x0, x1, y0, y1 = d["in"]
    length, width, _ = d["size"]
    floor, rim, zb, top = d["floor_top"], d["rim"], d["board_z"], d["top"]
    s.add(_pb_outline(s, d, 0, rim))
    s.cut(s.box(x0, x1, y0, y1, floor, rim + 1))
    for c in d["posts"]:
        s.add(s.cylinder("z", c, d["post_r"], 0, rim))
    blocked = []
    for x, y in d["holes"]:
        r = d["hold_r"]
        s.add(s.cylinder("z", (x, y), r, 0, zb))
        # A wider foot where the solder joints of the board do not reach.
        if p["standoff"] > 3.5:
            s.add(s.cone("z", (x, y), r + 1.5, r, floor - 0.2, floor + 1.3))
        blocked.append((x - r - 2.2, x + r + 2.2, y - r - 2.2, y + r + 2.2))
    if d["clip"]:
        # The board rests on two blocks between its rows of pins and is held by four clips.
        for lo in (0.0, length - 4):
            s.add(s.box(lo, lo + 4, 4.5, width - 4.5, 0, zb))
            blocked.append((lo - 1, lo + 5, 3.5, width - 3.5))
        for y in (0.0, width - 2.4):
            end = x1 if x1 - length < 4 else length + _PB_ARM_GAP + 3
            for a, b in ((x0, -_PB_ARM_GAP), (length + _PB_ARM_GAP, end)):
                s.add(s.box(a, b, y, y + 2.4, 0, top))
                blocked.append((a - 1, b + 1, y - 1, y + 3.4))
        for x in (4.0, length - 9):
            shape = [(-_PB_ARM_GAP - _PB_ARM, 0), (-_PB_ARM_GAP, 0), (-_PB_ARM_GAP, top + 0.1), (_PB_HOOK - _PB_ARM_GAP, top + 0.4),
                     (_PB_HOOK - _PB_ARM_GAP, top + 0.8), (-_PB_ARM_GAP - 0.2, top + 2.2), (-_PB_ARM_GAP - _PB_ARM, top + 2.2)]
            s.add(s.prism("x", shape, x, x + 5), s.prism("x", [(width - y, z) for y, z in shape], x, x + 5))
            blocked += [(x - 1, x + 6, -3, 1), (x - 1, x + 6, width - 1, width + 3)]
    for q in d["ports"]:
        inward = {"left": -x0, "right": x1 - length, "front": -y0, "back": y1 - width}[q["side"]]
        s.cut(_pb_wall_box(s, d, q["side"], q["a"], q["b"], q["lo"], rim + 1 if q["open"] else q["hi"], inward))
    if d["sd"]:  # room to grip the memory card below the board
        s.cut(s.box(d["out"][0] - 1, 6, d["sd"] - 8, d["sd"] + 8, -1, zb))
        blocked.append((-9, 8, d["sd"] - 10, d["sd"] + 10))
    for o in d["openings"]:
        if o["round"]:
            along = o["side"] in ("front", "back")
            i, j = (2, 3) if along else (0, 1)
            lo, hi = ((d["out"][i] - 1, d["in"][i] + 0.5) if o["side"] in ("front", "left")
                      else (d["in"][j] - 0.5, d["out"][j] + 1))
            s.cut(s.cylinder("y" if along else "x", (o["c"], o["z"]), o["w"] / 2, lo, hi))
        else:
            s.cut(_pb_wall_box(s, d, o["side"], o["a"], o["b"], o["lo"], o["hi"], 0.5))
    if p["vents"] == "both":
        s.cut(_pb_vents(s, p, (x0 + 3, x1 - 3, y0 + 3, y1 - 3), blocked, -1, floor + 0.5))
    for c in d["posts"]:
        s.cut(s.cylinder("z", c, d["post_hole"] / 2, rim - d["post_depth"], rim + 1))
    for c in d["holes"]:
        s.cut(s.cylinder("z", c, d["hold_hole"] / 2, zb - d["hold_depth"], zb + 1))
    return s.mesh("case")


def _pb_lid(p, d):
    """In its assembled place; build() turns it over for printing."""
    s = FpSolid()
    x0, x1, y0, y1 = d["in"]
    rim, top = d["rim"], d["rim"] + p["lid"]
    s.add(_pb_outline(s, d, rim, top))
    for q in d["ports"]:
        if q["open"] and rim - q["hi"] > 0.8:
            s.add(_pb_wall_box(s, d, q["side"], q["a"] + _PB_TONGUE_GAP, q["b"] - _PB_TONGUE_GAP, q["hi"], rim + 0.5, 0, 0))
    blocked = []
    if p["pins"]:
        for a, b, c, e in d["board"].get("pins", ()):
            s.cut(s.box(a, b, c, e, rim - 1, top + 1))
            blocked.append((a - 2.4, b + 2.4, c - 2.4, e + 2.4))
    if p["vents"] != "none":
        s.cut(_pb_vents(s, p, (x0 + 4, x1 - 4, y0 + 4, y1 - 4), blocked, rim - 1, top + 1))
    hole, head = BOX_SCREWS[p["lid_screw"]][:2]
    head += 0.4
    for c in d["posts"]:
        s.cut(s.cylinder("z", c, hole / 2, rim - 1, top + 1))
        if p["countersunk"]:
            s.cut(s.cone("z", c, hole / 2, head / 2 + 0.3, top - (head - hole) / 2, top + 0.3))
    return s.mesh("lid")


def _pb_board_model(p, d):
    """Board with its connectors, for the preview."""
    s = FpSolid()
    b, (length, width, thick) = d["board"], d["size"]
    s.add(s.box(0, length, 0, width, 0, thick))
    if b.get("tail"):
        s.add(s.box(length - 19, length + b["tail"], width / 2 - 9, width / 2 + 9, thick, thick + 3.1))
    for x, y in d["holes"]:
        s.cut(s.cylinder("z", (x, y), 0.55 * float(p["board_screw"]), -1, thick + 1))
    for side, at, kind in b["ports"]:
        _, _, _, w, depth, high, over = PB_CONNECTORS[kind]
        a, e, z = at - w / 2, at + w / 2, (thick - 0.3, thick + high)
        s.add({"front": lambda: s.box(a, e, -over, depth - over, *z),
               "back": lambda: s.box(a, e, width + over - depth, width + over, *z),
               "left": lambda: s.box(-over, depth - over, a, e, *z),
               "right": lambda: s.box(length + over - depth, length + over, a, e, *z)}[side]())
    return s.mesh("board")


def _box_build(p):
    d = box_layout(p)
    top = d["rim"] + p["lid"]
    turn = fp_pose(rx=180, move=(0, 0, top))  # its own inverse
    lift = max(20.0, d["rim"])
    return [
        fp_item("Case", _pb_case(p, d)),
        fp_item("Lid", fp_transform(_pb_lid(p, d), turn), assembled=turn,
                motion={"type": "slide", "origin": [0, 0, 0], "axis": [0, 0, 1], "range": [0, lift]}),
        fp_item("Circuit board", _pb_board_model(p, d), reference=True, color="#2f7d4f",
                assembled=fp_pose(move=(0, 0, d["board_z"]))),
    ]


def _pb_num(key, label, default, lo, hi, step=0.5, unit="mm", **kw):
    return {"key": key, "label": label, "type": "number", "default": default, "min": lo, "max": hi,
            "step": step, "unit": unit, **kw}


def _pb_pick(key, label, default, options, **kw):
    return {"key": key, "label": label, "type": "select", "default": default, "options": options, **kw}


def _pb_board_fill(b):
    length, width, thick = b["size"]
    standoff, room, screw = b["fill"]
    return {"board_length": length, "board_width": width, "board_thickness": thick, "standoff": standoff,
            "top_room": room, "board_screw": screw}


PROJECT_BOX = {
    "id": "project_box", "family": ELECTRONICS_FAMILY, "name": "Electronics project box",
    "hint": "Case and screw-on lid for a Raspberry Pi, Arduino, ESP32 or your own board.",
    "icon": '<path d="M6 18l18-8 18 8-18 8zM6 18v14l18 8 18-8V18M24 26v14M11 26v4M15 28v4"/>',
    "fields": [
        _pb_pick("board", "Circuit board", "rpi4", [[k, b["name"]] for k, b in PB_BOARDS.items()] + [["custom", "Custom board"]],
              group="Circuit board", wide=True, fills={k: _pb_board_fill(b) for k, b in PB_BOARDS.items()}),
        _pb_num("board_length", "Board length", 85, 15, 220, 0.1, group="Circuit board", show_if={"board": _PB_ADJUSTABLE}),
        _pb_num("board_width", "Board width", 56, 12, 180, 0.1, group="Circuit board", show_if={"board": _PB_ADJUSTABLE}),
        _pb_num("board_thickness", "Board thickness", 1.6, 0.6, 4, 0.1, group="Circuit board", show_if={"board": _PB_ADJUSTABLE}),
        _pb_pick("mount", "Board held by", "screws", [["screws", "Screws"], ["clips", "Clips at the edges"]],
              group="Circuit board", show_if={"board": "custom"}),
        _pb_num("hole_length", "Hole spacing, length", 58, 5, 210, 0.1, group="Circuit board",
             show_if={"board": "custom", "mount": "screws"}),
        _pb_num("hole_width", "Hole spacing, width", 49, 5, 170, 0.1, group="Circuit board",
             show_if={"board": "custom", "mount": "screws"}),
        _pb_num("standoff", "Height under the board", 5, 2, 40, group="Space",
             hint="Boards with pins underneath need about 12 mm, more if wires plug onto them."),
        _pb_num("top_room", "Space above the board", 20, 5, 100, group="Space"),
        _pb_num("gap", "Gap around the board", 1.6, 0.6, 5, 0.1, group="Space"),
        _pb_num("extra_length", "Extra length", 0, 0, 150, 1, group="Space", hint="Room for wires or a second board."),
        _pb_num("extra_width", "Extra width", 0, 0, 150, 1, group="Space"),
        {"key": "openings", "label": "", "type": "custom", "control": "box_openings", "default": [],
         "max_bytes": 8000, "group": "Cable holes and other openings",
         "hint": "Seen from outside. Measured from the left end of the wall and from the bottom to the middle of the opening."},
        {"key": "pins", "label": "Lid opening for the header pins", "type": "toggle", "default": False,
         "group": "Lid", "show_if": {"board": [k for k, b in PB_BOARDS.items() if b.get("pins")]}},
        _pb_pick("vents", "Air vents", "lid", [["none", "None"], ["lid", "Lid"], ["both", "Lid and floor"]], group="Lid"),
        _pb_pick("vent_shape", "Vent shape", "slots", [["slots", "Slots"], ["hexagons", "Hexagons"]], group="Lid",
              show_if={"vents": ["lid", "both"]}),
        _pb_pick("thread", "Screws go into", "plastic", [["plastic", "The plastic"], ["inserts", "Heat-set inserts"]],
              group="Screws", wide=True),
        _pb_pick("board_screw", "Board screws", "2.5", [["2", "M2"], ["2.5", "M2.5"], ["3", "M3"]], group="Screws",
              literal_options=True),
        _pb_pick("lid_screw", "Lid screws", "3", [["2.5", "M2.5"], ["3", "M3"], ["4", "M4"]], group="Screws",
              literal_options=True),
        {"key": "countersunk", "label": "Countersunk heads", "type": "toggle", "default": True, "group": "Screws"},
        _pb_num("wall", "Wall thickness", 2, 1.2, 5, 0.1, group="Thickness"),
        _pb_num("floor", "Floor thickness", 2, 1.2, 5, 0.1, group="Thickness"),
        _pb_num("lid", "Lid thickness", 2.4, 1.2, 6, 0.1, group="Thickness"),
    ],
    "presets": [
        {"name": "Custom board with cable holes", "params": {
            "board": "custom", "board_length": 70, "board_width": 50, "hole_length": 64, "hole_width": 44, "top_room": 25,
            "openings": [{"side": "left", "shape": "round", "x": 28, "z": 18, "w": 7},
                         {"side": "right", "shape": "round", "x": 28, "z": 18, "w": 7}]}},
    ],
    "check": _box_check, "build": _box_build,
    "slicer": {"spiral_mode": "0", "wall_loops": "3"},
}

# One row per opening: side, shape, position of its middle and size.
OPENINGS_CONTROL_SCRIPT = r"""
FP_CONTROLS.box_openings = (host, value, onChange, api) => {
  const { el, T } = api;
  const rows = Array.isArray(value) ? value : [];
  const changed = () => onChange(JSON.parse(JSON.stringify(rows)));
  const list = el("div");
  const number = (row, key, label, min, max) => {
    const box = el("label", "", "");
    box.style.cssText = "display:flex;flex-direction:column;gap:2px;font-size:11px;min-width:0";
    const input = el("input");
    Object.assign(input, { type: "number", step: "any", min, max, value: row[key] });
    input.style.width = "100%";
    input.addEventListener("change", () => {
      const v = Number(input.value);
      if (input.value !== "" && Number.isFinite(v)) row[key] = Math.min(max, Math.max(min, v));
      input.value = row[key];
      changed();
    });
    box.append(el("span", "", T(label)), input);
    return box;
  };
  function draw() {
    list.replaceChildren();
    rows.forEach((row, i) => {
      const card = el("div");
      card.style.cssText = "border-top:1px solid var(--border-subtle);padding:6px 0";
      const head = el("div");
      head.style.cssText = "display:flex;gap:6px;align-items:center;margin-bottom:4px";
      const side = el("select");
      side.style.flex = "1";
      side.setAttribute("aria-label", T("Side"));
      for (const [key, label] of [["front", "Front"], ["right", "Right"], ["back", "Rear"], ["left", "Left"]]) {
        const o = el("option", "", T(label));
        o.value = key;
        side.append(o);
      }
      side.value = row.side;
      side.addEventListener("change", () => { row.side = side.value; changed(); });
      const remove = el("button", "btn btn-soft", "\u00d7");
      remove.type = "button";
      remove.title = T("Remove");
      remove.setAttribute("aria-label", T("Remove"));
      remove.addEventListener("click", () => { rows.splice(i, 1); draw(); changed(); });
      head.append(el("strong", "", String(i + 1)), side, remove);
      const sizes = el("div");
      sizes.style.cssText = "display:grid;grid-template-columns:1fr 1fr;gap:4px 8px;align-items:end";
      sizes.append(number(row, "x", "From the left", 0, 400), number(row, "z", "From the bottom", 0, 200));
      if (row.shape === "rect") sizes.append(number(row, "w", "Opening width", 1, 200), number(row, "h", "Opening height", 1, 200));
      else sizes.append(number(row, "w", "Diameter", 1, 200));
      card.append(head, sizes);
      list.append(card);
    });
  }
  const bar = el("div", "fp-btns");
  const add = (label, row) => {
    const b = el("button", "btn btn-soft", T(label));
    b.type = "button";
    b.addEventListener("click", () => {
      if (rows.length >= 24) return;
      // The next one goes beside the last one.
      const last = rows[rows.length - 1];
      rows.push({ side: last?.side ?? "back", x: last ? last.x + (last.w + row.w) / 2 + 4 : 20, z: last?.z ?? 14, ...row });
      draw(); changed();
    });
    bar.append(b);
  };
  add("Add round hole", { shape: "round", w: 6 });
  add("Add rectangle", { shape: "rect", w: 12, h: 6 });
  draw();
  host.append(list, bar);
};
"""

ELECTRONICS_PARTS: list[dict[str, Any]] = [PROJECT_BOX]
