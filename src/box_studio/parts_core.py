"""Shared contract of the Functional Parts designer.

A part definition is a plain dict.  Everything the designer needs (form, checks,
preview, export, saving, translation) is generated from it, so adding a part means
adding one module with definitions and listing it in ``parts_library.py``:

    {
      "id": "coat_hook",              unique, lower case
      "family": "Hooks",              heading in the part picker
      "name": "Coat hook", "hint": "One line shown under the name.",
      "icon": '<path d="..."/>',      SVG content, viewBox 0 0 48 48, optional
      "fields": [...],                see FIELD_TYPES
      "check": fn(params) -> {"errors": [], "warnings": [], "facts": [(label, value)]},
      "build": fn(params) -> [fp_item(...), ...],
      "slicer": {"wall_loops": "5"},  optional process settings for "Send to OrcaSlicer"
      "actions": [{"id", "label", "run": fn(params, box_params) -> {key: value}}],  optional
      "presets": [{"name": "M4", "params": {...}}],                                optional
    }

``check`` and ``build`` always receive complete, type-checked params.  ``build`` is
only called when ``check`` returns no errors.  Messages and labels are English; use
``fp_msg("Wall must be at least {n} mm.", n=2)`` when a text contains a value.
Translations live beside the definitions as {"English": {"de": "...", ...}}.
"""

from __future__ import annotations

import copy
import json
import math
from typing import Any

import numpy as np

from .mesh_generator import MeshData

FIELD_TYPES = ("number", "integer", "toggle", "select", "text", "custom")
FP_LANGUAGES = ("pt", "es", "it", "fr", "de", "ja", "ru", "cs", "zh")
FP_CUSTOM_LIMIT = 400_000


def fp_msg(text: str, **values: Any) -> dict[str, Any]:
    """A translatable message whose {placeholders} are filled after translation."""
    return {"text": text, "values": {k: (f"{v:g}" if isinstance(v, float) else str(v)) for k, v in values.items()}}


def fp_plain(message: Any) -> str:
    """English text of a message made by fp_msg (or of a plain string)."""
    if isinstance(message, dict):
        text = str(message["text"])
        for key, value in message.get("values", {}).items():
            text = text.replace("{" + key + "}", value)
        return text
    return str(message)


def fp_defaults(definition: dict[str, Any]) -> dict[str, Any]:
    return {f["key"]: copy.deepcopy(f["default"]) for f in definition["fields"]}


def fp_normalize(definition: dict[str, Any], raw: dict[str, Any] | None) -> dict[str, Any]:
    """Complete, type-checked params.  Out-of-range numbers are clamped."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {}
    for f in definition["fields"]:
        key, kind, default = f["key"], f.get("type", "number"), f["default"]
        value = raw.get(key, default)
        if kind in ("number", "integer"):
            try:
                value = float(value)
            except (TypeError, ValueError):
                value = float(default)
            if not math.isfinite(value):
                value = float(default)
            value = min(float(f.get("max", math.inf)), max(float(f.get("min", -math.inf)), value))
            value = int(round(value)) if kind == "integer" else round(value, 4)
        elif kind == "toggle":
            value = value if isinstance(value, bool) else bool(default)
        elif kind == "select":
            allowed = [o[0] for o in f["options"]]
            value = value if value in allowed else default
        elif kind == "text":
            value = str(value if value is not None else "")[: int(f.get("max_length", 200))]
        elif kind == "custom":
            try:
                if len(json.dumps(value)) > int(f.get("max_bytes", FP_CUSTOM_LIMIT)):
                    raise ValueError
            except (TypeError, ValueError):
                value = default
            value = copy.deepcopy(value)
        else:
            raise ValueError(f"Unknown field type: {kind}")
        out[key] = value
    return out


def fp_mesh(vertices, triangles, part: str = "", error: float = 0.0) -> MeshData:
    """MeshData from plain arrays (outward triangles, millimetres)."""
    v = np.asarray(vertices, dtype=np.float32)
    t = np.asarray(triangles, dtype=np.int32)
    tri = v[t].astype(np.float64)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    length = np.linalg.norm(n, axis=1)
    volume = float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6000)
    lo, hi = v.min(axis=0), v.max(axis=0)
    return MeshData(v, t, (n / np.maximum(length, 1e-30)[:, None]).astype(np.float32),
                    {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                    volume, part, error)


def fp_transform(mesh: MeshData, matrix) -> MeshData:
    """Rigid copy of a mesh (4x4 matrix, rotation and translation only)."""
    m = np.asarray(matrix, dtype=float)
    v = np.asarray(mesh.vertices, dtype=float) @ m[:3, :3].T + m[:3, 3]
    return fp_mesh(v, mesh.triangles, mesh.part, mesh.interface_error_mm)


def fp_pose(rx: float = 0, ry: float = 0, rz: float = 0, move=(0, 0, 0)) -> np.ndarray:
    """4x4 pose: rotate about X, then Y, then Z (degrees), then move."""
    a, b, c = (math.radians(x) for x in (rx, ry, rz))
    x = np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
    y = np.array([[math.cos(b), 0, math.sin(b)], [0, 1, 0], [-math.sin(b), 0, math.cos(b)]])
    z = np.array([[math.cos(c), -math.sin(c), 0], [math.sin(c), math.cos(c), 0], [0, 0, 1]])
    out = np.eye(4)
    out[:3, :3] = z @ y @ x
    out[:3, 3] = move
    return out


def fp_on_bed(mesh: MeshData) -> MeshData:
    """Same mesh, lowest point at z = 0 and centred in XY."""
    lo, hi = np.array(mesh.bounds_mm["min"]), np.array(mesh.bounds_mm["max"])
    return fp_transform(mesh, fp_pose(move=(-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2])))


def fp_item(name: str, mesh: MeshData, *, count: int = 1, assembled=None, reference: bool = False,
            inlays=(), shells: int = 1, motion: dict[str, Any] | None = None,
            color: str | None = None) -> dict[str, Any]:
    """One output of ``build``.

    mesh       in print orientation, resting on z = 0.
    count      copies to print.
    assembled  4x4 pose from print orientation to the assembled preview; a list of
               poses shows several copies.  None: not moved.
    reference  shown in the assembled preview only, never exported (a phone, a desk).
    inlays     [(name, mesh)] volumes of the same object, printed with filament 2.
    shells     separate closed shells the mesh is made of (2 for a print-in-place hinge).
    motion     {"type": "rotate" | "slide", "origin", "axis", "range": [from, to],
               "start": 0..1} in the assembled pose; adds a closed-to-open slider.
               {"type": "steps", "steps": [4x4, ...]} shows fixed positions instead, each
               a matrix applied on top of the assembled pose.
    color      "#rrggbb" for the preview.
    """
    return {"name": name, "mesh": mesh, "count": max(1, int(count)), "assembled": assembled,
            "reference": bool(reference), "inlays": list(inlays), "shells": int(shells),
            "motion": motion, "color": color}


def fp_public_definition(d: dict[str, Any]) -> dict[str, Any]:
    """The JSON part of a definition, sent to the page."""
    out = {k: copy.deepcopy(d.get(k)) for k in ("id", "family", "name", "hint", "icon", "fields", "presets")}
    out["actions"] = [{"id": a["id"], "label": a["label"]} for a in d.get("actions", [])]
    out["defaults"] = fp_defaults(d)
    return out


def fp_definition_texts(d: dict[str, Any]) -> set[str]:
    """Every English text of a definition that the page shows (for translation tests)."""
    texts = {d["family"], d["name"], d.get("hint", "")}
    for f in d["fields"]:
        texts |= {f["label"], f.get("group", ""), f.get("hint", "")}
        if not f.get("literal_options"):
            texts |= {str(o[1]) for o in f.get("options", ())}
    texts |= {a["label"] for a in d.get("actions", ())}
    texts |= {p["name"] for p in d.get("presets") or () if not p.get("literal")}
    return {t for t in texts if t and any(c.isalpha() for c in t)}


def fp_texts(rows: str) -> dict[str, dict[str, str]]:
    """Translations from lines "English | pt | es | it | fr | de | ja | ru | cs | zh"."""
    out = {}
    for line in rows.strip().splitlines():
        cells = [c.strip() for c in line.split("|")]
        if len(cells) != 1 + len(FP_LANGUAGES):
            raise ValueError(f"Translation row needs {1 + len(FP_LANGUAGES)} cells: {line}")
        out[cells[0]] = dict(zip(FP_LANGUAGES, cells[1:]))
    return out
