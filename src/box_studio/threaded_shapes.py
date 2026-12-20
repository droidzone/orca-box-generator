"""Body outlines and cap surface patterns for the Threaded Container Designer.

Outlines are convex, star-shaped about the axis and described by their polar
radius ``R(theta)``, so every ring of a body shares the part's angular grid.
Rounded shapes are exact Minkowski sums (core polygon + disc), and an inward
offset is the same construction with smaller core/radius, so walls keep their
true normal thickness on flat sides and around corners.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Outline:
    """Rounded convex polygon (or circle) centred on the axis."""

    kind: str  # "round" | "rounded_square" | "rectangle" | "polygon"
    half_x: float = 0.0  # rectangle half width (X)
    half_y: float = 0.0  # rectangle half length (Y)
    radius: float = 0.0  # circle radius, or polygon inradius (half across flats)
    sides: int = 0
    corner: float = 0.0  # corner rounding radius

    def offset(self, inset: float) -> "Outline":
        """Outline moved inward by ``inset`` along the normals."""
        if self.kind == "round":
            return Outline("round", radius=self.radius - inset)
        corner = max(self.corner - inset, 0.0)
        return Outline(self.kind, self.half_x - inset, self.half_y - inset, self.radius - inset,
                       self.sides, corner)

    # Core polygon (outline minus the corner disc) ---------------------------------
    def _core_vertices(self) -> np.ndarray:
        if self.kind in ("rounded_square", "rectangle"):
            a, b = self.half_x - self.corner, self.half_y - self.corner
            return np.array([[a, -b], [a, b], [-a, b], [-a, -b]], dtype=float)
        n = self.sides
        ri = self.radius - self.corner  # core inradius
        rc = ri / math.cos(math.pi / n)
        # A flat faces -Y (front), like the box styles.
        angles = -math.pi / 2 + math.pi / n + 2 * math.pi * np.arange(n) / n
        return np.column_stack((rc * np.cos(angles), rc * np.sin(angles)))

    def _distance_to_core(self, pts: np.ndarray) -> np.ndarray:
        verts = self._core_vertices()
        a = verts
        b = np.roll(verts, -1, axis=0)
        d = b - a
        ap = pts[:, None, :] - a[None, :, :]
        t = np.clip(np.einsum("pnk,nk->pn", ap, d) / np.maximum(np.einsum("nk,nk->n", d, d), 1e-30), 0, 1)
        closest = a[None] + t[..., None] * d[None]
        dist = np.linalg.norm(pts[:, None, :] - closest, axis=2).min(axis=1)
        # Inside test for a CCW convex polygon.
        cross = d[None, :, 0] * ap[..., 1] - d[None, :, 1] * ap[..., 0]
        inside = np.all(cross >= -1e-12, axis=1)
        return np.where(inside, 0.0, dist)

    def polar_radius(self, theta: np.ndarray) -> np.ndarray:
        theta = np.asarray(theta, dtype=float)
        if self.kind == "round":
            return np.full_like(theta, self.radius)
        u = np.column_stack((np.cos(theta), np.sin(theta)))
        lo = np.zeros(len(theta))
        hi = np.full(len(theta), self.circumradius + 1.0)
        for _ in range(60):  # bisection on the convex set's boundary
            mid = (lo + hi) / 2
            outside = self._distance_to_core(u * mid[:, None]) > self.corner
            hi = np.where(outside, mid, hi)
            lo = np.where(outside, lo, mid)
        return (lo + hi) / 2

    @property
    def inradius(self) -> float:
        if self.kind == "round":
            return self.radius
        if self.kind in ("rounded_square", "rectangle"):
            return min(self.half_x, self.half_y)
        return self.radius

    @property
    def circumradius(self) -> float:
        if self.kind == "round":
            return self.radius
        if self.kind in ("rounded_square", "rectangle"):
            return math.hypot(self.half_x - self.corner, self.half_y - self.corner) + self.corner
        return (self.radius - self.corner) / math.cos(math.pi / self.sides) + self.corner

    def corner_angles(self, per_corner: int = 12) -> np.ndarray:
        """Extra angular samples across every rounded corner arc."""
        if self.kind == "round":
            return np.zeros(0)
        verts = self._core_vertices()
        n = len(verts)
        out = []
        for i in range(n):
            prev_v, v, next_v = verts[i - 1], verts[i], verts[(i + 1) % n]
            e1, e2 = v - prev_v, next_v - v
            n1 = np.array([e1[1], -e1[0]]) / np.linalg.norm(e1)
            n2 = np.array([e2[1], -e2[0]]) / np.linalg.norm(e2)
            a1, a2 = math.atan2(n1[1], n1[0]), math.atan2(n2[1], n2[0])
            if a2 < a1:
                a2 += 2 * math.pi
            for s in np.linspace(0, 1, per_corner + 1):
                ang = a1 + (a2 - a1) * s
                p = v + self.corner * np.array([math.cos(ang), math.sin(ang)])
                out.append(math.atan2(p[1], p[0]))
        return np.mod(np.asarray(out), 2 * math.pi)

    def area(self) -> float:
        theta = np.linspace(0, 2 * math.pi, 4097)
        r = self.polar_radius(theta)
        return float(0.5 * np.trapezoid(r * r, theta))


def angular_grid(outline: Outline, base_count: int, per_corner: int = 12) -> np.ndarray:
    """Sorted angles in [0, 2 pi): a uniform grid plus corner refinement."""
    uniform = np.linspace(0, 2 * math.pi, base_count, endpoint=False)
    theta = np.concatenate((uniform, outline.corner_angles(per_corner)))
    theta = np.unique(np.round(np.mod(theta, 2 * math.pi), 9))
    # Drop near-duplicates that would make sliver columns.
    keep = np.concatenate(([True], np.diff(theta) > 1e-4))
    theta = theta[keep]
    if 2 * math.pi - theta[-1] < 1e-4:
        theta = theta[:-1]
    return theta


# ---------------------------------------------------------------------------
# Cap grip patterns: radial offset g(theta, z) of the cap skirt
# ---------------------------------------------------------------------------
GRIP_DEFAULTS = {
    # kind: (pitch along circumference mm, depth mm, raised?, profile, twist_deg, width share)
    "straight_knurl": (1.6, 0.5, False, "triangle", 0.0, 1.0),
    "diamond_knurl": (2.4, 0.5, False, "triangle", 30.0, 1.0),
    "vertical_ribs": (6.0, 0.8, True, "square", 0.0, 0.35),
    "horizontal_grooves": (2.5, 0.6, False, "triangle", 0.0, 0.6),
    "custom": (4.0, 0.6, True, "round", 15.0, 0.5),
}


def _wave(x: np.ndarray, profile: str, width: float) -> np.ndarray:
    """Periodic bump in [0, 1] with period 1; ``width`` is the bump share."""
    f = np.mod(x, 1.0)
    w = min(max(width, 0.05), 1.0)
    t = np.clip((f - (1 - w) / 2) / w, 0.0, 1.0)  # 0..1 across the bump
    inside = (f >= (1 - w) / 2) & (f <= (1 + w) / 2)
    if profile == "triangle":
        v = 1 - np.abs(2 * t - 1)
    elif profile == "round":
        v = np.sqrt(np.clip(1 - (2 * t - 1) ** 2, 0, 1))
    else:  # square bump with short 45-degree-ish flanks
        v = np.clip(np.minimum(t, 1 - t) * 8, 0, 1)
    return np.where(inside, v, 0.0)


@dataclass(frozen=True)
class GripPattern:
    kind: str
    count: int
    depth: float
    raised: bool
    profile: str
    twist_deg: float
    width: float
    z_lo: float
    z_hi: float
    radius: float
    fade: float = 0.8

    def offset(self, theta: np.ndarray, z: np.ndarray) -> np.ndarray:
        """Signed radial offset (positive = outward).

        ``twist_deg`` is the helix angle of the pattern lines on the cylinder.
        A diamond knurl is the intersection of two opposite-hand knurls: the
        surface keeps the lower of both, leaving pyramids between the grooves.
        """
        theta = np.asarray(theta, dtype=float)
        z = np.asarray(z, dtype=float)
        if self.kind == "smooth" or self.count <= 0 or self.depth <= 0:
            return np.zeros(np.broadcast(theta, z).shape)
        u = self.count * theta / (2 * math.pi)
        shift = (z - self.z_lo) * math.tan(math.radians(self.twist_deg)) * self.count / (2 * math.pi * self.radius)
        if self.kind == "horizontal_grooves":
            pitch = (self.z_hi - self.z_lo) / max(self.count, 1)
            v = _wave((z - self.z_lo) / pitch, self.profile, self.width)
        elif self.kind == "diamond_knurl":
            v = np.maximum(_wave(u + shift, "triangle", 1.0), _wave(u - shift, "triangle", 1.0))
        else:
            v = _wave(u + shift, self.profile, self.width)
        fade = np.minimum(np.clip((z - self.z_lo) / self.fade, 0, 1), np.clip((self.z_hi - z) / self.fade, 0, 1))
        fade = fade * fade * (3 - 2 * fade)
        return (1.0 if self.raised else -1.0) * self.depth * v * fade

    def z_samples(self, base_step: float) -> np.ndarray:
        n = max(2, int(math.ceil((self.z_hi - self.z_lo) / base_step)))
        z = np.linspace(self.z_lo, self.z_hi, n + 1)
        if self.kind == "horizontal_grooves":
            pitch = (self.z_hi - self.z_lo) / max(self.count, 1)
            k = np.arange(self.count + 1)
            w = min(max(self.width, 0.05), 1.0)
            extra = np.concatenate([(k + s) * pitch for s in ((1 - w) / 2, 0.5, (1 + w) / 2)]) + self.z_lo
            z = np.concatenate((z, extra[(extra > self.z_lo) & (extra < self.z_hi)]))
        z = np.concatenate((z, [self.z_lo + self.fade, self.z_hi - self.fade]))
        return np.unique(np.round(z[(z >= self.z_lo) & (z <= self.z_hi)], 7))

    def theta_count(self, minimum: int) -> int:
        """Angular samples: a multiple of the pattern count with fine sampling."""
        if self.kind in ("smooth", "horizontal_grooves") or self.count <= 0:
            return minimum
        # Triangle knurls are exact with their crest/root on the grid.
        per = {"straight_knurl": 4, "diamond_knurl": 8}.get(self.kind, 12)
        n = self.count * per
        while n < minimum:
            n += self.count * per
        return n
