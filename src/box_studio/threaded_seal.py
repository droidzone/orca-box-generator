"""Sealing grooves for the Threaded Container Designer.

Two seal kinds sit in a rectangular groove:

* ``o_ring``: a bought O-ring of cross-section ``size`` (not printed).
* ``flat_gasket``: a printed flat ring (TPU or similar) of thickness ``size``.

Two positions:

* ``rim``: a face seal.  The groove is cut into the cap ceiling and the
  container rim presses the seal when the cap is seated.
* ``shoulder``: the groove is cut into the container shoulder and the cap
  skirt presses the seal across the gap under the cap.

All quantities are millimetres.  Nothing here claims a watertight closure: the
numbers only say whether the groove follows common static-seal practice.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

SEAL_TYPES = ("none", "o_ring", "flat_gasket")
SEAL_POSITIONS = ("rim", "shoulder")
GASKET_FIT = 0.3  # printed gasket is this much narrower than its groove
O_RING_WIDTH_FACTOR = 1.35  # groove width / cord for a static face seal


@dataclass(frozen=True)
class SealGroove:
    kind: str
    position: str
    size: float  # O-ring cord or gasket thickness
    r_center: float
    width: float
    depth: float
    z_face: float  # plane of the face the groove is cut into
    gap: float  # extra closed height between the pressing faces (shoulder gap)
    face_inner: float  # radial span of the face that presses the seal
    face_outer: float

    @property
    def r_inner(self) -> float:
        return self.r_center - self.width / 2

    @property
    def r_outer(self) -> float:
        return self.r_center + self.width / 2

    @property
    def closed_height(self) -> float:
        """Room for the seal once the cap is seated."""
        return self.depth + self.gap

    @property
    def compression(self) -> float:
        """Squeeze as a share of the free seal size."""
        return (self.size - self.closed_height) / self.size

    @property
    def seal_area(self) -> float:
        if self.kind == "o_ring":
            return math.pi * self.size ** 2 / 4
        return self.size * self.gasket_width

    @property
    def fill(self) -> float:
        """Seal cross-section over the closed groove cross-section."""
        return self.seal_area / max(self.width * self.closed_height, 1e-9)

    @property
    def gasket_width(self) -> float:
        """Printed gasket width: a fit gap to the groove, and room to spread.

        A flexible gasket keeps its volume, so a squeezed gasket gets wider;
        it is printed narrow enough to fill at most 90% of the closed groove.
        """
        spread = 0.9 * self.width * self.closed_height / self.size
        return max(min(self.width - GASKET_FIT, spread), 0.2)

    @property
    def into_cap(self) -> bool:
        return self.position == "rim"

    def seal_z_range(self) -> tuple[float, float]:
        """Axial extent of the free (uncompressed) seal resting in its groove."""
        if self.into_cap:
            top = self.z_face + self.depth
            return top - self.size, top
        bottom = self.z_face - self.depth
        return bottom, bottom + self.size

    def summary(self) -> dict:
        out = {
            "type": self.kind,
            "position": self.position,
            "size_mm": round(self.size, 3),
            "groove_inner_diameter_mm": round(2 * self.r_inner, 3),
            "groove_outer_diameter_mm": round(2 * self.r_outer, 3),
            "groove_width_mm": round(self.width, 3),
            "groove_depth_mm": round(self.depth, 3),
            "compression_pct": round(100 * self.compression, 1),
            "fill_pct": round(100 * self.fill, 1),
        }
        if self.kind == "o_ring":
            # Face seal: the ring sits against the inner groove wall.
            out["o_ring_inner_diameter_mm"] = round(2 * self.r_inner, 2)
        else:
            out["gasket_inner_diameter_mm"] = round(2 * (self.r_center - self.gasket_width / 2), 3)
            out["gasket_outer_diameter_mm"] = round(2 * (self.r_center + self.gasket_width / 2), 3)
            out["gasket_thickness_mm"] = round(self.size, 3)
        return out


def make_groove(p: dict, *, face_inner: float, face_outer: float, z_face: float, gap: float) -> SealGroove | None:
    kind = p["seal_type"]
    if kind not in ("o_ring", "flat_gasket"):
        return None
    size = p["seal_size"]
    face = max(face_outer - face_inner, 0.0)
    width = p["seal_groove_width"]
    if width <= 0:
        width = O_RING_WIDTH_FACTOR * size if kind == "o_ring" else max(face - 0.4, 1.0)
    depth = p["seal_groove_depth"]
    if depth <= 0:
        depth = size * (1 - p["seal_compression"] / 100.0) - gap
    return SealGroove(kind, p["seal_position"], size, (face_inner + face_outer) / 2, width,
                      depth, z_face, gap, face_inner, face_outer)


def groove_checks(g: SealGroove) -> tuple[list[str], list[str]]:
    """Seal-practice checks that need only the groove (placement is checked by the caller)."""
    errors: list[str] = []
    warnings: list[str] = []
    if g.depth < 0.3:
        errors.append("The seal is too thin for its groove and the gap under the cap; use a thicker seal or a smaller gap.")
        return errors, warnings
    c = g.compression
    if c <= 0.05:
        errors.append("The seal is barely compressed; reduce the groove depth or use a thicker seal.")
    elif c >= 0.5:
        errors.append("The seal is compressed by more than half; deepen the groove.")
    elif c < 0.10 or c > 0.40:
        warnings.append("Seal compression is outside 10 to 40 percent; the seal may leak or the cap may be hard to close.")
    if g.fill > 1.0:
        errors.append("The seal groove is too small for the compressed seal; widen or deepen it.")
    elif g.fill > 0.9:
        warnings.append("The seal groove is almost full when closed; leave room for the compressed seal.")
    if g.kind == "o_ring" and g.width < g.size:
        errors.append("The groove is narrower than the O-ring.")
    if g.width > g.face_outer - g.face_inner + 1e-6:
        if g.position == "rim":
            warnings.append("The seal groove is wider than the container rim; increase the neck wall.")
        else:
            warnings.append("The seal groove is wider than the cap wall; increase the cap wall.")
    return errors, warnings


def segment_distance(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L = dx * dx + dy * dy
    t = 0.0 if L <= 0 else min(1.0, max(0.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def _segments_cross(a, b, c, d) -> bool:
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return o1 * o2 < 0 and o3 * o4 < 0


def polyline_gap(rect: tuple[float, float, float, float], polyline: list[tuple[float, float]]) -> float:
    """Smallest distance between a (r0, z0, r1, z1) rectangle and a polyline in the meridian plane."""
    r0, z0, r1, z1 = rect
    edges = [((r0, z0), (r1, z0)), ((r1, z0), (r1, z1)), ((r1, z1), (r0, z1)), ((r0, z1), (r0, z0))]
    best = math.inf
    for i in range(len(polyline) - 1):
        a, b = polyline[i], polyline[i + 1]
        for corner in ((r0, z0), (r1, z0), (r1, z1), (r0, z1)):
            best = min(best, segment_distance(corner, a, b))
        for q in (a, b):
            if r0 <= q[0] <= r1 and z0 <= q[1] <= z1:
                return 0.0
            for e in edges:
                best = min(best, segment_distance(q, *e))
        if any(_segments_cross(a, b, *e) for e in edges):
            return 0.0
    return best
