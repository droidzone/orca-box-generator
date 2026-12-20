"""Validated, JSON-compatible parameters for Orca Box Studio (millimetres)."""

from __future__ import annotations
import copy
import math
from typing import Any

from .internal_trays import normalize_internal_organization, validate_internal_organization

SCHEMA_VERSION = 2
VALID_STYLES = (
    "lip_snap",
    "rugged_box",
    "sliding_lid",
    "screw_corner",
    "open_bin",
    "snap_latch",
    "stackable_bin",
    "clamshell_pip",
)
VALID_EXPORT_TARGETS = (
    "base_and_lid",
    "base_only",
    "lid_only",
    "gasket",
    "fit_test_kit",
    "full_suite",
)
DEFAULT_PARAMS: dict[str, Any] = {
    "schema_version": SCHEMA_VERSION,
    "name": "Caixa de projeto",
    "style": "lip_snap",
    "width_x": 90.0,
    "depth_y": 65.0,
    "height_z": 35.0,
    "wall_thickness": 2.4,
    "floor_thickness": 2.4,
    "lid_height": 3.0,
    "rugged_lid_height": 20.0,
    "rugged_model": "snaplock",
    "corner_radius": 4.0,
    "fit_clearance": 0.2,
    "lip_depth": 5.0,
    "snap_retention": 0.12,
    "handles_enabled": True,
    "handle_faces": "left_right",
    "handle_width": 45.0,
    "handle_height": 12.0,
    "handle_top_margin": 8.0,
    "latch_width": 18.0,
    "latch_thickness": 2.0,
    "latch_retention": 0.6,
    "latch_pivot_diameter": 3.0,
    "lid_wall_height": 8.0,
    "stack_foot_height": 2.0,
    "stack_clearance": 0.25,
    "front_access_width": 60.0,
    "front_access_drop": 14.0,
    "pip_clearance": 0.30,
    "hinge_separation": 5.0,
    "hinge_mode": "pin",
    "hinge_pin_diameter": 3.0,
    "screw_size": "M3",
    "screw_diameter": 3.0,
    "standoffs": [],
    "cutouts": [],
    "dividers_x": [],
    "dividers_y": [],
    "gasket_enabled": False,
    "gasket_width": 0.8,
    "gasket_depth": 0.8,
    "export_target": "base_and_lid",
    "auto_configure_slicer": True,
    "quality": "standard",
    "lang": "pt",
    "theme": "dark",
}
INSERT_PRESETS = {
    "M2": {"hole_diameter": 3.2, "hole_depth": 4.0},
    "M2.5": {"hole_diameter": 3.8, "hole_depth": 4.0},
    "M3": {"hole_diameter": 4.2, "hole_depth": 5.0},
}
CUTOUT_PRESETS = {
    "usb_c": {"width": 10.0, "height": 4.0, "shape": "rounded"},
    "hdmi": {"width": 16.0, "height": 7.0, "shape": "rounded"},
    "dc": {"width": 8.0, "height": 8.0, "shape": "circle"},
    "slot": {"width": 20.0, "height": 3.0, "shape": "rounded"},
    "hex": {"width": 6.0, "height": 6.0, "shape": "hex"},
}


def _number(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        result = float(value) if not isinstance(value, bool) else default
    except (TypeError, ValueError):
        result = default
    return min(hi, max(lo, result if math.isfinite(result) else default))


def normalize_params(raw: dict[str, Any] | None = None) -> dict[str, Any]:
    """Clamp scalar controls, preserve valid features, reject invalid feature geometry separately."""
    source = raw if isinstance(raw, dict) else {}
    p = copy.deepcopy(DEFAULT_PARAMS)
    for key in p:
        if key in source:
            p[key] = copy.deepcopy(source[key])
    # The rebuilt Rugged changes both its shell and its latch mechanism. Preserve
    # old personal presets as identifiable records instead of silently changing
    # their manufacturing geometry when they are loaded.
    if source.get("style") == "rugged_box":
        for key, value in {"width_x": 160.0, "depth_y": 95.0, "height_z": 35.0,
                           "wall_thickness": 2.5, "floor_thickness": 2.5,
                           "corner_radius": 12.0, "fit_clearance": 0.15}.items():
            if key not in source:
                p[key] = value
        if source.get("schema_version") == 1 and "rugged_model" not in source:
            p["rugged_model"] = "legacy"
    p["schema_version"] = SCHEMA_VERSION
    p["rugged_model"] = "legacy" if p["rugged_model"] == "legacy" else "snaplock"
    for key, lo, hi in (
        ("width_x", 20, 350),
        ("depth_y", 20, 350),
        ("height_z", 10, 250),
        ("wall_thickness", 1.2, 12),
        ("floor_thickness", 1.2, 12),
        ("lid_height", 1.2, 12),
        ("rugged_lid_height", 18, 120),
        ("corner_radius", 0.8, 30),
        ("fit_clearance", 0.1, 0.4),
        ("lip_depth", 3, 10),
        ("snap_retention", 0.03, 0.30),
        ("handle_width", 12, 160),
        ("handle_height", 6, 40),
        ("handle_top_margin", 3, 40),
        ("latch_width", 8, 30),
        ("latch_thickness", 1.2, 4),
        ("latch_retention", 0.2, 1.2),
        ("latch_pivot_diameter", 2.4, 4.0),
        ("lid_wall_height", 3, 25),
        ("stack_foot_height", 1, 5),
        ("stack_clearance", 0.1, 0.8),
        ("front_access_width", 12, 300),
        ("front_access_drop", 4, 150),
        ("pip_clearance", 0.20, 0.60),
        ("hinge_separation", 4, 12),
        ("hinge_pin_diameter", 2, 6),
        ("screw_diameter", 2, 3),
        ("gasket_width", 0.6, 2),
        ("gasket_depth", 0.5, 2),
    ):
        p[key] = _number(p[key], DEFAULT_PARAMS[key], lo, hi)
    p["wall_thickness"] = min(p["wall_thickness"], min(p["width_x"], p["depth_y"]) / 6)
    p["floor_thickness"] = min(p["floor_thickness"], p["height_z"] / 4)
    p["corner_radius"] = min(p["corner_radius"], min(p["width_x"], p["depth_y"]) / 5)
    p["lip_depth"] = min(p["lip_depth"], p["height_z"] - p["floor_thickness"] - 2)
    p["style"] = p["style"] if p["style"] in VALID_STYLES else "lip_snap"
    p["handle_faces"] = (
        "front_back" if p["handle_faces"] == "front_back" else "left_right"
    )
    p["hinge_mode"] = (
        p["hinge_mode"] if p["hinge_mode"] in ("pin", "print_in_place") else "pin"
    )
    p["quality"] = p["quality"] if p["quality"] in ("standard", "fine") else "standard"
    p["export_target"] = (
        p["export_target"]
        if p["export_target"] in VALID_EXPORT_TARGETS
        else "base_and_lid"
    )
    p["name"] = str(p["name"])[:80].strip() or DEFAULT_PARAMS["name"]
    p["lang"] = "en" if str(p["lang"]).startswith("en") else "pt"
    p["theme"] = "light" if p["theme"] == "light" else "dark"
    p["screw_size"] = p["screw_size"] if p["screw_size"] in INSERT_PRESETS else "M3"
    p["screw_diameter"] = {"M2": 2.0, "M2.5": 2.5, "M3": 3.0}[p["screw_size"]]
    for key in ("gasket_enabled", "auto_configure_slicer", "handles_enabled"):
        p[key] = p[key] is True or p[key] == 1
    for key in ("dividers_x", "dividers_y"):
        values = p[key] if isinstance(p[key], list) else []
        p[key] = sorted(set(round(_number(v, 0, -170, 170), 3) for v in values[:12]))
    p["standoffs"] = []
    for item in (
        source.get("standoffs", [])
        if isinstance(source.get("standoffs", []), list)
        else []
    )[:24]:
        if not isinstance(item, dict):
            continue
        preset = INSERT_PRESETS.get(item.get("insert", "M3"), INSERT_PRESETS["M3"])
        pilot_default = {"M2": 1.6, "M2.5": 2.1, "M3": 2.5}.get(
            item.get("insert", "M3"), 2.5
        )
        hole = _number(
            item.get("hole_diameter"),
            pilot_default if item.get("mode") == "pilot" else preset["hole_diameter"],
            1,
            10,
        )
        p["standoffs"].append(
            {
                "x": _number(item.get("x"), 0, -170, 170),
                "y": _number(item.get("y"), 0, -170, 170),
                "height": _number(item.get("height"), 8, 3, p["height_z"] - 3),
                "outer_diameter": _number(
                    item.get("outer_diameter"), max(7, hole + 2.4), hole + 2.4, 20
                ),
                "hole_diameter": hole,
                "hole_depth": _number(
                    item.get("hole_depth"), preset["hole_depth"], 1, 20
                ),
                "insert": str(item.get("insert", "M3")),
                "mode": "pilot" if item.get("mode") == "pilot" else "insert",
            }
        )
    p["cutouts"] = []
    for item in (
        source.get("cutouts", []) if isinstance(source.get("cutouts", []), list) else []
    )[:48]:
        if not isinstance(item, dict):
            continue
        kind = item.get("kind", "usb_c")
        defaults = CUTOUT_PRESETS.get(kind, CUTOUT_PRESETS["usb_c"])
        p["cutouts"].append(
            {
                "face": item.get("face")
                if item.get("face") in ("front", "back", "left", "right")
                else "front",
                "kind": kind,
                "shape": item.get("shape", defaults["shape"]),
                "u": _number(item.get("u"), 0, -170, 170),
                "z": _number(item.get("z"), p["height_z"] / 2, 2, p["height_z"] - 2),
                "width": _number(item.get("width"), defaults["width"], 2, 150),
                "height": _number(item.get("height"), defaults["height"], 2, 150),
            }
        )
    # Internal Organization is optional: designs without it keep their exact keys.
    organization = normalize_internal_organization(source.get("internal_organization"))
    if organization is not None:
        p["internal_organization"] = organization
    # Present only when the design has used it, so older presets keep the
    # exact parameter set (and preset-mesh keys) they had before.
    if "drawer_system" in source:
        from .drawer_system import normalize_drawer_system

        p["drawer_system"] = normalize_drawer_system(source["drawer_system"])
    return p


def validate_params(p: dict[str, Any]) -> list[str]:
    """Return actionable errors; never silently delete overlapping requested features."""
    from .drawer_system import drawer_system_active, validate_drawer_system

    if drawer_system_active(p):
        # The standalone drawer module replaces the box parts entirely.
        return validate_drawer_system(p)
    errors: list[str] = []
    w, d, h, t, f = (
        p[k]
        for k in ("width_x", "depth_y", "height_z", "wall_thickness", "floor_thickness")
    )
    keepout = t + p["corner_radius"] + 1
    if p["style"] == "rugged_box":
        if p["rugged_model"] == "legacy":
            return [
                "This preset uses the previous Rugged design. Select the SnapLock box in the gallery; "
                "your saved preset was preserved."
            ]
        r = p["corner_radius"]
        if w < 2 * r + 88:
            errors.append("SnapLock box: increase the width or reduce the corner radius to make room for both hinges.")
        if d < 2 * r + 20:
            errors.append("SnapLock box: increase the depth to preserve the rounded corners.")
        if h < 30:
            errors.append("SnapLock box: the base height must be at least 30 mm.")
        minimum_radius = max(6.774 + t / math.sqrt(3), (10 - f + 2 * t) / math.sqrt(3) + 0.8)
        if r < minimum_radius:
            errors.append("SnapLock box: increase the corner radius to preserve the internal chamfer.")
        if not 2.1 <= t <= 4 or not 1.5 <= f <= 4:
            errors.append("SnapLock box: use 2.1–4 mm walls and a 1.5–4 mm floor.")
        if p["fit_clearance"] > 0.30:
            errors.append("SnapLock box: use 0.10–0.30 mm clearance.")
        if any(p[key] for key in ("standoffs", "cutouts", "gasket_enabled")):
            errors.append("SnapLock box: remove posts, cutouts and gasket to use this standard design.")
        # Dividers must meet the straight inner walls, clear of the rounded corners.
        for axis, span, label in (("dividers_x", w, "X"), ("dividers_y", d, "Y")):
            limit = span / 2 - r - 0.5 - t / 2
            if any(abs(v) > limit for v in p[axis]):
                errors.append(
                    f"SnapLock box: keep {label} dividers within ±{max(limit, 0):.1f} mm, clear of the rounded corners."
                )
        if p["export_target"] in ("gasket", "fit_test_kit"):
            errors.append("SnapLock box: export the actual parts to test the joints.")
    if p["style"] == "clamshell_pip":
        outer_radius = p["hinge_pin_diameter"] / 2 + p["pip_clearance"] + 1.4
        knuckle = max(4.0, min(6.0, w * 0.06))
        tangent = min(
            w / 2 - p["corner_radius"], w / 2 - t - max(0.15, p["corner_radius"] - t)
        )
        if w * 0.26 + 1.5 * knuckle + 2 * p["pip_clearance"] + 1.2 > tangent - 1.2:
            errors.append(
                "Hinges: increase the width or reduce the corner radius to make room for both hinges."
            )
        if p["hinge_separation"] < outer_radius + 0.8:
            errors.append(
                "Hinges: increase the hinge separation to preserve rotation."
            )
        if h + p["fit_clearance"] / 2 - 0.7 * outer_radius < f + 1.2:
            errors.append(
                "Hinges: increase the height of each half."
            )
        if any(
            p[k]
            for k in (
                "standoffs",
                "cutouts",
                "dividers_x",
                "dividers_y",
                "gasket_enabled",
            )
        ):
            errors.append(
                "Articulated case: posts, cutouts, dividers and TPU are not supported yet."
            )
    if p["style"] == "stackable_bin":
        f += p["stack_foot_height"]
        if p["front_access_width"] > w - 2 * (p["corner_radius"] + 2 * t):
            errors.append(
                "Front access: preserve the corners and side supports."
            )
        if h - p["front_access_drop"] < f + max(3.0, t):
            errors.append(
                "Front access: preserve the floor and the lower bridge."
            )
        if h - p["stack_foot_height"] < f + 1.2:
            errors.append(
                "Not enough height to receive the foot of the next bin."
            )
        if min(w, d) - 2 * (t + p["stack_clearance"]) < 4:
            errors.append(
                "Stacking foot is too small."
            )
    if p["style"] == "open_bin" and p["handles_enabled"]:
        span = d if p["handle_faces"] == "left_right" else w
        if p["handle_width"] < p["handle_height"] or p["handle_width"] > span - 2 * (
            p["corner_radius"] + 1.2
        ):
            errors.append(
                "Handles: reduce the handle width to preserve the corners."
            )
        if h - p["handle_top_margin"] - p["handle_height"] < f + 1.2:
            errors.append(
                "Handles: leave 1.2 mm above the floor."
            )
        if p["handle_top_margin"] < max(3, t):
            errors.append(
                "Handles: preserve the top rim thickness."
            )
    if p["style"] == "snap_latch":
        c = p["fit_clearance"]
        pr = p["latch_pivot_diameter"] / 2
        outer = pr + 2 * c + 0.15 + 1.2
        offset = pr + c + 0.4
        ear = max(1.6, p["latch_thickness"])
        frame = p["latch_width"] / 2 + c + ear
        tangent = min(
            w / 2 - p["corner_radius"], w / 2 - t - max(0.15, p["corner_radius"] - t)
        )
        if w * 0.24 + frame > tangent - 1.2 or w * 0.48 < 2 * frame + 1.2:
            errors.append(
                "Latches: increase the box width or reduce the latch width to make room for the pivot ears."
            )
        if h - 7.5 - outer - offset < f + 1.2:
            errors.append(
                "Latches: increase the height to support the latch pivots."
            )
        if t < outer - offset + 0.8:
            errors.append(
                "Latches: increase the wall thickness behind the latch pivots."
            )
        if p["lid_wall_height"] > h - f - 1.2:
            errors.append(
                "Lid wall height enters the floor clearance."
            )
    if p["style"] in ("open_bin", "stackable_bin") and p["gasket_enabled"]:
        errors.append(
            "Open bins do not use a lid gasket."
        )
    for i, s in enumerate(p["standoffs"]):
        r = s["outer_diameter"] / 2
        if abs(s["x"]) + r > w / 2 - keepout or abs(s["y"]) + r > d / 2 - keepout:
            errors.append(
                f"Standoff {i + 1}: keep the standoff inside the usable floor."
            )
        if s["hole_depth"] > s["height"] - 1.2:
            errors.append(
                f"Standoff {i + 1}: the hole needs a 1.2 mm blind floor."
            )
        depth = (
            0
            if p["style"] == "open_bin"
            else p["stack_foot_height"]
            if p["style"] == "stackable_bin"
            else p["lid_wall_height"]
            if p["style"] == "snap_latch"
            else p["lip_depth"]
        )
        if f + s["height"] > h - depth - 0.5:
            errors.append(
                f"Standoff {i + 1}: its height enters the lid clearance."
            )
        for j, other in enumerate(p["standoffs"][:i]):
            if (
                math.hypot(s["x"] - other["x"], s["y"] - other["y"])
                < r + other["outer_diameter"] / 2 + 1
            ):
                errors.append(
                    f"Standoffs {j + 1}/{i + 1}: not enough separation."
                )
    for axis, span in (("dividers_x", w), ("dividers_y", d)):
        for v in p[axis]:
            if abs(v) + t / 2 > span / 2 - t - 1:
                errors.append(
                    "Divider outside the usable floor."
                )
        for a, b in zip(p[axis], p[axis][1:]):
            if b - a < t + 1:
                errors.append("Dividers too close together.")
    for i, c in enumerate(p["cutouts"]):
        span = w if c["face"] in ("front", "back") else d
        if (
            abs(c["u"]) + c["width"] / 2 > span / 2 - keepout
            or c["z"] - c["height"] / 2 < f + 1.2
            or c["z"] + c["height"] / 2
            > h
            - (
                p["stack_foot_height"]
                if p["style"] == "stackable_bin"
                else p["lid_wall_height"]
                if p["style"] == "snap_latch"
                else p["lip_depth"]
            )
            - 2
        ):
            errors.append(
                f"Cutout {i + 1}: preserve the floor, corners and lid interface."
            )
        if (
            p["style"] == "stackable_bin"
            and c["face"] == "front"
            and abs(c["u"]) < p["front_access_width"] / 2 + c["width"] / 2 + 1.2
            and c["z"] + c["height"] / 2 > h - p["front_access_drop"] - 1.2
        ):
            errors.append(
                f"Cutout {i + 1}: move the port away from the front access opening."
            )
        if p["style"] in ("rugged_box", "snap_latch") and c["face"] == "front":
            half = (
                3
                if p["style"] == "rugged_box"
                else p["latch_width"] / 2
                + p["fit_clearance"]
                + max(1.6, p["latch_thickness"])
            )
            top = h - 5.5 if p["style"] == "rugged_box" else h
            root = (
                h - 7.2
                if p["style"] == "rugged_box"
                else h
                - 7.5
                - (p["latch_pivot_diameter"] / 2 + 2 * p["fit_clearance"] + 0.15 + 1.2)
                - (p["latch_pivot_diameter"] / 2 + p["fit_clearance"] + 0.4)
            )
            if (
                c["z"] + c["height"] / 2 > root - 1.2
                and c["z"] - c["height"] / 2 < top + 1.2
                and any(
                    abs(c["u"] - cx) < c["width"] / 2 + half + 1.2
                    for cx in (-w * 0.24, w * 0.24)
                )
            ):
                errors.append(
                    f"Cutout {i + 1}: move the port away from the latch catch."
                )
        faces = (
            ("left", "right")
            if p["handle_faces"] == "left_right"
            else ("front", "back")
        )
        if p["style"] == "open_bin" and p["handles_enabled"] and c["face"] in faces:
            center = h - p["handle_top_margin"] - p["handle_height"] / 2
            if (
                abs(c["u"]) < (c["width"] + p["handle_width"]) / 2 + 1.2
                and abs(c["z"] - center) < (c["height"] + p["handle_height"]) / 2 + 1.2
            ):
                errors.append(
                    f"Cutout {i + 1}: move the port away from the handle opening."
                )
        for j, o in enumerate(p["cutouts"][:i]):
            if (
                c["face"] == o["face"]
                and abs(c["u"] - o["u"]) < (c["width"] + o["width"]) / 2 + 1.2
                and abs(c["z"] - o["z"]) < (c["height"] + o["height"]) / 2 + 1.2
            ):
                errors.append(
                    f"Cutouts {j + 1}/{i + 1}: leave 1.2 mm between ports."
                )
    for s in p["standoffs"]:
        for axis, coord in (("dividers_x", "x"), ("dividers_y", "y")):
            if any(
                abs(s[coord] - v) < s["outer_diameter"] / 2 + t / 2 + 0.6
                for v in p[axis]
            ):
                errors.append(
                    "A standoff intersects a divider."
                )
    if p["gasket_enabled"] and p["gasket_width"] > t - 1.2:
        errors.append(
            "TPU channel: leave 0.6 mm on each side of the gasket channel."
        )
    if p["gasket_enabled"] and p["style"] == "sliding_lid":
        errors.append(
            "The TPU channel needs a press-fit, screwed or hinged lid."
        )
    errors.extend(validate_internal_organization(p))
    return list(dict.fromkeys(errors))
