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
BODY_SHAPES = ("round",)
LID_TOPS = ("flat",)
LID_GRIPS = ("smooth",)
EXPORT_TARGETS = ("container_and_lid", "container", "lid", "assembly")
SIZE_MODES = ("outer", "inner")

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
    "outer_diameter": 60.0,
    "inner_diameter": 52.0,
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
    "lid_grip": "smooth",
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
    p["size_mode"] = p["size_mode"] if p["size_mode"] in SIZE_MODES else "outer"
    p["lid_top"] = p["lid_top"] if p["lid_top"] in LID_TOPS else "flat"
    p["lid_grip"] = p["lid_grip"] if p["lid_grip"] in LID_GRIPS else "smooth"
    p["quality"] = "fine" if p["quality"] == "fine" else "standard"
    p["export_target"] = (
        p["export_target"] if p["export_target"] in EXPORT_TARGETS else "container_and_lid"
    )
    p["auto_configure_slicer"] = p["auto_configure_slicer"] is True or p["auto_configure_slicer"] == 1
    p["name"] = str(p["name"])[:80].strip() or TC_DEFAULTS["name"]
    if p["size_mode"] == "inner":
        # Inner dimensions drive the outer ones.
        p["outer_diameter"] = _number(
            p["inner_diameter"] + 2 * p["wall_thickness"], 60.0, *_LIMITS["outer_diameter"]
        )
        p["height"] = _number(
            p["inner_depth"] + p["bottom_thickness"], 70.0, *_LIMITS["height"]
        )
    p["inner_diameter"] = round(p["outer_diameter"] - 2 * p["wall_thickness"], 4)
    p["inner_depth"] = round(p["height"] - p["bottom_thickness"], 4)
    return p
