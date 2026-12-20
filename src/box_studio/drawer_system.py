"""Miniature Drawer System: parameters, layout and mechanical validation.

Pure Python (no numpy) so it can be imported by the schema, the UI bridge and
tests without touching the mesh pipeline. Geometry lives in drawer_geometry.py.

Coordinates follow the box: X width, Y depth (front is -Y), Z up, millimetres.

Mechanism (phase 1, "side_rails"):
* Each drawer carries two captive trapezoid rails (45-degree flanks) on the
  outside of its side walls. They run in matching channels cut into the
  cabinet walls. The flanks carry the drawer and stop it lifting or tipping;
  every flank is <= 45 degrees, so neither part needs supports.
* Rear stop: the channels end before the cabinet back wall. The rail ends meet
  them while the front panel is still ``front_gap`` clear of the cabinet face.
* Front retention: stop lugs on the drawer's side walls run in the headroom
  under the cabinet ceiling and meet the tongues of two removable stop keys.
  The keys drop into dovetail pockets in the cabinet's front edge. Lifting the
  keys out lets the drawer come out completely.
* The front panel is part of the drawer and carries an integrated recessed
  finger pull.
"""

from __future__ import annotations

import copy
import math
from typing import Any

MECHANISMS = ("side_rails",)
FRONT_STOPS = ("removable", "none")
HANDLES = ("recessed", "notch", "none")
MOUNTS = ("standalone",)
CLEARANCE_PROFILES = {"pla": 0.30, "petg": 0.40, "abs": 0.35, "custom": None}

DEFAULT_DRAWER_SYSTEM: dict[str, Any] = {
    "enabled": False,
    "mount": "standalone",
    "mechanism": "side_rails",
    "rows": 1,
    "columns": 1,
    "wall_thickness": 1.6,
    "floor_thickness": 1.2,
    "corner_radius": 2.0,
    "front_thickness": 5.0,
    "clearance_profile": "pla",
    "running_clearance": 0.30,
    "rail_engagement": 1.6,
    "rail_height": 5.0,
    "max_travel": 0.0,  # 0 = automatic (70 % of drawer depth)
    "front_stop": "removable",
    "handle": "recessed",
    "handle_width": 32.0,
    "handle_height": 12.0,
    "handle_depth": 3.0,
}

# Fixed design constants (mm). Kept here so tests and validation share them.
MIN_FEATURE = 1.2  # thinnest printable wall left behind a channel or pocket
LUG_HEIGHT = 2.5
LUG_LENGTH = 4.0
LUG_INWARD = 2.5  # gusset width added inside the drawer side wall
KEY_FRONT_WIDTH = 4.0
KEY_DOVETAIL = 1.0  # widening of the key pocket per side, front to back
KEY_DEPTH = 3.0
KEY_LEDGE = 1.0  # ceiling material under the key pocket that carries the key
FRONT_GAP = 0.4  # front panel to cabinet face when closed
REAR_GAP = 1.0  # drawer back to cabinet back wall when closed
FLOOR_GAP = 0.5  # drawer underside to cabinet floor (rails carry the drawer)
MIN_ENGAGED_FRACTION = 0.30  # rail length still engaged at full travel


def _number(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        result = float(value) if not isinstance(value, bool) else default
    except (TypeError, ValueError):
        result = default
    if not math.isfinite(result):
        result = default
    return min(hi, max(lo, result))


def normalize_drawer_system(raw: Any) -> dict[str, Any]:
    """Clamp every control; unknown keys are dropped, missing keys defaulted."""
    source = raw if isinstance(raw, dict) else {}
    d = copy.deepcopy(DEFAULT_DRAWER_SYSTEM)
    d["enabled"] = source.get("enabled") is True or source.get("enabled") == 1
    for key, choices in (
        ("mount", MOUNTS),
        ("mechanism", MECHANISMS),
        ("front_stop", FRONT_STOPS),
        ("handle", HANDLES),
        ("clearance_profile", tuple(CLEARANCE_PROFILES)),
    ):
        value = source.get(key, d[key])
        d[key] = value if value in choices else DEFAULT_DRAWER_SYSTEM[key]
    for key, lo, hi in (
        ("wall_thickness", 0.8, 6.0),
        ("floor_thickness", 0.6, 6.0),
        ("corner_radius", 0.0, 15.0),
        ("front_thickness", 2.0, 12.0),
        ("running_clearance", 0.10, 1.0),
        ("rail_engagement", 0.8, 4.0),
        ("rail_height", 3.0, 16.0),
        ("max_travel", 0.0, 400.0),
        ("handle_width", 8.0, 200.0),
        ("handle_height", 4.0, 60.0),
        ("handle_depth", 1.0, 8.0),
    ):
        d[key] = round(_number(source.get(key, d[key]), DEFAULT_DRAWER_SYSTEM[key], lo, hi), 3)
    for key in ("rows", "columns"):
        d[key] = int(_number(source.get(key, d[key]), 1, 1, 1))  # phase 1: one drawer
    preset = CLEARANCE_PROFILES[d["clearance_profile"]]
    if preset is not None:
        d["running_clearance"] = preset
    return d


def drawer_system_active(p: dict[str, Any]) -> bool:
    ds = p.get("drawer_system")
    return isinstance(ds, dict) and ds.get("enabled") is True


def geometry_params(p: dict[str, Any]) -> dict[str, Any]:
    """Params with an inactive drawer section removed (stable geometry keys).

    Old presets and designs with the drawer system switched off must keep the
    same geometry/preset keys they had before the feature existed.
    """
    if "drawer_system" in p and not drawer_system_active(p):
        return {k: v for k, v in p.items() if k != "drawer_system"}
    return p


def drawer_layout(p: dict[str, Any]) -> dict[str, Any]:
    """All derived dimensions of the cabinet, drawer, rails, stops and handle.

    ``p`` is a normalized box parameter dict with an (active) drawer_system.
    The cabinet's outer size is the box size; walls grow where the rail
    channels and key pockets need material.
    """
    ds = normalize_drawer_system(p.get("drawer_system"))
    W, D, H = p["width_x"], p["depth_y"], p["height_z"]
    c = ds["running_clearance"]
    e = ds["rail_engagement"]
    rh = ds["rail_height"]
    retained = ds["front_stop"] == "removable"

    side = max(p["wall_thickness"], e + MIN_FEATURE)
    back = p["wall_thickness"]
    floor = p["floor_thickness"]
    top = max(p["wall_thickness"], KEY_LEDGE + 2.0 if retained else 0.0)
    radius = min(p["corner_radius"], side + back, W / 4, D / 4)

    ceiling = H - top
    inner_x = W / 2 - side  # cabinet inner side faces at +-inner_x
    front_y = -D / 2
    back_y = D / 2 - back
    headroom = LUG_HEIGHT + max(0.6, c + 0.3) if retained else max(1.0, 2 * c)

    # Drawer body (closed position).
    body_half = inner_x - c
    wt = ds["wall_thickness"]
    df = ds["floor_thickness"]
    tf = ds["front_thickness"]
    z_bottom = floor + FLOOR_GAP
    z_rim = ceiling - headroom
    y_panel_back = front_y - FRONT_GAP
    y_panel_front = y_panel_back - tf
    y_rear = back_y - REAR_GAP
    body_radius = min(ds["corner_radius"], body_half * 0.45, (y_rear - y_panel_back) * 0.45)
    depth = y_rear - y_panel_back

    # Rails: centred on the drawer side height.
    z_rail = (z_bottom + z_rim) / 2
    rail_rear = y_rear - max(body_radius, 0.5)
    rail_front = y_panel_back - tf / 2  # buried in the front panel
    # The channel ends exactly where the rail's rear end sits when closed:
    # that end face is the rear travel stop.
    channel_end = rail_rear

    # Front panel overlays the cabinet frame, leaving a margin at the edges.
    margin = 0.6
    panel_half = min(W / 2 - margin, inner_x + max(0.0, side - margin))
    panel_z0 = z_bottom
    panel_z1 = min(H - margin, ceiling + max(0.0, top - margin))
    panel_radius = min(max(radius - margin, 0.8), 3.0)

    # Removable stop keys over the drawer side walls.
    key_x = body_half - (wt + LUG_INWARD) / 2
    key_rear = front_y + KEY_DEPTH
    key_bottom = z_rim + 0.5
    lug_top = ceiling - max(0.6, c + 0.3)
    lug_bottom = z_rim
    max_travel_geometric = (y_rear - LUG_LENGTH - 0.5) - key_rear
    auto_travel = round(depth * 0.70, 1)
    # Keep at least MIN_ENGAGED_FRACTION of the rail inside its channel.
    rail_inside = rail_rear - front_y
    travel_limit = min(max_travel_geometric, rail_inside * (1 - MIN_ENGAGED_FRACTION))
    requested = ds["max_travel"] or auto_travel
    travel = min(requested, travel_limit) if retained else depth
    lug_front = key_rear + travel

    # Handle (recessed pull) centred near the top of the panel.
    hw = min(ds["handle_width"], 2 * panel_half - 8)
    hh = min(ds["handle_height"], (panel_z1 - panel_z0) * 0.6)
    handle_top = panel_z1 - max(3.0, (panel_z1 - panel_z0) * 0.18)
    return {
        "drawer_system": ds,
        "clearance": c,
        "engagement": e,
        "rail_height": rh,
        "retained": retained,
        "cabinet": {
            "width": W, "depth": D, "height": H,
            "side": side, "back": back, "floor": floor, "top": top,
            "radius": radius, "ceiling": ceiling, "inner_x": inner_x,
            "front_y": front_y, "back_y": back_y, "headroom": headroom,
        },
        "drawer": {
            "half_width": body_half, "wall": wt, "floor": df,
            "radius": body_radius, "z_bottom": z_bottom, "z_rim": z_rim,
            "y_rear": y_rear, "y_panel_back": y_panel_back,
            "y_panel_front": y_panel_front, "depth": depth,
            "inner_width": 2 * (body_half - wt),
            "inner_depth": y_rear - y_panel_back - wt,
            "inner_height": z_rim - z_bottom - df,
        },
        "rail": {
            "z_center": z_rail, "rear": rail_rear, "front": rail_front,
            "channel_end": channel_end,
        },
        "panel": {
            "half_width": panel_half, "z0": panel_z0, "z1": panel_z1,
            "radius": panel_radius, "thickness": tf,
        },
        "stop": {
            "key_x": key_x, "key_rear": key_rear, "key_bottom": key_bottom,
            "lug_front": lug_front, "lug_top": lug_top, "lug_bottom": lug_bottom,
            "travel": travel, "travel_limit": travel_limit,
            "requested_travel": requested,
        },
        "handle": {
            "type": ds["handle"], "width": hw, "height": hh,
            "depth": ds["handle_depth"], "top": handle_top,
        },
    }


def drawer_part_names() -> list[tuple[str, str]]:
    """(part id, export name) in export order. Integrated geometry (front
    panel, finger pull, rails) belongs to the body and is not repeated."""
    return [
        ("drawer_cabinet", "Drawer_Cabinet"),
        ("drawer_01_body", "Drawer_01_Body"),
        ("drawer_01_stop", "Drawer_01_Stop"),
    ]


def active_drawer_parts(p: dict[str, Any]) -> list[tuple[str, str]]:
    ds = normalize_drawer_system(p.get("drawer_system"))
    return [
        item for item in drawer_part_names()
        if item[0] != "drawer_01_stop" or ds["front_stop"] == "removable"
    ]


def validate_drawer_system(p: dict[str, Any]) -> list[str]:
    """Actionable English messages (translated through msg:: keys)."""
    if not drawer_system_active(p):
        return []
    L = drawer_layout(p)
    cab, dr, st, hd, panel = L["cabinet"], L["drawer"], L["stop"], L["handle"], L["panel"]
    c, e, rh = L["clearance"], L["engagement"], L["rail_height"]
    errors: list[str] = []
    side_height = dr["z_rim"] - dr["z_bottom"]
    if dr["inner_width"] < 10:
        errors.append("Drawer: the cabinet is too narrow for a drawer; increase the width.")
    if dr["inner_depth"] < 20:
        errors.append("Drawer: the cabinet is too shallow for a drawer; increase the depth.")
    if dr["inner_height"] < 5:
        errors.append("Drawer: the cabinet is too low for a drawer; increase the height.")
    if rh < 2 * e + 1.0:
        errors.append("Drawer: the rail height must be at least twice the engagement plus 1 mm.")
    if side_height < rh + 2.0:
        errors.append("Drawer: the drawer sides are too low for the rails; reduce the rail height or increase the box height.")
    if c < 0.15:
        errors.append("Drawer: running clearance below 0.15 mm will bind on most FDM printers.")
    if e < 2 * c + 0.4:
        errors.append("Drawer: rail engagement is too small for the running clearance; the drawer could jump the rails.")
    if dr["wall"] < 1.0 or dr["floor"] < 0.8:
        errors.append("Drawer: use at least 1.0 mm drawer walls and a 0.8 mm drawer floor.")
    if hd["type"] == "recessed" and hd["depth"] > panel["thickness"] - MIN_FEATURE:
        errors.append("Drawer: the finger pull is deeper than the front panel allows; make the front thicker or the pull shallower.")
    if hd["type"] != "none" and (hd["width"] < 8 or hd["height"] < 4):
        errors.append("Drawer: the front panel is too small for the finger pull.")
    if L["retained"]:
        if st["travel"] < 10:
            errors.append("Drawer: the drawer is too short for the travel stop; increase the depth.")
        if st["key_x"] - KEY_FRONT_WIDTH / 2 - KEY_DOVETAIL < -cab["inner_x"] + 1 or st["key_x"] < KEY_FRONT_WIDTH:
            errors.append("Drawer: the cabinet is too narrow for the stop keys.")
    return errors


def mechanical_report(p: dict[str, Any]) -> dict[str, Any]:
    """Numbers the UI shows and tests check: clearances, engagement, travel."""
    L = drawer_layout(p)
    c, e = L["clearance"], L["engagement"]
    dr, st = L["drawer"], L["stop"]
    engaged_closed = L["rail"]["rear"] - L["cabinet"]["front_y"]
    engaged_open = engaged_closed - st["travel"]
    return {
        "running_clearance": c,
        "vertical_play": round(c * math.sqrt(2), 3),
        "lateral_play": round(c * math.sqrt(2), 3),
        "rail_engagement": e,
        "travel": round(st["travel"], 2),
        "engaged_closed": round(engaged_closed, 2),
        "engaged_at_full_travel": round(max(0.0, engaged_open), 2),
        "drawer_inner": [round(dr["inner_width"], 2), round(dr["inner_depth"], 2), round(dr["inner_height"], 2)],
        "travel_limited": bool(L["retained"] and L["drawer_system"]["max_travel"] > 0
                               and st["requested_travel"] > st["travel_limit"] + 1e-6),
        "travel_limit": round(st["travel_limit"], 2),
        "front_gap": FRONT_GAP,
        "rear_gap": REAR_GAP,
    }
