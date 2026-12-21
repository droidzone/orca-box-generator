"""Typography & Graphics Studio: design objects placed on part faces.

A design object (text today) lives outside the box parameters so editing it
never regenerates the box body: the controller applies the objects of a part
to that part's cached canonical mesh. Each object is laid out from real glyph
outlines, united into clean regions and merged into the selected flat face as
emboss, engrave or flush inlay geometry. Problems are reported per object so
the box keeps rendering while the user moves the text somewhere valid.
"""

from __future__ import annotations

import copy
import json
import math
import re
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .typography_fonts import BUNDLED_FAMILY, FontError, FontRegistry
from .typography_geometry import (
    ArtworkError,
    available_thickness,
    build_artwork,
    find_face,
    flatten_path,
    merge_artwork_into_face,
    mesh_is_closed,
)

MAX_OBJECTS = 32
OPERATIONS = ("emboss", "engrave", "inlay")
PT_MM = 25.4 / 72.0

DEFAULT_TEXT_OBJECT = {
    "id": "",
    "kind": "text",
    "name": "",
    "visible": True,
    "text": "TEXT",
    "font_family": BUNDLED_FAMILY,
    "font_style": "",
    "bold": False,
    "italic": False,
    "size": 8.0,
    "size_unit": "mm",
    "depth": 0.6,
    "operation": "emboss",
    "separate": True,  # raised text as its own part (second filament)
    "tracking": 0.0,
    "line_spacing": 1.2,
    "align": "center",
    "rotation": 0.0,
    "direction": "horizontal",
    "color": "#f2f2f2",
    "part": "base",
    "normal": [0.0, -1.0, 0.0],
    "u": 0.0,
    "v": 0.0,
    # Surface point and normal where the text was placed (part coordinates).
    # Used when the text does not sit on one flat area: it then wraps
    # around a cylinder or follows the surface (typography_surface).
    "anchor": None,
    "anchor_normal": None,
    # Shape objects (kind "shape", typography_shapes): one outline or a pattern.
    "shape": "circle",
    "shape_height": 8.0,
    "corner": 1.0,
    "star_points": 5,
    "shape_rotation": 0.0,
    "keep_aspect": True,
    "contours": None,
    "pattern": "single",
    "area_width": 40.0,
    "area_height": 30.0,
    "area_shape": "rect",
    "gap": 2.0,
    "invert": False,
}

_REGISTRY: FontRegistry | None = None


def set_font_registry(registry: FontRegistry) -> None:
    global _REGISTRY
    _REGISTRY = registry


def font_registry() -> FontRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = FontRegistry(scan_system=False)
    return _REGISTRY


def _num(value, default, lo, hi):
    try:
        out = float(value) if not isinstance(value, bool) else default
    except (TypeError, ValueError):
        out = default
    if not math.isfinite(out):
        out = default
    return min(hi, max(lo, out))


def normalize_design_objects(raw: Any) -> list[dict[str, Any]]:
    """Clamp every field; drop entries that are not objects."""
    items = raw if isinstance(raw, list) else []
    out = []
    seen = set()
    for index, item in enumerate(items[:MAX_OBJECTS]):
        if not isinstance(item, dict):
            continue
        o = copy.deepcopy(DEFAULT_TEXT_OBJECT)
        for key in o:
            if key in item:
                o[key] = copy.deepcopy(item[key])
        oid = re.sub(r"[^A-Za-z0-9_-]", "", str(o["id"]))[:40] or "obj%d" % (index + 1)
        while oid in seen:
            oid += "x"
        seen.add(oid)
        o["id"] = oid
        o["kind"] = "shape" if item.get("kind") == "shape" else "text"
        o["name"] = str(o["name"])[:80]
        o["visible"] = o["visible"] is not False
        o["separate"] = o["separate"] is not False
        text = str(o["text"]).replace("\r\n", "\n").replace("\r", "\n")
        o["text"] = "\n".join(text.split("\n")[:12])[:500]
        o["font_family"] = str(o["font_family"])[:120] or BUNDLED_FAMILY
        o["font_style"] = str(o["font_style"])[:80]
        o["bold"] = o["bold"] is True
        o["italic"] = o["italic"] is True
        o["size_unit"] = "pt" if o["size_unit"] == "pt" else "mm"
        o["size"] = _num(o["size"], 8.0, 1.0, 200.0) if o["size_unit"] == "mm" else _num(o["size"], 24.0, 3.0, 560.0)
        o["depth"] = _num(o["depth"], 0.6, 0.2, 5.0)
        o["operation"] = o["operation"] if o["operation"] in OPERATIONS else "emboss"
        o["tracking"] = _num(o["tracking"], 0.0, -5.0, 20.0)
        o["line_spacing"] = _num(o["line_spacing"], 1.2, 0.6, 3.0)
        o["align"] = o["align"] if o["align"] in ("left", "center", "right") else "center"
        o["rotation"] = _num(o["rotation"], 0.0, -360.0, 360.0)
        o["direction"] = "vertical" if o["direction"] == "vertical" else "horizontal"
        color = str(o["color"])
        o["color"] = color.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else "#f2f2f2"
        o["part"] = re.sub(r"[^a-z_]", "", str(o["part"]))[:20] or "base"
        normal = o["normal"] if isinstance(o["normal"], list) and len(o["normal"]) == 3 else [0, -1, 0]
        nv = np.array([_num(c, 0.0, -1.0, 1.0) for c in normal])
        length = float(np.linalg.norm(nv))
        nv = nv / length if length > 1e-6 else np.array([0.0, -1.0, 0.0])
        # Snap near-axis normals so tiny float drift never changes the face.
        for axis in range(3):
            if abs(abs(nv[axis]) - 1.0) < 1e-3:
                nv = np.zeros(3)
                nv[axis] = 1.0 if normal[axis] > 0 else -1.0
        o["normal"] = [round(float(c), 6) for c in nv]
        o["u"] = round(_num(o["u"], 0.0, -400.0, 400.0), 4)
        o["v"] = round(_num(o["v"], 0.0, -400.0, 400.0), 4)
        anchor = o["anchor"]
        if isinstance(anchor, list) and len(anchor) == 3:
            o["anchor"] = [round(_num(c, 0.0, -2000.0, 2000.0), 4) for c in anchor]
            an = o["anchor_normal"]
            an = np.array([_num(c, 0.0, -1.0, 1.0) for c in an]) if isinstance(an, list) and len(an) == 3 else nv
            length = float(np.linalg.norm(an))
            o["anchor_normal"] = [round(float(c), 6) for c in (an / length if length > 1e-6 else nv)]
        else:
            o["anchor"] = None
            o["anchor_normal"] = None
        _normalize_shape(o)
        out.append(o)
    return out


def _normalize_shape(o):
    from .typography_shapes import AREA_SHAPES, PATTERNS, SHAPES, normalize_contours

    if o["kind"] != "shape":
        for key in ("contours",):
            o[key] = None
        return
    o["shape"] = o["shape"] if o["shape"] in SHAPES else "circle"
    if o["size_unit"] != "mm":
        o["size_unit"] = "mm"
        o["size"] = _num(o["size"], 8.0, 0.5, 200.0)
    o["size"] = _num(o["size"], 8.0, 0.5, 200.0)
    o["shape_height"] = _num(o["shape_height"], o["size"], 0.5, 200.0)
    o["corner"] = _num(o["corner"], 1.0, 0.0, 100.0)
    o["star_points"] = int(_num(o["star_points"], 5, 3, 24))
    o["shape_rotation"] = _num(o["shape_rotation"], 0.0, -360.0, 360.0)
    o["keep_aspect"] = o["keep_aspect"] is not False
    o["contours"] = normalize_contours(o["contours"]) if o["shape"] == "custom" else None
    if o["shape"] == "custom" and not o["contours"]:
        o["shape"] = "circle"
    o["pattern"] = o["pattern"] if o["pattern"] in PATTERNS else "single"
    o["area_width"] = _num(o["area_width"], 40.0, 1.0, 400.0)
    o["area_height"] = _num(o["area_height"], 30.0, 1.0, 400.0)
    o["area_shape"] = o["area_shape"] if o["area_shape"] in AREA_SHAPES else "rect"
    o["gap"] = _num(o["gap"], 2.0, 0.2, 100.0)
    o["invert"] = o["invert"] is True


def shape_object(contours, name="", size_mm=20.0, **fields):
    """A design object for outlines from an importer or the symbol set.

    ``contours``: closed loops in mm (see typography_shapes for the format).
    Pass part/normal/u/v/anchor/operation etc. in ``fields``.
    """
    from .typography_shapes import normalize_contours

    loops = normalize_contours(contours)
    if not loops:
        raise ArtworkError("empty", "Nothing to place: the shape has no outline.")
    pts = np.vstack([np.asarray(l, dtype=float) for l in loops])
    span = pts.max(axis=0) - pts.min(axis=0)
    width = float(size_mm)
    height = float(size_mm) * float(span[1]) / max(float(span[0]), 1e-6)
    raw = {"kind": "shape", "shape": "custom", "contours": loops, "name": str(name)[:80],
           "size": width, "shape_height": height, "keep_aspect": True}
    raw.update(fields)
    return normalize_design_objects([raw])[0]


def _drawable(o):
    return o["kind"] == "shape" or bool(o["text"].strip())


def objects_for_part(objects, part):
    return [o for o in objects if o["part"] == part and o["visible"] and _drawable(o)]


def objects_key(objects) -> str:
    return json.dumps(objects, sort_keys=True)


# ---------------------------------------------------------------------------
# layout


@dataclass
class TextLayout:
    loops: list[np.ndarray]
    missing: list[str] = field(default_factory=list)
    font: str = ""
    box: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)


def layout_text(obj: dict[str, Any], registry: FontRegistry | None = None,
                tolerance_mm: float = 0.01) -> TextLayout:
    registry = registry or font_registry()
    face = registry.resolve(obj["font_family"], obj["font_style"] or None, obj["bold"], obj["italic"])
    try:
        font = registry.font(face)
    except (FontError, OSError) as exc:
        raise ArtworkError("font", "The font could not be read: {reason}", reason=str(exc))
    upm = font.units_per_em
    if obj["size_unit"] == "pt":
        scale = obj["size"] * PT_MM / upm
    else:
        scale = obj["size"] / max(1, font.cap_height)
    cap = font.cap_height * scale
    line_height = (font.ascender - font.descender + font.line_gap) * scale * obj["line_spacing"]
    tracking = obj["tracking"]
    tol = tolerance_mm / scale
    placements = []  # (glyph, x, y) in mm before centring
    missing = []
    lines = obj["text"].split("\n")
    vertical = obj["direction"] == "vertical"
    widths = []
    if vertical:
        step = cap * 1.35 * obj["line_spacing"] + tracking
        for column, line in enumerate(lines):
            x_col = column * line_height
            for k, ch in enumerate(line):
                if ch.isspace():
                    continue
                g = font.glyph_index(ord(ch))
                if g == 0:
                    missing.append(ch)
                    continue
                adv = font.advance(g) * scale
                placements.append((g, x_col - adv / 2, -k * step))
        rows = max((len(l) for l in lines), default=1)
        box = (-line_height / 2, -(rows - 1) * step, (len(lines) - 1) * line_height + line_height / 2, cap)
    else:
        for row, line in enumerate(lines):
            x = 0.0
            prev = None
            row_items = []
            for ch in line:
                g = font.glyph_index(ord(ch))
                if g == 0 and not ch.isspace():
                    missing.append(ch)
                    prev = None
                    continue
                if prev is not None:
                    x += font.kerning(prev, g) * scale
                if not ch.isspace():
                    row_items.append((g, x))
                x += font.advance(g) * scale + tracking
                prev = g
            width = max(0.0, x - tracking) if line else 0.0
            widths.append(width)
            shift = {"left": 0.0, "center": -width / 2, "right": -width}[obj["align"]]
            for g, gx in row_items:
                placements.append((g, gx + shift, -row * line_height))
        maxw = max(widths) if widths else 0.0
        x_lo = {"left": 0.0, "center": -maxw / 2, "right": -maxw}[obj["align"]]
        box = (x_lo, -(len(lines) - 1) * line_height, x_lo + maxw, cap)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    theta = math.radians(obj["rotation"])
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    loops = []
    for g, gx, gy in placements:
        path = font.glyph_path(g)
        if not path:
            continue
        ox, oy = gx - cx, gy - cy

        def transform(x, y, ox=ox, oy=oy):
            px, py = x * scale + ox, y * scale + oy
            return (px * cos_t - py * sin_t, px * sin_t + py * cos_t)

        loops.extend(flatten_path(path, transform, tol))
    half_w, half_h = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
    return TextLayout(loops, sorted(set(missing)), face["family"] + " " + face["style"],
                      (-half_w, -half_h, half_w, half_h))


def layout_object(obj, registry=None):
    """Text or shape outlines (mm, centred) for one design object."""
    if obj.get("kind") == "shape":
        from .typography_shapes import layout_shape

        loops, box = layout_shape(obj)
        return TextLayout(loops, [], "", box)
    return layout_text(obj, registry)


def object_label(o):
    if o["name"]:
        return o["name"]
    if o.get("kind") == "shape":
        return o["shape"].replace("_", " ").capitalize()
    return o["text"].split("\n")[0]


# ---------------------------------------------------------------------------
# applying objects to a part mesh


@dataclass
class ObjectReport:
    id: str
    ok: bool = True
    code: str = ""
    message: str = ""
    values: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    depth_used: float | None = None
    plane: dict | None = None
    outline: list | None = None
    surface: dict | None = None  # curved placement (typography_surface.SurfaceMap)

    def as_dict(self):
        return {
            "id": self.id, "ok": self.ok, "code": self.code, "message": self.message,
            "values": self.values, "warnings": self.warnings, "depth_used": self.depth_used,
            "plane": self.plane, "outline": self.outline, "surface": self.surface,
        }


def _outline_for_ui(artwork, limit=6000):
    """Loops relative to the anchor, rounded, capped for transport.

    The page uses them for the selection box and hit test, so a large pattern
    keeps every loop, simplified (down to its bounding box) to fit the cap.
    """
    loops = [np.asarray(l) for l in artwork.loops if len(l)]
    sizes = [min(len(l), 400) for l in loops]
    boxes_only = sum(sizes) > limit
    out = []
    for loop, size in zip(loops, sizes):
        if boxes_only:
            lo, hi = loop.min(axis=0), loop.max(axis=0)
            pts = [(lo[0], lo[1]), (hi[0], lo[1]), (hi[0], hi[1]), (lo[0], hi[1])]
        else:
            pts = loop[::max(1, int(math.ceil(len(loop) / size)))]
        out.append([[round(float(x), 3), round(float(y), 3)] for x, y in pts])
    return out


def apply_design_objects(mesh, part: str, objects: list[dict[str, Any]],
                         registry: FontRegistry | None = None, line_width: float = 0.42,
                         bed_normal=None):
    """Return (vertices, triangles, inlays, reports) for one part.

    ``inlays`` is a list of (object, vertices, triangles). Objects that cannot
    be placed are skipped and reported; the remaining geometry stays closed.
    """
    V = np.asarray(mesh.vertices, dtype=float)
    T = np.asarray(mesh.triangles, dtype=np.int64)
    N = np.asarray(mesh.face_normals, dtype=float)
    center = (V.min(axis=0) + V.max(axis=0)) / 2
    bed = None
    if bed_normal is not None:
        bed = np.asarray(bed_normal, dtype=float)
        bed = bed / (np.linalg.norm(bed) or 1.0)
        bed_level = float((V @ bed).max())
    inlays = []
    overlays = []
    reports = []
    for obj in objects:
        report = ObjectReport(obj["id"])
        reports.append(report)
        try:
            layout = layout_object(obj, registry)
            if layout.missing:
                report.warnings.append({"code": "missing_glyphs", "values": {"chars": "".join(layout.missing[:20])}})
            if not layout.loops:
                raise ArtworkError("empty", "Nothing to place: the text has no visible outlines.")
            local = build_artwork(layout.loops, min_feature_mm=line_width)
            report.outline = _outline_for_ui(local)
            if local.thin_area_fraction > 0.03:
                report.warnings.append({"code": "thin_strokes", "values": {"width": round(line_width, 2)}})
            try:
                V, T, N = _place_flat(V, T, N, obj, local, report, center, bed, bed_level if bed is not None else 0.0,
                                      inlays, overlays)
            except ArtworkError as exc:
                if obj["anchor"] is None or exc.code not in _CURVED_FALLBACK:
                    raise
                report.plane = None
                report.warnings = [w for w in report.warnings if w["code"] in ("missing_glyphs", "thin_strokes")]
                V, T, N = _place_curved(V, T, N, obj, layout, line_width, report, inlays, overlays)
        except ArtworkError as exc:
            report.ok = False
            report.code = exc.code
            report.message = exc.template
            report.values = exc.values
    return V, T, N, inlays, reports, overlays


_CURVED_FALLBACK = ("not_flat", "off_face", "no_face")


def _place_flat(V, T, N, obj, local, report, center, bed, bed_level, inlays, overlays):
    offset = np.array([obj["u"], obj["v"]])
    for region_loop in local.loops:
        region_loop += offset
    local.bounds = (local.bounds[0] + offset[0], local.bounds[1] + offset[1],
                    local.bounds[2] + offset[0], local.bounds[3] + offset[1])
    plane, UV, W = find_face(V, T, N, obj["normal"], offset, center)
    report.plane = {
        "origin": [float(c) for c in plane.to3d(np.zeros((1, 2)), [0.0])[0]],
        "u": plane.u.tolist(), "v": plane.v.tolist(), "n": plane.n.tolist(),
        "region": [round(b, 4) for b in plane.region_bounds],
    }
    depth = obj["depth"]
    if obj["operation"] in ("engrave", "inlay"):
        lo = np.array(local.bounds[:2])
        hi = np.array(local.bounds[2:])
        gx = np.linspace(lo[0], hi[0], max(2, int((hi[0] - lo[0]) / 0.5) + 1))
        gy = np.linspace(lo[1], hi[1], max(2, int((hi[1] - lo[1]) / 0.5) + 1))
        grid = np.array(np.meshgrid(gx, gy)).reshape(2, -1).T
        samples = np.vstack([grid] + [l for l in local.loops])
        thickness = float(available_thickness(V, T, plane, UV, W, samples).min())
        keep = max(0.6, 0.4 * thickness)
        limit = thickness - keep
        if limit < 0.2:
            raise ArtworkError("too_thin", "The wall here is only {thickness} mm thick, too thin to engrave.",
                               thickness=round(thickness, 2))
        if depth > limit:
            report.warnings.append({"code": "depth_capped", "values": {
                "depth": round(limit, 2), "keep": round(keep, 2)}})
            depth = limit
    report.depth_used = round(depth, 3)
    if (bed is not None and obj["operation"] == "emboss" and float(np.dot(plane.n, bed)) > 0.95
            and float(plane.offset) > bed_level - 0.05):
        report.warnings.append({"code": "bed_face", "values": {}})
    V2, T2, inlay, text_count = merge_artwork_into_face(
        V, T, N, plane, UV, W, local, obj["operation"], depth,
        separate=obj["operation"] == "emboss" and obj["separate"])
    V, T = V2, T2
    tri = V[T]
    N = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    lengths = np.linalg.norm(N, axis=1)
    N = N / np.where(lengths > 0, lengths, 1.0)[:, None]
    if inlay is not None:
        inlays.append((obj, inlay[0], inlay[1]))
    elif text_count:
        # Preview-only skin over the raised/recessed letters, in the
        # object's colour; never exported.
        tt = T[-text_count:]
        used, local_t = np.unique(tt, return_inverse=True)
        overlays.append((obj, V[used].copy(), local_t.reshape(-1, 3)))
    return V, T, N


def _place_curved(V, T, N, obj, layout, line_width, report, inlays, overlays):
    """Text that does not sit on one flat area: wrap or project it."""
    from .typography_surface import ENGRAVE_LIFT_MM, SINK_MM, map_text

    art = build_artwork(layout.loops, min_feature_mm=line_width)
    op = obj["operation"]
    depth = obj["depth"]
    ct = map_text(V, T, N, art, obj["anchor"], obj["anchor_normal"] or obj["normal"],
                  measure_thickness=op in ("engrave", "inlay"))
    report.surface = ct.surface.as_dict()
    if op in ("engrave", "inlay") and math.isfinite(ct.thickness):
        keep = max(0.6, 0.4 * ct.thickness)
        limit = ct.thickness - keep
        if limit < 0.2:
            raise ArtworkError("too_thin", "The wall here is only {thickness} mm thick, too thin to engrave.",
                               thickness=round(ct.thickness, 2))
        if depth > limit:
            report.warnings.append({"code": "depth_capped", "values": {
                "depth": round(limit, 2), "keep": round(keep, 2)}})
            depth = limit
    report.depth_used = round(depth, 3)
    if op == "emboss":
        sV, sT = ct.solid(depth, -SINK_MM)
        if obj["separate"]:
            inlays.append((obj, sV, sT))
        else:
            base = len(V)
            V = np.vstack((V, sV))
            T = np.vstack((T, sT + base))
            tri = sV[sT]
            n_new = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            n_new /= np.where(np.linalg.norm(n_new, axis=1) > 0, np.linalg.norm(n_new, axis=1), 1.0)[:, None]
            N = np.vstack((N, n_new))
            overlays.append((obj, sV, sT))
    elif op == "inlay":
        sV, sT = ct.solid(0.0, -depth)
        inlays.append((obj, sV, sT))
    else:
        sV, sT = ct.solid(ENGRAVE_LIFT_MM, -depth)
        inlays.append((obj, sV, sT, "negative_part"))
        overlays.append((obj, *ct.skin()))
    return V, T, N


def mesh_volume_cm3(vertices, triangles):
    tri = np.asarray(vertices, dtype=float)[np.asarray(triangles)]
    return float(np.einsum("ij,ij->i", tri[:, 0], np.cross(tri[:, 1], tri[:, 2])).sum() / 6000.0)


# ---------------------------------------------------------------------------
# controller helpers


def _mesh_data(vertices, triangles, part, error=0.0, normals=None):
    from .mesh_generator import MeshData

    v = np.asarray(vertices, dtype=np.float64)
    t = np.asarray(triangles, dtype=np.int32)
    if normals is None:
        tri = v[t]
        normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        lengths = np.linalg.norm(normals, axis=1)
        normals = normals / np.where(lengths > 0, lengths, 1.0)[:, None]
    lo, hi = v.min(axis=0), v.max(axis=0)
    return MeshData(v, t, normals, {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                    mesh_volume_cm3(v, t), part, error)


def decorate_part(mesh, part, objects, line_width=0.42, registry=None, bed_normal=None):
    """Canonical part mesh + its design objects -> MeshData with extras.

    The returned mesh carries ``inlays`` (name, MeshData, object) exported as
    extra parts, ``overlays`` (preview colour skins) and ``design_reports``.
    """
    V, T, N, inlays, reports, overlays = apply_design_objects(mesh, part, objects, registry, line_width,
                                                              bed_normal)
    out = _mesh_data(V, T, part, getattr(mesh, "interface_error_mm", 0.0), N)
    label = {"base": "Base", "lid": "Lid"}.get(part, part)
    out.inlays = []
    for entry in inlays:
        o, v, t = entry[:3]
        piece = _mesh_data(v, t, part)
        suffix = {"inlay": " inlay)", "engrave": " engraving)"}.get(
            o["operation"], " shape)" if o.get("kind") == "shape" else " text)")
        if len(entry) > 3:
            piece.subtype = entry[3]  # "negative_part": cuts the part in the slicer
        out.inlays.append((object_label(o)[:40] + " (" + label + suffix, piece, o))
    out.overlays = [(o, _mesh_data(v, t, part)) for o, v, t in overlays]
    out.design_reports = [dict(r.as_dict(), part=part) for r in reports]
    vin = np.asarray(mesh.vertices, dtype=float)
    out.canonical_center = ((vin.min(axis=0) + vin.max(axis=0)) / 2).tolist()
    return out


def bed_normal_for(orient):
    """Canonical direction that faces the print bed under ``orient`` (or None)."""
    probe = _mesh_data(np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float),
                       np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]]), "probe")
    try:
        posed = np.asarray(orient(probe).vertices, dtype=float)
    except Exception:
        return None
    R = (posed[1:] - posed[0]).T  # columns: images of the canonical axes
    down = R.T @ np.array([0.0, 0.0, -1.0])
    length = float(np.linalg.norm(down))
    return (down / length).tolist() if length > 1e-9 else None


def orient_with_parts(mesh, orient):
    """Apply a print-pose function to a body and its inlays as one rigid set."""
    inlays = getattr(mesh, "inlays", None)
    if not inlays:
        return orient(mesh)
    from .mesh_generator import combine_meshes

    pieces = [mesh] + [m for _, m, _ in inlays]
    combined = orient(combine_meshes(pieces, mesh.part))
    out = []
    v0 = t0 = 0
    for piece in pieces:
        nv, nt = len(piece.vertices), len(piece.triangles)
        out.append(_mesh_data(combined.vertices[v0:v0 + nv], combined.triangles[t0:t0 + nt] - v0,
                              piece.part, piece.interface_error_mm, combined.face_normals[t0:t0 + nt]))
        v0 += nv
        t0 += nt
    body = out[0]
    for (_, src, _), m in zip(inlays, out[1:]):
        if getattr(src, "subtype", ""):
            m.subtype = src.subtype
    body.inlays = [(name, m, o) for (name, _, o), m in zip(inlays, out[1:])]
    body.design_reports = getattr(mesh, "design_reports", [])
    return body


def font_preview(family, text, bold=False, italic=False, registry=None):
    """SVG path data of ``text`` set in ``family`` (cap height 10)."""
    registry = registry or font_registry()
    obj = normalize_design_objects([{"text": text or "Aa", "font_family": family, "bold": bold,
                                     "italic": italic, "size": 10}])[0]
    obj["text"] = obj["text"].split("\n")[0][:40] or "Aa"
    layout = layout_text(obj, registry, tolerance_mm=0.04)
    parts = []
    xs, ys = [], []
    for loop in layout.loops:
        xs.append(loop[:, 0])
        ys.append(loop[:, 1])
        parts.append("M" + "L".join("%.2f %.2f" % (x, -y) for x, y in loop) + "Z")
    if not parts:
        return {"family": family, "d": "", "box": [0, -10, 10, 10], "missing": layout.missing}
    x = np.concatenate(xs)
    y = -np.concatenate(ys)
    pad = 0.6
    return {"family": family, "d": "".join(parts),
            "box": [round(float(x.min()) - pad, 2), round(float(y.min()) - pad, 2),
                    round(float(np.ptp(x)) + 2 * pad, 2), round(float(np.ptp(y)) + 2 * pad, 2)],
            "missing": layout.missing}
