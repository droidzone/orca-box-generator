"""Spacers, washers, bushings, hose adapters and tube joiners."""

from __future__ import annotations

import itertools
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from box_studio import parts_spacers as ps  # noqa: E402
from box_studio.mesh_generator import topology_report  # noqa: E402

SPACER = {"screw": "M4", "hole": 4.0, "hole_extra": 0.2, "outer": 10.0, "shape": "round",
          "length": 10.0, "quantity": 1}
WASHER = {"style": "normal", "washer_screw": "M4", "hole": 4.3, "hole_extra": 0.2, "outer": 12.0,
          "thickness": 1.6, "quantity": 1}
ANGLED = {"screw": "M4", "hole": 4.0, "hole_extra": 0.2, "outer": 14.0, "low_side": 3.0,
          "angle": 10.0, "quantity": 1}
CUP = {"screw": "M4", "hole": 4.0, "hole_extra": 0.2, "head": 9.0, "cone": "90", "rim": 2.0,
       "floor": 1.0, "quantity": 1}
BUSHING = {"fits_hole": 12.0, "shaft": 8.0, "clearance": 0.2, "length": 10.0, "flange": True,
           "flange_diameter": 18.0, "flange_thickness": 2.0, "quantity": 1}
ADAPTER = {"a_size": "shop_2_5_over", "a_fit": "over", "a_diameter": 50.0, "a_length": 30.0,
           "b_size": "tool_35_over", "b_fit": "over", "b_diameter": 35.0, "b_length": 25.0,
           "wall": 2.4, "clearance": 0.4, "taper": 0.8, "transition": 10.0, "stop": True,
           "thread_diameter": 40.0, "thread_pitch": 4.0, "thread_clearance": 0.25,
           "test_rings": False, "quantity": 1}
JOINER = {"tube_a": 8.0, "tube_b": 6.0, "wall": 1.2, "barbs": 3, "barb_spacing": 4.0, "quantity": 1}


def one(items):
    assert len(items) == 1
    return items[0]["mesh"]


def radii_at(mesh, z, eps=1e-3):
    """(smallest, largest) radius of the solid's vertices on the plane z."""
    v = mesh.vertices.astype(float)
    r = np.hypot(v[:, 0], v[:, 1])[np.abs(v[:, 2] - z) < eps]
    return r.min(), r.max()


class PartsSpacersTest(unittest.TestCase):
    def assert_printable(self, mesh, label="", overhang=True):
        rep = topology_report(mesh)
        self.assertTrue(rep["closed"], label)
        self.assertTrue(rep["oriented"], label)
        self.assertEqual((rep["components"], rep["genus"]), (1, 1), label)
        self.assertGreater(mesh.volume_cm3, 0, label)
        self.assertAlmostEqual(float(mesh.vertices[:, 2].min()), 0.0, places=5, msg=label)
        if overhang:
            tri = mesh.vertices[mesh.triangles].astype(float)
            cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            big = np.linalg.norm(cross, axis=1) > 1e-4
            above = tri[:, :, 2].min(axis=1) > 1e-4
            down = mesh.face_normals[big & above, 2]
            self.assertGreaterEqual(float(down.min()), -math.sin(math.radians(46)), label)

    def test_spacer_sizes(self):
        for shape, screw in itertools.product(("round", "hex"), ps.SCREW_HOLES):
            p = {**SPACER, "shape": shape, "screw": screw, "outer": 18.0}
            mesh = one(ps.build_spacer(p))
            self.assert_printable(mesh, f"{shape} {screw}")
            self.assertAlmostEqual(mesh.bounds_mm["size"][2], 10.0, places=4)
            r = np.hypot(*mesh.vertices[:, :2].astype(float).T)
            self.assertAlmostEqual(2 * r.min(), ps.SCREW_HOLES[screw][1] + 0.2, places=4)
        # Hexagon: 18 across flats, corners sampled exactly.
        self.assertAlmostEqual(2 * r.max(), 18 / math.cos(math.pi / 6), places=4)
        self.assertLess(mesh.volume_cm3, (18 ** 2 * math.sqrt(3) / 2 - math.pi * 25) / 100)

    def test_spacer_volume_and_count(self):
        items = ps.build_spacer({**SPACER, "quantity": 4})
        self.assertEqual([(i["name"], i["count"]) for i in items], [("Spacer", 4)])
        ideal = math.pi * (5 ** 2 - 2.35 ** 2) * 10 / 1000
        self.assertAlmostEqual(items[0]["mesh"].volume_cm3, ideal, delta=ideal * 0.04)

    def test_washer_standards(self):
        for style, table in (("normal", ps.WASHERS_NORMAL), ("large", ps.WASHERS_LARGE)):
            for screw, (hole, outer, _) in table.items():
                p = {**WASHER, "style": style, "washer_screw": screw}
                self.assertEqual(ps.check_washer(p)["errors"], [], (style, screw))
                mesh = one(ps.build_washer(p))
                self.assert_printable(mesh, f"{style} {screw}")
                r = np.hypot(*mesh.vertices[:, :2].astype(float).T)
                self.assertAlmostEqual(2 * r.max(), outer, places=4)
                self.assertAlmostEqual(2 * r.min(), hole + 0.2, places=4)
        self.assertTrue(ps.check_washer({**WASHER, "style": "large", "washer_screw": "M2"})["errors"])

    def test_walls_are_checked(self):
        self.assertTrue(ps.check_spacer({**SPACER, "outer": 5.0})["errors"])
        self.assertTrue(ps.check_bushing({**BUSHING, "shaft": 11.5})["errors"])
        self.assertTrue(ps.check_bushing({**BUSHING, "flange_diameter": 12.0})["errors"])

    def test_angled_spacer_slope(self):
        for angle in (0.0, 1.0, 10.0, 45.0):
            mesh = one(ps.build_angled({**ANGLED, "angle": angle}))
            self.assert_printable(mesh, str(angle))
            v = mesh.vertices.astype(float)
            top = v[v[:, 2] > 2.9]
            expected = 3.0 + math.tan(math.radians(angle)) * (7.0 + top[:, 0])
            np.testing.assert_allclose(top[:, 2], expected, atol=1e-4)

    def test_countersunk_washer_holds_the_head(self):
        for cone in ("90", "82"):
            p = {**CUP, "cone": cone}
            s = ps.cup_washer_size(p)
            self.assertAlmostEqual(s["head"], 2.24 * 4 + 0.4)
            half = math.degrees(math.atan((s["head"] - s["hole"]) / 2 / s["depth"]))
            self.assertAlmostEqual(2 * half, float(cone), places=6)
            self.assert_printable(one(ps.build_cup_washer(p)), cone)

    def test_bushing(self):
        for flange in (True, False):
            mesh = one(ps.build_bushing({**BUSHING, "flange": flange}))
            self.assert_printable(mesh, str(flange))
            r = np.hypot(*mesh.vertices[:, :2].astype(float).T)
            self.assertAlmostEqual(2 * r.min(), 8.2, places=4)
            self.assertAlmostEqual(2 * r.max(), 18.0 if flange else 11.8, places=4)

    def test_every_pair_of_hose_ends(self):
        ends = list(ps.HOSE_ENDS) + ["thread_out", "thread_in"]
        for a, b, stop in itertools.product(list(ps.HOSE_ENDS), ends, (True, False)):
            label = f"{a} -> {b} stop={stop}"
            p = {**ADAPTER, "a_size": a, "b_size": b, "stop": stop}
            check = ps.check_adapter(p)
            self.assertEqual(check["errors"], [], label)
            mesh = ps._adapter_mesh(p)
            # The first half millimetre of a male thread overhangs more, exactly as on
            # the threaded containers, so its slope is not limited here.
            self.assert_printable(mesh, label, overhang=b != "thread_out")
            lay = ps.adapter_layout(p)
            self.assertAlmostEqual(mesh.bounds_mm["size"][2], lay["height"], places=3)
            self.assert_wall(lay, 0.8 * p["wall"], label)

    def assert_wall(self, lay, least, label):
        """Horizontal wall thickness along the transition."""
        z = np.linspace(lay["z1"], lay["z2"], 400)
        inner = np.interp(z, [q for _, q in lay["inner"]], [r for r, _ in lay["inner"]])
        outer = np.interp(z, [q for _, q in lay["outer"]], [r for r, _ in lay["outer"]])
        self.assertGreaterEqual(float((outer - inner).min()), least, label)

    def test_hose_end_diameters(self):
        p = {**ADAPTER, "b_size": "makita_38_inside"}
        facts = dict(ps.check_adapter(p)["facts"])
        # Starts loose on a 57.2 mm hose end and grips at the bottom.
        self.assertEqual(facts["End A, opening / fully inserted"], "57.6 / 56.8 mm")
        self.assertEqual(facts["End B, opening / fully inserted"], "37.7 / 38.5 mm")
        mesh = ps._adapter_mesh(p)
        self.assertAlmostEqual(2 * radii_at(mesh, 30.0)[0], 56.8, places=3)
        top = mesh.bounds_mm["size"][2]
        self.assertAlmostEqual(2 * radii_at(mesh, top - 25.0)[1], 38.5, places=3)

    def test_stop_blocks_the_tube(self):
        p = {**ADAPTER, "a_size": "tool_35_over", "b_size": "shop_2_5_over"}
        lay = ps.adapter_layout(p)
        self.assertLess(min(r for r, _ in lay["inner"]), 35.0 / 2 - 1.0)
        without = ps.adapter_layout({**p, "stop": False})
        self.assertGreater(without["bore"], 34.0)

    def test_threaded_halves_fit_each_other(self):
        from box_studio.thread_engine import ThreadSurface, minimum_radial_gap
        s = ps._thread_spec(ADAPTER)
        male = ThreadSurface(s, "male", z0=25.0, z_start=0.0, z_end=25.0, lead_in_at="top")
        female = ThreadSurface(s, "female", z0=25.0, z_start=0.0, z_end=25.0, lead_in_at="bottom")
        self.assertGreaterEqual(minimum_radial_gap(male, female), 0.24)

    def test_test_rings(self):
        items = ps.build_adapter({**ADAPTER, "test_rings": True})
        self.assertEqual([i["name"] for i in items], ["Hose adapter", "Test ring end A", "Test ring end B"])
        for item in items:
            self.assert_printable(item["mesh"], item["name"])
        self.assertAlmostEqual(2 * radii_at(items[1]["mesh"], 0.0)[0], 56.8, places=3)
        threaded = ps.build_adapter({**ADAPTER, "b_size": "thread_in", "test_rings": True})
        self.assertEqual([i["name"] for i in threaded], ["Hose adapter", "Test ring end A"])

    def test_adapter_limits(self):
        self.assertTrue(ps.check_adapter({**ADAPTER, "b_size": "thread_in", "wall": 1.2})["errors"])
        tiny = {**ADAPTER, "b_size": "custom", "b_fit": "inside", "b_diameter": 8.0}
        self.assertTrue(ps.check_adapter(tiny)["errors"])
        self.assertTrue(ps.check_adapter({**ADAPTER, "b_size": "thread_out", "thread_pitch": 12.0})["errors"])

    def test_tube_joiner(self):
        for a, b in ((4.0, 4.0), (8.0, 6.0), (6.0, 25.0), (25.0, 6.0)):
            p = {**JOINER, "tube_a": a, "tube_b": b, "wall": 1.0}
            check = ps.check_joiner(p)
            self.assertEqual(check["errors"], [])
            mesh = one(ps.build_joiner(p))
            self.assert_printable(mesh, f"{a}-{b}")
            self.assertIn(f"{round(mesh.bounds_mm['size'][2], 2):g} mm", dict(check["facts"])["Overall size"])
        self.assertTrue(ps.check_joiner({**JOINER, "tube_a": 3.0})["errors"])


if __name__ == "__main__":
    unittest.main()
