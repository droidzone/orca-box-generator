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

PART_NAMES = {"container": "Container", "lid": "Screw cap"}
EDGE_CHAMFER = 0.6


@dataclass
class TcLayout:
    p: dict[str, Any]
    spec: ThreadSpec
    r_body: float
    r_in: float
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
        r_in, r_nb = self.r_in, self.r_neck_bore
        h_body = self.z_cone_bottom - self.bottom
        h_cone = self.z_cone_top - self.z_cone_bottom
        h_neck = self.height - self.z_cone_top
        v = math.pi * r_in ** 2 * h_body
        v += math.pi * h_cone * (r_in ** 2 + r_in * r_nb + r_nb ** 2) / 3
        v += math.pi * r_nb ** 2 * h_neck
        return v / 1000.0


def tc_layout(raw: dict[str, Any] | None) -> TcLayout:
    p = normalize_tc_params(raw)
    t = p["thread"]
    r_body = p["outer_diameter"] / 2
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
    r_in = r_body - p["wall_thickness"]
    if r_nb >= r_in:
        # Wide mouth: the neck bore is the body bore.
        r_nb = r_in
        z_cone_top = z_cone_bottom = z_shoulder - 0.5 * p["neck_wall"]
    else:
        z_cone_top = z_shoulder - 0.5 * p["neck_wall"]
        z_cone_bottom = z_cone_top - (r_in - r_nb)  # 45 degree, self-supporting
    male = ThreadSurface(spec, "male", z0=height, z_start=height - spec.engagement, z_end=height,
                         lead_in_at="top")
    female = ThreadSurface(spec, "female", z0=height, z_start=z_mouth, z_end=height,
                           lead_in_at="bottom")
    return TcLayout(
        p=p,
        spec=spec,
        r_body=r_body,
        r_in=r_in,
        r_root=r_root,
        r_neck_bore=r_nb,
        r_cap=spec.female_bore_radius + p["lid_wall"],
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
    if s.major_diameter / 2 > lay.r_body + 1e-6:
        errors.append("The threaded neck is wider than the container body.")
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


# ---------------------------------------------------------------------------
# Revolved mesh builder
# ---------------------------------------------------------------------------
class _RevolvedMesh:
    """Index-based builder; rings share one angular grid so joins weld exactly."""

    def __init__(self, n_theta: int):
        self.n = n_theta
        self.theta = np.linspace(0.0, 2 * math.pi, n_theta, endpoint=False)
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
            theta_b = self.theta[j] + 2 * math.pi / self.n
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
    n = int(math.ceil(2 * math.pi * max(lay.r_body, lay.r_cap) / chord))
    n = max(160, min(960 if fine else 640, n))
    n += n % 2
    density = 48 if fine else 28
    return n, density


def _chord_error(radius: float, n: int) -> float:
    return radius * (1 - math.cos(math.pi / n))


def container_mesh(lay: TcLayout) -> MeshData:
    n, density = _resolution(lay)
    b = _RevolvedMesh(n)
    s = lay.spec
    ch = min(EDGE_CHAMFER, lay.bottom * 0.4, lay.p["wall_thickness"] * 0.4)
    c0 = b.point(0.0)
    r0 = b.ring(lay.r_body - ch, 0.0)
    r1 = b.ring(lay.r_body, ch)
    r2 = b.ring(lay.r_body, lay.z_shoulder)
    b.fan(c0, r0, outward=True)
    b.join(r0, r1)
    b.join(r1, r2)
    runout = lay.male.runout
    extra = [lay.male.z_start + runout * f for f in (0.0, 0.25, 0.5, 0.75, 1.0)]
    extra += [lay.height - s.lead_in * f for f in (0.25, 0.5, 0.75, 1.0)]
    band_lo, band_hi = b.helical_band(lay.male, lay.z_shoulder, lay.height, density, extra, upward=True)
    if lay.r_body - lay.r_root > 1e-6:
        b.join(r2, band_lo)
    else:
        raise ValueError("The threaded neck is wider than the container body.")
    rim = b.ring(lay.r_neck_bore, lay.height)
    b.join(band_hi, rim)
    prev = rim
    if lay.z_cone_top > lay.z_cone_bottom + 1e-6:
        cone_top = b.ring(lay.r_neck_bore, lay.z_cone_top)
        cone_bot = b.ring(lay.r_in, lay.z_cone_bottom)
        b.join(prev, cone_top)
        b.join(cone_top, cone_bot)
        prev = cone_bot
    floor_edge = b.ring(lay.r_in, lay.bottom)
    b.join(prev, floor_edge)
    c1 = b.point(lay.bottom)
    b.fan(c1, floor_edge, outward=False)
    return b.mesh("container", _chord_error(lay.r_body, n))


def lid_mesh(lay: TcLayout) -> MeshData:
    n, density = _resolution(lay)
    b = _RevolvedMesh(n)
    s = lay.spec
    ch = min(EDGE_CHAMFER, lay.p["lid_wall"] * 0.4)
    c_ceiling = b.point(lay.height)
    runout = lay.female.runout
    extra = [lay.z_cap_mouth + s.lead_in * f for f in (0.25, 0.5, 0.75, 1.0)]
    extra += [lay.height - runout * f for f in (0.0, 0.25, 0.5, 0.75, 1.0)]
    band_lo, band_hi = b.helical_band(lay.female, lay.z_cap_mouth, lay.height, density, extra, upward=False)
    b.fan(c_ceiling, band_hi, outward=True)
    skirt_in = b.ring(lay.r_cap - ch, lay.z_cap_mouth)
    skirt_out = b.ring(lay.r_cap, lay.z_cap_mouth + ch)
    top_edge = b.ring(lay.r_cap, lay.z_cap_top - ch)
    top_in = b.ring(lay.r_cap - ch, lay.z_cap_top)
    b.join(band_lo, skirt_in)
    b.join(skirt_in, skirt_out)
    b.join(skirt_out, top_edge)
    b.join(top_edge, top_in)
    c_top = b.point(lay.z_cap_top)
    b.fan(c_top, top_in, outward=False)
    return b.mesh("lid", _chord_error(lay.r_cap, n))


def generate_tc_part(raw: dict[str, Any] | None, part: str, print_orientation: bool = False) -> MeshData:
    errors, _ = validate_tc(raw)
    if errors:
        raise ValueError("\n".join(errors))
    lay = tc_layout(raw)
    if part == "container":
        mesh = container_mesh(lay)
    elif part == "lid":
        mesh = lid_mesh(lay)
    else:
        raise ValueError("Unknown threaded container part.")
    return orient_tc_for_print(mesh, part) if print_orientation else mesh


def orient_tc_for_print(mesh: MeshData, part: str) -> MeshData:
    """Print pose.  The cap turns top-down by a proper half-turn about X.

    A mirror (z -> -z) would reverse the thread hand, so it is never used.
    """
    v = mesh.vertices.astype(float).copy()
    if part == "lid":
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


def collect_tc_meshes(raw: dict[str, Any] | None, target: str | None = None,
                      assembled: bool = False, mesh_factory=None) -> list[tuple[str, MeshData]]:
    """Named parts for preview (assembled) or printing (each in its print pose)."""
    p = normalize_tc_params(raw)
    target = target or p["export_target"]
    make = mesh_factory or generate_tc_part
    parts = {
        "container_and_lid": ("container", "lid"),
        "assembly": ("container", "lid"),
        "container": ("container",),
        "lid": ("lid",),
    }.get(target)
    if parts is None:
        raise ValueError("Unknown threaded export target.")
    print_pose = not assembled and target != "assembly"
    return [(PART_NAMES[part], make(p, part, print_pose)) for part in parts]


def tc_mesh_report(mesh: MeshData) -> dict[str, Any]:
    report = topology_report(mesh)
    report["manifold"] = bool(report["closed"] and report["oriented"] and report["components"] == 1)
    return report


def tc_summary(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Facts for the UI: dimensions, thread data, motion and closure status."""
    lay = tc_layout(raw)
    s = lay.spec
    angle_per_turn, lift_per_turn = screw_transform(s, 1.0)
    return {
        "thread": s.summary(),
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
        "motion": {
            "axis": [0.0, 0.0, 1.0],
            "unscrew_deg_per_turn": angle_per_turn,
            "lift_mm_per_turn": lift_per_turn,
            "turns_to_release": round(lay.closing_turns + 0.1, 3),
        },
        "profiles": {
            "male": describe_profile(s, "male"),
            "female": describe_profile(s, "female"),
        },
    }
