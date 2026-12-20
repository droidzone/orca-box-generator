"""Internal Organization: data model, layout and validation of suspended trays.

Pure Python (no NumPy) so the parameter schema can use it. A tray hangs inside the
outer enclosure: a continuous perimeter flange at its rim rests on supports welded
to the enclosure's inner walls, so the tray is held above the floor and lifts out
vertically. Geometry is built from :func:`tray_layout`, which both the meshes and
the validation read, so the preview, the export and the checks cannot disagree.

All positions are millimetres in the enclosure's assembled frame: X across the
width, Y across the depth, Z up from the bed; tray dividers are relative to the
tray centre.
"""

from __future__ import annotations

import copy
import math
from typing import Any

from .stationery import holder_errors, holder_layout, insert_parts, normalize_holders

MAX_TRAYS = 4
MAX_TRAY_DIVIDERS = 16
SUPPORT_TYPES = ("ledges", "rails", "snap")
SUPPORT_WALLS = ("all", "left_right", "front_back")
WALLS = ("left", "right", "front", "back")
UNSUPPORTED_STYLES = ("screw_corner", "clamshell_pip")
# Minimum vertical flange-on-ledge engagement and printable feature sizes (mm).
MIN_ENGAGEMENT = 1.0
MIN_SUPPORT_THICKNESS = 1.2
MIN_SUPPORT_WIDTH = 1.0
MIN_TRAY_WALL = 1.2
MIN_TRAY_FLOOR = 1.0
MIN_FLANGE_THICKNESS = 1.2
MIN_DIVIDER_THICKNESS = 0.8
MIN_SLOT_WALL = 1.6
CORNER_MARGIN = 0.6
STOP_LENGTH = 4.0
SNAP_GAP = 0.15

TRAY_DEFAULTS: dict[str, Any] = {
    "support": "ledges",
    "support_walls": "all",
    "elevation": None,  # gap from the enclosure floor to the tray underside; None = auto
    "width": None,  # flange outer size along X; None = fill the enclosure
    "length": None,  # flange outer size along Y; None = fill the enclosure
    "depth": 20.0,
    "wall": 1.6,
    "floor": 1.2,
    "corner_radius": 3.0,
    "flange_width": 4.0,
    "flange_thickness": 2.0,
    "clearance": None,  # tray-to-enclosure insertion clearance; None = from fit clearance
    "removal_clearance": 0.5,
    "ledge_width": None,  # None = chosen to engage the flange
    "ledge_thickness": 2.0,
    "ledge_height": None,  # ledge top above the enclosure floor; None = under the flange
    "ledge_chamfer": True,  # 45 degree underside: printable without supports
    "rail_travel": 30.0,
    "end_stops": True,
    "snap_tabs": 2,
    "snap_tab_length": 10.0,
    "snap_retention": 0.4,
    "dividers": [],
    "holders": [],  # pen & stationery holder groups (see stationery.py)
}
DIVIDER_DEFAULTS: dict[str, Any] = {
    "axis": "x",  # x: a wall across X at `position`, running along Y
    "position": 0.0,
    "height": None,  # None = flush with the tray rim
    "thickness": 1.6,
    "start": None,  # partial dividers: along-span limits; None = to the wall
    "end": None,
    "removable": False,
    "finger_notch": False,
}


def _num(value, default, lo, hi):
    try:
        out = float(value) if not isinstance(value, bool) else float(default)
    except (TypeError, ValueError):
        out = float(default)
    if not math.isfinite(out):
        out = float(default)
    return round(min(hi, max(lo, out)), 3)


def _opt(value, default, lo, hi):
    if value is None or value == "" or value == "auto":
        return None
    return _num(value, default, lo, hi)


def _flag(value, default):
    if value is None:
        return default
    return value is True or value == 1


def normalize_divider(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    out = copy.deepcopy(DIVIDER_DEFAULTS)
    out["axis"] = "y" if src.get("axis") == "y" else "x"
    out["position"] = _num(src.get("position"), 0, -170, 170)
    out["height"] = _opt(src.get("height"), 10, 1, 200)
    out["thickness"] = _num(src.get("thickness"), 1.6, 0.4, 6)
    out["start"] = _opt(src.get("start"), 0, -170, 170)
    out["end"] = _opt(src.get("end"), 0, -170, 170)
    if out["start"] is not None and out["end"] is not None and out["start"] > out["end"]:
        out["start"], out["end"] = out["end"], out["start"]
    out["removable"] = _flag(src.get("removable"), False)
    out["finger_notch"] = _flag(src.get("finger_notch"), False)
    return out


def normalize_tray(raw: Any) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    t = copy.deepcopy(TRAY_DEFAULTS)
    t["support"] = src.get("support") if src.get("support") in SUPPORT_TYPES else "ledges"
    t["support_walls"] = (
        src.get("support_walls") if src.get("support_walls") in SUPPORT_WALLS else "all"
    )
    t["elevation"] = _opt(src.get("elevation"), 0, -50, 250)
    t["width"] = _opt(src.get("width"), 50, 5, 350)
    t["length"] = _opt(src.get("length"), 50, 5, 350)
    for key, lo, hi in (
        ("depth", 3, 240),
        ("wall", 0.4, 10),
        ("floor", 0.4, 10),
        ("corner_radius", 0, 40),
        ("flange_width", 0.5, 20),
        ("flange_thickness", 0.4, 10),
        ("removal_clearance", 0, 5),
        ("ledge_thickness", 0.4, 10),
        ("rail_travel", 0, 300),
        ("snap_tab_length", 3, 80),
        ("snap_retention", 0, 3),
    ):
        t[key] = _num(src.get(key), TRAY_DEFAULTS[key], lo, hi)
    t["clearance"] = _opt(src.get("clearance"), 0.6, 0, 10)
    t["ledge_width"] = _opt(src.get("ledge_width"), 3, 0.2, 30)
    t["ledge_height"] = _opt(src.get("ledge_height"), 10, -50, 250)
    t["ledge_chamfer"] = _flag(src.get("ledge_chamfer"), True)
    t["end_stops"] = _flag(src.get("end_stops"), True)
    t["snap_tabs"] = int(_num(src.get("snap_tabs"), 2, 1, 6))
    dividers = src.get("dividers") if isinstance(src.get("dividers"), list) else []
    t["dividers"] = [normalize_divider(d) for d in dividers[:MAX_TRAY_DIVIDERS]]
    t["holders"] = normalize_holders(src.get("holders"))
    return t


def normalize_internal_organization(raw: Any) -> dict[str, Any] | None:
    """Return the normalized section, or None when a design has none (old presets)."""
    if not isinstance(raw, dict):
        return None
    trays = raw.get("trays") if isinstance(raw.get("trays"), list) else []
    return {
        "enabled": _flag(raw.get("enabled"), False),
        "trays": [normalize_tray(t) for t in trays[:MAX_TRAYS]],
        "floor_holders": normalize_holders(raw.get("floor_holders")),
    }


def active_trays(p: dict[str, Any]) -> list[dict[str, Any]]:
    org = p.get("internal_organization")
    if not isinstance(org, dict) or not org.get("enabled"):
        return []
    return list(org.get("trays") or [])


def floor_holders(p: dict[str, Any]) -> list[dict[str, Any]]:
    org = p.get("internal_organization")
    if not isinstance(org, dict) or not org.get("enabled"):
        return []
    return list(org.get("floor_holders") or [])


def organization_active(p: dict[str, Any]) -> bool:
    return bool(active_trays(p) or floor_holders(p))


ORGANIZATION_PART_PREFIXES = ("tray_", "box_insert_")


def is_organization_part(part: str) -> bool:
    return str(part).startswith(ORGANIZATION_PART_PREFIXES)


def geometry_params(p: dict[str, Any]) -> dict[str, Any]:
    """Parameters that shape a mesh: an inactive tray section changes nothing."""
    if "internal_organization" in p and not organization_active(p):
        return {k: v for k, v in p.items() if k != "internal_organization"}
    return p


# --------------------------------------------------------------------------- layout


def enclosure_cavity(p: dict[str, Any]) -> dict[str, float]:
    """Straight inner walls of the enclosure base, as every style builds them."""
    w, d, h, t, r = (p[k] for k in ("width_x", "depth_y", "height_z", "wall_thickness", "corner_radius"))
    floor = p["floor_thickness"] + (p["stack_foot_height"] if p["style"] == "stackable_bin" else 0.0)
    style = p["style"]
    intrusion = {
        "lip_snap": p["lip_depth"],
        "snap_latch": p["lid_wall_height"],
        "sliding_lid": 4.0,
        "open_bin": 0.0,
        "stackable_bin": p["stack_foot_height"],
        "rugged_box": 1.0,
    }.get(style, p["lip_depth"])
    return {
        "ax": w / 2 - t,
        "ay": d / 2 - t,
        "radius": max(0.15, r - t),
        "floor": floor,
        "top": h - intrusion - 0.5,  # highest point a tray may reach below the lid
        "height": h,
    }


def _walls(tray: dict[str, Any]) -> tuple[str, ...]:
    walls = tray["support_walls"]
    if tray["support"] == "rails" and walls == "all":
        walls = "left_right"
    return {"all": WALLS, "left_right": ("left", "right"), "front_back": ("front", "back")}[walls]


def _wall_axis(wall: str) -> str:
    return "x" if wall in ("left", "right") else "y"


def tray_layouts(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Resolved dimensions of every active tray, top tray first for auto heights."""
    trays = active_trays(p)
    cav = enclosure_cavity(p)
    fit = p["fit_clearance"]
    layouts: list[dict[str, Any]] = []
    auto_top = cav["top"]
    for index, tray in enumerate(trays):
        lay = _tray_layout(p, cav, fit, index, tray, layouts, auto_top)
        layouts.append(lay)
        auto_top = lay["z_bottom"] - 1.0
    return layouts


def _tray_layout(p, cav, fit, index, tray, previous, auto_top):
    walls = _walls(tray)
    base_cl = tray["clearance"] if tray["clearance"] is not None else round(2 * fit + 0.2, 3)
    # A lower tray must pass the supports of every tray above it when lifted out.
    pass_x = pass_y = base_cl
    for upper in previous:
        for wall in upper["walls"]:
            needed = upper["ledge_width"] + 0.3
            if _wall_axis(wall) == "x":
                pass_x = max(pass_x, needed)
            else:
                pass_y = max(pass_y, needed)
    slide = None
    if tray["support"] == "rails":
        slide = "y" if walls == ("left", "right") else "x"
    travel = tray["rail_travel"] if slide else 0.0
    fx = tray["width"] / 2 if tray["width"] is not None else cav["ax"] - pass_x - (travel / 2 if slide == "x" else 0)
    fy = tray["length"] / 2 if tray["length"] is not None else cav["ay"] - pass_y - (travel / 2 if slide == "y" else 0)
    fw = tray["flange_width"]
    gap_x, gap_y = cav["ax"] - fx, cav["ay"] - fy
    gaps = {w: (gap_x if _wall_axis(w) == "x" else gap_y) for w in WALLS}
    support_gap = max([gaps[w] for w in walls] or [base_cl])
    if tray["ledge_width"] is not None:
        lw = tray["ledge_width"]
    else:
        lw = round(support_gap + min(fw - tray["removal_clearance"], max(1.5, 0.6 * fw)), 3)
    # Rims: the flange radius follows the enclosure corner so it cannot touch it.
    rf = max(tray["corner_radius"] + fw, cav["radius"] - min(gap_x, gap_y), fw + 0.3)
    rf = min(rf, max(0.3, min(fx, fy) - 0.01))
    rb = max(0.3, rf - fw)
    bx, by = fx - fw, fy - fw
    depth = tray["depth"]
    if tray["elevation"] is not None:
        z_bottom = cav["floor"] + tray["elevation"]
    else:
        z_bottom = auto_top - depth
    rim = z_bottom + depth
    ft = tray["flange_thickness"]
    flange_bottom = rim - ft
    ledge_top = cav["floor"] + tray["ledge_height"] if tray["ledge_height"] is not None else flange_bottom
    lt = tray["ledge_thickness"]
    ledge_bottom = ledge_top - lt - (lw if tray["ledge_chamfer"] else 0.0)
    # Flange underside: flat where it rests, then a 45 degree gusset to the tray wall
    # that stays clear of the ledges' inner edges by the removal clearance.
    rc = tray["removal_clearance"]
    gx = min(fx, cav["ax"] - lw - rc) if any(_wall_axis(w) == "x" for w in walls) else fx
    gy = min(fy, cav["ay"] - lw - rc) if any(_wall_axis(w) == "y" for w in walls) else fy
    gusset = max(0.0, min(gx - bx, gy - by))
    if gusset < 0.4:
        gusset = 0.0
    straight = {
        w: (cav["ay"] if _wall_axis(w) == "x" else cav["ax"]) - cav["radius"] - CORNER_MARGIN for w in WALLS
    }
    prisms = []
    stops = []
    if tray["support"] in ("ledges", "rails"):
        for wall in walls:
            e = straight[wall]
            if tray["support"] == "rails" and tray["end_stops"]:
                half_len = (fy if slide == "y" else fx)
                reach = half_len + travel / 2
                if reach + 0.3 + STOP_LENGTH <= e and reach - 0.7 > 2:
                    stops.append((wall, reach + 0.3, reach + 0.3 + STOP_LENGTH))
                    stops.append((wall, -reach - 0.3 - STOP_LENGTH, -reach - 0.3))
                    e = reach - 0.7
            prisms.append({"wall": wall, "kind": "ledge", "s0": -e, "s1": e, "profile": _ledge_profile(lw, lt, ledge_top, tray["ledge_chamfer"])})
        for wall, s0, s1 in stops:
            prisms.append({"wall": wall, "kind": "stop", "s0": s0, "s1": s1, "profile": _ledge_profile(lw, lt + ft, ledge_top + ft, tray["ledge_chamfer"])})
    tabs = []
    if tray["support"] == "snap":
        n, length = tray["snap_tabs"], tray["snap_tab_length"]
        for wall in walls:
            e = straight[wall]
            pitch = 2 * e / n
            for k in range(n):
                centre = -e + pitch * (k + 0.5)
                s0, s1 = centre - length / 2, centre + length / 2
                tabs.append((wall, s0, s1))
                prisms.append({"wall": wall, "kind": "tab", "s0": s0, "s1": s1, "profile": _ledge_profile(lw, lt, ledge_top, tray["ledge_chamfer"])})
                depth_bump = gaps[wall] + tray["snap_retention"]
                zb = ledge_top + ft + SNAP_GAP
                prisms.append({"wall": wall, "kind": "bump", "s0": s0, "s1": s1, "profile": _bump_profile(depth_bump, zb)})
    return {
        "index": index,
        "name": f"Tray_{index + 1:02d}",
        "part": f"tray_{index + 1}",
        "tray": tray,
        "walls": walls,
        "support": tray["support"],
        "slide_axis": slide,
        "travel": travel,
        "clearance": base_cl,
        "gaps": gaps,
        "fx": fx,
        "fy": fy,
        "bx": bx,
        "by": by,
        "ix": bx - tray["wall"],
        "iy": by - tray["wall"],
        "flange_radius": rf,
        "body_radius": rb,
        "inner_radius": max(0.3, rb - tray["wall"]),
        "z_bottom": z_bottom,
        "z_floor": z_bottom + tray["floor"],
        "rim": rim,
        "flange_bottom": flange_bottom,
        "gusset": gusset,
        "ledge_width": lw,
        "ledge_thickness": lt,
        "ledge_top": ledge_top,
        "ledge_bottom": ledge_bottom,
        "straight": straight,
        "prisms": prisms,
        "tabs": tabs,
        "cavity": cav,
        "dividers": divider_layouts(tray, bx - tray["wall"], by - tray["wall"], z_bottom + tray["floor"], rim),
    }


def _ledge_profile(width, thickness, top, chamfer):
    bottom = top - thickness
    return (
        (0.0, top),
        (width, top),
        (width, bottom),
        (0.0, bottom - (width if chamfer else 0.0)),
    )


def _bump_profile(depth, bottom):
    # Flat retaining underside; gentle 2:1 lead-in on top for insertion.
    return ((0.0, bottom + 0.3 + 2 * depth), (depth, bottom + 0.3), (depth, bottom), (0.0, bottom))


def divider_layouts(tray, ix, iy, z_floor, rim):
    out = []
    counts = {"x": 0, "y": 0}
    for i, d in enumerate(tray["dividers"]):
        axis = d["axis"]
        counts[axis] += 1
        span = iy if axis == "x" else ix
        lo = -span if d["start"] is None or d["removable"] else max(-span, d["start"])
        hi = span if d["end"] is None or d["removable"] else min(span, d["end"])
        height = d["height"] if d["height"] is not None else rim - z_floor
        out.append(
            {
                "index": i,
                "axis": axis,
                "number": counts[axis],
                "position": d["position"],
                "thickness": d["thickness"],
                "lo": lo,
                "hi": hi,
                "free_lo": lo > -span + 1e-6,
                "free_hi": hi < span - 1e-6,
                "top": z_floor + height,
                "height": height,
                "removable": d["removable"],
                "finger_notch": d["finger_notch"],
                "span": span,
            }
        )
    return out


def removable_divider_parts(lay: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    parts = []
    for div in lay["dividers"]:
        if div["removable"]:
            suffix = f"divider_{div['axis']}_{div['number']}"
            name = f"{lay['name']}_Divider_{div['axis'].upper()}_{div['number']:02d}"
            parts.append((lay["part"] + "_" + suffix, name, div))
    return parts


def tray_part_names(p: dict[str, Any]) -> list[tuple[str, str]]:
    """(part id, component name) for every exported organization component, in order."""
    names = []
    for parent, groups in holder_layouts(p):
        if parent["kind"] == "tray":
            lay = parent["tray_layout"]
            names.append((lay["part"], lay["name"]))
            names.extend((part, name) for part, name, _ in removable_divider_parts(lay))
        names.extend((part, name) for part, name, _ in insert_parts(parent, groups))
    return names


def holder_parents(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Every place holder groups can live: each tray (top first), then the box floor."""
    cav = enclosure_cavity(p)
    layouts = tray_layouts(p)
    parents = []
    for lay in sorted(layouts, key=lambda item: item["index"]):
        above = [o["z_bottom"] for o in layouts if o is not lay and o["rim"] > lay["rim"]]
        parents.append({
            "kind": "tray",
            "index": lay["index"],
            "hx": lay["ix"],
            "hy": lay["iy"],
            "radius": lay["inner_radius"],
            "floor": lay["z_floor"],
            "ceiling": lay["rim"],
            "lid": min(above + [cav["top"]]),
            "cx": 0.0,
            "cy": 0.0,
            "tray_layout": lay,
            "groups": lay["tray"]["holders"],
        })
    lowest = min([min(o["z_bottom"], o["ledge_bottom"]) - 0.5 for o in layouts] + [cav["top"]])
    parents.append({
        "kind": "box",
        "index": -1,
        "hx": cav["ax"],
        "hy": cav["ay"],
        "radius": cav["radius"],
        "floor": cav["floor"],
        "ceiling": lowest,
        "lid": min([o["z_bottom"] for o in layouts] + [cav["top"]]),
        "cx": 0.0,
        "cy": 0.0,
        "tray_layout": None,
        "groups": floor_holders(p),
    })
    return parents


def holder_layouts(p: dict[str, Any]) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """(parent, resolved groups) pairs; groups are numbered across the whole design."""
    if not organization_active(p):
        return []
    out = []
    number = 0
    for parent in holder_parents(p):
        groups = []
        for g in parent["groups"]:
            number += 1
            groups.append(holder_layout(g, parent, number))
        if parent["kind"] == "tray" or groups:
            out.append((parent, groups))
    return out


def slot_clearance(p: dict[str, Any]) -> float:
    return max(0.15, p["fit_clearance"])


# ----------------------------------------------------------------------- validation


def validate_internal_organization(p: dict[str, Any]) -> list[str]:
    if not organization_active(p):
        return []
    trays = active_trays(p)
    errors: list[str] = []
    if trays and p["style"] in UNSUPPORTED_STYLES:
        return ["Internal trays need plain inner walls: choose another box style or turn off Internal Organization."]
    if trays and (p["dividers_x"] or p["dividers_y"]):
        errors.append("Remove the box dividers to fit an internal tray, or add the dividers to the tray instead.")
    layouts = tray_layouts(p)
    cav = enclosure_cavity(p)
    for lay in layouts:
        n = lay["index"] + 1
        tray = lay["tray"]
        if lay["fx"] > cav["ax"] + 1e-6 or lay["fy"] > cav["ay"] + 1e-6 or lay["bx"] <= tray["wall"] + 1 or lay["by"] <= tray["wall"] + 1:
            errors.append(f"Tray {n} is larger than the inside of the box.")
            continue
        if min(lay["gaps"].values()) < 0.2 - 1e-6:
            errors.append(f"Tray {n}: leave at least 0.2 mm between the tray and the box walls.")
        if tray["wall"] < MIN_TRAY_WALL or tray["floor"] < MIN_TRAY_FLOOR:
            errors.append(f"Tray {n}: use walls of at least 1.2 mm and a floor of at least 1.0 mm.")
        if tray["flange_thickness"] < MIN_FLANGE_THICKNESS or tray["flange_thickness"] > tray["depth"] - tray["floor"]:
            errors.append(f"Tray {n}: the flange must be at least 1.2 mm thick and thinner than the tray.")
        if lay["ledge_thickness"] < MIN_SUPPORT_THICKNESS or lay["ledge_width"] < MIN_SUPPORT_WIDTH:
            errors.append(f"Tray {n}: the supports must be at least 1.2 mm thick and 1.0 mm wide.")
        for wall in lay["walls"]:
            if lay["ledge_width"] - lay["gaps"][wall] < MIN_ENGAGEMENT - 1e-6:
                errors.append(f"Tray {n}: the flange does not rest on the ledges; widen the flange or the ledges.")
                break
        for wall in lay["walls"]:
            if lay["gaps"][wall] + tray["flange_width"] - lay["ledge_width"] < tray["removal_clearance"] - 1e-6 or tray["removal_clearance"] < 0.2:
                errors.append(f"Tray {n}: the ledges touch the tray walls; narrow the ledges or widen the flange.")
                break
        if abs(lay["ledge_top"] - lay["flange_bottom"]) > 0.05:
            errors.append(
                f"Tray {n}: the ledges are at {lay['ledge_top'] - cav['floor']:.1f} mm but the flange rests at {lay['flange_bottom'] - cav['floor']:.1f} mm."
            )
        if lay["z_bottom"] < cav["floor"] + 0.5 - 1e-6:
            errors.append(f"Tray {n}: it does not fit above the floor; reduce its depth or raise it.")
        elif lay["ledge_bottom"] < cav["floor"] + 1.0:
            errors.append(f"Tray {n}: the ledges reach the floor of the box; raise the tray.")
        if lay["rim"] > cav["top"] + 1e-6:
            errors.append(f"Tray {n} interferes with the lid; lower it or reduce its depth.")
        if min(lay["straight"][w] for w in lay["walls"]) < 3:
            errors.append(f"Tray {n}: the rounded corners leave no straight wall for the supports.")
        if tray["support"] == "snap":
            if not 0.2 <= tray["snap_retention"] <= 1.0:
                errors.append(f"Tray {n}: snap retention must be 0.2–1.0 mm.")
            if any(
                b[1] - a[2] < 2.0
                for a, b in zip(lay["tabs"], lay["tabs"][1:])
                if a[0] == b[0]
            ) or any(s0 < -lay["straight"][w] - 1e-6 for w, s0, _ in lay["tabs"]):
                errors.append(f"Tray {n}: the snap tabs do not fit on the walls; use fewer or shorter tabs.")
        if tray["support"] == "rails":
            axis = lay["slide_axis"]
            half = lay["fy"] if axis == "y" else lay["fx"]
            room = cav["ay"] if axis == "y" else cav["ax"]
            if half + lay["travel"] / 2 > room - lay["clearance"] + 1e-6 or half < 5:
                errors.append(f"Tray {n}: the sliding travel does not fit; shorten the tray or the travel.")
        if _support_blocked(p, lay):
            errors.append(f"Tray {n}: a support does not sit on a flat inner wall; move the tray or choose other support walls.")
        for i, s in enumerate(p["standoffs"]):
            if cav["floor"] + s["height"] > lay["z_bottom"] - 0.5:
                errors.append(f"Standoff {i + 1} reaches tray {n}: lower the standoff or raise the tray.")
        errors.extend(_divider_errors(n, lay))
    for i, a in enumerate(layouts):
        for b in layouts[i + 1:]:
            lo_a, hi_a = min(a["z_bottom"], a["ledge_bottom"]), a["rim"]
            lo_b, hi_b = min(b["z_bottom"], b["ledge_bottom"]), b["rim"]
            if lo_a < hi_b + 0.5 and lo_b < hi_a + 0.5:
                errors.append(f"Trays {a['index'] + 1} and {b['index'] + 1} collide; separate their heights.")
                continue
            upper, lower = (a, b) if a["rim"] > b["rim"] else (b, a)
            for wall in upper["walls"]:
                if lower["gaps"][wall] < upper["ledge_width"] + 0.2 - 1e-6:
                    errors.append(
                        f"Tray {lower['index'] + 1} cannot be lifted past the supports of tray {upper['index'] + 1}; make it narrower."
                    )
                    break
    errors.extend(_holder_errors(p))
    return errors


def _holder_errors(p):
    errors = []
    fit = slot_clearance(p)
    for parent, groups in holder_layouts(p):
        obstacles = []
        if parent["kind"] == "tray":
            lay = parent["tray_layout"]
            for div in lay["dividers"]:
                pad = fit if div["removable"] else 0.0
                half = div["thickness"] / 2 + pad
                pos = div["position"]
                rect = (pos - half, pos + half, div["lo"], div["hi"]) if div["axis"] == "x" else (div["lo"], div["hi"], pos - half, pos + half)
                k, t = div["index"] + 1, lay["index"] + 1
                obstacles.append(
                    (lambda n, k=k, t=t: f"Holder group {n} crosses divider {k} of tray {t}; move the group or the divider.", rect)
                )
        else:
            for s in p["standoffs"]:
                r = s["outer_diameter"] / 2
                obstacles.append((lambda n: f"Holder group {n} reaches a standoff; move it.", (s["x"] - r, s["x"] + r, s["y"] - r, s["y"] + r)))
            t = p["wall_thickness"] / 2
            for v in p["dividers_x"]:
                obstacles.append((lambda n: f"Holder group {n} crosses a box divider; move it.", (v - t, v + t, -parent["hy"], parent["hy"])))
            for v in p["dividers_y"]:
                obstacles.append((lambda n: f"Holder group {n} crosses a box divider; move it.", (-parent["hx"], parent["hx"], v - t, v + t)))
        errors.extend(holder_errors(groups, fit, obstacles))
    return errors


def _support_blocked(p, lay):
    """Openings that would cut through a support footprint on its wall."""
    h = p["height_z"]
    z0, z1 = lay["ledge_bottom"] - 1, max(pr["profile"][0][1] for pr in lay["prisms"]) + 1 if lay["prisms"] else lay["ledge_top"]
    openings = []
    for c in p["cutouts"]:
        openings.append((c["face"], c["u"] - c["width"] / 2, c["u"] + c["width"] / 2, c["z"] - c["height"] / 2, c["z"] + c["height"] / 2))
    if p["style"] == "open_bin" and p["handles_enabled"]:
        faces = ("left", "right") if p["handle_faces"] == "left_right" else ("front", "back")
        top = h - p["handle_top_margin"]
        for face in faces:
            openings.append((face, -p["handle_width"] / 2, p["handle_width"] / 2, top - p["handle_height"], top))
    if p["style"] == "stackable_bin":
        openings.append(("front", -p["front_access_width"] / 2, p["front_access_width"] / 2, h - p["front_access_drop"] - 1, h + 1))
    if p["style"] == "snap_latch":
        pass
    for face, u0, u1, oz0, oz1 in openings:
        for pr in lay["prisms"]:
            if pr["wall"] != face:
                continue
            if oz1 > z0 and oz0 < z1 and u1 > pr["s0"] - 1 and u0 < pr["s1"] + 1:
                return True
    return False


def _divider_errors(n, lay):
    errors = []
    tray = lay["tray"]
    divs = lay["dividers"]
    for d in divs:
        k = d["index"] + 1
        limit = lay["ix"] if d["axis"] == "x" else lay["iy"]
        if abs(d["position"]) + d["thickness"] / 2 > limit - 1 or d["hi"] - d["lo"] < 3:
            errors.append(f"Tray {n}: divider {k} is outside the tray.")
        if d["height"] > lay["rim"] - lay["z_floor"] + 1e-6 or d["height"] < 2:
            errors.append(f"Tray {n}: divider {k} is taller than the tray or too low.")
        if d["thickness"] < MIN_DIVIDER_THICKNESS:
            errors.append(f"Tray {n}: divider {k} must be at least 0.8 mm thick.")
        if d["removable"] and tray["wall"] < MIN_SLOT_WALL:
            errors.append(f"Tray {n}: removable dividers need tray walls of at least 1.6 mm.")
    for i, a in enumerate(divs):
        for b in divs[i + 1:]:
            if a["axis"] == b["axis"]:
                overlap = a["hi"] > b["lo"] and b["hi"] > a["lo"]
                if overlap and abs(a["position"] - b["position"]) < (a["thickness"] + b["thickness"]) / 2 + 1:
                    errors.append(f"Tray {n}: dividers {a['index'] + 1} and {b['index'] + 1} are too close together.")
            else:
                crosses = a["lo"] < b["position"] < a["hi"] and b["lo"] < a["position"] < b["hi"]
                if crosses and (a["removable"] or b["removable"]):
                    other = b if a["removable"] else a
                    errors.append(f"Tray {n}: a removable divider cannot cross divider {other['index'] + 1}.")
    return list(dict.fromkeys(errors))
