"""Parameters of the Threaded Container Designer (millimetres, JSON compatible).

Kept separate from ``schema.py`` on purpose: box presets, their parameter keys
and the prebuilt preset meshes are unaffected by this designer.
"""

from __future__ import annotations

import copy
import math
from typing import Any

from .thread_engine import HANDS, PROFILES

DESIGNER_ID = "threaded_container"
TC_SCHEMA_VERSION = 1
BODY_SHAPES = ("round", "rounded_square", "rectangle", "polygon")
LID_TOPS = ("flat", "domed", "recessed")
LID_GRIPS = ("smooth", "straight_knurl", "diamond_knurl", "vertical_ribs", "horizontal_grooves", "custom")
GRIP_PROFILES = ("triangle", "round", "square")
EXPORT_TARGETS = ("container_and_lid", "container", "lid", "assembly", "organization")
SIZE_MODES = ("outer", "inner")
SEAL_TYPES = ("none", "o_ring", "flat_gasket")
SEAL_POSITIONS = ("rim", "shoulder")
POUR_INSERTS = ("none", "pour", "shaker", "pour_and_shaker")

DEFAULT_THREAD: dict[str, Any] = {
    "profile": "fdm_round",
    "pitch": 3.0,
    "depth": 0.0,  # 0 = profile default
    "lower_flank": 35.0,  # custom profile only
    "upper_flank": 35.0,
    "crest_share": 0.5,
    "rounding": 0.2,
    "starts": 1,
    "hand": "right",
    "engagement": 12.0,
    "radial_clearance": 0.25,
    "axial_clearance": 0.20,
    "lead_in": 0.8,
    "runout_deg": 90.0,
}

TC_DEFAULTS: dict[str, Any] = {
    "designer": DESIGNER_ID,
    "tc_version": TC_SCHEMA_VERSION,
    "name": "Threaded jar",
    "body_shape": "round",
    "size_mode": "outer",
    "outer_diameter": 60.0,  # round; polygon: across flats
    "inner_diameter": 52.0,
    "width": 60.0,  # square / rectangle (X)
    "length": 80.0,  # rectangle (Y)
    "inner_width": 56.0,
    "inner_length": 76.0,
    "corner_radius": 8.0,
    "polygon_sides": 6,
    "height": 70.0,
    "inner_depth": 50.0,
    "wall_thickness": 2.0,
    "bottom_thickness": 2.0,
    "neck_wall": 2.0,
    "thread_diameter": 0.0,  # 0 = flush cap (cap outer = body outer)
    "shoulder_gap": 1.0,
    "lid_height": 16.0,
    "lid_wall": 2.0,
    "lid_top_thickness": 2.0,
    "lid_top": "flat",
    "dome_height": 3.0,
    "recess_depth": 0.8,
    "recess_margin": 3.0,
    "lid_grip": "smooth",
    "grip_count": 0,  # 0 = automatic spacing
    "grip_depth": 0.0,  # 0 = pattern default
    "grip_angle": 15.0,  # helix angle of custom patterns
    "grip_profile": "round",
    "grip_relief": "raised",
    "grip_width": 0.5,
    "seal_type": "none",
    "seal_position": "rim",  # rim: face seal in the cap ceiling; shoulder: groove in the container shoulder
    "seal_size": 1.5,  # O-ring cord or gasket thickness
    "seal_groove_width": 0.0,  # 0 = automatic
    "seal_groove_depth": 0.0,  # 0 = from the target compression
    "seal_compression": 25.0,  # percent, used for the automatic depth
    # Internal organization: separate parts that pass through the neck.
    "org_clearance": 0.5,  # radial play to the neck opening and between nested parts
    "org_trays": 0,
    "tray_height": 15.0,
    "tray_wall": 1.2,
    "tray_floor": 1.2,
    "org_divider_walls": 0,  # 0 = none, 2..8 walls in a star
    "divider_height": 30.0,
    "divider_thickness": 1.2,
    "org_desiccant": False,
    "desiccant_diameter": 24.0,
    "desiccant_height": 14.0,
    "desiccant_wall": 1.2,
    "desiccant_slots": 12,
    "desiccant_lid_thickness": 1.2,
    "desiccant_lid_plug": 2.5,
    "pour_insert": "none",
    "pour_insert_thickness": 1.2,
    "pour_angle": 60.0,
    "shaker_hole": 2.5,
    "scale_step_ml": 0.0,  # 0 = no measuring scale
    "cap_text": "",  # text on the cap top (Typography Studio), empty = none
    "cap_text_size": 8.0,
    "cap_text_depth": 0.6,
    "cap_text_operation": "engrave",  # the cap prints top-down: engraved text suits the bed face
    "cap_text_font": "Roboto",
    "cap_text_bold": False,
    "cap_text_rotation": 0.0,
    "body_text": "",  # raised text wrapped around the container side, empty = none
    "body_text_size": 8.0,
    "body_text_depth": 0.8,
    "body_text_font": "Roboto",
    "body_text_bold": False,
    "body_text_angle": 0.0,  # around the body, 0 = front (-Y), positive toward +X
    "body_text_height": 50.0,  # % of the body height below the shoulder
    "scale_major_every": 2,
    "thread": DEFAULT_THREAD,
    "quality": "standard",
    "export_target": "container_and_lid",
    "auto_configure_slicer": True,
}

_LIMITS = {
    "outer_diameter": (16.0, 300.0),
    "inner_diameter": (10.0, 290.0),
    "height": (12.0, 300.0),
    "inner_depth": (5.0, 290.0),
    "width": (16.0, 300.0),
    "length": (16.0, 300.0),
    "inner_width": (10.0, 290.0),
    "inner_length": (10.0, 290.0),
    "corner_radius": (0.0, 100.0),
    "dome_height": (0.5, 20.0),
    "recess_depth": (0.2, 5.0),
    "recess_margin": (1.0, 30.0),
    "grip_depth": (0.0, 3.0),
    "grip_angle": (-60.0, 60.0),
    "grip_width": (0.1, 1.0),
    "seal_size": (0.5, 6.0),
    "seal_groove_width": (0.0, 12.0),
    "seal_groove_depth": (0.0, 6.0),
    "seal_compression": (5.0, 45.0),
    "org_clearance": (0.1, 3.0),
    "tray_height": (4.0, 200.0),
    "tray_wall": (0.6, 5.0),
    "tray_floor": (0.6, 5.0),
    "divider_height": (3.0, 250.0),
    "divider_thickness": (0.6, 5.0),
    "desiccant_diameter": (8.0, 200.0),
    "desiccant_height": (5.0, 150.0),
    "desiccant_wall": (0.8, 4.0),
    "desiccant_lid_thickness": (0.8, 4.0),
    "desiccant_lid_plug": (1.0, 6.0),
    "pour_insert_thickness": (0.8, 3.0),
    "pour_angle": (20.0, 120.0),
    "shaker_hole": (1.0, 6.0),
    "scale_step_ml": (0.0, 5000.0),
    "cap_text_size": (2.0, 100.0),
    "cap_text_depth": (0.2, 3.0),
    "cap_text_rotation": (-360.0, 360.0),
    "body_text_size": (2.0, 60.0),
    "body_text_depth": (0.2, 3.0),
    "body_text_angle": (-360.0, 360.0),
    "body_text_height": (0.0, 100.0),
    "wall_thickness": (0.8, 10.0),
    "bottom_thickness": (0.8, 10.0),
    "neck_wall": (0.8, 10.0),
    "thread_diameter": (0.0, 300.0),
    "shoulder_gap": (0.3, 10.0),
    "lid_height": (4.0, 120.0),
    "lid_wall": (0.8, 10.0),
    "lid_top_thickness": (0.8, 10.0),
}
_THREAD_LIMITS = {
    "pitch": (0.5, 12.0),
    "depth": (0.0, 6.0),
    "lower_flank": (0.5, 60.0),
    "upper_flank": (0.5, 60.0),
    "crest_share": (0.0, 1.0),
    "rounding": (0.0, 0.5),
    "engagement": (2.0, 100.0),
    "radial_clearance": (0.0, 1.5),
    "axial_clearance": (0.0, 1.5),
    "lead_in": (0.0, 5.0),
    "runout_deg": (0.0, 360.0),
}


def _number(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        result = float(value) if not isinstance(value, bool) else default
    except (TypeError, ValueError):
        result = default
    if not math.isfinite(result):
        result = default
    return min(hi, max(lo, result))


def is_threaded_params(raw: Any) -> bool:
    return isinstance(raw, dict) and raw.get("designer") == DESIGNER_ID


def normalize_tc_params(raw: dict[str, Any] | None = None) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    p = copy.deepcopy(TC_DEFAULTS)
    for key in p:
        if key in source and key != "thread":
            p[key] = copy.deepcopy(source[key])
    thread_src = source.get("thread") if isinstance(source.get("thread"), dict) else {}
    thread = copy.deepcopy(DEFAULT_THREAD)
    for key in thread:
        if key in thread_src:
            thread[key] = copy.deepcopy(thread_src[key])
    p["designer"] = DESIGNER_ID
    p["tc_version"] = TC_SCHEMA_VERSION
    for key, (lo, hi) in _LIMITS.items():
        p[key] = _number(p[key], TC_DEFAULTS[key], lo, hi)
    for key, (lo, hi) in _THREAD_LIMITS.items():
        thread[key] = _number(thread[key], DEFAULT_THREAD[key], lo, hi)
    try:
        starts = int(float(thread["starts"]))
    except (TypeError, ValueError):
        starts = 1
    thread["starts"] = min(8, max(1, starts))
    thread["profile"] = thread["profile"] if thread["profile"] in PROFILES else "fdm_round"
    thread["hand"] = thread["hand"] if thread["hand"] in HANDS else "right"
    p["thread"] = thread
    p["body_shape"] = p["body_shape"] if p["body_shape"] in BODY_SHAPES else "round"
    for key, lo, hi, default in (("polygon_sides", 5, 12, 6), ("grip_count", 0, 400, 0), ("org_trays", 0, 8, 0),
                                 ("org_divider_walls", 0, 8, 0), ("desiccant_slots", 3, 36, 12),
                                 ("scale_major_every", 1, 10, 2)):
        try:
            value = int(float(p[key]))
        except (TypeError, ValueError):
            value = default
        p[key] = min(hi, max(lo, value))
    p["grip_profile"] = p["grip_profile"] if p["grip_profile"] in GRIP_PROFILES else "round"
    p["grip_relief"] = "cut" if p["grip_relief"] == "cut" else "raised"
    p["size_mode"] = p["size_mode"] if p["size_mode"] in SIZE_MODES else "outer"
    p["lid_top"] = p["lid_top"] if p["lid_top"] in LID_TOPS else "flat"
    p["lid_grip"] = p["lid_grip"] if p["lid_grip"] in LID_GRIPS else "smooth"
    p["seal_type"] = p["seal_type"] if p["seal_type"] in SEAL_TYPES else "none"
    p["seal_position"] = p["seal_position"] if p["seal_position"] in SEAL_POSITIONS else "rim"
    p["pour_insert"] = p["pour_insert"] if p["pour_insert"] in POUR_INSERTS else "none"
    p["org_desiccant"] = p["org_desiccant"] is True or p["org_desiccant"] == 1
    p["cap_text"] = "\n".join(str(p["cap_text"]).replace("\r", "").split("\n")[:4])[:120]
    p["cap_text_operation"] = "emboss" if p["cap_text_operation"] == "emboss" else "engrave"
    p["cap_text_font"] = str(p["cap_text_font"])[:120] or "Roboto"
    p["cap_text_bold"] = p["cap_text_bold"] is True or p["cap_text_bold"] == 1
    p["body_text"] = "\n".join(str(p["body_text"]).replace("\r", "").split("\n")[:4])[:120]
    p["body_text_font"] = str(p["body_text_font"])[:120] or "Roboto"
    p["body_text_bold"] = p["body_text_bold"] is True or p["body_text_bold"] == 1
    if p["org_divider_walls"] == 1:
        p["org_divider_walls"] = 2
    p["quality"] = "fine" if p["quality"] == "fine" else "standard"
    p["export_target"] = (
        p["export_target"] if p["export_target"] in EXPORT_TARGETS else "container_and_lid"
    )
    p["auto_configure_slicer"] = p["auto_configure_slicer"] is True or p["auto_configure_slicer"] == 1
    p["name"] = str(p["name"])[:80].strip() or TC_DEFAULTS["name"]
    t = p["wall_thickness"]
    if p["size_mode"] == "inner":
        # Inner dimensions drive the outer ones.
        for outer, inner in (("outer_diameter", "inner_diameter"), ("width", "inner_width"),
                             ("length", "inner_length")):
            p[outer] = _number(p[inner] + 2 * t, TC_DEFAULTS[outer], *_LIMITS[outer])
        p["height"] = _number(
            p["inner_depth"] + p["bottom_thickness"], 70.0, *_LIMITS["height"]
        )
    if p["body_shape"] == "rounded_square":
        p["length"] = p["width"]
    p["inner_diameter"] = round(p["outer_diameter"] - 2 * t, 4)
    p["inner_width"] = round(p["width"] - 2 * t, 4)
    p["inner_length"] = round(p["length"] - 2 * t, 4)
    p["inner_depth"] = round(p["height"] - p["bottom_thickness"], 4)
    return p
