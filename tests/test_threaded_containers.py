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
    container_mesh,
    lid_mesh,
    orient_tc_for_print,
    tc_layout,
    tc_mesh_report,
    tc_summary,
    validate_tc,
)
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
