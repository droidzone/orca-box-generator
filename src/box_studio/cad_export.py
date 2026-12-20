"""Editable CAD exports: SolidCraft command scripts and Autodesk Fusion Python scripts.

Both formats rebuild the box as a feature history driven by named user
parameters (box_width, wall_t, corner_r, ...), so the result can be edited
parametrically in the CAD program instead of being a dead mesh or STEP solid.

The exported model is the box's core manufacturing geometry: the shell, the
cavity, the lid (plate and locating skirt, or a tray for the Rugged box),
dividers, standoffs, screw bosses, wall cutouts, handles and the gasket
channel.  Style-specific mechanisms that only exist as analytic meshes
(snap beads, latch levers, hinges, sliding rails) are listed in the export's
notes instead of being approximated silently.
"""

from __future__ import annotations

import json
import pprint
from pathlib import Path
from typing import Any

from .schema import normalize_params, validate_params

CAD_EXPORT_FORMATS = ("solidcraft", "fusion")
BASE_BODY = "Box base"
LID_BODY = "Box lid"
_MIN_RADIUS = 0.2

_MECHANISM_NOTES = {
    "lip_snap": "The snap bead on the lid skirt and the matching groove in the base are not modelled.",
    "snap_latch": "The latch levers, pivots and catches are not modelled; the lid uses a plain locating skirt.",
    "sliding_lid": "The dovetail rails and sliding lid are not modelled; the lid uses a plain locating skirt.",
    "clamshell_pip": "The print-in-place hinge knuckles are not modelled; the lid uses a plain locating skirt.",
    "rugged_box": "The SnapLock hinges, latches, ribs and seal are not modelled; base and lid are plain trays.",
    "stackable_bin": "The front access opening is a straight cut without the moulded ramps.",
}


def _fmt(value: float) -> str:
    text = f"{round(float(value), 4):.4f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


class X:
    """A length expression that also carries its value in millimetres."""

    __slots__ = ("text", "value", "atom")

    def __init__(self, text: str, value: float, atom: bool = True):
        self.text, self.value, self.atom = text, float(value), atom

    @staticmethod
    def mm(value: float) -> "X":
        return X(_fmt(value) + " mm", value)

    def _wrap(self) -> str:
        return self.text if self.atom else "(" + self.text + ")"

    def __add__(self, other: "X | float") -> "X":
        other = other if isinstance(other, X) else X.mm(other)
        if other.value == 0 and not other.text[0].isalpha():
            return self
        return X(self.text + " + " + other.text, self.value + other.value, False)

    def __sub__(self, other: "X | float") -> "X":
        other = other if isinstance(other, X) else X.mm(other)
        if other.value == 0 and not other.text[0].isalpha():
            return self
        return X(self.text + " - " + other._wrap(), self.value - other.value, False)

    def __mul__(self, factor: float) -> "X":
        if factor == 1:
            return self
        if factor == -1:
            return -self
        return X(_fmt(factor) + " * " + self._wrap(), self.value * factor, False)

    __rmul__ = __mul__

    def __truediv__(self, divisor: float) -> "X":
        return X(self._wrap() + " / " + _fmt(divisor), self.value / divisor, False)

    def __neg__(self) -> "X":
        return X("-" + self._wrap(), -self.value, False)

    def json(self) -> list:
        return [self.text, round(self.value, 6)]


def _radius(expr: X) -> X | None:
    return expr if expr.value >= _MIN_RADIUS else None


class _Model:
    def __init__(self, p: dict[str, Any]):
        self.p = p
        self.parameters: list[dict[str, Any]] = []
        self.features: list[dict[str, Any]] = []
        self.bodies: list[str] = []
        self.notes: list[str] = []

    def param(self, name: str, value: float, comment: str) -> X:
        self.parameters.append(
            {"name": name, "value_mm": round(float(value), 6), "comment": comment}
        )
        return X(name, value)

    def add(self, kind: str, name: str, body: str, op: str, **fields: Any) -> None:
        feature = {"kind": kind, "name": name, "body": body, "op": op}
        for key, value in fields.items():
            feature[key] = value.json() if isinstance(value, X) else value
        self.features.append(feature)
        if op == "new":
            self.bodies.append(body)


def _rrect(m, name, body, op, z, hw, hd, r, distance, inner=None):
    """A centred (rounded) rectangle on the XY plane at height z, extruded up."""
    fields = {"z": z, "hw": hw, "hd": hd, "r": _radius(r), "distance": distance}
    if inner is not None:
        ihw, ihd, ir = inner
        inner_r = _radius(ir)
        fields["inner"] = {"hw": ihw.json(), "hd": ihd.json(),
                           "r": inner_r.json() if inner_r is not None else None}
    m.add("rrect", name, body, op, **fields)


def build_cad_model(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Return the parametric feature model that both CAD writers replay."""
    p = normalize_params(raw)
    from .drawer_system import drawer_system_active

    if drawer_system_active(p):
        raise ValueError("Editable CAD export does not support drawers yet; export STL or 3MF.")
    errors = validate_params(p)
    if errors:
        raise ValueError("\n".join(errors))
    style = p["style"]
    m = _Model(p)
    W = m.param("box_width", p["width_x"], "Outside width (X)")
    D = m.param("box_depth", p["depth_y"], "Outside depth (Y)")
    H = m.param("box_height", p["height_z"], "Base height (Z)")
    T = m.param("wall_t", p["wall_thickness"], "Wall thickness")
    F = m.param("floor_t", p["floor_thickness"], "Floor thickness")
    R = m.param("corner_r", p["corner_radius"], "Outside corner radius")
    has_lid = style not in ("open_bin", "stackable_bin")
    if has_lid:
        C = m.param("fit_clearance", p["fit_clearance"], "Lid fit clearance")
    rugged = style == "rugged_box"
    if has_lid and not rugged:
        LT = m.param("lid_t", p["lid_height"], "Lid plate thickness")
        skirt_value = p["lid_wall_height"] if style == "snap_latch" else p["lip_depth"]
        LD = m.param("lip_depth", skirt_value, "Lid skirt depth into the base")
        SK = m.param("skirt_t", 1.2, "Lid skirt wall thickness")
    if rugged:
        RL = m.param("lid_tray_h", p["rugged_lid_height"], "Lid tray height")
    foot = p["stack_foot_height"] if style == "stackable_bin" else 0.0
    if foot:
        FT = m.param("stack_foot", foot, "Stacking foot height")
        SC = m.param("stack_clearance", p["stack_clearance"], "Stacking foot clearance")

    zero = X.mm(0)
    # ---- base shell and cavity -------------------------------------------
    shell_z = FT if foot else zero
    _rrect(m, "Base shell", BASE_BODY, "new", shell_z, W / 2, D / 2, R,
           (H - FT) if foot else H)
    cavity_z = (F + FT) if foot else F
    _rrect(m, "Cavity", BASE_BODY, "cut", cavity_z, W / 2 - T, D / 2 - T, R - T,
           H - cavity_z + 1)
    if foot:
        _rrect(m, "Stacking foot", BASE_BODY, "join", zero, W / 2 - T - SC,
               D / 2 - T - SC, R - T - SC, FT + 0.1)
    # ---- dividers ---------------------------------------------------------
    top_gap = (FT + 0.2) if foot else (LD if has_lid and not rugged else X.mm(p["lip_depth"]))
    floor_top = cavity_z
    divider_h = H - top_gap - 1 - floor_top + 0.2
    for i, x in enumerate(p["dividers_x"], 1):
        px = m.param(f"divider_x{i}", x, f"Divider {i} across X: centre X position")
        m.add("box", f"Divider X{i}", BASE_BODY, "join", x=px, y=zero,
              z0=floor_top - 0.2, lx=T, ly=D - 2 * T + 0.4, lz=divider_h)
    for i, y in enumerate(p["dividers_y"], 1):
        py = m.param(f"divider_y{i}", y, f"Divider {i} across Y: centre Y position")
        m.add("box", f"Divider Y{i}", BASE_BODY, "join", x=zero, y=py,
              z0=floor_top - 0.2, lx=W - 2 * T + 0.4, ly=T, lz=divider_h)
    # ---- standoffs --------------------------------------------------------
    for i, s in enumerate(p["standoffs"], 1):
        sx = m.param(f"standoff{i}_x", s["x"], f"Standoff {i} centre X")
        sy = m.param(f"standoff{i}_y", s["y"], f"Standoff {i} centre Y")
        sh = m.param(f"standoff{i}_h", s["height"], f"Standoff {i} height above floor")
        sd = m.param(f"standoff{i}_d", s["outer_diameter"], f"Standoff {i} outside diameter")
        hd = m.param(f"standoff{i}_hole_d", s["hole_diameter"], f"Standoff {i} hole diameter")
        hz = m.param(f"standoff{i}_hole_depth", s["hole_depth"], f"Standoff {i} hole depth")
        m.add("cyl", f"Standoff {i}", BASE_BODY, "join", x=sx, y=sy,
              z0=floor_top - 0.2, d=sd, h=sh + 0.2)
        m.add("cyl", f"Standoff {i} hole", BASE_BODY, "cut", x=sx, y=sy,
              z0=floor_top + sh - hz, d=hd, h=hz + 1)
    # ---- screw corner bosses ---------------------------------------------
    if style == "screw_corner":
        SD = m.param("screw_d", p["screw_diameter"], "Screw diameter")
        boss_r = max(4.2, p["screw_diameter"] / 2 + 2.4)
        BR = m.param("boss_d", 2 * boss_r, "Corner screw boss diameter")
        BI = m.param("boss_inset", 2.2, "Boss centre inset from the inner wall")
        pilot_z = max(1.2, p["height_z"] - 9)
        for n, (sx, sy) in enumerate(((-1, -1), (-1, 1), (1, -1), (1, 1)), 1):
            cx = (W / 2 - T - BI) * sx
            cy = (D / 2 - T - BI) * sy
            m.add("cyl", f"Screw boss {n}", BASE_BODY, "join", x=cx, y=cy,
                  z0=F - 0.2, d=BR, h=H - F + 0.2)
            pz = (H - 9) if p["height_z"] - 9 >= 1.2 else X.mm(pilot_z)
            m.add("cyl", f"Screw pilot {n}", BASE_BODY, "cut", x=cx, y=cy,
                  z0=pz, d=SD - 0.4, h=H - pz + 1)
    # ---- wall cutouts and handles ----------------------------------------
    cuts = list(p["cutouts"])
    if style == "open_bin" and p["handles_enabled"]:
        faces = ("left", "right") if p["handle_faces"] == "left_right" else ("front", "back")
        for face in faces:
            cuts.append({"face": face, "kind": "handle", "shape": "slot", "u": 0.0,
                         "z": p["height_z"] - p["handle_top_margin"] - p["handle_height"] / 2,
                         "width": p["handle_width"], "height": p["handle_height"]})
    handle_params = None
    for i, cut in enumerate(cuts, 1):
        if cut.get("kind") == "handle":
            if handle_params is None:
                handle_params = (
                    m.param("handle_w", cut["width"], "Handle opening width"),
                    m.param("handle_h", cut["height"], "Handle opening height"),
                    m.param("handle_top", p["handle_top_margin"], "Handle distance below the rim"),
                )
            hw_, hh_, ht_ = handle_params
            label = f"Handle {cut['face']}"
            u, w, h = zero, hw_, hh_
            z = H - ht_ - hh_ / 2
            corner = hh_ / 2 - 0.05
        else:
            label = f"Cutout {i} {cut['face']}"
            u = m.param(f"cutout{i}_u", cut["u"], f"Cutout {i} position along the {cut['face']} wall")
            z = m.param(f"cutout{i}_z", cut["z"], f"Cutout {i} centre height")
            w = m.param(f"cutout{i}_w", cut["width"], f"Cutout {i} width")
            h = m.param(f"cutout{i}_h", cut["height"], f"Cutout {i} height")
            corner = X.mm(min(1.0, cut["width"] * 0.2, cut["height"] * 0.2))
        shape = cut["shape"] if cut["shape"] in ("circle", "hex") else "rounded"
        half_span = D / 2 if cut["face"] in ("front", "back") else W / 2
        m.add("wall_cut", label, BASE_BODY, "cut", face=cut["face"], shape=shape,
              u=u, z=z, w=w, h=h, r=_radius(corner) if shape == "rounded" else None,
              offset=half_span, depth=T + 1)
    # ---- gasket channel ---------------------------------------------------
    if p["gasket_enabled"] and style != "sliding_lid":
        GW = m.param("gasket_w", p["gasket_width"], "Gasket channel width")
        GD = m.param("gasket_d", p["gasket_depth"], "Gasket channel depth")
        _rrect(m, "Gasket channel", BASE_BODY, "cut", H - GD,
               W / 2 - T / 2 + GW / 2, D / 2 - T / 2 + GW / 2, R - T / 2 + GW / 2,
               GD + 1, inner=(W / 2 - T / 2 - GW / 2, D / 2 - T / 2 - GW / 2,
                              R - T / 2 - GW / 2))
    # ---- lid ---------------------------------------------------------------
    if rugged:
        lid_z = H + C
        _rrect(m, "Lid tray", LID_BODY, "new", lid_z, W / 2, D / 2, R, RL)
        _rrect(m, "Lid cavity", LID_BODY, "cut", lid_z - 1, W / 2 - T, D / 2 - T,
               R - T, RL - F + 1)
    elif has_lid:
        lid_z = H + C
        _rrect(m, "Lid plate", LID_BODY, "new", lid_z, W / 2, D / 2, R, LT)
        ohw, ohd, orr = W / 2 - T - C, D / 2 - T - C, R - T - C
        _rrect(m, "Lid skirt", LID_BODY, "join", H - LD, ohw, ohd, orr, LD + C,
               inner=(ohw - SK, ohd - SK, orr - SK))
        if style == "screw_corner":
            for n, (sx, sy) in enumerate(((-1, -1), (-1, 1), (1, -1), (1, 1)), 1):
                cx = (W / 2 - T - BI) * sx
                cy = (D / 2 - T - BI) * sy
                m.add("cyl", f"Skirt boss relief {n}", LID_BODY, "cut", x=cx, y=cy,
                      z0=H - LD - 1, d=BR + 2 * C, h=LD + C + 1)
                m.add("cyl", f"Lid screw hole {n}", LID_BODY, "cut", x=cx, y=cy,
                      z0=H, d=SD + 2 * C, h=C + LT + 1)
    note = _MECHANISM_NOTES.get(style)
    if note:
        m.notes.append(note)
    if any(c["shape"] == "hex" for c in p["cutouts"]):
        m.notes.append("Hex cutouts are drawn as fixed six-sided outlines scaled from their width and height parameters.")
    return {
        "format": "orca-box-cad-model",
        "version": 1,
        "name": p["name"],
        "style": style,
        "units": "mm",
        "parameters": m.parameters,
        "bodies": m.bodies,
        "features": m.features,
        "notes": m.notes,
    }


# ===========================================================================
# SolidCraft command script
# ===========================================================================

_SC_WALL = {
    # face: (plane, sign of offset, sketch u axis is world, sketch y = sign*z, cut direction)
    "front": ("XZ", -1, -1, "positive"),
    "back": ("XZ", 1, -1, "negative"),
    "left": ("YZ", -1, 1, "positive"),
    "right": ("YZ", 1, 1, "negative"),
}


def _t(pair: list) -> str:
    return pair[0]


def _neg(pair: list) -> str:
    text = pair[0]
    return "-" + text if _is_atom(text) else "-(" + text + ")"


def _is_atom(text: str) -> bool:
    return all(ch.isalnum() or ch in "_." for ch in text) or (
        text.endswith(" mm") and all(ch.isdigit() or ch in ".-" for ch in text[:-3])
    )


def _wrap(text: str) -> str:
    return text if _is_atom(text) else "(" + text + ")"


def _sc_rect(hw: list, hd: list, r: list | None, cx: str = "0 mm", cy: str = "0 mm") -> dict:
    p0 = [f"{cx} - {_wrap(hw[0])}", f"{cy} - {_wrap(hd[0])}"]
    p1 = [f"{cx} + {_wrap(hw[0])}", f"{cy} + {_wrap(hd[0])}"]
    if cx == "0 mm" and cy == "0 mm":
        p0, p1 = [_neg(hw), _neg(hd)], [hw[0], hd[0]]
    if r is None:
        return {"command": "sketch.rectangle.two_point", "params": {"p0": p0, "p1": p1}}
    radius = r[0] if _is_atom(r[0]) else f"max({r[0]}, {_fmt(_MIN_RADIUS)} mm)"
    return {"command": "sketch.rectangle.rounded", "params": {"p0": p0, "p1": p1, "radius": radius}}


def _sc_op(op: str) -> str:
    return {"new": "new", "join": "join", "cut": "cut"}[op]


def solidcraft_commands(model: dict[str, Any]) -> list[dict[str, Any]]:
    """Translate the CAD model into SolidCraft batch / solidcraft-cli steps."""
    steps: list[dict[str, Any]] = []
    for prm in model["parameters"]:
        steps.append({"command": "parameters.add", "params": {
            "name": prm["name"], "expression": _fmt(prm["value_mm"]) + " mm",
            "comment": prm["comment"]}})
    for f in model["features"]:
        kind, name, op = f["kind"], f["name"], _sc_op(f["op"])
        target = {} if op == "new" else {"targets": [f["body"]]}
        body = {"body_name": f["body"]} if op == "new" else {}
        if kind == "rrect":
            steps.append({"command": "sketch.create", "params": {
                "plane": "XY", "offset": _t(f["z"]), "name": name + " sketch"}})
            steps.append(_sc_rect(f["hw"], f["hd"], f["r"]))
            if f.get("inner"):
                inner = f["inner"]
                steps.append(_sc_rect(inner["hw"], inner["hd"], inner["r"]))
            steps.append({"command": "sketch.finish", "params": {}})
            steps.append({"command": "solid.extrude", "params": {
                "distance": _t(f["distance"]), "operation": op, "name": name,
                **body, **target}})
        elif kind == "box":
            cz = f"{_wrap(f['z0'][0])} + {_wrap(f['lz'][0])} / 2"
            steps.append({"command": "solid.box", "params": {
                "length": _t(f["lx"]), "width": _t(f["ly"]), "height": _t(f["lz"]),
                "center": [_t(f["x"]), _t(f["y"]), cz], "operation": op,
                "name": name, **body, **target}})
        elif kind == "cyl":
            steps.append({"command": "solid.cylinder", "params": {
                "diameter": _t(f["d"]), "height": _t(f["h"]),
                "base": [_t(f["x"]), _t(f["y"]), _t(f["z0"])], "operation": op,
                "name": name, **body, **target}})
        elif kind == "wall_cut":
            plane, sign, zsign, direction = _SC_WALL[f["face"]]
            offset = f["offset"][0] if sign > 0 else _neg(f["offset"])
            u, z = _t(f["u"]), _t(f["z"])
            sz = z if zsign > 0 else _neg(f["z"])
            steps.append({"command": "sketch.create", "params": {
                "plane": plane, "offset": offset, "name": name + " sketch"}})
            hw = [f"{_wrap(f['w'][0])} / 2", f["w"][1] / 2]
            hh = [f"{_wrap(f['h'][0])} / 2", f["h"][1] / 2]
            if f["shape"] == "circle" and abs(f["w"][1] - f["h"][1]) <= 1e-9:
                steps.append({"command": "sketch.circle.center", "params": {
                    "center": [u, sz], "diameter": f["w"][0]}})
            elif f["shape"] == "circle":
                wide = f["w"][1] > f["h"][1]
                major = [f"{_wrap(u)} + {hw[0]}", sz] if wide else [u, f"{_wrap(sz)} + {hh[0]}"]
                steps.append({"command": "sketch.ellipse", "params": {
                    "center": [u, sz], "major": major,
                    "minor_radius": hh[0] if wide else hw[0], "axes": False}})
            elif f["shape"] == "hex":
                a, b = hw[0], hh[0]
                pts = [[f"{_wrap(u)} + {a}", sz], [f"{_wrap(u)} + {a} / 2", f"{_wrap(sz)} + {b}"],
                       [f"{_wrap(u)} - {a} / 2", f"{_wrap(sz)} + {b}"], [f"{_wrap(u)} - {a}", sz],
                       [f"{_wrap(u)} - {a} / 2", f"{_wrap(sz)} - {b}"], [f"{_wrap(u)} + {a} / 2", f"{_wrap(sz)} - {b}"]]
                steps.append({"command": "sketch.line", "params": {"points": pts, "closed": True}})
            else:
                steps.append(_sc_rect(hw, hh, f["r"], cx=_wrap(u), cy=_wrap(sz)))
            steps.append({"command": "sketch.finish", "params": {}})
            steps.append({"command": "solid.extrude", "params": {
                "distance": _t(f["depth"]), "direction": direction, "operation": "cut",
                "name": name, **target}})
        else:  # pragma: no cover - model and writer are versioned together
            raise ValueError(f"Unknown CAD feature: {kind}")
    return steps


def write_solidcraft_script(path: str | Path, raw: dict[str, Any] | None) -> dict[str, Any]:
    """Write a SolidCraft command script (`solidcraft-cli run`, or a batch `path`)."""
    model = build_cad_model(raw)
    document = {
        "comment": (
            "Orca Box Studio parametric box for SolidCraft. Run it in a new design "
            "(solidcraft-cli run FILE, or ask SolidCraft's assistant to run this command "
            "script), then edit the user parameters. " + " ".join(model["notes"])
        ).strip(),
        "commands": solidcraft_commands(model),
    }
    path = Path(path)
    path.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return model


# ===========================================================================
# Autodesk Fusion script
# ===========================================================================

_FUSION_RUNTIME = r'''
import json
import traceback

import adsk.core
import adsk.fusion

CM = 0.1  # Fusion's internal length unit is the centimetre.


def _vi(expr):
    return adsk.core.ValueInput.createByString(expr)


_MAX_SEPARATOR = []


def _at_least(design, expr, floor="0.2 mm"):
    """Keep a derived radius positive when the user thins walls or corners."""
    if all(ch.isalnum() or ch == "_" for ch in expr):
        return expr
    if not _MAX_SEPARATOR:
        units = design.unitsManager
        for sep in (", ", "; "):
            if units.isValidExpression("max(1 mm{}2 mm)".format(sep), "mm"):
                _MAX_SEPARATOR.append(sep)
                break
        else:
            _MAX_SEPARATOR.append(None)
    sep = _MAX_SEPARATOR[0]
    return expr if sep is None else "max({}{}{})".format(expr, sep, floor)


class Builder:
    def __init__(self, design):
        self.design = design
        self.root = design.rootComponent
        self.bodies = {}

    # -- parameters ---------------------------------------------------------
    def parameters(self):
        params = self.design.userParameters
        for prm in MODEL["parameters"]:
            expr = "{:g} mm".format(prm["value_mm"])
            existing = params.itemByName(prm["name"])
            if existing:
                existing.expression = expr
            else:
                params.add(prm["name"], _vi(expr), "mm", prm["comment"])

    # -- helpers ------------------------------------------------------------
    def plane(self, base, offset):
        if abs(offset[1]) < 1e-9 and offset[0] in ("0 mm", "0"):
            return base
        planes = self.root.constructionPlanes
        pin = planes.createInput()
        pin.setByOffset(base, _vi(offset[0]))
        return planes.add(pin)

    def sketch_on(self, plane, name):
        sketch = self.root.sketches.add(plane)
        sketch.name = name
        return sketch

    def anchor(self, sketch, world_point, exprs):
        """A sketch point at a world position, dimensioned from the origin."""
        origin = sketch.originPoint
        local = sketch.modelToSketchSpace(world_point)
        xs, ys = local.x, local.y
        if abs(xs) < 1e-7 and abs(ys) < 1e-7:
            return origin
        pt = sketch.sketchPoints.add(adsk.core.Point3D.create(xs, ys, 0))
        dims = sketch.sketchDimensions
        cons = sketch.geometricConstraints
        for value, expr, orient, text in (
            (xs, exprs[0], adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation,
             adsk.core.Point3D.create(xs / 2, ys + 0.5, 0)),
            (ys, exprs[1], adsk.fusion.DimensionOrientations.VerticalDimensionOrientation,
             adsk.core.Point3D.create(xs + 0.5, ys / 2, 0)),
        ):
            if abs(value) < 1e-7:
                if orient == adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation:
                    cons.addVerticalPoints(origin, pt)
                else:
                    cons.addHorizontalPoints(origin, pt)
                continue
            dim = dims.addDistanceDimension(origin, pt, orient, text)
            dim.parameter.expression = "abs({})".format(expr)
        return pt

    def axis_exprs(self, sketch, world_exprs):
        """Map world (x, y, z) expressions to the sketch's (horizontal, vertical)."""
        out = []
        for direction in (sketch.xDirection, sketch.yDirection):
            comps = (direction.x, direction.y, direction.z)
            idx = max(range(3), key=lambda i: abs(comps[i]))
            out.append(world_exprs[idx])
        return out

    def rect(self, sketch, center_world, center_exprs, size_world, size_exprs):
        """Rectangle centred on an anchored point with driven sizes (world X/Y/Z extents)."""
        anchor = self.anchor(sketch, center_world, self.axis_exprs(sketch, center_exprs))
        c = sketch.modelToSketchSpace(center_world)
        corner_world = adsk.core.Point3D.create(
            center_world.x + size_world[0] / 2, center_world.y + size_world[1] / 2,
            center_world.z + size_world[2] / 2)
        k = sketch.modelToSketchSpace(corner_world)
        hx, hy = abs(k.x - c.x), abs(k.y - c.y)
        lines = sketch.sketchCurves.sketchLines.addTwoPointRectangle(
            adsk.core.Point3D.create(c.x - hx, c.y - hy, 0),
            adsk.core.Point3D.create(c.x + hx, c.y + hy, 0))
        diag = sketch.sketchCurves.sketchLines.addByTwoPoints(
            lines.item(0).startSketchPoint, lines.item(2).startSketchPoint)
        diag.isConstruction = True
        sketch.geometricConstraints.addMidPoint(anchor, diag)
        exprs = self.axis_exprs(sketch, size_exprs)
        dims = sketch.sketchDimensions
        for line in (lines.item(0), lines.item(1)):
            s, e = line.startSketchPoint.geometry, line.endSketchPoint.geometry
            horizontal = abs(e.x - s.x) > abs(e.y - s.y)
            expr = exprs[0] if horizontal else exprs[1]
            text = adsk.core.Point3D.create((s.x + e.x) / 2 + 0.3, (s.y + e.y) / 2 + 0.3, 0)
            dim = dims.addDistanceDimension(
                line.startSketchPoint, line.endSketchPoint,
                adsk.fusion.DimensionOrientations.AlignedDimensionOrientation, text)
            dim.parameter.expression = expr

    def extrude(self, sketch, profiles, op, distance, body, symmetric=False, name=""):
        coll = adsk.core.ObjectCollection.create()
        for prof in profiles:
            coll.add(prof)
        ops = {"new": adsk.fusion.FeatureOperations.NewBodyFeatureOperation,
               "join": adsk.fusion.FeatureOperations.JoinFeatureOperation,
               "cut": adsk.fusion.FeatureOperations.CutFeatureOperation}
        extrudes = self.root.features.extrudeFeatures
        ein = extrudes.createInput(coll, ops[op])
        if symmetric:
            ein.setSymmetricExtent(_vi(distance), False)
        else:
            ein.setDistanceExtent(False, _vi(distance))
        if op != "new":
            ein.participantBodies = [self.bodies[body]]
        feature = extrudes.add(ein)
        feature.name = name
        if op == "new":
            new_body = feature.bodies.item(0)
            new_body.name = body
            self.bodies[body] = new_body
        return feature

    def fillet_side_edges(self, feature, groups, name):
        """Round the edges between side faces that run along the extrusion direction."""
        side = [feature.sideFaces.item(i) for i in range(feature.sideFaces.count)]
        tokens = set(f.entityToken for f in side)
        found = []
        for face in side:
            for edge in face.edges:
                line = adsk.core.Line3D.cast(edge.geometry)
                if line is None:
                    continue
                if not all(f.entityToken in tokens for f in edge.faces):
                    continue
                if edge.entityToken in [e.entityToken for e in found]:
                    continue
                found.append(edge)
        if not found or not any(radius for radius, _ in groups):
            return
        fillets = self.root.features.filletFeatures
        fin = fillets.createInput()
        if len(groups) == 1:
            sets = [(groups[0][0], found)]
        else:
            # Outer loop edges lie farther from the profile centre than inner ones.
            dist = {}
            for e in found:
                mid = e.pointOnEdge
                dist[e.entityToken] = abs(mid.x) + abs(mid.y)
            cut = (max(dist.values()) + min(dist.values())) / 2
            sets = [(groups[0][0], [e for e in found if dist[e.entityToken] >= cut]),
                    (groups[1][0], [e for e in found if dist[e.entityToken] < cut])]
        added = False
        for radius, edges in sets:
            if not radius or not edges:
                continue
            coll = adsk.core.ObjectCollection.create()
            for e in edges:
                coll.add(e)
            try:
                fin.edgeSetInputs.addConstantRadiusEdgeSet(
                    coll, _vi(_at_least(self.design, radius)), True)
            except AttributeError:
                fin.addConstantRadiusEdgeSet(coll, _vi(_at_least(self.design, radius)), True)
            added = True
        if added:
            fillets.add(fin).name = name

    # -- features -----------------------------------------------------------
    def rrect(self, f):
        xy = self.root.xYConstructionPlane
        sketch = self.sketch_on(self.plane(xy, f["z"]), f["name"] + " sketch")
        z = f["z"][1] * CM
        origin = adsk.core.Point3D.create(0, 0, z)
        loops = [(f["hw"], f["hd"], f["r"])]
        if f.get("inner"):
            loops.append((f["inner"]["hw"], f["inner"]["hd"], f["inner"]["r"]))
        for hw, hd, _ in loops:
            self.rect(sketch, origin, ("0 mm", "0 mm", "0 mm"),
                      (2 * hw[1] * CM, 2 * hd[1] * CM, 0),
                      ("2 * ({})".format(hw[0]), "2 * ({})".format(hd[0]), "0 mm"))
        want = 2 if f.get("inner") else 1
        profiles = [p for p in sketch.profiles if p.profileLoops.count == want]
        profiles.sort(key=lambda p: -p.areaProperties().area)
        feature = self.extrude(sketch, profiles[:1], f["op"], f["distance"][0],
                               f["body"], name=f["name"])
        groups = [((loop[2] or [None])[0], None) for loop in loops]
        self.fillet_side_edges(feature, groups, f["name"] + " corners")

    def box(self, f):
        xy = self.root.xYConstructionPlane
        sketch = self.sketch_on(self.plane(xy, f["z0"]), f["name"] + " sketch")
        center = adsk.core.Point3D.create(f["x"][1] * CM, f["y"][1] * CM, f["z0"][1] * CM)
        self.rect(sketch, center, (f["x"][0], f["y"][0], "0 mm"),
                  (f["lx"][1] * CM, f["ly"][1] * CM, 0), (f["lx"][0], f["ly"][0], "0 mm"))
        profiles = [p for p in sketch.profiles if p.profileLoops.count == 1]
        self.extrude(sketch, profiles[:1], f["op"], f["lz"][0], f["body"], name=f["name"])

    def cyl(self, f):
        xy = self.root.xYConstructionPlane
        sketch = self.sketch_on(self.plane(xy, f["z0"]), f["name"] + " sketch")
        center = adsk.core.Point3D.create(f["x"][1] * CM, f["y"][1] * CM, f["z0"][1] * CM)
        anchor = self.anchor(sketch, center, self.axis_exprs(sketch, (f["x"][0], f["y"][0], "0 mm")))
        circle = sketch.sketchCurves.sketchCircles.addByCenterRadius(anchor, f["d"][1] * CM / 2)
        loc = anchor.geometry
        dim = sketch.sketchDimensions.addDiameterDimension(
            circle, adsk.core.Point3D.create(loc.x + f["d"][1] * CM, loc.y, 0))
        dim.parameter.expression = f["d"][0]
        self.extrude(sketch, [sketch.profiles.item(0)], f["op"], f["h"][0], f["body"],
                     name=f["name"])

    def wall_cut(self, f):
        face = f["face"]
        base = self.root.xZConstructionPlane if face in ("front", "back") else self.root.yZConstructionPlane
        normal = base.geometry.normal
        world_sign = -1 if face in ("front", "left") else 1
        axis_value = normal.y if face in ("front", "back") else normal.x
        sign = world_sign * (1 if axis_value > 0 else -1)
        offset = [f["offset"][0] if sign > 0 else "-({})".format(f["offset"][0]), sign * f["offset"][1]]
        sketch = self.sketch_on(self.plane(base, offset), f["name"] + " sketch")
        half = f["offset"][1] * CM * world_sign
        u, z = f["u"][1] * CM, f["z"][1] * CM
        if face in ("front", "back"):
            center = adsk.core.Point3D.create(u, half, z)
            center_exprs = (f["u"][0], "0 mm", f["z"][0])
            size = (f["w"][1] * CM, 0, f["h"][1] * CM)
            size_exprs = (f["w"][0], "0 mm", f["h"][0])
        else:
            center = adsk.core.Point3D.create(half, u, z)
            center_exprs = ("0 mm", f["u"][0], f["z"][0])
            size = (0, f["w"][1] * CM, f["h"][1] * CM)
            size_exprs = ("0 mm", f["w"][0], f["h"][0])
        if f["shape"] == "circle" and abs(f["w"][1] - f["h"][1]) < 1e-9:
            anchor = self.anchor(sketch, center, self.axis_exprs(sketch, center_exprs))
            circle = sketch.sketchCurves.sketchCircles.addByCenterRadius(anchor, f["w"][1] * CM / 2)
            loc = anchor.geometry
            sketch.sketchDimensions.addDiameterDimension(
                circle, adsk.core.Point3D.create(loc.x + f["w"][1] * CM, loc.y, 0)
            ).parameter.expression = f["w"][0]
        elif f["shape"] in ("circle", "hex"):
            c = sketch.modelToSketchSpace(center)
            a = f["w"][1] * CM / 2
            b = f["h"][1] * CM / 2
            horizontal_is_u = self.axis_exprs(sketch, center_exprs)[0] == f["u"][0]
            ua, vb = (a, b) if horizontal_is_u else (b, a)
            if f["shape"] == "circle":
                major = adsk.core.Point3D.create(c.x + ua, c.y, 0) if ua >= vb else adsk.core.Point3D.create(c.x, c.y + vb, 0)
                minor = adsk.core.Point3D.create(c.x, c.y + vb, 0) if ua >= vb else adsk.core.Point3D.create(c.x + ua, c.y, 0)
                sketch.sketchCurves.sketchEllipses.add(adsk.core.Point3D.create(c.x, c.y, 0), major, minor)
            else:
                pts = [(a, 0), (a / 2, b), (-a / 2, b), (-a, 0), (-a / 2, -b), (a / 2, -b)]
                if not horizontal_is_u:
                    pts = [(y, x) for x, y in pts]
                lines = sketch.sketchCurves.sketchLines
                corners = [adsk.core.Point3D.create(c.x + px, c.y + py, 0) for px, py in pts]
                first = lines.addByTwoPoints(corners[0], corners[1])
                prev = first.endSketchPoint
                for point in corners[2:]:
                    prev = lines.addByTwoPoints(prev, point).endSketchPoint
                lines.addByTwoPoints(prev, first.startSketchPoint)
        else:
            self.rect(sketch, center, center_exprs, size, size_exprs)
        profiles = sorted(sketch.profiles, key=lambda p: -p.areaProperties().area)
        feature = self.extrude(sketch, profiles[:1], "cut", f["depth"][0], f["body"],
                               symmetric=True, name=f["name"])
        if f["shape"] == "rounded" and f.get("r"):
            self.fillet_side_edges(feature, [(f["r"][0], None)], f["name"] + " corners")

    def build(self):
        self.parameters()
        for feature in MODEL["features"]:
            getattr(self, feature["kind"])(feature)


def run(context):
    app = adsk.core.Application.get()
    ui = app.userInterface
    try:
        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
        design.fusionUnitsManager.distanceDisplayUnits = adsk.fusion.DistanceUnits.MillimeterDistanceUnits
        Builder(design).build()
        message = "Box built. Edit it under Modify > Change Parameters."
        if MODEL["notes"]:
            message += "\n\n" + "\n".join(MODEL["notes"])
        ui.messageBox(message, "Orca Box Studio")
    except Exception:
        ui.messageBox("Orca Box Studio could not build the box:\n" + traceback.format_exc())
'''


def fusion_script_text(model: dict[str, Any]) -> str:
    header = (
        '"""Orca Box Studio parametric box for Autodesk Fusion.\n\n'
        "Run it from Utilities > Add-Ins > Scripts and Add-Ins (add this folder with +).\n"
        "It opens a new parametric design; edit the box under Modify > Change Parameters.\n"
        '"""\n'
    )
    # pformat writes plain Python literals (repr of every string), so no box
    # name can break out of the embedded model.
    payload = pprint.pformat(json.loads(json.dumps(model)), indent=1, width=100, sort_dicts=False)
    return header + "\nMODEL = " + payload + "\n" + _FUSION_RUNTIME


def write_fusion_script(folder: str | Path, raw: dict[str, Any] | None) -> dict[str, Any]:
    """Write a Fusion script folder: <folder>/<name>.py plus its manifest."""
    model = build_cad_model(raw)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stem = folder.name
    (folder / (stem + ".py")).write_text(fusion_script_text(model), encoding="utf-8")
    manifest = {
        "autodeskProduct": "Fusion",
        "type": "script",
        "author": "Orca Box Studio",
        "description": {"": "Rebuilds the box '" + model["name"] + "' with editable user parameters."},
        "supportedOS": "windows|mac",
        "editEnabled": True,
    }
    (folder / (stem + ".manifest")).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return model

