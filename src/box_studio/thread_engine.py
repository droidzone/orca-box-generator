"""Parametric helical thread engine (millimetres, NumPy only, no UI imports).

A thread is a periodic axial profile swept along a helix.  For a point at polar
angle ``theta`` and height ``z`` the helical phase is

    u = (z - z0) / pitch - hand * starts * theta / (2 pi)      (mod 1)

so every surface built from ``radius(theta, z)`` is a true helicoid: the profile
is constant along the helix ``z = z0 + hand * lead * theta / (2 pi)`` with
``lead = starts * pitch``.  Because the profile period is the pitch and the lead is
an integer number of pitches, the phase field is continuous around the axis for
any number of starts.

External (male) and internal (female) threads are built from the same basic
profile but the female surface is *not* a scaled copy: it is the male profile
dilated axially by the axial (flank) clearance and offset radially by the radial
clearance.  Every point of the female surface therefore keeps at least the
radial clearance from the male surface at the mated pose, while flank gaps are
controlled independently.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Iterable, Sequence

import numpy as np

PROFILES = ("fdm_round", "iso_metric", "trapezoidal", "buttress", "square", "custom")
HANDS = ("right", "left")

# Profile presets: (lower flank deg, upper flank deg, depth / pitch, crest share of
# the remaining flat, corner rounding as a share of depth).  A crest share of None
# balances the teeth: the male crest equals the female ridge left in the male
# root after both axial clearances, so neither part gets a weaker tooth.  Flank angles are
# measured from the radial plane (half of the included angle for symmetric
# threads).  "Lower" is the flank facing -Z on the male thread.
PROFILE_PRESETS: dict[str, dict[str, float]] = {
    # 90 degree included angle prints without support; rounded crest and root.
    "fdm_round": {"lower_flank": 45.0, "upper_flank": 45.0, "depth_ratio": 0.30,
                  "crest_share": None, "rounding": 0.45},
    # ISO 68-1 basic profile: H1 = 5/8 H = 0.5413 P, crest P/8, root P/4.
    "iso_metric": {"lower_flank": 30.0, "upper_flank": 30.0, "depth_ratio": 0.541266,
                   "crest_share": 1.0 / 3.0, "rounding": 0.0},
    # ISO 2904 trapezoidal (30 degree included), depth P/2.
    "trapezoidal": {"lower_flank": 15.0, "upper_flank": 15.0, "depth_ratio": 0.5,
                    "crest_share": None, "rounding": 0.0},
    # Load flank faces +Z on the male thread (cap pulled upward / pressure).
    # 45 degree back flank keeps the male thread printable upright.
    "buttress": {"lower_flank": 45.0, "upper_flank": 3.0, "depth_ratio": 0.5,
                 "crest_share": None, "rounding": 0.0},
    # Square thread: 0.5 degree flanks keep the radius function single valued.
    "square": {"lower_flank": 0.5, "upper_flank": 0.5, "depth_ratio": 0.5,
               "crest_share": None, "rounding": 0.0},
    "custom": {"lower_flank": 35.0, "upper_flank": 35.0, "depth_ratio": 0.45,
               "crest_share": 0.5, "rounding": 0.2},
}

MIN_FLAT_SHARE = 0.02  # every profile keeps a little root flat for the solver


class ThreadError(ValueError):
    """Invalid thread definition (message is English source text)."""


@dataclass(frozen=True)
class ThreadSpec:
    """Complete definition of one mating thread pair.

    ``major_diameter`` is the male (container neck) crest diameter.  ``depth`` is
    the radial height of the male thread; 0 selects the profile's default.
    """

    major_diameter: float
    pitch: float
    profile: str = "fdm_round"
    depth: float = 0.0
    lower_flank: float | None = None
    upper_flank: float | None = None
    crest_share: float | None = None
    rounding: float | None = None
    starts: int = 1
    hand: str = "right"
    engagement: float = 10.0
    radial_clearance: float = 0.25
    axial_clearance: float = 0.20
    lead_in: float = 0.8
    runout_deg: float = 90.0

    # ---- derived quantities -------------------------------------------------
    @property
    def hand_sign(self) -> int:
        return 1 if self.hand == "right" else -1

    @property
    def lead(self) -> float:
        """Axial advance per revolution: starts x pitch."""
        return self.starts * self.pitch

    @property
    def start_spacing_deg(self) -> float:
        return 360.0 / self.starts

    @property
    def helix_angle_deg(self) -> float:
        """Lead angle at the pitch diameter."""
        return math.degrees(math.atan(self.lead / (math.pi * self.pitch_diameter)))

    def _preset(self) -> dict[str, float]:
        return PROFILE_PRESETS[self.profile]

    @property
    def flank_lower(self) -> float:
        return float(self.lower_flank if self.lower_flank is not None else self._preset()["lower_flank"])

    @property
    def flank_upper(self) -> float:
        return float(self.upper_flank if self.upper_flank is not None else self._preset()["upper_flank"])

    @property
    def thread_depth(self) -> float:
        return float(self.depth if self.depth and self.depth > 0 else self._preset()["depth_ratio"] * self.pitch)

    @property
    def crest(self) -> float | None:
        value = self.crest_share if self.crest_share is not None else self._preset()["crest_share"]
        return None if value is None else float(value)

    @property
    def corner_rounding(self) -> float:
        return float(self.rounding if self.rounding is not None else self._preset()["rounding"])

    @property
    def root_radius(self) -> float:
        """Male minor (root) radius."""
        return self.major_diameter / 2 - self.thread_depth

    @property
    def pitch_diameter(self) -> float:
        return self.major_diameter - self.thread_depth

    @property
    def female_bore_radius(self) -> float:
        """Female major radius (groove root): male crest + radial clearance."""
        return self.major_diameter / 2 + self.radial_clearance

    @property
    def female_minor_radius(self) -> float:
        """Smallest radius of the female thread ridges."""
        return self.root_radius + self.radial_clearance

    def summary(self) -> dict[str, Any]:
        return {
            "profile": self.profile,
            "pitch_mm": self.pitch,
            "lead_mm": self.lead,
            "starts": self.starts,
            "hand": self.hand,
            "depth_mm": round(self.thread_depth, 4),
            "major_diameter_mm": self.major_diameter,
            "minor_diameter_mm": round(2 * self.root_radius, 4),
            "pitch_diameter_mm": round(self.pitch_diameter, 4),
            "female_major_diameter_mm": round(2 * self.female_bore_radius, 4),
            "female_minor_diameter_mm": round(2 * self.female_minor_radius, 4),
            "helix_angle_deg": round(self.helix_angle_deg, 3),
            "flanks_deg": [self.flank_lower, self.flank_upper],
            "radial_clearance_mm": self.radial_clearance,
            "axial_clearance_mm": self.axial_clearance,
        }


def spec_from_dict(data: dict[str, Any], major_diameter: float) -> ThreadSpec:
    """Build a spec from normalized designer parameters (see threaded_schema)."""
    optional = {}
    if data.get("profile") == "custom":
        optional = {
            "lower_flank": float(data.get("lower_flank", 35.0)),
            "upper_flank": float(data.get("upper_flank", 35.0)),
            "crest_share": float(data.get("crest_share", 0.5)),
            "rounding": float(data.get("rounding", 0.2)),
        }
    return ThreadSpec(
        major_diameter=float(major_diameter),
        pitch=float(data["pitch"]),
        profile=str(data["profile"]),
        depth=float(data.get("depth", 0.0) or 0.0),
        starts=int(data.get("starts", 1)),
        hand=str(data.get("hand", "right")),
        engagement=float(data.get("engagement", 10.0)),
        radial_clearance=float(data.get("radial_clearance", 0.25)),
        axial_clearance=float(data.get("axial_clearance", 0.2)),
        lead_in=float(data.get("lead_in", 0.8)),
        runout_deg=float(data.get("runout_deg", 90.0)),
        **optional,
    )


# ---------------------------------------------------------------------------
# Axial profile
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class AxialProfile:
    """Periodic piecewise-linear radial height over one pitch.

    ``a`` holds strictly increasing axial positions in [0, pitch]; ``h`` holds the
    radial height above the male root (0 = root, depth = crest).  a[0] = 0,
    a[-1] = pitch and h[0] == h[-1].
    """

    a: np.ndarray
    h: np.ndarray
    pitch: float

    def __call__(self, axial: np.ndarray) -> np.ndarray:
        x = np.mod(np.asarray(axial, dtype=float), self.pitch)
        return np.interp(x, self.a, self.h)

    @property
    def breakpoints(self) -> np.ndarray:
        return self.a[:-1]


def _trapezoid_points(spec: ThreadSpec) -> list[tuple[float, float]]:
    p, d = spec.pitch, spec.thread_depth
    lo = math.tan(math.radians(spec.flank_lower)) * d
    up = math.tan(math.radians(spec.flank_upper)) * d
    flat = p - lo - up
    if flat < MIN_FLAT_SHARE * p * 2:
        raise ThreadError(
            "Thread depth is too large for this pitch and flank angle."
        )
    if spec.crest is None:
        crest = (flat - 2 * max(spec.axial_clearance, 0.0)) / 2
    else:
        crest = flat * min(max(spec.crest, 0.0), 1.0)
    crest = min(max(crest, MIN_FLAT_SHARE * p), flat - MIN_FLAT_SHARE * p)
    root = flat - crest
    # Centre the tooth in the period: half root, rise, crest, fall, half root.
    a0 = root / 2
    return [
        (0.0, 0.0),
        (a0, 0.0),
        (a0 + lo, d),
        (a0 + lo + crest, d),
        (a0 + lo + crest + up, 0.0),
        (p, 0.0),
    ]


def _round_corners(points: list[tuple[float, float]], radius: float, steps: int = 4):
    """Replace interior corners with circular-ish fillets (quadratic Bezier)."""
    if radius <= 0:
        return points
    out = [points[0]]
    for i in range(1, len(points) - 1):
        (x0, y0), (x1, y1), (x2, y2) = points[i - 1], points[i], points[i + 1]
        la = math.hypot(x1 - x0, y1 - y0)
        lb = math.hypot(x2 - x1, y2 - y1)
        if la < 1e-9 or lb < 1e-9:
            out.append(points[i])
            continue
        # Do not consume more than 45% of either neighbouring segment.
        t = min(radius, 0.45 * la, 0.45 * lb)
        pa = (x1 - (x1 - x0) * t / la, y1 - (y1 - y0) * t / la)
        pb = (x1 + (x2 - x1) * t / lb, y1 + (y2 - y1) * t / lb)
        for k in range(steps + 1):
            s = k / steps
            bx = (1 - s) ** 2 * pa[0] + 2 * (1 - s) * s * x1 + s ** 2 * pb[0]
            by = (1 - s) ** 2 * pa[1] + 2 * (1 - s) * s * y1 + s ** 2 * pb[1]
            out.append((bx, by))
    out.append(points[-1])
    # Keep strictly increasing axial positions.
    clean = [out[0]]
    for x, y in out[1:]:
        if x > clean[-1][0] + 1e-9:
            clean.append((x, y))
    return clean


def male_profile(spec: ThreadSpec) -> AxialProfile:
    pts = _trapezoid_points(spec)
    if spec.corner_rounding > 0:
        pts = _round_corners(pts, spec.corner_rounding * spec.thread_depth)
    a = np.array([x for x, _ in pts])
    h = np.array([y for _, y in pts])
    a[-1] = spec.pitch
    h[-1] = h[0]
    return AxialProfile(a, h, spec.pitch)


def female_profile(spec: ThreadSpec) -> AxialProfile:
    """Clearance envelope: max over |delta| <= axial clearance of the male height.

    The result is the radial height (above the male root) of the female surface
    *minus* the radial clearance; callers add ``radial_clearance``.  Each male
    tooth is unimodal, so its flat dilation is exact: the rising flank moves by
    -c, the falling flank by +c and the crest widens by 2c.
    """
    male = male_profile(spec)
    c = max(0.0, spec.axial_clearance)
    p = spec.pitch
    a, h = male.a, male.h
    top = h.max()
    peak = np.flatnonzero(h >= top - 1e-12)
    first, last = int(peak[0]), int(peak[-1])
    # Tooth support: from the last root point before the rise to the first after.
    rise_start = int(np.flatnonzero(h[: first + 1] <= 1e-12)[-1])
    fall_end = last + int(np.flatnonzero(h[last:] <= 1e-12)[0])
    tooth_a = np.concatenate((a[rise_start: first + 1] - c, a[last: fall_end + 1] + c))
    tooth_h = np.concatenate((h[rise_start: first + 1], h[last: fall_end + 1]))
    if tooth_a[-1] - tooth_a[0] >= 2 * p - 1e-9:
        raise ThreadError("Axial clearance is too large for this thread profile.")

    def periodic(x):
        x = np.mod(np.asarray(x, dtype=float), p)
        out = np.zeros_like(x)
        for k in (-2, -1, 0, 1, 2):
            out = np.maximum(out, np.interp(x + k * p, tooth_a, tooth_h, left=0.0, right=0.0))
        return out

    # Neighbouring widened teeth may meet in the (rounded) root.  The maximum of
    # the two flanks is convex there, so dense linear sampling stays on the safe
    # (larger) side of the exact envelope.
    knots = np.concatenate(([0.0], np.mod(tooth_a, p), np.linspace(0.0, p, 1201)[:-1]))
    knots = np.unique(np.round(knots, 12))
    knots = knots[knots < p - 1e-12]
    pts_a = np.append(knots, p)
    pts_h = periodic(pts_a)
    pts_h[-1] = pts_h[0]
    if pts_h.min() > 0.35 * spec.thread_depth:
        raise ThreadError("Axial clearance is too large for this thread profile.")
    # Drop collinear interior samples to keep the lattice small.
    keep = np.ones(len(pts_a), dtype=bool)
    for i in range(1, len(pts_a) - 1):
        x0, x1, x2 = pts_a[i - 1], pts_a[i], pts_a[i + 1]
        y0, y1, y2 = pts_h[i - 1], pts_h[i], pts_h[i + 1]
        if abs((y2 - y0) * (x1 - x0) - (y1 - y0) * (x2 - x0)) < 1e-12 and not np.any(np.isclose(x1, np.mod(tooth_a, p))):
            keep[i] = False
    return AxialProfile(pts_a[keep], pts_h[keep], p)


# ---------------------------------------------------------------------------
# Thread surfaces as radius fields r(theta, z)
# ---------------------------------------------------------------------------
def _smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


@dataclass
class ThreadSurface:
    """Radius field of one threaded cylindrical surface.

    ``kind`` is "male" (solid inside the radius) or "female" (solid outside).
    Thread depth fades to zero over ``runout`` (axial mm) at both ends of
    [z_start, z_end].  The male lead-in cone trims the crest towards the top end
    (z_end); the female lead-in widens the bore towards the bottom (mouth).
    """

    spec: ThreadSpec
    kind: str
    z0: float  # helical phase origin (shared by both mating parts)
    z_start: float
    z_end: float
    lead_in_at: str = "top"  # "top" | "bottom" | "none"
    profile: AxialProfile = field(init=False)
    runout: float = field(init=False)

    def __post_init__(self):
        self.profile = male_profile(self.spec) if self.kind == "male" else female_profile(self.spec)
        self.runout = max(
            1e-3,
            min(self.spec.lead * max(self.spec.runout_deg, 1.0) / 360.0, (self.z_end - self.z_start) / 3),
        )

    # Phase / envelope ---------------------------------------------------------
    def axial_phase(self, theta: np.ndarray, z: np.ndarray) -> np.ndarray:
        """Axial coordinate along the profile (mm, periodic in pitch)."""
        s = self.spec
        return (np.asarray(z) - self.z0) - s.hand_sign * s.lead * np.asarray(theta) / (2 * math.pi)

    def envelope(self, z: np.ndarray) -> np.ndarray:
        """Depth factor: fades over the runout at the closed end only.

        The male thread runs out at its bottom (the top is cut by the lead-in
        chamfer); the female thread runs out at its top (the mouth has a chamfer).
        """
        z = np.asarray(z, dtype=float)
        if self.kind == "male":
            env = _smoothstep((z - self.z_start) / self.runout)
        else:
            env = _smoothstep((self.z_end - z) / self.runout)
        return np.where((z < self.z_start) | (z > self.z_end), 0.0, env)

    def radius(self, theta: np.ndarray, z: np.ndarray) -> np.ndarray:
        s = self.spec
        theta = np.asarray(theta, dtype=float)
        z = np.asarray(z, dtype=float)
        h = self.profile(self.axial_phase(theta, z))
        env = self.envelope(z)
        if self.kind == "male":
            r = s.root_radius + h * env
            if self.lead_in_at == "top" and s.lead_in > 0:
                # Chamfer from the root radius at the top end down to full depth.
                cone = s.root_radius + s.thread_depth * np.maximum(self.z_end - z, 0.0) / s.lead_in
                r = np.minimum(r, cone)
            return r
        bore = s.female_bore_radius
        full = s.root_radius + s.radial_clearance + h
        # Faded female ridges recede into the bore (never into the male).
        r = bore - (bore - full) * env
        if self.lead_in_at == "bottom" and s.lead_in > 0:
            cone = bore + s.lead_in - np.maximum(z - self.z_start, 0.0)
            r = np.maximum(r, np.minimum(cone, bore + s.lead_in))
        return r

    # Sampling --------------------------------------------------------------------
    def axial_lattice(self, density: int) -> np.ndarray:
        """Profile sample positions within one pitch (breakpoints + uniform)."""
        p = self.spec.pitch
        uniform = np.linspace(0.0, p, density + 1)[:-1]
        pts = np.unique(np.round(np.concatenate((self.profile.breakpoints, uniform)), 9))
        return pts[pts < p - 1e-9]

    def column_samples(
        self, theta: float, z_lo: float, z_hi: float, lattice: np.ndarray, extra: Iterable[float] = ()
    ) -> np.ndarray:
        """Monotone z samples for one angular column (helix-aligned + fixed)."""
        s = self.spec
        shift = self.z0 + s.hand_sign * s.lead * theta / (2 * math.pi)
        a_lo = max(z_lo, self.z_start - 1e-9)
        a_hi = min(z_hi, self.z_end + 1e-9)
        values = [z_lo, z_hi, *extra]
        if a_hi > a_lo:
            k0 = math.floor((a_lo - shift) / s.pitch) - 1
            k1 = math.ceil((a_hi - shift) / s.pitch) + 1
            ks = np.arange(k0, k1 + 1)
            z = (shift + ks[:, None] * s.pitch + lattice[None, :]).ravel()
            values.extend(z[(z > a_lo) & (z < a_hi)].tolist())
        z = np.unique(np.round(np.asarray(values, dtype=float), 7))
        return z[(z >= z_lo) & (z <= z_hi)]

    def helical_coordinate(self, theta: float, z: np.ndarray) -> np.ndarray:
        """Coordinate along the axis measured from the helix through theta."""
        s = self.spec
        return np.asarray(z) - s.hand_sign * s.lead * theta / (2 * math.pi)


def screw_transform(spec: ThreadSpec, turns: float) -> tuple[float, float]:
    """Rotation (deg, about +Z, CCW from above) and axial lift for unscrewing.

    Unscrewing a right-hand cap turns it counter-clockwise seen from above and
    lifts it by one lead per revolution; a left-hand cap turns the other way.
    """
    angle = spec.hand_sign * 360.0 * turns
    return angle, spec.lead * turns


def minimum_radial_gap(
    male: ThreadSurface, female: ThreadSurface, turns: float = 0.0, n_theta: int = 720, n_z: int = 600
) -> float:
    """Smallest female-minus-male radius over the shared band at a screw pose.

    ``turns`` > 0 lifts the female part along the helix (unscrewing).  Values are
    evaluated analytically on a dense grid; tessellation is checked separately.
    """
    angle, lift = screw_transform(female.spec, turns)
    z_lo = max(male.z_start - male.spec.pitch, female.z_start + lift)
    z_hi = min(male.z_end, female.z_end + lift)
    if z_hi <= z_lo:
        return float("inf")
    theta = np.linspace(0, 2 * math.pi, n_theta, endpoint=False)
    z = np.linspace(z_lo, z_hi, n_z)
    tt, zz = np.meshgrid(theta, z)
    r_m = male.radius(tt, zz)
    # A female point now at (theta, z) came from (theta - angle, z - lift).
    r_f = female.radius(tt - math.radians(angle), zz - lift)
    return float(np.min(r_f - r_m))


def describe_profile(spec: ThreadSpec, kind: str = "male", samples: int = 200) -> dict[str, list[float]]:
    """Axial-section polyline (for the UI's high-zoom inspector)."""
    prof = male_profile(spec) if kind == "male" else female_profile(spec)
    a = np.linspace(0, 2 * spec.pitch, samples)
    base = spec.root_radius + (spec.radial_clearance if kind == "female" else 0.0)
    return {"axial": a.round(5).tolist(), "radius": (base + prof(a)).round(5).tolist()}


def validate_thread(spec: ThreadSpec) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) as English source messages."""
    errors: list[str] = []
    warnings: list[str] = []
    if spec.profile not in PROFILES:
        errors.append("Unknown thread profile.")
        return errors, warnings
    if spec.hand not in HANDS:
        errors.append("Thread hand must be right or left.")
    if spec.starts < 1 or spec.starts > 8:
        errors.append("Thread starts must be between 1 and 8.")
    if spec.pitch < 0.5:
        errors.append("Thread pitch must be at least 0.5 mm.")
    d = spec.thread_depth
    if d < 0.3:
        errors.append("Thread depth is below 0.3 mm; the thread will not hold.")
    try:
        male_profile(spec)
        female_profile(spec)
    except ThreadError as exc:
        errors.append(str(exc))
    if spec.major_diameter < 8:
        errors.append("Thread diameter must be at least 8 mm.")
    elif spec.pitch > spec.major_diameter / 4:
        errors.append("Pitch is too coarse for this thread diameter.")
    if spec.lead > math.pi * spec.pitch_diameter * math.tan(math.radians(25)):
        errors.append("Thread lead is too steep; reduce starts or pitch.")
    if spec.radial_clearance < 0.05 or spec.radial_clearance > 1.0:
        errors.append("Radial clearance must be between 0.05 and 1.0 mm.")
    if spec.axial_clearance < 0.0 or spec.axial_clearance > 1.0:
        errors.append("Axial clearance must be between 0 and 1.0 mm.")
    if spec.radial_clearance >= d * 0.8:
        errors.append("Radial clearance leaves too little thread overlap.")
    if spec.engagement < max(2 * spec.pitch, 3.0):
        errors.append("Thread engagement is too short; use at least two pitches.")
    elif spec.engagement < 3 * spec.pitch:
        warnings.append("Short thread engagement; fewer than three pitches are engaged.")
    if min(spec.flank_lower, spec.flank_upper) < 20 and spec.profile not in ("buttress", "square"):
        warnings.append("Steep thread flanks may need slower printing.")
    if spec.flank_lower < 25 and d > 1.0:
        warnings.append("The lower thread flank overhangs more than 65 degrees; print slowly or use a rounded FDM profile.")
    return errors, warnings
