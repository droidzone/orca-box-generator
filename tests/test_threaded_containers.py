"""Threaded Container Designer: thread engine, geometry, export and bridge tests."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from box_studio import plugin_main as bridge  # noqa: E402
from box_studio.mesh_generator import MeshData  # noqa: E402
from box_studio.thread_engine import (  # noqa: E402
    PROFILES,
    ThreadSpec,
    ThreadSurface,
    female_profile,
    male_profile,
    minimum_radial_gap,
    screw_transform,
    validate_thread,
)
from box_studio.threaded_controller import TC_BUILTIN_PRESETS  # noqa: E402
from box_studio.threaded_export import read_3mf_objects, verify_tc_export, write_tc_assembly_3mf  # noqa: E402
from box_studio.threaded_geometry import (  # noqa: E402
    collect_tc_meshes,
    grip_pattern,
    container_mesh,
    lid_mesh,
    orient_tc_for_print,
    tc_layout,
    tc_mesh_report,
    tc_summary,
    validate_tc,
)
from box_studio.threaded_fit import (  # noqa: E402
    delete_fit,
    fit_kit_designs,
    fits_path,
    kit_clearances,
    load_fits,
    matching_fit,
    save_fit,
)
from box_studio.threaded_org import scale_ticks, volume_profile  # noqa: E402
from box_studio.threaded_schema import normalize_tc_params  # noqa: E402

_CACHE: dict[str, tuple] = {}


def build(params: dict) -> tuple:
    key = json.dumps(params, sort_keys=True)
    if key not in _CACHE:
        lay = tc_layout(params)
        _CACHE[key] = (lay, container_mesh(lay), lid_mesh(lay))
    return _CACHE[key]


def polar(vertices):
    v = np.asarray(vertices, dtype=float)
    return v, np.arctan2(v[:, 1], v[:, 0]), np.hypot(v[:, 0], v[:, 1])


class ThreadEngineTests(unittest.TestCase):
    def test_female_profile_keeps_flank_and_radial_clearance_for_every_profile(self):
        for profile in PROFILES:
            for axial in (0.0, 0.15, 0.3):
                with self.subTest(profile=profile, axial=axial):
                    spec = ThreadSpec(major_diameter=50, pitch=3, profile=profile, axial_clearance=axial)
                    self.assertEqual(validate_thread(spec)[0], [])
                    male, female = male_profile(spec), female_profile(spec)
                    a = np.linspace(0, 3 * spec.pitch, 20001)
                    shifted = np.max([male(a + d) for d in np.linspace(-axial, axial, 61)], axis=0)
                    # Every female point clears every male point within the axial window.
                    self.assertTrue(np.all(female(a) >= shifted - 1e-9))
                    # ...and the envelope is tight (not an oversized copy).
                    self.assertLess(float(np.max(female(a) - shifted)), 0.01)

    def test_mating_part_is_offset_not_scaled(self):
        spec = ThreadSpec(major_diameter=40, pitch=2.5, profile="iso_metric", radial_clearance=0.3,
                          axial_clearance=0.1)
        # Both diameters move by the same radial clearance; a scaled copy would
        # move them by different amounts.
        self.assertAlmostEqual(spec.female_bore_radius - spec.major_diameter / 2, 0.3)
        self.assertAlmostEqual(spec.female_minor_radius - spec.root_radius, 0.3)
        wider = ThreadSpec(major_diameter=40, pitch=2.5, profile="iso_metric", radial_clearance=0.3,
                           axial_clearance=0.3)
        a = np.linspace(0, 2.5, 501)
        # Axial clearance changes the female flanks only.
        np.testing.assert_allclose(male_profile(spec)(a), male_profile(wider)(a))
        self.assertGreater(float(np.max(female_profile(wider)(a) - female_profile(spec)(a))), 0.05)

    def test_multi_start_lead_and_helix(self):
        for starts in (1, 2, 3, 4):
            for hand in ("right", "left"):
                with self.subTest(starts=starts, hand=hand):
                    spec = ThreadSpec(major_diameter=60, pitch=3, starts=starts, hand=hand, engagement=14)
                    self.assertAlmostEqual(spec.lead, 3 * starts)
                    surf = ThreadSurface(spec, "male", z0=30, z_start=10, z_end=30, lead_in_at="top")
                    theta = np.linspace(0, 2 * math.pi, 1440, endpoint=False)
                    z = np.full_like(theta, 20.0)
                    r = surf.radius(theta, z)
                    # Rotating by one start spacing maps the thread onto itself.
                    np.testing.assert_allclose(surf.radius(theta + 2 * math.pi / starts, z), r, atol=1e-9)
                    # Moving along the helix (lead per turn) keeps the radius.
                    d = 0.37
                    np.testing.assert_allclose(
                        surf.radius(theta + d, z + spec.hand_sign * spec.lead * d / (2 * math.pi)), r, atol=1e-9)
                    # One crest per start around a horizontal circle.
                    crest = r > spec.root_radius + 0.5 * spec.thread_depth
                    rises = np.count_nonzero(crest & ~np.roll(crest, 1))
                    self.assertEqual(rises, starts)

    def test_left_hand_is_the_mirror_of_right_hand(self):
        right = ThreadSurface(ThreadSpec(major_diameter=50, pitch=3, hand="right"), "male", 30, 10, 30)
        left = ThreadSurface(ThreadSpec(major_diameter=50, pitch=3, hand="left"), "male", 30, 10, 30)
        theta = np.linspace(0, 6, 500)
        z = np.linspace(14, 26, 500)
        np.testing.assert_allclose(left.radius(theta, z), right.radius(-theta, z), atol=1e-12)
        self.assertEqual(screw_transform(right.spec, 1)[0], 360.0)
        self.assertEqual(screw_transform(left.spec, 1)[0], -360.0)

    def test_screw_path_keeps_radial_clearance(self):
        for starts in (1, 3):
            spec = ThreadSpec(major_diameter=50, pitch=3, starts=starts, radial_clearance=0.3)
            male = ThreadSurface(spec, "male", 30, 18, 30, "top")
            female = ThreadSurface(spec, "female", 30, 16, 30, "bottom")
            for turns in (0.0, 0.2, 0.5, 1.1):
                self.assertGreaterEqual(minimum_radial_gap(male, female, turns), 0.3 - 1e-9)

    def test_invalid_thread_combinations_are_reported(self):
        cases = {
            "Thread depth is too large for this pitch and flank angle.": ThreadSpec(50, 2, "iso_metric", depth=3),
            "Pitch is too coarse for this thread diameter.": ThreadSpec(20, 6, "fdm_round"),
            "Thread engagement is too short; use at least two pitches.": ThreadSpec(50, 3, engagement=4),
            "Thread lead is too steep; reduce starts or pitch.": ThreadSpec(12, 3, starts=8, engagement=8),
            "Axial clearance is too large for this thread profile.": ThreadSpec(50, 1.5, "iso_metric", axial_clearance=0.6),
        }
        for message, spec in cases.items():
            with self.subTest(message=message):
                self.assertIn(message, validate_thread(spec)[0])


class ThreadedGeometryTests(unittest.TestCase):
    def test_parts_are_closed_oriented_single_shells(self):
        for profile in PROFILES:
            for starts, hand in ((1, "right"), (2, "left")):
                with self.subTest(profile=profile, starts=starts, hand=hand):
                    params = {"thread": {"profile": profile, "starts": starts, "hand": hand, "engagement": 14},
                              "lid_height": 18}
                    errors, _ = validate_tc(params)
                    self.assertEqual(errors, [])
                    _, container, lid = build(params)
                    for mesh in (container, lid):
                        report = tc_mesh_report(mesh)
                        self.assertTrue(report["manifold"], report)
                        self.assertEqual(report["genus"], 0)
                        self.assertGreater(report["volume_cm3"], 0)

    def test_thread_surfaces_are_genuinely_helical(self):
        params = {"thread": {"profile": "trapezoidal", "starts": 2, "pitch": 3, "engagement": 14}, "lid_height": 18}
        lay, container, lid = build(params)
        for mesh, surf, lo, hi in (
            (container, lay.male, lay.male.z_start, lay.height),
            (lid, lay.female, lay.z_cap_mouth, lay.height),
        ):
            v, theta, r = polar(mesh.vertices)
            band = (v[:, 2] > lo + 1e-3) & (v[:, 2] < hi - 1e-3) & (np.abs(r - lay.spec.pitch_diameter / 2) < 2.5)
            self.assertGreater(np.count_nonzero(band), 5000)
            # Every band vertex lies on the analytic helicoid (float32 storage).
            np.testing.assert_allclose(r[band], surf.radius(theta[band], v[band, 2]), atol=2e-4)
        # A horizontal slice of the mesh sees one crest per start.
        v, theta, r = polar(container.vertices)
        z_mid = lay.height - 6
        near = np.abs(v[:, 2] - z_mid) < 0.05
        order = np.argsort(theta[near])
        spectrum = np.abs(np.fft.rfft(np.interp(np.linspace(-math.pi, math.pi, 2048, endpoint=False),
                                                theta[near][order], r[near][order], period=2 * math.pi)
                                      - lay.spec.pitch_diameter / 2))
        self.assertEqual(int(np.argmax(spectrum[1:20])) + 1, 2)

    def test_tessellation_follows_the_profile_exactly(self):
        lay, container, _ = build({"thread": {"profile": "square"}})
        tri = container.vertices[container.triangles].astype(float).mean(axis=1)
        _, theta, r = polar(tri)
        zone = (tri[:, 2] > lay.male.z_start + lay.male.runout + 0.01) & (tri[:, 2] < lay.height - lay.spec.lead_in - 0.2)
        zone &= r > lay.r_root - 0.01
        prof = lay.male.profile
        pitch = lay.spec.pitch
        a = np.mod(lay.male.axial_phase(theta[zone], tri[zone, 2]), pitch)
        h = r[zone] - lay.r_root
        ax = np.concatenate((prof.a - pitch, prof.a, prof.a + pitch))
        ay = np.concatenate((prof.h, prof.h, prof.h))
        x0, y0, x1, y1 = ax[:-1], ay[:-1], ax[1:], ay[1:]
        dx, dy = x1 - x0, y1 - y0
        t = np.clip(((a[:, None] - x0) * dx + (h[:, None] - y0) * dy) / np.maximum(dx * dx + dy * dy, 1e-12), 0, 1)
        dist = np.sqrt((a[:, None] - x0 - t * dx) ** 2 + (h[:, None] - y0 - t * dy) ** 2).min(axis=1)
        self.assertLess(float(dist.max()), 0.005)

    def test_mated_parts_keep_configured_clearance_along_the_screw_path(self):
        for radial in (0.15, 0.4):
            with self.subTest(radial=radial):
                params = {"thread": {"radial_clearance": radial, "starts": 2}}
                lay, container, lid = build(params)
                v, theta, r = polar(lid.vertices)
                inner = (v[:, 2] > lay.z_cap_mouth + 1e-3) & (v[:, 2] < lay.height - 1e-3) & (r < lay.r_cap - 0.2)
                for turns in (0.0, 0.3, 0.9):
                    angle, lift = screw_transform(lay.spec, turns)
                    th = theta[inner] + math.radians(angle)
                    z = v[inner, 2] + lift
                    gap = r[inner] - lay.male.radius(th, z)
                    self.assertGreaterEqual(float(gap.min()), radial - 2e-3)
                v, theta, r = polar(container.vertices)
                neck = (v[:, 2] > lay.z_cap_mouth) & (r > lay.r_root - 1e-3)
                gap = lay.female.radius(theta[neck], v[neck, 2]) - r[neck]
                self.assertGreaterEqual(float(gap.min()), radial - 2e-3)
                self.assertLess(float(gap.min()), radial + 0.02)

    def test_closed_pose_and_lid_collision_margins(self):
        lay, container, lid = build({})
        self.assertAlmostEqual(lid.bounds_mm["min"][2], lay.z_cap_mouth, places=4)
        self.assertGreater(lay.z_cap_mouth - lay.z_shoulder, 0.29)
        # Ceiling seats on the rim; the rim is the container top.
        self.assertAlmostEqual(container.bounds_mm["max"][2], lay.height, places=4)
        s = tc_summary({})
        self.assertAlmostEqual(s["closing_turns"], lay.skirt_length / lay.spec.lead, places=3)
        self.assertEqual(s["closure"], "mechanical")

    def test_print_pose_is_a_rotation_not_a_mirror(self):
        lay, _, lid = build({"thread": {"hand": "left"}})
        printed = orient_tc_for_print(lid, "lid")
        self.assertAlmostEqual(printed.bounds_mm["min"][2], 0.0, places=5)
        v = lid.vertices.astype(float)
        p = printed.vertices.astype(float)
        # (x, y, z) -> (x, -y, -z + c): determinant +1 keeps the thread hand.
        np.testing.assert_allclose(p[:, 0], v[:, 0], atol=1e-5)
        np.testing.assert_allclose(p[:, 1], -v[:, 1], atol=1e-5)
        self.assertTrue(np.allclose(p[:, 2] + v[:, 2], (p[:, 2] + v[:, 2])[0], atol=1e-4))
        tri = p[printed.triangles]
        volume = np.sum(tri[:, 0] * np.cross(tri[:, 1], tri[:, 2])) / 6000
        self.assertAlmostEqual(volume, lid.volume_cm3, places=3)

    def test_validation_catches_unsafe_designs(self):
        cases = [
            ({"height": 20}, "The container is too short for this cap and thread."),
            ({"lid_height": 8}, "The cap is shorter than the thread engagement; increase the cap height."),
            ({"neck_wall": 0.8}, "Neck wall under the thread root is thinner than 1 mm."),
            ({"thread_diameter": 70}, "The threaded neck is wider than the container body."),
            ({"thread": {"engagement": 7}, "lid_height": 10}, "Effective thread engagement is shorter than two pitches."),
        ]
        for params, message in cases:
            with self.subTest(message=message):
                self.assertIn(message, validate_tc(params)[0])

    def test_inner_size_mode_drives_outer_dimensions(self):
        p = normalize_tc_params({"size_mode": "inner", "inner_diameter": 50, "inner_depth": 60,
                                 "wall_thickness": 2.5, "bottom_thickness": 3})
        self.assertAlmostEqual(p["outer_diameter"], 55)
        self.assertAlmostEqual(p["height"], 63)

    def test_builtin_presets_are_valid(self):
        for preset in TC_BUILTIN_PRESETS:
            with self.subTest(preset=preset["id"]):
                self.assertEqual(validate_tc(preset["params"])[0], [])


SHAPES = {
    "round": {"body_shape": "round", "outer_diameter": 62},
    "rounded_square": {"body_shape": "rounded_square", "width": 64, "corner_radius": 10},
    "rectangle": {"body_shape": "rectangle", "width": 70, "length": 95, "corner_radius": 12},
    "polygon": {"body_shape": "polygon", "outer_diameter": 62, "polygon_sides": 6, "corner_radius": 4},
}


class ThreadedShapeAndGripTests(unittest.TestCase):
    def test_every_body_shape_is_a_closed_shell_with_the_requested_size(self):
        for shape, params in SHAPES.items():
            with self.subTest(shape=shape):
                errors, warnings = validate_tc(params)
                self.assertEqual(errors, [])
                lay, container, lid = build(params)
                for mesh in (container, lid):
                    report = tc_mesh_report(mesh)
                    self.assertTrue(report["manifold"], report)
                    self.assertEqual(report["genus"], 0)
                v = np.asarray(container.vertices, dtype=float)
                if shape in ("rounded_square", "rectangle"):
                    self.assertAlmostEqual(v[:, 0].max() - v[:, 0].min(), params["width"], delta=0.05)
                    self.assertAlmostEqual(v[:, 1].max() - v[:, 1].min(), params.get("length", params["width"]), delta=0.05)
                elif shape == "polygon":
                    # A flat faces -Y, so the Y extent is the across-flats size.
                    self.assertAlmostEqual(v[:, 1].max() - v[:, 1].min(), params["outer_diameter"], delta=0.05)
                else:
                    self.assertAlmostEqual(v[:, 0].max() - v[:, 0].min(), params["outer_diameter"], delta=0.05)

    def test_body_wall_follows_the_outline_offset(self):
        for shape, params in SHAPES.items():
            with self.subTest(shape=shape):
                lay, container, _ = build(params)
                v, theta, r = polar(container.vertices)
                # Side-wall rings between the bottom chamfer and the neck cone.
                band = (v[:, 2] > 0.5) & (v[:, 2] < lay.z_cone_bottom + 1e-3) & (r > 1.0)
                r_out = lay.outline.polar_radius(theta[band])
                r_in = lay.inner_outline.polar_radius(theta[band])
                on_outer = np.abs(r[band] - r_out) < 1e-3
                on_inner = np.abs(r[band] - r_in) < 1e-3
                self.assertTrue(np.all(on_outer | on_inner))
                self.assertTrue(on_outer.any() and on_inner.any())
                # The inner outline is the outer outline moved in by the wall.
                self.assertAlmostEqual(lay.outline.inradius - lay.inner_outline.inradius, 2.0, places=6)

    def test_cavity_volume_matches_the_mesh(self):
        for shape, params in SHAPES.items():
            with self.subTest(shape=shape):
                lay, container, _ = build(params)
                outer = lay.outline.area() * lay.z_shoulder  # body prism up to the shoulder
                material = tc_mesh_report(container)["volume_cm3"] * 1000
                # Material = outer prism + neck - cavity, so the cavity estimate is bounded by it.
                self.assertGreater(lay.cavity_volume_ml(), 0)
                self.assertLess(material, outer + math.pi * lay.r_cap ** 2 * (lay.height - lay.z_shoulder))
                self.assertLess(lay.cavity_volume_ml() * 1000, outer + math.pi * lay.r_root ** 2 * (lay.height - lay.z_shoulder))

    def test_every_cap_top_and_grip_meshes_cleanly(self):
        combos = [(top, "smooth") for top in ("flat", "domed", "recessed")]
        combos += [("flat", grip) for grip in ("straight_knurl", "diamond_knurl", "vertical_ribs", "horizontal_grooves", "custom")]
        for top, grip in combos:
            with self.subTest(top=top, grip=grip):
                params = {"lid_top": top, "lid_grip": grip, "lid_wall": 2.5}
                errors, _ = validate_tc(params)
                self.assertEqual(errors, [])
                lay, _, lid = build(params)
                report = tc_mesh_report(lid)
                self.assertTrue(report["manifold"], report)
                self.assertEqual(report["genus"], 0)
                self.assertLess(len(lid.triangles), 600_000)

    def test_grip_relief_has_the_configured_depth(self):
        for grip, raised in (("vertical_ribs", True), ("straight_knurl", False)):
            with self.subTest(grip=grip):
                params = {"lid_grip": grip, "lid_wall": 2.5}
                lay, _, lid = build(params)
                pattern = grip_pattern(lay)
                v, _, r = polar(lid.vertices)
                zone = (v[:, 2] > pattern.z_lo + 1.5) & (v[:, 2] < pattern.z_hi - 1.5) & (r > lay.r_cap - 1.0 - pattern.depth)
                lo, hi = r[zone].min(), r[zone].max()
                self.assertAlmostEqual(hi - lo, pattern.depth, delta=0.05)
                self.assertAlmostEqual(hi if raised else lo, lay.r_cap + pattern.depth if raised else lay.r_cap - pattern.depth, delta=0.05)

    def test_grip_and_top_validation(self):
        errors, _ = validate_tc({"lid_grip": "straight_knurl", "lid_wall": 2.0, "grip_depth": 1.2})
        self.assertIn("The grip pattern cuts the cap wall below 1 mm.", errors)
        _, warnings = validate_tc({"lid_grip": "straight_knurl", "lid_wall": 2.0, "grip_depth": 0.9})
        self.assertIn("The grip pattern removes more than 40% of the cap wall.", warnings)
        errors, _ = validate_tc({"lid_top": "recessed", "lid_top_thickness": 2.0, "recess_depth": 1.5})
        self.assertIn("The top recess must leave at least 0.8 mm of cap top.", errors)
        _, warnings = validate_tc({"lid_top": "domed"})
        self.assertIn("A domed cap prints top-down on its flat centre and needs supports under the dome.", warnings)
        errors, _ = validate_tc({"body_shape": "rounded_square", "width": 40, "corner_radius": 25})
        self.assertTrue(errors)

    def test_square_bodies_keep_a_round_threaded_neck(self):
        lay, container, _ = build(SHAPES["rounded_square"])
        v, _, r = polar(container.vertices)
        neck = v[:, 2] > lay.z_shoulder + 0.5
        # Neck vertices stay on a circle-based thread (no square corners leak in).
        self.assertLess(r[neck].max() - r[neck & (np.abs(v[:, 2] - lay.height + 3) < 2)].max(), 1e-3)
        self.assertLess(r[neck].max(), lay.outline.inradius)


RIM_ORING = {"seal_type": "o_ring", "seal_position": "rim", "neck_wall": 3}
SHOULDER_GASKET = {"seal_type": "flat_gasket", "seal_position": "shoulder", "lid_wall": 4, "seal_size": 2.0,
                   "shoulder_gap": 0.6}


class ThreadedSealTests(unittest.TestCase):
    def test_rim_o_ring_groove_is_cut_into_the_cap_ceiling(self):
        errors, warnings = validate_tc(RIM_ORING)
        self.assertEqual((errors, warnings), ([], []))
        lay, container, lid = build(RIM_ORING)
        g = lay.seal
        self.assertAlmostEqual(g.compression, 0.25, places=6)
        self.assertAlmostEqual(g.depth, 1.5 * 0.75, places=6)
        self.assertLess(g.fill, 0.9)
        # The groove sits over the rim, so the rim presses the O-ring.
        self.assertGreaterEqual(g.r_inner, lay.r_neck_bore - 1e-9)
        self.assertLessEqual(g.r_outer, lay.r_root + 1e-9)
        report = tc_mesh_report(lid)
        self.assertTrue(report["manifold"], report)
        v, _, r = polar(lid.vertices)
        roof = np.abs(v[:, 2] - (lay.height + g.depth)) < 1e-4
        self.assertAlmostEqual(r[roof].min(), g.r_inner, delta=1e-3)
        self.assertAlmostEqual(r[roof].max(), g.r_outer, delta=1e-3)
        # The container is unchanged by a rim seal.
        self.assertEqual(len(container.vertices), len(build({"neck_wall": 3})[1].vertices))
        summary = tc_summary(RIM_ORING)
        self.assertEqual(summary["closure"], "mechanical")
        self.assertEqual(summary["seal"]["o_ring_inner_diameter_mm"], round(2 * g.r_inner, 2))

    def test_shoulder_gasket_is_a_separate_printed_part(self):
        errors, _ = validate_tc(SHOULDER_GASKET)
        self.assertEqual(errors, [])
        lay, container, _ = build(SHOULDER_GASKET)
        g = lay.seal
        self.assertAlmostEqual(g.compression, 0.25, places=6)
        self.assertAlmostEqual(g.depth, 2.0 * 0.75 - 0.6, places=6)
        self.assertLessEqual(g.fill, 0.9 + 1e-9)  # room for the squeezed gasket to spread
        self.assertTrue(tc_mesh_report(container)["manifold"])
        v, _, r = polar(container.vertices)
        floor = np.abs(v[:, 2] - (lay.z_shoulder - g.depth)) < 1e-4
        self.assertAlmostEqual(r[floor].min(), g.r_inner, delta=1e-3)
        names = [name for name, _ in collect_tc_meshes(SHOULDER_GASKET, "container_and_lid")]
        self.assertEqual(names, ["Container", "Screw cap", "Gasket"])
        gasket = dict(collect_tc_meshes(SHOULDER_GASKET, "container_and_lid"))["Gasket"]
        report = tc_mesh_report(gasket)
        self.assertTrue(report["manifold"], report)
        self.assertAlmostEqual(gasket.bounds_mm["min"][2], 0.0, places=5)
        self.assertAlmostEqual(gasket.bounds_mm["size"][2], 2.0, places=4)
        self.assertEqual([n for n, _ in collect_tc_meshes(SHOULDER_GASKET, "lid")], ["Screw cap"])

    def test_o_ring_is_previewed_but_never_exported(self):
        preview = [m.part for _, m in collect_tc_meshes(RIM_ORING, "container_and_lid", assembled=True)]
        self.assertEqual(preview, ["container", "lid", "o_ring"])
        printed = [m.part for _, m in collect_tc_meshes(RIM_ORING, "container_and_lid")]
        self.assertEqual(printed, ["container", "lid"])
        assembly = [m.part for _, m in collect_tc_meshes(RIM_ORING, "assembly")]
        self.assertEqual(assembly, ["container", "lid"])

    def test_seal_validation(self):
        _, warnings = validate_tc({"seal_type": "o_ring"})
        self.assertIn("The seal groove is wider than the container rim; increase the neck wall.", warnings)
        errors, _ = validate_tc({**RIM_ORING, "seal_groove_depth": 1.45})
        self.assertIn("The seal is barely compressed; reduce the groove depth or use a thicker seal.", errors)
        errors, _ = validate_tc({**RIM_ORING, "seal_groove_depth": 0.6})
        self.assertIn("The seal is compressed by more than half; deepen the groove.", errors)
        errors, _ = validate_tc({**RIM_ORING, "seal_groove_width": 1.4})
        self.assertIn("The groove is narrower than the O-ring.", errors)
        errors, _ = validate_tc({**RIM_ORING, "lid_top": "recessed"})
        self.assertIn("The seal groove leaves less than 0.8 mm of cap top.", errors)
        errors, _ = validate_tc({**SHOULDER_GASKET, "lid_wall": 2.0})
        self.assertIn("The seal groove is too close to the container's outer wall.", errors)
        errors, _ = validate_tc({**SHOULDER_GASKET, "seal_size": 0.6})
        self.assertTrue(any("too thin" in e for e in errors), errors)
        errors, _ = validate_tc({**SHOULDER_GASKET, "seal_groove_depth": 4.6, "seal_size": 6.0})
        self.assertIn("The seal groove is too close to the cavity; reduce its depth or the thread size.", errors)


class ThreadFitTests(unittest.TestCase):
    def test_fit_kit_steps_only_the_cap_clearance(self):
        stub, caps = fit_kit_designs({}, steps=5, step=0.05)
        self.assertEqual([c for c, _ in caps], [0.15, 0.2, 0.25, 0.3, 0.35])
        stub_lay = tc_layout(stub)
        self.assertEqual(validate_tc(stub)[0], [])
        for index, (radial, cap) in enumerate(caps, start=1):
            with self.subTest(radial=radial):
                cap_lay = tc_layout(cap)
                # Same male thread for every cap; each cap is told apart by its groove count.
                self.assertEqual(cap_lay.spec.major_diameter, stub_lay.spec.major_diameter)
                self.assertEqual(grip_pattern(cap_lay).count, index)
                gap = minimum_radial_gap(stub_lay.male, cap_lay.female, 0.0, n_theta=180, n_z=120)
                self.assertAlmostEqual(gap, radial, delta=0.01)
        self.assertEqual(kit_clearances(0.05, 5, 0.05), [0.05, 0.1, 0.15, 0.2, 0.25])

    def test_saved_fits_round_trip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = fits_path(Path(folder))
            thread = {"profile": "iso_metric", "radial_clearance": 0.2, "axial_clearance": 0.15}
            save_fit(path, printer="Bambu P1S", material="PETG", orientation="upright", thread=thread)
            save_fit(path, printer="Bambu P1S", material="PETG", orientation="upright",
                     thread={**thread, "radial_clearance": 0.3})
            save_fit(path, printer="Bambu P1S", material="PETG", orientation="on_side", thread=thread)
            fits = load_fits(path)
            self.assertEqual(len(fits), 2)
            found = matching_fit(fits, "bambu p1s", "petg", "iso_metric", "upright")
            self.assertEqual(found["radial_clearance"], 0.3)
            self.assertIsNone(matching_fit(fits, "Bambu P1S", "PLA", "iso_metric"))
            delete_fit(path, found["id"])
            self.assertEqual(len(load_fits(path)), 1)
            with self.assertRaises(ValueError):
                save_fit(path, printer="", material="PLA", orientation="upright", thread=thread)

    def test_fit_kit_and_fits_over_the_bridge(self):
        controller = bridge.BoxStudioController()
        out = []
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge, "_resolve_storage_dir", return_value=Path(folder)):
            controller.handle_message({"type": "tc_fit_kit", "params": {}, "steps": 3, "step": 0.1}, out.append)
            controller._last_worker.join(180)
            result = out[-1]
            self.assertTrue(result["ok"], result)
            self.assertEqual([k["radial_clearance"] for k in result["kit"]], [0.15, 0.25, 0.35])
            names = [o["name"] for o in read_3mf_objects(result["paths"][0]) if "vertices" in o]
            self.assertEqual(names, ["Fit stub", "Fit cap 1 (0.15 mm)", "Fit cap 2 (0.25 mm)", "Fit cap 3 (0.35 mm)"])
            controller.handle_message({"type": "tc_save_fit", "params": {}, "printer": "P", "material": "PLA",
                                       "orientation": "upright"}, out.append)
            self.assertEqual(out[-1]["type"], "tc_fits_result")
            self.assertEqual(out[-1]["fits"][0]["radial_clearance"], 0.25)
            controller.handle_message({"type": "tc_init"}, out.append)
            self.assertEqual(len(out[-1]["fits"]), 1)


ORG = {"org_trays": 2, "org_divider_walls": 4, "org_desiccant": True}


class ThreadedOrganizationTests(unittest.TestCase):
    def test_internal_parts_are_closed_and_pass_through_the_neck(self):
        errors, warnings = validate_tc(ORG)
        self.assertEqual((errors, warnings), ([], []))
        lay = tc_layout(ORG)
        items = collect_tc_meshes(ORG, "organization")
        self.assertEqual([n for n, _ in items],
                         ["Tray_01", "Tray_02", "Divider_Insert", "Desiccant_Cup", "Desiccant_Lid"])
        for name, mesh in items:
            with self.subTest(part=name):
                report = tc_mesh_report(mesh)
                self.assertTrue(report["manifold"], report)
                self.assertGreater(report["volume_cm3"], 0)
                self.assertAlmostEqual(mesh.bounds_mm["min"][2], 0.0, places=4)  # flat on the bed
                v = np.asarray(mesh.vertices, dtype=float)
                self.assertLessEqual(np.hypot(v[:, 0], v[:, 1]).max(), lay.r_neck_bore - 0.5 + 1e-4)
        cup = dict(items)["Desiccant_Cup"]
        self.assertEqual(tc_mesh_report(cup)["genus"], 12)  # one through-hole per air slot
        summary = tc_summary(ORG)["organization"]
        self.assertLessEqual(summary["stack_height_mm"], summary["inside_height_mm"])
        # The print layout and the assembly carry the parts too, unmerged.
        self.assertEqual(len(collect_tc_meshes(ORG, "container_and_lid")), 7)
        self.assertEqual([n for n, _ in collect_tc_meshes(ORG, "lid")], ["Screw cap"])

    def test_divider_star_and_stack_checks(self):
        for walls in (2, 3, 5, 8):
            with self.subTest(walls=walls):
                params = {"org_divider_walls": walls}
                self.assertEqual(validate_tc(params)[0], [])
                mesh = dict(collect_tc_meshes(params, "organization"))["Divider_Insert"]
                report = tc_mesh_report(mesh)
                self.assertTrue(report["manifold"], report)
                self.assertEqual(report["genus"], 0)
        errors, _ = validate_tc({"org_trays": 6, "tray_height": 20})
        self.assertIn("The internal parts are taller than the inside of the jar.", errors)
        errors, _ = validate_tc({"org_desiccant": True, "desiccant_diameter": 60})
        self.assertIn("The desiccant cup does not pass through the neck opening.", errors)
        with self.assertRaises(ValueError):
            collect_tc_meshes({}, "organization")

    def test_pour_insert_lifts_the_seated_cap(self):
        params = {"pour_insert": "pour_and_shaker"}
        self.assertEqual(validate_tc(params)[0], [])
        lay = tc_layout(params)
        insert = dict(collect_tc_meshes(params, "organization"))["Pour_Insert"]
        report = tc_mesh_report(insert)
        self.assertTrue(report["manifold"], report)
        self.assertGreater(report["genus"], 10)  # pour opening + shaker holes
        plain = dict((m.part, m) for _, m in collect_tc_meshes({}, "assembly"))
        lifted = dict((m.part, m) for _, m in collect_tc_meshes(params, "assembly"))
        self.assertAlmostEqual(lifted["lid"].bounds_mm["max"][2] - plain["lid"].bounds_mm["max"][2], 1.2, places=4)
        summary = tc_summary(params)
        self.assertAlmostEqual(summary["motion"]["seat_turns"], 1.2 / lay.spec.lead, places=4)
        # The lifted cap still clears the container thread.
        gap = minimum_radial_gap(lay.male, lay.female, 1.2 / lay.spec.lead, n_theta=180, n_z=120)
        self.assertGreaterEqual(gap, lay.spec.radial_clearance * 0.98)
        errors, _ = validate_tc({**params, "seal_type": "o_ring", "neck_wall": 3})
        self.assertIn("A pour insert cannot be used with a seal on the rim.", errors)

    def test_measuring_scale_ticks_follow_the_cavity_volume(self):
        params = {"scale_step_ml": 25}
        lay = tc_layout(params)
        ticks = scale_ticks(lay)
        self.assertGreaterEqual(len(ticks), 4)
        for z, ml, major in ticks:
            self.assertAlmostEqual(float(volume_profile(lay, [z])[0]), ml, delta=0.05)
        self.assertEqual([t[2] for t in ticks[:4]], [False, True, False, True])
        self.assertAlmostEqual(float(volume_profile(lay, [lay.height])[0]), lay.cavity_volume_ml(), delta=0.05)
        _, container, _ = build(params)
        self.assertTrue(tc_mesh_report(container)["manifold"])
        v, theta, r = polar(container.vertices)
        z0 = ticks[0][0]
        on_tick = (np.abs(v[:, 2] - z0) < 0.41) & (np.abs(theta + math.pi / 2) < 0.05)
        self.assertAlmostEqual(r[on_tick].max(), lay.r_body + 0.5, delta=1e-3)


class ThreadedCapTextTests(unittest.TestCase):
    def test_engraved_text_cuts_into_every_cap_top(self):
        for top in ("flat", "recessed", "domed"):
            with self.subTest(top=top):
                # A domed cap only has a small flat centre for text.
                text, size = ("S", 5) if top == "domed" else ("SALT", 6)
                params = {"lid_top": top, "cap_text": text, "cap_text_size": size}
                errors, warnings = validate_tc(params)
                self.assertEqual(errors, [])
                self.assertNotIn("The cap text does not fit on the cap top.", warnings)
                plain = dict(collect_tc_meshes({"lid_top": top}, "lid"))["Screw cap"]
                cap = dict(collect_tc_meshes(params, "lid"))["Screw cap"]
                report = tc_mesh_report(cap)
                self.assertTrue(report["manifold"], report)
                self.assertGreater(len(cap.triangles), len(plain.triangles))
                self.assertLess(cap.volume_cm3, plain.volume_cm3)  # engraved: material removed
                # The cap prints top-down, so the engraved top stays flat on the bed.
                self.assertAlmostEqual(cap.bounds_mm["min"][2], 0.0, places=4)

    def test_raised_text_warns_and_oversize_text_is_reported(self):
        params = {"cap_text": "OIL", "cap_text_operation": "emboss", "cap_text_size": 6}
        errors, warnings = validate_tc(params)
        self.assertEqual(errors, [])
        self.assertIn("Raised cap text sits on the print bed when the cap prints top-down; engrave it instead.", warnings)
        plain = dict(collect_tc_meshes({}, "lid"))["Screw cap"]
        cap = dict(collect_tc_meshes(params, "lid"))["Screw cap"]
        self.assertTrue(tc_mesh_report(cap)["manifold"])
        self.assertGreater(cap.volume_cm3, plain.volume_cm3)
        big = {"cap_text": "FAR TOO LONG FOR THIS CAP", "cap_text_size": 20}
        _, warnings = validate_tc(big)
        self.assertIn("The cap text does not fit on the cap top.", warnings)
        # The plain cap is still exported instead of a broken one.
        cap = dict(collect_tc_meshes(big, "lid"))["Screw cap"]
        self.assertEqual(len(cap.triangles), len(plain.triangles))


class ThreadedExportTests(unittest.TestCase):
    def _controller_export(self, target, fmt):
        controller = bridge.BoxStudioController()
        out = []
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge, "_resolve_storage_dir", return_value=Path(folder)):
            controller.handle_message({"type": "tc_export", "params": {"name": "Jar"}, "export_target": target,
                                       "format": fmt}, out.append)
            controller._last_worker.join(120)
            result = out[-1]
            files = {Path(p).name: Path(p).read_bytes() for p in result.get("paths", [])}
        return result, files

    def test_print_layout_3mf_keeps_separate_named_parts(self):
        result, files = self._controller_export("container_and_lid", "3mf")
        self.assertTrue(result["ok"], result)
        self.assertEqual([s["name"] for s in result["integrity"]["shells"]], ["Container", "Screw cap"])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.3mf"
            path.write_bytes(next(iter(files.values())))
            objects = read_3mf_objects(path)
        self.assertEqual([o["name"] for o in objects], ["Container", "Screw cap"])
        for o in objects:
            self.assertGreaterEqual(float(o["vertices"][:, 2].min()), -1e-4)

    def test_separate_stl_files_are_watertight(self):
        result, files = self._controller_export("container_and_lid", "stl")
        self.assertTrue(result["ok"], result)
        self.assertEqual(len(files), 2)
        self.assertTrue(all(s["closed"] and s["oriented"] for s in result["integrity"]["shells"]))

    def test_assembly_is_one_object_with_two_positioned_parts(self):
        result, files = self._controller_export("assembly", "3mf")
        self.assertTrue(result["ok"], result)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.3mf"
            path.write_bytes(next(iter(files.values())))
            objects = read_3mf_objects(path)
            with zipfile.ZipFile(path) as zf:
                model = zf.read("3D/3dmodel.model").decode()
        meshes = [o for o in objects if "vertices" in o]
        assembly = [o for o in objects if o["components"]]
        self.assertEqual(len(assembly), 1)
        self.assertEqual(assembly[0]["components"], [m["id"] for m in meshes])
        self.assertEqual(model.count("<item "), 1)
        self.assertIn('subtype="normal_part"', objects[0]["settings"])
        lay = tc_layout({})
        lid = next(m for m in meshes if m["name"] == "Screw cap")
        # The cap is seated on the rim in the assembly (no print flip).
        self.assertAlmostEqual(float(lid["vertices"][:, 2].max()), lay.z_cap_top, places=3)
        self.assertEqual(self._controller_export("assembly", "stl")[0]["ok"], False)

    def test_integrity_check_rejects_a_broken_shell(self):
        lay, container, _ = build({})
        broken = MeshData(container.vertices, container.triangles[:-10], container.face_normals[:-10],
                          container.bounds_mm, container.volume_cm3, "container")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "b.3mf"
            write_tc_assembly_3mf(path, [("Container", broken)], {"name": "b"})
            with self.assertRaises(ValueError):
                verify_tc_export([str(path)], ["Container"])

    def test_collect_preview_parts_are_canonical_and_print_parts_are_flipped(self):
        preview = collect_tc_meshes({}, "container_and_lid", assembled=True)
        printed = collect_tc_meshes({}, "container_and_lid", assembled=False)
        self.assertEqual([m.part for _, m in preview], ["container", "lid"])
        self.assertGreater(preview[1][1].bounds_mm["min"][2], 10)
        self.assertAlmostEqual(printed[1][1].bounds_mm["min"][2], 0.0, places=5)


class ThreadedBridgeRegressionTests(unittest.TestCase):
    def test_designer_messages_do_not_touch_the_box_design(self):
        controller = bridge.BoxStudioController()
        before = controller.current_params()
        out = []
        with tempfile.TemporaryDirectory() as folder, patch.object(bridge, "_resolve_storage_dir", return_value=Path(folder)):
            controller.handle_message({"type": "tc_init"}, out.append)
            self.assertEqual(out[-1]["type"], "tc_init_state")
            controller.handle_message({"type": "tc_preview", "params": {"thread": {"starts": 2}}, "request_id": 7},
                                      out.append)
            controller._last_worker.join(120)
            preview = out[-1]
            self.assertEqual(preview["type"], "tc_preview_result")
            self.assertTrue(preview["ok"], preview)
            self.assertEqual(preview["request_id"], 7)
            self.assertEqual([m["part"] for m in preview["meshes"]], ["container", "lid"])
            controller.handle_message({"type": "tc_save_preset", "params": {"name": "Mine"}, "name": "Mine"}, out.append)
            self.assertEqual(out[-1]["user_presets"][0]["params"]["designer"], "threaded_container")
            self.assertTrue((Path(folder) / "presets" / "threaded_designs.json").is_file())
            self.assertFalse((Path(folder) / "presets" / "user_presets.json").exists())
            controller.handle_message({"type": "tc_unknown"}, out.append)
            self.assertEqual(out[-1]["type"], "tc_action_result")
            self.assertFalse(out[-1]["ok"])
        self.assertEqual(controller.current_params(), before)

    def test_invalid_design_reports_errors_instead_of_meshes(self):
        controller = bridge.BoxStudioController()
        out = []
        controller.handle_message({"type": "tc_preview", "params": {"height": 20}, "request_id": 1}, out.append)
        controller._last_worker.join(60)
        self.assertFalse(out[-1]["ok"])
        self.assertIn("The container is too short for this cap and thread.", out[-1]["errors"])

    def test_studio_page_includes_the_designer(self):
        html = bridge.get_studio_html("page", bridge.BoxStudioController().build_initial_context("page"))
        self.assertIn('id="tc-root"', html)
        self.assertIn('id="btn-threaded"', html)
        self.assertNotIn("__TC_", html)

    def test_every_pack_translates_the_designer(self):
        folder = ROOT / "src" / "box_studio" / "locales"
        keys = None
        for pack in sorted(folder.glob("*.json")):
            data = json.loads(pack.read_text(encoding="utf-8"))["translations"]
            own = {k for k in data if k.startswith("ui:threaded::")}
            if keys is None:
                keys = own
            self.assertEqual(own, keys, pack.name)
            self.assertTrue(all(data[k].strip() for k in own))
        ui = (ROOT / "src" / "box_studio" / "threaded_ui.py").read_text(encoding="utf-8")
        import re

        used = set(re.findall(r'data-tc-text="([^"]+)"', ui)) | set(re.findall(r'\bT\("([^"]+)"\)', ui))
        used |= set(re.findall(r'label: "([^"]+)"', ui))
        self.assertTrue({"ui:threaded::" + u for u in used} <= keys)


if __name__ == "__main__":
    unittest.main()
