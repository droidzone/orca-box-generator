"""Dividers welded into the SnapLock base: one closed solid, exact chamfer ends."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from box_studio import rugged_geometry as rg
from box_studio.mesh_generator import np, topology_report, generate_box_mesh, build_part_field
from box_studio.presets_catalog import BUILTIN_PRESETS
from box_studio.schema import normalize_params, validate_params

REFERENCE = next(x["params"] for x in BUILTIN_PRESETS if x["id"] == "tool_rugged")
LAYOUTS = (([0], []), ([], [0]), ([10], [-20]), ([-30, 25], [-10, 12]), ([-66], [33.5]))


class RuggedDividerTests(unittest.TestCase):
    def params(self, xs, ys):
        return normalize_params({**REFERENCE, "dividers_x": xs, "dividers_y": ys})

    def assertSolid(self, mesh):
        report = topology_report(mesh)
        self.assertTrue(report["closed"], report)
        self.assertTrue(report["oriented"], report)
        self.assertEqual(report["components"], 1, report)
        self.assertEqual(report["genus"], 0, report)
        self.assertGreater(mesh.volume_cm3, 0)

    def test_dividers_are_accepted_inside_the_straight_walls(self):
        for xs, ys in LAYOUTS:
            with self.subTest(xs=xs, ys=ys):
                self.assertEqual(validate_params(self.params(xs, ys)), [])
        for xs, ys in (([67], []), ([], [-34.5])):
            with self.subTest(xs=xs, ys=ys):
                self.assertIn("rounded corners", " ".join(validate_params(self.params(xs, ys))))

    def test_shell_with_dividers_is_one_welded_solid_on_the_field(self):
        plain = rg._generate_body_mesh(REFERENCE, "base").volume_cm3
        for xs, ys in LAYOUTS:
            with self.subTest(xs=xs, ys=ys):
                p = self.params(xs, ys)
                mesh = rg._generate_body_mesh(p, "base")
                self.assertSolid(mesh)
                body, dividers = rg._body_field(p, "base"), rg._divider_field(p)
                field = lambda pts: np.minimum(body(pts), dividers(pts))
                self.assertLess(np.max(np.abs(field(mesh.vertices))), 1e-5)
                self.assertLess(np.max(np.abs(field(mesh.vertices[mesh.triangles].mean(1)))), 0.03)
                self.assertGreater(mesh.volume_cm3, plain)

    def test_single_divider_volume_matches_its_section(self):
        p = self.params([0], [])
        added = rg._generate_body_mesh(p, "base").volume_cm3 - rg._generate_body_mesh(REFERENCE, "base").volume_cm3
        q = rg.rugged_dimensions(p)
        height = q["base_height"] - rg.RUGGED_DIVIDER_TOP_GAP - q["floor"]
        full = q["wall"] * height * (q["depth"] - 2 * q["wall"]) / 1000
        # Only the two chamfer triangles at the divider ends are missing.
        self.assertLess(added, full)
        self.assertGreater(added, full * 0.97)

    def test_complete_base_with_fittings_is_closed_and_dividers_are_solid(self):
        p = self.params([-30, 25], [-10, 12])
        self.assertSolid(generate_box_mesh(p, "base"))
        field, _, _ = build_part_field(p, "base")
        top = rg.rugged_divider_layout(p)["top"]
        inside = np.array([[-30, 0, 20], [25, 30, 5], [0, -10, top - 0.1], [0, 12, 20]])
        self.assertTrue(np.all(field(inside) < 0))
        gaps = np.array([[0, 0, 20], [-30, 0, top + 0.2], [10, -10, top + 0.5]])
        self.assertTrue(np.all(field(gaps) > 0))

    def test_dividers_meeting_latch_seams_keep_the_base_closed(self):
        # The front latch patches split the inner wall loops at x = ±26.5 mm;
        # a divider whose end straddles that seam must still weld to it.
        for xs, ys in (([26], []), ([-26], [-5]), ([27.5], [0])):
            with self.subTest(xs=xs, ys=ys):
                self.assertSolid(generate_box_mesh(self.params(xs, ys), "base"))

    def test_lid_and_latches_are_unchanged_by_dividers(self):
        p = self.params([0], [0])
        for part in ("lid", "clip_left"):
            with self.subTest(part=part):
                a, b = generate_box_mesh(REFERENCE, part), generate_box_mesh(p, part)
                self.assertEqual(a.vertices.tobytes(), b.vertices.tobytes())

    def test_without_dividers_the_base_is_bit_identical(self):
        p = normalize_params({**REFERENCE, "dividers_x": [], "dividers_y": []})
        a, b = rg._generate_body_mesh(REFERENCE, "base"), rg._generate_body_mesh(p, "base")
        self.assertEqual(a.vertices.tobytes(), b.vertices.tobytes())
        self.assertEqual(a.triangles.tobytes(), b.triangles.tobytes())


if __name__ == "__main__":
    unittest.main()
