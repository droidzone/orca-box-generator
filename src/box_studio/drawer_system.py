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
* The front panel is part of the drawer and carries the handle: by default a
  pull tab (flat top, 45-degree underside, prints without support), or a
  recessed finger pull / top notch.
* Stacking: a stackable cabinet carries two dovetail rails on its top, running
  front to back, and matching dovetail grooves in its floor (open at the
  back, closed near the front). The next cabinet slides on from the front and
  is pushed back until its grooves' closed ends meet the rails' front ends, so
  fronts line up and any number of cabinets lock into one column. The
  cabinet prints on its back, so rails and grooves are vertical extrusions.
"""

from __future__ import annotations

import copy
import math
from typing import Any

MECHANISMS = ("side_rails",)
FRONT_STOPS = ("removable", "none")
HANDLES = ("pull", "recessed", "notch", "none")
MOUNTS = ("standalone",)

CLEARANCE_PROFILES = {"pla": 0.30, "petg": 0.40, "abs": 0.35, "custom": None}

DEFAULT_DRAWER_SYSTEM: dict[str, Any] = {
    "enabled": False,
    "mount": "standalone",
    "mechanism": "side_rails",
    "rows": 1,
    "columns": 1,
    "layout": [],  # rows top to bottom: {"height": weight, "columns": [weights]}
    "compartments_x": 1,
    "compartments_y": 1,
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
    "handle": "pull",
    "handle_width": 32.0,
    "handle_height": 12.0,
    "handle_depth": 3.0,  # recessed pull depth into the front panel
    "pull_projection": 8.0,  # how far the pull tab stands out from the front
    "stackable": True,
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
CHANNEL_FLARE = 0.5  # 45-degree entry flare at the channel mouths
PANEL_MARGIN = 0.6  # front panel edge to frame edge (and half the gap between fronts)
STACK_RAIL_BASE = 6.0  # dovetail rail width where it meets the cabinet top
STACK_RAIL_HEIGHT = 2.0  # rail height; flanks flare out at 45 degrees
STACK_SETBACK = 6.0  # rails and grooves stop this far behind the front face
PULL_MIN_TIP = 2.0  # thinnest vertical edge left at the tip of a pull tab
MAX_ROWS = 6
MAX_COLUMNS = 6
MAX_DRAWERS = 16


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
    stackable = source.get("stackable", DEFAULT_DRAWER_SYSTEM["stackable"])
    d["stackable"] = stackable is True or stackable == 1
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
        ("pull_projection", 3.0, 20.0),
    ):
        d[key] = round(_number(source.get(key, d[key]), DEFAULT_DRAWER_SYSTEM[key], lo, hi), 3)
    for key, hi in (("rows", MAX_ROWS), ("columns", MAX_COLUMNS),
                    ("compartments_x", 6), ("compartments_y", 6)):
        d[key] = int(_number(source.get(key, d[key]), 1, 1, hi))
    d["layout"] = normalize_layout(d, source)
    d["rows"] = len(d["layout"])
    d["columns"] = max(len(r["columns"]) for r in d["layout"])
    preset = CLEARANCE_PROFILES[d["clearance_profile"]]
    if preset is not None:
        d["running_clearance"] = preset
    return d


def _weights(values: Any, count: int) -> list[float]:
    out = []
    for v in (values if isinstance(values, list) else [])[:count]:
        out.append(round(_number(v, 1.0, 0.2, 10.0), 3))
    return out + [1.0] * (count - len(out))


def normalize_layout(d: dict[str, Any], source: dict[str, Any]) -> list[dict[str, Any]]:
    """Rows top to bottom; each row has a height weight and column width weights.

    An explicit ``layout`` (the arrangement editor) wins; otherwise a regular
    ``rows`` x ``columns`` grid is generated. At most MAX_DRAWERS drawers.
    """
    raw = source.get("layout")
    rows: list[dict[str, Any]] = []
    if isinstance(raw, list) and raw:
        for item in raw[:MAX_ROWS]:
            if not isinstance(item, dict):
                continue
            cols = item.get("columns")
            n = len(cols) if isinstance(cols, list) and cols else 1
            n = max(1, min(MAX_COLUMNS, n))
            rows.append({"height": round(_number(item.get("height"), 1.0, 0.2, 10.0), 3),
                         "columns": _weights(cols, n)})
    if not rows:
        rows = [{"height": 1.0, "columns": [1.0] * d["columns"]} for _ in range(d["rows"])]
    total = 0
    kept = []
    for row in rows:
        room = MAX_DRAWERS - total
        if room <= 0:
            break
        row["columns"] = row["columns"][:room]
        total += len(row["columns"])
        kept.append(row)
    return kept


def drawer_system_active(p: dict[str, Any]) -> bool:
    ds = p.get("drawer_system")
    return isinstance(ds, dict) and ds.get("enabled") is True


def drawer_geometry_params(p: dict[str, Any]) -> dict[str, Any]:
    """Params with an inactive drawer section removed (stable geometry keys).

    Old presets and designs with the drawer system switched off must keep the
    same geometry/preset keys they had before the feature existed.
    """
    if "drawer_system" in p and not drawer_system_active(p):
        return {k: v for k, v in p.items() if k != "drawer_system"}
    return p


def _drawer_in_bay(ds, cab, bay, c, e, rh, retained):
    """One drawer in one bay. X is local to the bay centre; Y and Z absolute."""
    inner_x, floor_z, ceiling = bay["half"], bay["floor"], bay["ceiling"]
    front_y, back_y = cab["front_y"], cab["back_y"]
    headroom = cab["headroom"]
    body_half = inner_x - c
    wt, df, tf = ds["wall_thickness"], ds["floor_thickness"], ds["front_thickness"]
    z_bottom = floor_z + FLOOR_GAP
    z_rim = ceiling - headroom
    y_panel_back = front_y - FRONT_GAP
    y_panel_front = y_panel_back - tf
    y_rear = back_y - REAR_GAP
    body_radius = max(0.0, min(ds["corner_radius"], body_half * 0.45, (y_rear - y_panel_back) * 0.45))
    depth = y_rear - y_panel_back

    z_rail = (z_bottom + z_rim) / 2
    rail_rear = y_rear - max(body_radius, 0.5)
    rail_front = y_panel_back - tf / 2  # buried in the front panel
    # The channel ends exactly where the rail's rear end sits when closed:
    # that end face is the rear travel stop.
    channel_end = rail_rear

    # Front panel overlays the frame around the bay, leaving a margin so
    # neighbouring fronts never touch.
    margin = PANEL_MARGIN
    left = inner_x + max(0.0, bay["frame_left"] - margin)
    right = inner_x + max(0.0, bay["frame_right"] - margin)
    panel_z0 = z_bottom
    panel_z1 = min(cab["height"] - margin, ceiling + max(0.0, bay["frame_top"] - margin))
    panel_radius = min(max(cab["radius"] - margin, 0.8), 3.0) if bay["outer_corner"] else 0.8

    key_x = body_half - (wt + LUG_INWARD) / 2
    key_rear = front_y + KEY_DEPTH
    key_bottom = z_rim + 0.5
    lug_top = ceiling - max(0.6, c + 0.3)
    max_travel_geometric = (y_rear - LUG_LENGTH - 0.5) - key_rear
    auto_travel = round(depth * 0.70, 1)
    # Keep at least MIN_ENGAGED_FRACTION of the rail inside its channel.
    rail_inside = rail_rear - front_y
    travel_limit = min(max_travel_geometric, rail_inside * (1 - MIN_ENGAGED_FRACTION))
    requested = ds["max_travel"] or auto_travel
    travel = min(requested, travel_limit) if retained else depth
    lug_front = key_rear + travel

    panel_half = min(left, right)
    hw = min(ds["handle_width"], 2 * panel_half - 8)
    hh = min(ds["handle_height"], (panel_z1 - panel_z0) * 0.6)
    handle_top = panel_z1 - max(3.0, (panel_z1 - panel_z0) * 0.18)
    nx, ny = ds["compartments_x"], ds["compartments_y"]
    inner_w = 2 * (body_half - wt)
    inner_d = y_rear - y_panel_back - wt
    dividers_x = [-inner_w / 2 + k * inner_w / nx for k in range(1, nx)]
    dividers_y = [y_panel_back + k * inner_d / ny for k in range(1, ny)]
    return {
        "drawer": {
            "half_width": body_half, "wall": wt, "floor": df,
            "radius": body_radius, "z_bottom": z_bottom, "z_rim": z_rim,
            "y_rear": y_rear, "y_panel_back": y_panel_back,
            "y_panel_front": y_panel_front, "depth": depth,
            "inner_width": inner_w, "inner_depth": inner_d,
            "inner_height": z_rim - z_bottom - df,
            "dividers_x": dividers_x, "dividers_y": dividers_y,
        },
        "rail": {
            "z_center": z_rail, "rear": rail_rear, "front": rail_front,
            "channel_end": channel_end,
        },
        "panel": {
            "left": left, "right": right, "half_width": panel_half,
            "z0": panel_z0, "z1": panel_z1, "radius": panel_radius, "thickness": tf,
        },
        "stop": {
            "key_x": key_x, "key_rear": key_rear, "key_bottom": key_bottom,
            "lug_front": lug_front, "lug_top": lug_top, "lug_bottom": z_rim,
            "travel": travel, "travel_limit": travel_limit,
            "requested_travel": requested,
        },
        "handle": {
            "type": ds["handle"], "width": hw, "height": hh,
            "depth": ds["handle_depth"], "top": handle_top,
            # Pull tab: never so far out that its tip gets thinner than PULL_MIN_TIP.
            "projection": max(0.0, min(ds["pull_projection"], hh - PULL_MIN_TIP)),
        },
    }


def drawer_layout(p: dict[str, Any]) -> dict[str, Any]:
    """All derived dimensions of the cabinet and of every drawer.

    ``p`` is a normalized box parameter dict with a drawer_system. The
    cabinet's outer size is the box size; rows are separated by shelves and
    columns by partitions thick enough for a rail channel on each side.
    Per-drawer dimensions use X local to the drawer's bay centre
    (``x_center``). The first drawer's sections are repeated at the top level.
    """
    ds = normalize_drawer_system(p.get("drawer_system"))
    W, D, H = p["width_x"], p["depth_y"], p["height_z"]
    c = ds["running_clearance"]
    e = ds["rail_engagement"]
    rh = ds["rail_height"]
    retained = ds["front_stop"] == "removable"
    flare = min(CHANNEL_FLARE, e / 2)

    side = max(p["wall_thickness"], e + flare + MIN_FEATURE)
    partition = 2 * (e + flare) + MIN_FEATURE
    back = p["wall_thickness"]
    stack_clearance = max(0.25, p["fit_clearance"])
    groove_depth = STACK_RAIL_HEIGHT + stack_clearance
    floor = p["floor_thickness"]
    if ds["stackable"]:
        floor = max(floor, groove_depth + MIN_FEATURE)
    top = max(p["wall_thickness"], KEY_LEDGE + 2.0 if retained else 0.0)
    shelf = top
    radius = min(p["corner_radius"], side + back, W / 4, D / 4)
    headroom = LUG_HEIGHT + max(0.6, c + 0.3) if retained else max(1.0, 2 * c)
    cab = {
        "width": W, "depth": D, "height": H,
        "side": side, "back": back, "floor": floor, "top": top,
        "shelf": shelf, "partition": partition, "flare": flare,
        "radius": radius, "front_y": -D / 2, "back_y": D / 2 - back,
        "headroom": headroom,
    }
    rows = ds["layout"]
    usable_h = H - floor - top - shelf * (len(rows) - 1)
    weight_h = sum(r["height"] for r in rows)
    drawers = []
    z_top = H - top
    for ri, row in enumerate(rows):
        height = usable_h * row["height"] / weight_h
        ceiling = z_top
        floor_z = ceiling - height
        z_top = floor_z - shelf
        cols = row["columns"]
        usable_w = W - 2 * side - partition * (len(cols) - 1)
        weight_w = sum(cols)
        x = -W / 2 + side
        for ci, wgt in enumerate(cols):
            width = usable_w * wgt / weight_w
            bay = {
                "row": ri, "column": ci,
                "x0": x, "x1": x + width, "half": width / 2,
                "floor": floor_z, "ceiling": ceiling,
                "frame_left": side if ci == 0 else partition / 2,
                "frame_right": side if ci == len(cols) - 1 else partition / 2,
                "frame_top": top if ri == 0 else shelf,
                "outer_corner": (ri == 0 or ri == len(rows) - 1) and (ci == 0 or ci == len(cols) - 1),
            }
            item = _drawer_in_bay(ds, cab, bay, c, e, rh, retained)
            item.update(index=len(drawers) + 1, x_center=x + width / 2, bay=bay)
            drawers.append(item)
            x += width + partition
    stack = None
    if ds["stackable"]:
        # Two rails at the quarter points (one in the middle on narrow cabinets).
        rails_x = [-W / 4, W / 4] if W >= 60 else [0.0]
        groove_front = -D / 2 + STACK_SETBACK
        stack = {
            "rails_x": rails_x, "base": STACK_RAIL_BASE, "height": STACK_RAIL_HEIGHT,
            "clearance": stack_clearance, "groove_depth": groove_depth,
            "groove_front": groove_front, "rail_front": groove_front + stack_clearance,
            "pitch": H,
        }
    first = drawers[0]
    # Single-drawer aliases (bay faces of the first drawer).
    cab["inner_x"] = first["bay"]["half"]
    cab["ceiling"] = first["bay"]["ceiling"]
    return {
        "drawer_system": ds,
        "clearance": c,
        "engagement": e,
        "rail_height": rh,
        "retained": retained,
        "cabinet": cab,
        "stack": stack,
        "drawers": drawers,
        **{k: first[k] for k in ("drawer", "rail", "panel", "stop", "handle")},
    }


def part_id(index: int, kind: str) -> str:
    return f"drawer_{index:02d}_{kind}"


def parse_part(part: str) -> tuple[int, str] | None:
    """'drawer_03_body' -> (3, 'body'); None for the cabinet or bad names."""
    pieces = part.split("_")
    if len(pieces) == 3 and pieces[0] == "drawer" and pieces[1].isdigit():
        return int(pieces[1]), pieces[2]
    return None


def active_drawer_parts(p: dict[str, Any]) -> list[tuple[str, str]]:
    """(part id, export name) in export order. Integrated geometry (front
    panel, finger pull, rails, compartments) belongs to the body and is not
    repeated as separate parts."""
    ds = normalize_drawer_system(p.get("drawer_system"))
    count = sum(len(r["columns"]) for r in ds["layout"])
    items = [("drawer_cabinet", "Drawer_Cabinet")]
    for n in range(1, count + 1):
        items.append((part_id(n, "body"), f"Drawer_{n:02d}_Body"))
        if ds["front_stop"] == "removable":
            items.append((part_id(n, "stop"), f"Drawer_{n:02d}_Stop"))
    return items


def _msg(text: str, index: int) -> str:
    return text.replace("{index}", str(index))


def validate_drawer_system(p: dict[str, Any]) -> list[str]:
    """Actionable English messages (translated through msg:: keys)."""
    if not drawer_system_active(p):
        return []
    L = drawer_layout(p)
    c, e, rh = L["clearance"], L["engagement"], L["rail_height"]
    ds = L["drawer_system"]
    errors: list[str] = []
    if rh < 2 * e + 1.0:
        errors.append(_msg("Drawer {index}: the rail height must be at least twice the engagement plus 1 mm.", 1))
    if c < 0.15:
        errors.append(_msg("Drawer {index}: running clearance below 0.15 mm will bind on most FDM printers.", 1))
    if e < 2 * c + 0.4:
        errors.append(_msg("Drawer {index}: rail engagement is too small for the running clearance; the drawer could jump the rails.", 1))
    if ds["wall_thickness"] < 1.0 or ds["floor_thickness"] < 0.8:
        errors.append(_msg("Drawer {index}: use at least 1.0 mm drawer walls and a 0.8 mm drawer floor.", 1))
    if ds["handle"] == "recessed" and ds["handle_depth"] > ds["front_thickness"] - MIN_FEATURE:
        errors.append(_msg("Drawer {index}: the finger pull is deeper than the front panel allows; make the front thicker or the pull shallower.", 1))
    for item in L["drawers"]:
        n = item["index"]
        dr, st, hd = item["drawer"], item["stop"], item["handle"]
        side_height = dr["z_rim"] - dr["z_bottom"]
        if dr["inner_width"] < 10:
            errors.append(_msg("Drawer {index}: the cabinet is too narrow for a drawer; increase the width.", n))
        if dr["inner_depth"] < 20:
            errors.append(_msg("Drawer {index}: the cabinet is too shallow for a drawer; increase the depth.", n))
        if dr["inner_height"] < 5:
            errors.append(_msg("Drawer {index}: the cabinet is too low for a drawer; increase the height.", n))
        if side_height < rh + 2.0:
            errors.append(_msg("Drawer {index}: the drawer sides are too low for the rails; reduce the rail height or increase the box height.", n))
        if hd["type"] != "none" and (hd["width"] < 8 or hd["height"] < 4):
            errors.append(_msg("Drawer {index}: the front panel is too small for the finger pull.", n))
        compartment = min(dr["inner_width"] / ds["compartments_x"], dr["inner_depth"] / ds["compartments_y"])
        if compartment < 8:
            errors.append(_msg("Drawer {index}: the compartments are too small; use fewer dividers.", n))
        if L["retained"]:
            if st["travel"] < 10:
                errors.append(_msg("Drawer {index}: the drawer is too short for the travel stop; increase the depth.", n))
            if st["key_x"] < KEY_FRONT_WIDTH + KEY_DOVETAIL:
                errors.append(_msg("Drawer {index}: the cabinet is too narrow for the stop keys.", n))
    return errors


def mechanical_report(p: dict[str, Any], index: int = 1) -> dict[str, Any]:
    """Numbers the UI shows and tests check: clearances, engagement, travel."""
    L = drawer_layout(p)
    c, e = L["clearance"], L["engagement"]
    item = L["drawers"][max(0, min(index, len(L["drawers"])) - 1)]
    dr, st = item["drawer"], item["stop"]
    engaged_closed = item["rail"]["rear"] - L["cabinet"]["front_y"]
    engaged_open = engaged_closed - st["travel"]
    return {
        "drawers": len(L["drawers"]),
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
        "stack_pitch": L["stack"]["pitch"] if L["stack"] else None,
    }


# --------------------------------------------------------------------------- gallery

# Ready-made drawer cabinets for the Model Gallery: (id, English name, outer
# size X/Y/Z in mm, drawer rows top to bottom, extra drawer settings).
DRAWER_GALLERY: tuple[tuple[str, str, tuple[float, float, float], list[dict[str, Any]], dict[str, Any]], ...] = (
    ("drawers_single", "Single drawer", (90, 80, 45), [{"height": 1, "columns": [1]}], {}),
    ("drawers_two_stacked", "Two stacked drawers", (100, 90, 70),
     [{"height": 1, "columns": [1]}, {"height": 1, "columns": [1]}], {}),
    ("drawers_tower", "Three-drawer tower", (100, 100, 100),
     [{"height": 1, "columns": [1]}] * 3, {}),
    ("drawers_side_by_side", "Two side by side", (150, 90, 50), [{"height": 1, "columns": [1, 1]}], {}),
    ("drawers_grid", "2 × 2 cabinet", (130, 90, 80),
     [{"height": 1, "columns": [1, 1]}, {"height": 1, "columns": [1, 1]}], {"compartments_x": 2}),
    ("drawers_wide_base", "Two small over one wide", (130, 90, 80),
     [{"height": 1, "columns": [1, 1]}, {"height": 1.4, "columns": [1]}], {}),
    ("drawers_parts", "3 × 3 parts organiser", (160, 100, 105),
     [{"height": 1, "columns": [1, 1, 1]}] * 3,
     {"handle_width": 22, "handle_height": 9, "pull_projection": 6, "compartments_y": 2}),
)


def drawer_gallery(normalize: Any) -> list[dict[str, Any]]:
    """Gallery entries with full parameters; ``normalize`` is schema.normalize_params."""
    items = []
    for key, name, (w, d, h), rows, extra in DRAWER_GALLERY:
        raw = {
            "name": name,
            "style": "open_bin",
            "width_x": w,
            "depth_y": d,
            "height_z": h,
            "corner_radius": 3,
            "wall_thickness": 2.0,
            "floor_thickness": 1.6,
            "export_target": "base_and_lid",
            "drawer_system": {"enabled": True, "layout": [dict(r) for r in rows], **extra},
        }
        items.append({"id": key, "name_en": name, "params": normalize(raw)})
    return items
