"""Threaded containers and matching screw caps as welded, watertight meshes.

Both parts are solids of revolution whose threaded faces are true helicoids from
:mod:`thread_engine`.  Each part is assembled from one closed meridian loop:
plain faces are rings joined by quads; the threaded face is a helix-aligned
sheet stitched column to column, so profile corners (crest/root/flank) are
sampled exactly on every angular column.  Nothing is boolean-merged, so the
result is closed and consistently oriented by construction.

Coordinates: millimetres, +Z up, container bottom at Z = 0.  The canonical lid
pose is the closed (seated) pose, so the assembly is simply both canonical meshes.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

import numpy as np

from .mesh_generator import MeshData, topology_report
from .thread_engine import (
    ThreadError,
    ThreadSpec,
    ThreadSurface,
    describe_profile,
    minimum_radial_gap,
    screw_transform,
    spec_from_dict,
    validate_thread,
)
from .threaded_schema import normalize_tc_params
from .threaded_shapes import GRIP_DEFAULTS, GripPattern, Outline, angular_grid
from .threaded_seal import SealGroove, groove_checks, make_groove, polyline_gap

PART_NAMES = {"container": "Container", "lid": "Screw cap", "gasket": "Gasket", "o_ring": "O-ring"}
EDGE_CHAMFER = 0.6


@dataclass
class TcLayout:
    p: dict[str, Any]
    spec: ThreadSpec
    outline: Outline
    inner_outline: Outline
    r_body: float  # inscribed radius of the outer outline
    r_in: float  # inscribed radius of the cavity
    r_root: float
    r_neck_bore: float
    r_cap: float
    height: float
    bottom: float
    z_shoulder: float
    z_cap_mouth: float
    z_cap_top: float
    z_cone_top: float
    z_cone_bottom: float
    male: ThreadSurface
    female: ThreadSurface
    seal: SealGroove | None = None

    @property
    def skirt_length(self) -> float:
        return self.height - self.z_cap_mouth

    @property
    def effective_engagement(self) -> float:
        s = self.spec
        top = min(self.height - s.lead_in, self.height - self.female.runout)
        bottom = max(self.male.z_start + self.male.runout, self.z_cap_mouth + s.lead_in)
        return max(0.0, top - bottom)

    @property
    def closing_turns(self) -> float:
        """Turns from first thread contact (cap mouth at the rim) to seated."""
        return self.skirt_length / self.spec.lead

    def cavity_volume_ml(self) -> float:
        r_nb = self.r_neck_bore
        theta = np.linspace(0, 2 * math.pi, 2049)
        r_in = self.inner_outline.polar_radius(theta)
        h_body = self.z_cone_bottom - self.bottom
        h_cone = self.z_cone_top - self.z_cone_bottom
        h_neck = self.height - self.z_cone_top
        v = self.inner_outline.area() * h_body
        # Ruled transition: radius interpolates linearly per angle.
        s = np.linspace(0, 1, 41)
        areas = [0.5 * np.trapezoid(((1 - t) * r_in + t * r_nb) ** 2, theta) for t in s]
        v += h_cone * float(np.trapezoid(areas, s))
        v += math.pi * r_nb ** 2 * h_neck
        return v / 1000.0


def body_outline(p: dict[str, Any]) -> Outline:
    shape = p["body_shape"]
    if shape == "round":
        return Outline("round", radius=p["outer_diameter"] / 2)
    if shape in ("rounded_square", "rectangle"):
        hx, hy = p["width"] / 2, p["length"] / 2
        return Outline(shape, hx, hy, corner=min(p["corner_radius"], min(hx, hy)))
    ri = p["outer_diameter"] / 2
    return Outline("polygon", radius=ri, sides=p["polygon_sides"], corner=min(p["corner_radius"], ri))


def tc_layout(raw: dict[str, Any] | None) -> TcLayout:
    p = normalize_tc_params(raw)
    t = p["thread"]
    outline = body_outline(p)
    inner_outline = outline.offset(p["wall_thickness"])
    r_body = outline.inradius
    radial = t["radial_clearance"]
    if p["thread_diameter"] > 0:
        major = p["thread_diameter"]
    else:
        # Flush cap: cap outer radius equals the body radius.
        major = 2 * (r_body - p["lid_wall"] - radial)
    spec = spec_from_dict(t, major)
    height = p["height"]
    top_t = p["lid_top_thickness"]
    skirt = p["lid_height"] - top_t
    z_mouth = height - skirt
    z_shoulder = z_mouth - p["shoulder_gap"]
    r_root = spec.root_radius
    r_nb = r_root - p["neck_wall"]
    r_in = inner_outline.inradius
    theta = np.linspace(0, 2 * math.pi, 721)
    widest = float(np.max(inner_outline.polar_radius(theta)))
    z_cone_top = z_shoulder - 0.5 * p["neck_wall"]
    # 45 degree (or steeper) transition at every angle: self-supporting.
    z_cone_bottom = z_cone_top - max(widest - r_nb, 0.0)
    male = ThreadSurface(spec, "male", z0=height, z_start=height - spec.engagement, z_end=height,
                         lead_in_at="top")
    female = ThreadSurface(spec, "female", z0=height, z_start=z_mouth, z_end=height,
                           lead_in_at="bottom")
    r_cap = spec.female_bore_radius + p["lid_wall"]
    if p["seal_position"] == "rim":
        seal = make_groove(p, face_inner=r_nb, face_outer=r_root, z_face=height, gap=0.0)
    else:
        mouth = float(np.max(female.radius(theta, np.full(theta.shape, z_mouth))))
        ch = min(EDGE_CHAMFER, p["lid_wall"] * 0.4)
        seal = make_groove(p, face_inner=mouth, face_outer=r_cap - ch, z_face=z_shoulder,
                           gap=p["shoulder_gap"])
    return TcLayout(
        seal=seal,
        p=p,
        spec=spec,
        outline=outline,
        inner_outline=inner_outline,
        r_body=r_body,
        r_in=r_in,
        r_root=r_root,
        r_neck_bore=r_nb,
        r_cap=r_cap,
        height=height,
        bottom=p["bottom_thickness"],
        z_shoulder=z_shoulder,
        z_cap_mouth=z_mouth,
        z_cap_top=height + top_t,
        z_cone_top=z_cone_top,
        z_cone_bottom=z_cone_bottom,
        male=male,
        female=female,
    )


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_tc(raw: dict[str, Any] | None) -> tuple[list[str], list[str]]:
    """Geometry checks before meshing; returns (errors, warnings), English text."""
    p = normalize_tc_params(raw)
    try:
        lay = tc_layout(p)
    except ThreadError as exc:
        return [str(exc)], []
    s = lay.spec
    errors, warnings = validate_thread(s)
    if errors:
        return errors, warnings
    if p["wall_thickness"] < 1.0:
        errors.append("Container wall is thinner than 1 mm.")
    elif p["wall_thickness"] < 1.2:
        warnings.append("Container wall is thin; print at least three perimeters.")
    if p["neck_wall"] < 1.0:
        errors.append("Neck wall under the thread root is thinner than 1 mm.")
    if p["lid_wall"] < 1.0:
        errors.append("Cap wall behind the thread is thinner than 1 mm.")
    if p["bottom_thickness"] < 1.0 or p["lid_top_thickness"] < 1.0:
        errors.append("Container bottom and cap top must be at least 1 mm thick.")
    if p["body_shape"] != "round":
        half = min(p["width"], p["length"]) / 2 if p["body_shape"] != "polygon" else p["outer_diameter"] / 2
        if p["corner_radius"] > half - 1.0:
            errors.append("Corner radius is too large for this body.")
        elif p["corner_radius"] < p["wall_thickness"]:
            warnings.append("Corner radius is smaller than the wall; inner corners will be sharp.")
    if s.major_diameter / 2 > lay.r_body + 1e-6:
        errors.append("The threaded neck is wider than the container body.")
    elif lay.r_neck_bore > lay.r_in + 1e-6:
        errors.append("The neck opening is wider than the cavity; reduce the thread diameter.")
    if lay.r_neck_bore < 3.0:
        errors.append("The neck opening is smaller than 6 mm; increase the thread diameter.")
    if lay.skirt_length < s.engagement:
        errors.append("The cap is shorter than the thread engagement; increase the cap height.")
    if lay.z_cone_bottom < lay.bottom + 1.0:
        errors.append("The container is too short for this cap and thread.")
    eff = lay.effective_engagement
    if eff < 2 * s.pitch:
        errors.append("Effective thread engagement is shorter than two pitches.")
    elif eff < 3 * s.pitch and "Short thread engagement; fewer than three pitches are engaged." not in warnings:
        warnings.append("Short thread engagement; fewer than three pitches are engaged.")
    errors_cap, warnings_cap = _validate_cap(lay)
    errors += errors_cap
    warnings += warnings_cap
    errors_seal, warnings_seal = _validate_seal(lay)
    errors += errors_seal
    warnings += warnings_seal
    from .threaded_org import validate_org  # late import: threaded_org builds on this module

    errors_org, warnings_org = validate_org(lay)
    errors += errors_org
    warnings += warnings_org
    if p["body_text"].strip() and not errors:
        warnings += body_text_reports(lay)
    if p["cap_text"].strip():
        if p["cap_text_operation"] == "emboss":
            warnings.append("Raised cap text sits on the print bed when the cap prints top-down; engrave it instead.")
        if not errors:
            warnings += cap_text_reports(lay)
    if errors:
        return errors, warnings
    # Interference along the whole closing travel (analytic surfaces).
    gaps = [
        minimum_radial_gap(lay.male, lay.female, turns, n_theta=360, n_z=240)
        for turns in np.linspace(0.0, max(lay.closing_turns - 0.05, 0.0), 5)
    ]
    if min(gaps) < s.radial_clearance * 0.98 - 1e-6:
        errors.append("Thread interference: the cap thread collides with the container thread.")
    return errors, warnings


def grip_pattern(lay: TcLayout) -> GripPattern:
    p = lay.p
    kind = p["lid_grip"]
    ch = min(EDGE_CHAMFER, p["lid_wall"] * 0.4)
    z_lo, z_hi = lay.z_cap_mouth + ch, lay.z_cap_top - ch
    if kind == "smooth":
        return GripPattern("smooth", 0, 0.0, False, "round", 0.0, 0.0, z_lo, z_hi, lay.r_cap)
    pitch, depth, raised, profile, angle, width = GRIP_DEFAULTS[kind]
    if kind == "custom":
        raised = p["grip_relief"] == "raised"
        profile, angle, width = p["grip_profile"], p["grip_angle"], p["grip_width"]
    depth = p["grip_depth"] or depth
    if kind == "horizontal_grooves":
        count = p["grip_count"] or max(1, int(round((z_hi - z_lo) / pitch)))
    else:
        count = p["grip_count"] or max(6, int(round(2 * math.pi * lay.r_cap / pitch)))
    return GripPattern(kind, count, depth, raised, profile, angle, width, z_lo, z_hi, lay.r_cap)


def _validate_cap(lay: TcLayout) -> tuple[list[str], list[str]]:
    p = lay.p
    errors: list[str] = []
    warnings: list[str] = []
    grip = grip_pattern(lay)
    if grip.kind != "smooth" and not grip.raised:
        remaining = p["lid_wall"] - grip.depth
        if remaining < 1.0:
            errors.append("The grip pattern cuts the cap wall below 1 mm.")
        elif grip.depth > 0.4 * p["lid_wall"]:
            warnings.append("The grip pattern removes more than 40% of the cap wall.")
    if grip.kind == "horizontal_grooves" and grip.profile == "triangle":
        pitch = (grip.z_hi - grip.z_lo) / max(grip.count, 1)
        if grip.depth > pitch * grip.width / 2 + 1e-9:
            warnings.append("Grooves steeper than 45 degrees may need slower printing.")
    if grip.kind != "smooth" and grip.z_hi - grip.z_lo < 2 * grip.fade + 0.5:
        errors.append("The cap is too short for a grip pattern.")
    if p["lid_top"] == "recessed":
        if p["recess_depth"] > p["lid_top_thickness"] - 0.8:
            errors.append("The top recess must leave at least 0.8 mm of cap top.")
        recess_r = lay.r_cap - min(EDGE_CHAMFER, p["lid_wall"] * 0.4) - p["recess_margin"]
        if recess_r < 3.0:
            errors.append("The recess margin leaves no room for a recess.")
        elif 2 * recess_r > 60:
            warnings.append("The top recess is a long bridge when the cap prints top-down.")
    if p["lid_top"] == "domed":
        warnings.append("A domed cap prints top-down on its flat centre and needs supports under the dome.")
    return errors, warnings


def _cavity_meridian(lay: TcLayout) -> list[tuple[float, float]]:
    """Cavity wall at its widest angle, (r, z) from the neck down to the floor."""
    theta = np.linspace(0, 2 * math.pi, 721)
    widest = float(np.max(lay.inner_outline.polar_radius(theta)))
    return [(lay.r_neck_bore, lay.height), (lay.r_neck_bore, lay.z_cone_top),
            (widest, lay.z_cone_bottom), (widest, lay.bottom)]


def _validate_seal(lay: TcLayout) -> tuple[list[str], list[str]]:
    g = lay.seal
    if g is None:
        return [], []
    errors, warnings = groove_checks(g)
    if errors and g.depth < 0.3:
        return errors, warnings
    p = lay.p
    if g.position == "rim":
        left = p["lid_top_thickness"] - g.depth
        if p["lid_top"] == "recessed":
            recess_r = lay.r_cap - min(EDGE_CHAMFER, p["lid_wall"] * 0.4) - p["recess_margin"]
            if g.r_inner < recess_r:
                left -= p["recess_depth"]
        if left < 0.8:
            errors.append("The seal groove leaves less than 0.8 mm of cap top.")
        if g.r_outer > lay.spec.female_bore_radius - 0.3 or g.r_inner < 0.5:
            errors.append("The seal groove does not fit the cap ceiling.")
    else:
        if g.r_inner < lay.r_root + 0.3:
            errors.append("The seal groove reaches into the container thread.")
        theta = np.linspace(0, 2 * math.pi, 721)
        if float(np.min(lay.outline.polar_radius(theta))) - g.r_outer < 0.8:
            errors.append("The seal groove is too close to the container's outer wall.")
        rect = (g.r_inner, g.z_face - g.depth, g.r_outer, g.z_face)
        if polyline_gap(rect, _cavity_meridian(lay)) < 0.8:
            errors.append("The seal groove is too close to the cavity; reduce its depth or the thread size.")
    return errors, warnings


# ---------------------------------------------------------------------------
# Revolved mesh builder
# ---------------------------------------------------------------------------
class _RevolvedMesh:
    """Index-based builder; rings share one angular grid so joins weld exactly."""

    def __init__(self, theta):
        if isinstance(theta, (int, np.integer)):
            theta = np.linspace(0.0, 2 * math.pi, int(theta), endpoint=False)
        self.theta = np.asarray(theta, dtype=float)
        self.n = len(self.theta)
        self._points: list[np.ndarray] = []
        self._faces: list[np.ndarray] = []
        self.count = 0

    def _add(self, pts: np.ndarray) -> np.ndarray:
        pts = np.asarray(pts, dtype=float).reshape(-1, 3)
        idx = np.arange(self.count, self.count + len(pts))
        self._points.append(pts)
        self.count += len(pts)
        return idx

    def point(self, z: float) -> int:
        return int(self._add(np.array([[0.0, 0.0, z]]))[0])

    def ring(self, r, z) -> np.ndarray:
        r = np.broadcast_to(np.asarray(r, dtype=float), (self.n,))
        z = np.broadcast_to(np.asarray(z, dtype=float), (self.n,))
        return self._add(np.column_stack((r * np.cos(self.theta), r * np.sin(self.theta), z)))

    def join(self, a: np.ndarray, b: np.ndarray):
        """Quads between consecutive meridian rings a -> b (CCW loop)."""
        a1, b1 = np.roll(a, -1), np.roll(b, -1)
        self._faces.append(np.column_stack((a, a1, b1)))
        self._faces.append(np.column_stack((a, b1, b)))

    def fan(self, center: int, ring: np.ndarray, outward: bool = True):
        r1 = np.roll(ring, -1)
        c = np.full(self.n, center)
        if outward:  # meridian goes centre -> ring
            self._faces.append(np.column_stack((c, r1, ring)))
        else:  # ring -> centre
            self._faces.append(np.column_stack((ring, r1, c)))

    def helical_band(self, surface: ThreadSurface, z_lo: float, z_hi: float, density: int,
                     extra: list[float], upward: bool) -> tuple[np.ndarray, np.ndarray]:
        """Threaded sheet between z_lo and z_hi; returns (bottom ring, top ring)."""
        lattice = surface.axial_lattice(density)
        columns = [surface.column_samples(t, z_lo, z_hi, lattice, extra) for t in self.theta]
        thetas = np.concatenate([np.full(len(c), t) for c, t in zip(columns, self.theta)])
        zs = np.concatenate(columns)
        r = surface.radius(thetas, zs)
        # Bottom/top rows lie on circles; snap them so joins weld exactly.
        idx = self._add(np.column_stack((r * np.cos(thetas), r * np.sin(thetas), zs)))
        offsets = np.cumsum([0] + [len(c) for c in columns])
        col_idx = [idx[offsets[j]:offsets[j + 1]] for j in range(self.n)]
        tris: list[tuple[int, int, int]] = []
        for j in range(self.n):
            k = (j + 1) % self.n
            theta_b = self.theta[k] + (2 * math.pi if k == 0 else 0.0)
            sa = surface.helical_coordinate(self.theta[j], columns[j])
            sb = surface.helical_coordinate(theta_b, columns[k])
            ia, ib = col_idx[j], col_idx[k]
            i = m = 0
            na, nb = len(ia) - 1, len(ib) - 1
            while i < na or m < nb:
                if i < na and (m >= nb or sa[i + 1] <= sb[m + 1]):
                    tris.append((ia[i], ib[m], ia[i + 1]))
                    i += 1
                else:
                    tris.append((ia[i], ib[m], ib[m + 1]))
                    m += 1
        faces = np.asarray(tris, dtype=np.int64)
        if not upward:
            faces = faces[:, ::-1]
        self._faces.append(faces)
        bottom = np.array([c[0] for c in col_idx])
        top = np.array([c[-1] for c in col_idx])
        return bottom, top

    def mesh(self, part: str, error: float) -> MeshData:
        v = np.concatenate(self._points).astype(np.float32)
        tri = np.concatenate(self._faces).astype(np.int32)
        pts = v[tri].astype(float)
        normals = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])
        lengths = np.linalg.norm(normals, axis=1)
        normals /= np.maximum(lengths, 1e-30)[:, None]
        volume = float(np.sum(pts[:, 0] * np.cross(pts[:, 1], pts[:, 2])) / 6 / 1000)
        if volume < 0:
            raise ValueError("Internal error: inverted threaded part surface.")
        lo, hi = v.min(axis=0), v.max(axis=0)
        return MeshData(v, tri, normals.astype(np.float32),
                        {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                        volume, part, error)


def _resolution(lay: TcLayout) -> tuple[int, int]:
    fine = lay.p["quality"] == "fine"
    chord = 0.25 if fine else 0.45
    n = int(math.ceil(2 * math.pi * max(lay.outline.circumradius, lay.r_cap) / chord))
    n = max(160, min(960 if fine else 640, n))
    n += n % 2
    density = 48 if fine else 28
    return n, density


def _chord_error(radius: float, n: int) -> float:
    return radius * (1 - math.cos(math.pi / n))


def container_mesh(lay: TcLayout) -> MeshData:
    n, density = _resolution(lay)
    from .threaded_org import scale_rings, scale_theta_samples  # late import

    theta = angular_grid(lay.outline, n, 16 if lay.p["quality"] == "fine" else 10)
    extra_theta = scale_theta_samples(lay)
    if len(extra_theta):
        theta = np.unique(np.round(np.concatenate((theta, extra_theta)), 12))
    b = _RevolvedMesh(theta)
    s = lay.spec
    ch = min(EDGE_CHAMFER, lay.bottom * 0.4, lay.p["wall_thickness"] * 0.4)
    outer = lay.outline.polar_radius(theta)
    c0 = b.point(0.0)
    r0 = b.ring(lay.outline.offset(ch).polar_radius(theta), 0.0)
    r1 = b.ring(outer, ch)
    b.fan(c0, r0, outward=True)
    b.join(r0, r1)
    prev = r1
    for z, bump in scale_rings(lay, theta):  # measuring-scale ticks on the wall
        ring = b.ring(outer + bump, z)
        b.join(prev, ring)
        prev = ring
    r2 = b.ring(outer, lay.z_shoulder)
    b.join(prev, r2)
    runout = lay.male.runout
    extra = [lay.male.z_start + runout * f for f in (0.0, 0.25, 0.5, 0.75, 1.0)]
    extra += [lay.height - s.lead_in * f for f in (0.25, 0.5, 0.75, 1.0)]
    band_lo, band_hi = b.helical_band(lay.male, lay.z_shoulder, lay.height, density, extra, upward=True)
    if float(outer.min()) - lay.r_root <= 1e-6:
        raise ValueError("The threaded neck is wider than the container body.")
    g = lay.seal
    if g is not None and g.position == "shoulder":
        # Groove cut down into the shoulder (outer wall first: the loop runs inward here).
        prev = r2
        for r, z in ((g.r_outer, g.z_face), (g.r_outer, g.z_face - g.depth),
                     (g.r_inner, g.z_face - g.depth), (g.r_inner, g.z_face)):
            ring = b.ring(r, z)
            b.join(prev, ring)
            prev = ring
        r2 = prev
    b.join(r2, band_lo)
    rim = b.ring(lay.r_neck_bore, lay.height)
    b.join(band_hi, rim)
    inner = lay.inner_outline.polar_radius(theta)
    prev = rim
    if lay.z_cone_top > lay.z_cone_bottom + 1e-6:
        cone_top = b.ring(lay.r_neck_bore, lay.z_cone_top)
        cone_bot = b.ring(inner, lay.z_cone_bottom)
        b.join(prev, cone_top)
        b.join(cone_top, cone_bot)
        prev = cone_bot
    floor_edge = b.ring(inner, lay.bottom)
    b.join(prev, floor_edge)
    c1 = b.point(lay.bottom)
    b.fan(c1, floor_edge, outward=False)
    return b.mesh("container", _chord_error(lay.outline.circumradius, n))


def _cap_top_profile(lay: TcLayout, r_edge: float) -> list[tuple[float, float]]:
    """(radius, z) points of the cap's outer top from the edge to the axis."""
    p = lay.p
    top = lay.z_cap_top
    if p["lid_top"] == "domed":
        h = p["dome_height"]
        landing = 0.35 * r_edge
        pts = []
        for f in np.linspace(1.0, landing / r_edge, 14):
            r = r_edge * f
            pts.append((r, top + h * (1 - f * f)))
        return pts
    if p["lid_top"] == "recessed":
        r_rec = r_edge - p["recess_margin"]
        return [(r_edge, top), (r_rec, top), (r_rec, top - p["recess_depth"])]
    return [(r_edge, top)]


def lid_mesh(lay: TcLayout) -> MeshData:
    n, density = _resolution(lay)
    grip = grip_pattern(lay)
    n = grip.theta_count(n)
    b = _RevolvedMesh(n)
    s = lay.spec
    ch = min(EDGE_CHAMFER, lay.p["lid_wall"] * 0.4)
    c_ceiling = b.point(lay.height)
    runout = lay.female.runout
    extra = [lay.z_cap_mouth + s.lead_in * f for f in (0.25, 0.5, 0.75, 1.0)]
    extra += [lay.height - runout * f for f in (0.0, 0.25, 0.5, 0.75, 1.0)]
    band_lo, band_hi = b.helical_band(lay.female, lay.z_cap_mouth, lay.height, density, extra, upward=False)
    g = lay.seal
    if g is not None and g.position == "rim":
        # Face-seal groove cut up into the ceiling (the loop runs outward here).
        first = None
        prev = None
        for r, z in ((g.r_inner, g.z_face), (g.r_inner, g.z_face + g.depth),
                     (g.r_outer, g.z_face + g.depth), (g.r_outer, g.z_face)):
            ring = b.ring(r, z)
            if prev is None:
                first = ring
            else:
                b.join(prev, ring)
            prev = ring
        b.fan(c_ceiling, first, outward=True)
        b.join(prev, band_hi)
    else:
        b.fan(c_ceiling, band_hi, outward=True)
    skirt_in = b.ring(lay.r_cap - ch, lay.z_cap_mouth)
    b.join(band_lo, skirt_in)
    prev = b.ring(lay.r_cap, lay.z_cap_mouth + ch)
    b.join(skirt_in, prev)
    if grip.kind != "smooth":
        fine = lay.p["quality"] == "fine"
        twisted = grip.kind in ("diamond_knurl", "horizontal_grooves") or abs(grip.twist_deg) > 1e-9
        step = (0.12 if fine else 0.2) if twisted else (grip.z_hi - grip.z_lo)
        zs = grip.z_samples(step)
        fade_lo = np.linspace(grip.z_lo, grip.z_lo + grip.fade, 7)
        fade_hi = np.linspace(grip.z_hi - grip.fade, grip.z_hi, 7)
        zs = np.unique(np.round(np.concatenate((zs, fade_lo, fade_hi)), 7))
        for z in zs[1:-1]:
            ring = b.ring(lay.r_cap + grip.offset(b.theta, np.full(b.n, z)), z)
            b.join(prev, ring)
            prev = ring
    top_edge = b.ring(lay.r_cap, lay.z_cap_top - ch)
    b.join(prev, top_edge)
    profile = _cap_top_profile(lay, lay.r_cap - ch)
    prev = top_edge
    for r, z in profile:
        ring = b.ring(r, z)
        b.join(prev, ring)
        prev = ring
    c_top = b.point(profile[-1][1])
    b.fan(c_top, prev, outward=False)
    return b.mesh("lid", _chord_error(lay.r_cap, n))


def seal_mesh(lay: TcLayout) -> MeshData:
    """The seal at its seated pose: a printed flat gasket, or an O-ring for preview."""
    g = lay.seal
    if g is None:
        raise ValueError("This design has no seal.")
    n, _ = _resolution(lay)
    b = _RevolvedMesh(n)
    z_lo, z_hi = g.seal_z_range()
    if g.kind == "flat_gasket":
        ri, ro = g.r_center - g.gasket_width / 2, g.r_center + g.gasket_width / 2
        ch = min(0.3, g.size * 0.2, g.gasket_width * 0.2)
        loop = [(ri + ch, z_lo), (ro - ch, z_lo), (ro, z_lo + ch), (ro, z_hi - ch),
                (ro - ch, z_hi), (ri + ch, z_hi), (ri, z_hi - ch), (ri, z_lo + ch)]
        part = "gasket"
    else:
        a = g.size / 2
        zc = (z_lo + z_hi) / 2
        loop = [(g.r_center + a * math.cos(t), zc + a * math.sin(t))
                for t in np.linspace(-math.pi, math.pi, 24, endpoint=False)]
        part = "o_ring"
    rings = [b.ring(r, z) for r, z in loop]
    for a_ring, b_ring in zip(rings, rings[1:] + rings[:1]):
        b.join(a_ring, b_ring)
    return b.mesh(part, _chord_error(g.r_outer, n))


def cap_text_object(p: dict[str, Any]) -> dict[str, Any]:
    """The cap text as a Typography Studio design object on the cap top (+Z face)."""
    from .typography import normalize_design_objects  # late import

    return normalize_design_objects([{
        "id": "cap_text", "name": "Cap text", "text": p["cap_text"], "font_family": p["cap_text_font"],
        "bold": p["cap_text_bold"], "size": p["cap_text_size"], "depth": p["cap_text_depth"],
        "operation": p["cap_text_operation"], "rotation": p["cap_text_rotation"], "part": "lid",
        "normal": [0.0, 0.0, 1.0], "u": 0.0, "v": 0.0,
        "separate": False,  # raised cap text stays part of the cap (one filament)
    }])[0]


def cap_text_reports(lay: TcLayout) -> list[str]:
    """English problems with the cap text (empty when it fits)."""
    if not lay.p["cap_text"].strip():
        return []
    if not _cap_text_fits(lay):
        return ["The cap text does not fit on the cap top."]
    from .typography import apply_design_objects  # late import

    *_, reports, _ = apply_design_objects(lid_mesh(lay), "lid", [cap_text_object(lay.p)])
    return [] if all(r.ok for r in reports) else ["The cap text does not fit on the cap top."]


def cap_text_radius(lay: TcLayout) -> float:
    """Radius of the flat area of the cap top that can carry text."""
    p = lay.p
    edge = lay.r_cap - min(EDGE_CHAMFER, p["lid_wall"] * 0.4)
    if p["lid_top"] == "recessed":
        return edge - p["recess_margin"] - 0.5
    if p["lid_top"] == "domed":
        return 0.35 * edge - 0.3
    return edge - 0.8


def _cap_text_fits(lay: TcLayout) -> bool:
    """Quick bound check before the (slower) face merge."""
    from .typography import ArtworkError, layout_text  # late import

    try:
        layout = layout_text(cap_text_object(lay.p))
    except ArtworkError:
        return False
    if not layout.loops:
        return False
    pts = np.concatenate([np.asarray(loop, dtype=float) for loop in layout.loops])
    return float(np.hypot(pts[:, 0], pts[:, 1]).max()) <= cap_text_radius(lay)


def _with_cap_text(mesh: MeshData, p: dict[str, Any]) -> MeshData:
    if not _cap_text_fits(tc_layout(p)):
        return mesh  # reported by validate_tc; the plain cap stays printable
    from .typography import apply_design_objects  # late import

    V, T, _, _, reports, _ = apply_design_objects(mesh, "lid", [cap_text_object(p)])
    if not all(r.ok for r in reports):
        return mesh  # reported by validate_tc; the plain cap stays printable
    v = np.asarray(V, dtype=np.float32)
    tri = np.asarray(T, dtype=np.int32)
    pts = v[tri].astype(float)
    normals = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-30)[:, None]
    volume = float(np.sum(pts[:, 0] * np.cross(pts[:, 1], pts[:, 2])) / 6 / 1000)
    lo, hi = v.min(axis=0), v.max(axis=0)
    return MeshData(v, tri, normals.astype(np.float32),
                    {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                    volume, "lid", mesh.interface_error_mm)


def body_text_object(lay: TcLayout, mesh: MeshData) -> dict[str, Any] | None:
    """The side text as a Typography Studio object anchored on the container wall.

    It wraps around a round body (or sits flat on a square body's side); the
    anchor is found by casting a ray at the requested angle and height.
    """
    from .typography import normalize_design_objects  # late import
    from .typography_geometry import face_basis
    from .typography_surface import raycast

    p = lay.p
    ang = math.radians(p["body_text_angle"])
    d = np.array([math.sin(ang), -math.cos(ang), 0.0])
    d[np.abs(d) < 1e-9] = 0.0
    top = lay.z_shoulder
    z = min(max(top * p["body_text_height"] / 100.0, 0.5), max(top - 0.5, 0.5))
    V = np.asarray(mesh.vertices, dtype=float)
    reach = float(np.abs(V[:, :2]).max()) + 20.0
    origin = np.array([0.0, 0.0, z]) + reach * d
    t, _ = raycast(V, np.asarray(mesh.triangles), origin[None], -d[None])
    if not np.isfinite(t[0]):
        return None
    anchor = origin - t[0] * d
    center = (V.min(axis=0) + V.max(axis=0)) / 2
    u, v, _ = face_basis(d)
    return normalize_design_objects([{
        "id": "body_text", "name": "Body text", "text": p["body_text"], "font_family": p["body_text_font"],
        "bold": p["body_text_bold"], "size": p["body_text_size"], "depth": p["body_text_depth"],
        "operation": "emboss", "separate": False, "part": "container",
        "normal": d.tolist(), "u": float((anchor - center) @ u), "v": float((anchor - center) @ v),
        "anchor": anchor.tolist(), "anchor_normal": d.tolist(),
    }])[0]


def _body_text_apply(lay: TcLayout, mesh: MeshData):
    from .typography import apply_design_objects  # late import

    obj = body_text_object(lay, mesh)
    if obj is None:
        return None, None
    V, T, _, _, reports, _ = apply_design_objects(mesh, "container", [obj])
    return (V, T), reports[0]


def body_text_reports(lay: TcLayout) -> list[str]:
    """English problems with the side text (empty when it fits)."""
    if not lay.p["body_text"].strip():
        return []
    _, report = _body_text_apply(lay, container_mesh(lay))
    if report is None or not report.ok:
        return ["The body text does not fit on the container side here. Make it smaller or move it."]
    return []


def _with_body_text(mesh: MeshData, lay: TcLayout) -> MeshData:
    result, report = _body_text_apply(lay, mesh)
    if result is None or not report.ok:
        return mesh  # reported by validate_tc; the plain container stays printable
    v = np.asarray(result[0], dtype=np.float32)
    tri = np.asarray(result[1], dtype=np.int32)
    pts = v[tri].astype(float)
    normals = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0])
    normals /= np.maximum(np.linalg.norm(normals, axis=1), 1e-30)[:, None]
    volume = float(np.sum(pts[:, 0] * np.cross(pts[:, 1], pts[:, 2])) / 6 / 1000)
    lo, hi = v.min(axis=0), v.max(axis=0)
    return MeshData(v, tri, normals.astype(np.float32),
                    {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                    volume, "container", mesh.interface_error_mm)


def generate_tc_part(raw: dict[str, Any] | None, part: str, print_orientation: bool = False) -> MeshData:
    errors, _ = validate_tc(raw)
    if errors:
        raise ValueError("\n".join(errors))
    lay = tc_layout(raw)
    if part == "container":
        mesh = container_mesh(lay)
        if lay.p["body_text"].strip():
            mesh = _with_body_text(mesh, lay)
    elif part == "lid":
        mesh = lid_mesh(lay)
        if lay.p["cap_text"].strip():
            mesh = _with_cap_text(mesh, lay.p)
    elif part in ("gasket", "o_ring") and lay.seal is not None:
        mesh = seal_mesh(lay)
    elif part in _org_parts(lay.p):
        from .threaded_org import org_mesh  # late import

        mesh = org_mesh(lay, part)
    else:
        raise ValueError("Unknown threaded container part.")
    return orient_tc_for_print(mesh, part) if print_orientation else mesh


def _org_parts(p: dict[str, Any]) -> list[str]:
    from .threaded_org import org_part_ids  # late import

    return org_part_ids(p)


def part_name(part: str) -> str:
    if part in PART_NAMES:
        return PART_NAMES[part]
    from .threaded_org import org_part_name  # late import

    return org_part_name(part)


def _flipped_for_print(part: str) -> bool:
    from .threaded_org import org_print_flip  # late import

    return part == "lid" or org_print_flip(part)


def orient_tc_for_print(mesh: MeshData, part: str) -> MeshData:
    """Print pose.  The cap turns top-down by a proper half-turn about X.

    A mirror (z -> -z) would reverse the thread hand, so it is never used.
    """
    v = mesh.vertices.astype(float).copy()
    if _flipped_for_print(part):
        v[:, 1] *= -1
        v[:, 2] *= -1
    v[:, 2] -= v[:, 2].min()
    v32 = v.astype(np.float32)
    tr = v32[mesh.triangles].astype(float)
    nrm = np.cross(tr[:, 1] - tr[:, 0], tr[:, 2] - tr[:, 0])
    nrm /= np.linalg.norm(nrm, axis=1)[:, None]
    lo, hi = v32.min(axis=0), v32.max(axis=0)
    return MeshData(v32, mesh.triangles.copy(), nrm.astype(np.float32),
                    {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                    mesh.volume_cm3, mesh.part, mesh.interface_error_mm)


def _screwed(mesh: MeshData, angle_deg: float, lift: float) -> MeshData:
    """The mesh turned about +Z and lifted (a screw motion of a cap)."""
    a = math.radians(angle_deg)
    c, s_ = math.cos(a), math.sin(a)
    v = mesh.vertices.astype(float)
    out = np.column_stack((c * v[:, 0] - s_ * v[:, 1], s_ * v[:, 0] + c * v[:, 1], v[:, 2] + lift)).astype(np.float32)
    n = mesh.face_normals.astype(float)
    nrm = np.column_stack((c * n[:, 0] - s_ * n[:, 1], s_ * n[:, 0] + c * n[:, 1], n[:, 2])).astype(np.float32)
    lo, hi = out.min(axis=0), out.max(axis=0)
    return MeshData(out, mesh.triangles.copy(), nrm,
                    {"min": lo.tolist(), "max": hi.tolist(), "size": (hi - lo).tolist()},
                    mesh.volume_cm3, mesh.part, mesh.interface_error_mm)


def seat_turns(lay: TcLayout) -> float:
    """Turns the cap stays short of the rim because a pour insert sits on it."""
    from .threaded_org import seat_lift  # late import

    return seat_lift(lay) / lay.spec.lead


TARGET_PARTS = {
    "container_and_lid": ("container", "lid"),
    "assembly": ("container", "lid"),
    "container": ("container",),
    "lid": ("lid",),
    "organization": (),
}


def collect_tc_meshes(raw: dict[str, Any] | None, target: str | None = None,
                      assembled: bool = False, mesh_factory=None) -> list[tuple[str, MeshData]]:
    """Named parts for preview (assembled) or printing (each in its print pose)."""
    p = normalize_tc_params(raw)
    target = target or p["export_target"]
    make = mesh_factory or generate_tc_part
    parts = TARGET_PARTS.get(target)
    if parts is None:
        raise ValueError("Unknown threaded export target.")
    if p["seal_type"] == "flat_gasket" and target in ("container_and_lid", "assembly"):
        parts += ("gasket",)  # printed separately, usually in a flexible material
    elif p["seal_type"] == "o_ring" and assembled:
        parts += ("o_ring",)  # bought part: shown in the preview, never exported
    if target in ("container_and_lid", "assembly", "organization"):
        parts += tuple(_org_parts(p))
    if not parts:
        raise ValueError("This design has no internal parts to export.")
    print_pose = not assembled and target != "assembly"
    items = [(part_name(part), make(p, part, print_pose)) for part in parts]
    if not print_pose:
        lay = tc_layout(p)
        turns = seat_turns(lay)
        if turns > 0:
            angle, lift = screw_transform(lay.spec, turns)
            moving = {"lid"} | ({"gasket", "o_ring"} if lay.seal is not None and lay.seal.position == "rim" else set())
            items = [(name, _screwed(m, angle, lift) if m.part in moving else m) for name, m in items]
    return items


def tc_mesh_report(mesh: MeshData) -> dict[str, Any]:
    report = topology_report(mesh)
    report["manifold"] = bool(report["closed"] and report["oriented"] and report["components"] == 1)
    return report


def _outline_size(outline: Outline) -> tuple[float, float]:
    theta = np.linspace(0, 2 * math.pi, 1441)
    r = outline.polar_radius(theta)
    x, y = r * np.cos(theta), r * np.sin(theta)
    return float(x.max() - x.min()), float(y.max() - y.min())


def _org_summary(lay: TcLayout) -> dict[str, Any]:
    from .threaded_org import insert_radius, org_part_ids, org_part_name, scale_ticks, stack_plan  # late import

    plan = stack_plan(lay)
    return {
        "parts": [org_part_name(x) for x in org_part_ids(lay.p)],
        "insert_max_diameter_mm": round(2 * insert_radius(lay), 3),
        "stack_height_mm": round(max((z + h for _, z, h in plan), default=lay.bottom) - lay.bottom, 3),
        "inside_height_mm": round(lay.height - lay.bottom, 3),
        "scale": [{"ml": ml, "z_mm": round(z, 2), "major": major} for z, ml, major in scale_ticks(lay)],
    }


def tc_summary(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Facts for the UI: dimensions, thread data, motion and closure status."""
    lay = tc_layout(raw)
    s = lay.spec
    angle_per_turn, lift_per_turn = screw_transform(s, 1.0)
    return {
        "thread": s.summary(),
        "body_shape": lay.p["body_shape"],
        "outer_size_mm": [round(v, 3) for v in _outline_size(lay.outline)],
        "inner_size_mm": [round(v, 3) for v in _outline_size(lay.inner_outline)],
        "outer_diameter_mm": round(2 * lay.r_body, 3),
        "inner_diameter_mm": round(2 * lay.r_in, 3),
        "opening_diameter_mm": round(2 * lay.r_neck_bore, 3),
        "height_mm": round(lay.height, 3),
        "inner_depth_mm": round(lay.height - lay.bottom, 3),
        "cap_outer_diameter_mm": round(2 * lay.r_cap, 3),
        "cap_height_mm": round(lay.z_cap_top - lay.z_cap_mouth, 3),
        "assembled_height_mm": round(lay.z_cap_top, 3),
        "capacity_ml": round(lay.cavity_volume_ml(), 1),
        "effective_engagement_mm": round(lay.effective_engagement, 3),
        "engaged_turns": round(lay.effective_engagement / s.lead, 3),
        "closing_turns": round(lay.closing_turns, 3),
        "closure": "mechanical",  # never "watertight" without a recorded test
        "seal": lay.seal.summary() if lay.seal is not None else None,
        "organization": _org_summary(lay),
        "motion": {
            "axis": [0.0, 0.0, 1.0],
            "unscrew_deg_per_turn": angle_per_turn,
            "lift_mm_per_turn": lift_per_turn,
            "turns_to_release": round(lay.closing_turns - seat_turns(lay) + 0.1, 3),
            "seat_turns": round(seat_turns(lay), 4),
        },
        "profiles": {
            "male": describe_profile(s, "male"),
            "female": describe_profile(s, "female"),
        },
    }
