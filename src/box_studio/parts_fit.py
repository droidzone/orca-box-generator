"""Spaces of the current box, tray or drawer design that an insert can fill."""

from __future__ import annotations

import math
from typing import Any

from .drawer_system import drawer_layout, drawer_system_active
from .internal_trays import enclosure_cavity, tray_layouts

FIT_INSERT_GAP = 0.4  # free space per side between an insert and the walls around it
FIT_MIN_TARGET = 15.0


def _target(kind, number, hx, hy, radius, height):
    width, length = 2 * (hx - FIT_INSERT_GAP), 2 * (hy - FIT_INSERT_GAP)
    if min(width, length) < FIT_MIN_TARGET or height < 3:
        return None
    down = lambda value: math.floor(value * 10 + 1e-6) / 10
    return {
        "kind": kind, "number": number,
        # A slightly larger insert radius always clears the corner it sits in.
        "values": {"width": down(width), "length": down(length),
                   "corner_radius": round(min(max(0.0, radius), width / 2, length / 2), 1),
                   "space_height": down(height)},
    }


def _spans(half, positions, thickness):
    edges = [-half]
    for x in sorted(float(v) for v in positions):
        edges += [x - thickness / 2, x + thickness / 2]
    edges.append(half)
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b > a]


def fit_insert_targets(p: dict[str, Any]) -> list[dict[str, Any]]:
    """Every space of a normalized box design an insert can be sized to.

    ``values`` are insert field values.
    Equal spaces are listed once.
    """
    found = []
    if drawer_system_active(p):
        for item in drawer_layout(p)["drawers"]:
            d = item["drawer"]
            nx, ny = len(d["dividers_x"]) + 1, len(d["dividers_y"]) + 1
            t = d["wall"]
            hx = (d["inner_width"] - (nx - 1) * t) / nx / 2
            hy = (d["inner_depth"] - (ny - 1) * t) / ny / 2
            radius = max(0.0, d["radius"] - t)
            found.append(_target("drawer", item["index"], hx, hy, radius, d["inner_height"]))
    else:
        cavity = enclosure_cavity(p)
        trays = tray_layouts(p)
        top = min([lay["z_bottom"] for lay in trays] + [cavity["top"]])
        t = p["wall_thickness"]
        for a, b in _spans(cavity["ax"], p["dividers_x"], t):
            for c, d in _spans(cavity["ay"], p["dividers_y"], t):
                found.append(_target("box", 1, (b - a) / 2, (d - c) / 2, cavity["radius"], top - cavity["floor"]))
        for lay in trays:
            if not lay["dividers"]:
                n = lay["index"] + 1
                found.append(_target("tray", n, lay["ix"], lay["iy"], lay["inner_radius"], lay["rim"] - lay["z_floor"]))
    out, seen = [], set()
    for target in found:
        if target is None:
            continue
        key = (target["kind"], tuple(target["values"].values()))
        if key not in seen:
            seen.add(key)
            out.append(target)
    return out


def _fit_to(kind):
    def run(params, box_params):
        targets = [t["values"] for t in fit_insert_targets(box_params) if t["kind"] == kind]
        if not targets:
            raise ValueError("The box design that is open has no space of that kind for an insert.")
        # Pressing the button again moves on to the next different space.
        current = [k for k, t in enumerate(targets) if all(abs(params[key] - v) < 1e-6 for key, v in t.items())]
        return targets[(current[0] + 1) % len(targets) if current else 0]
    return run


FIT_ACTIONS: list[dict[str, Any]] = [
    {"id": "fit_box", "label": "Fit to my box", "run": _fit_to("box")},
    {"id": "fit_tray", "label": "Fit to my tray", "run": _fit_to("tray")},
    {"id": "fit_drawer", "label": "Fit to my drawer", "run": _fit_to("drawer")},
]
