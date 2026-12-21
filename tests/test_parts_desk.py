import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np

from box_studio.mesh_generator import topology_report
from box_studio.parts_desk import (
    DESK_PARTS,
    LID_LIP,
    SEAM_GAP,
    assembled_vertices,
    power_box_layout,
)
from box_studio.prism_mesh import PrismStack, prism_box, prism_circle

PARTS = {d["id"]: d for d in DESK_PARTS}


def section(part, z):
    """Filled test of the assembled part at height z: returns inside(x, y) by ray casting."""
    v = assembled_vertices(part)
    tri = v[part["mesh"].triangles]

    def inside(x, y):
        # Count crossings of an upward ray through every triangle (offset avoids edges).
        px, py = x + 1.37e-3, y + 0.73e-3
        a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
        d = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        with np.errstate(divide="ignore", invalid="ignore"):
            u = ((px - a[:, 0]) * (c[:, 1] - a[:, 1]) - (py - a[:, 1]) * (c[:, 0] - a[:, 0])) / d
            w = ((b[:, 0] - a[:, 0]) * (py - a[:, 1]) - (b[:, 1] - a[:, 1]) * (px - a[:, 0])) / d
            hit = (np.abs(d) > 1e-12) & (u > 0) & (w > 0) & (u + w < 1)
            height = a[:, 2] + u * (b[:, 2] - a[:, 2]) + w * (c[:, 2] - a[:, 2])
        return bool(np.sum(hit & (height > z)) % 2)

    return inside


class PrismMeshTests(unittest.TestCase):
    def test_volume_and_size_are_exact(self):
        s = PrismStack()
        s.add(prism_box(0, 30, 0, 20), 0, 10)
        s.cut(prism_box(5, 10, 5, 10), 2, 10)
        s.add(prism_box(4, 11, 7, 8), 0, 6)
        mesh = s.mesh("t")
        self.assertAlmostEqual(mesh.volume_cm3, (6000 - 200 + 5 * 1 * 4) / 1000, places=5)
        self.assertEqual(mesh.bounds_mm["size"], [30.0, 20.0, 10.0])

    def test_curves_stay_within_the_chord_tolerance(self):
        s = PrismStack()
        s.add(prism_circle(0, 0, 40), 0, 10)
        self.assertAlmostEqual(s.mesh().volume_cm3, math.pi * 16, delta=0.05)

    def test_overlapping_outlines_become_one_closed_solid(self):
        s = PrismStack()
        s.add(prism_circle(0, 0, 10), 0, 5)
        s.add(prism_circle(7, 3, 10), 2, 9)
        s.cut(prism_circle(3, 1, 4), 0, 9)
        r = topology_report(s.mesh())
        self.assertTrue(r["closed"] and r["oriented"])
        self.assertEqual((r["components"], r["genus"]), (1, 1))


class DeskPartTests(unittest.TestCase):
    def build(self, part_id, **params):
        report = PARTS[part_id]["check"](params)
        self.assertEqual(report["errors"], [])
        parts = PARTS[part_id]["build"](params)
        for part in parts:
            with self.subTest(part=part["name"], params=params):
                r = topology_report(part["mesh"])
                self.assertTrue(r["closed"] and r["oriented"], r)
                self.assertEqual(r["components"], 1)
                self.assertLess(r["triangles"], 60000)
                self.assertAlmostEqual(part["mesh"].bounds_mm["min"][2], 0.0, places=5)
        return parts, report["report"]

    def test_fields_are_complete_and_defaults_are_valid(self):
        for d in DESK_PARTS:
            keys = [f["key"] for f in d["fields"]]
            self.assertEqual(len(keys), len(set(keys)))
            for f in d["fields"]:
                if f["type"] == "number":
                    self.assertTrue(f["min"] <= f["default"] <= f["max"], f["key"])
                if f["type"] == "select":
                    self.assertIn(f["default"], [o["value"] for o in f["options"]])
                self.assertTrue(set(f.get("show_if", {})) <= set(keys))
            self.build(d["id"])

    def test_bad_values_fall_back_or_clamp(self):
        parts, report = self.build("pen_cup", width="abc", height=float("nan"), shape="star")
        self.assertEqual(report["outer_mm"], [80.0, 80.0, 100.0])

    def test_pen_cup_variants(self):
        for params in ({"shape": "round", "cols": 1, "rows": 1}, {"shape": "hex", "cols": 3},
                       {"tray_depth": 40}, {"tray_depth": 40, "corner": 0}, {"corner": 40, "tray_depth": 30}):
            parts, report = self.build("pen_cup", **params)
            size = parts[0]["mesh"].bounds_mm["size"]
            self.assertTrue(np.allclose(size, report["outer_mm"], atol=0.02), (size, report))

    def test_pen_cup_front_tray_is_open_and_separate_from_the_cup(self):
        parts, _ = self.build("pen_cup", tray_depth=40, cols=1, rows=1)
        at = section(parts[0], 10.0)
        self.assertFalse(at(0, -60))
        self.assertTrue(at(0, -39))  # the cup's front wall
        self.assertFalse(at(0, 0))
        self.assertFalse(section(parts[0], 30.0)(0, -79))

    def test_pen_cup_rejects_tiny_compartments(self):
        self.assertTrue(PARTS["pen_cup"]["check"]({"width": 40, "cols": 6})["errors"])
        with self.assertRaises(ValueError):
            PARTS["pen_cup"]["build"]({"width": 40, "cols": 6})

    def test_cable_clip_holds_the_cable(self):
        parts, report = self.build("cable_clip", count=1, cable=6, clearance=0.4, opening=70)
        at = section(parts[0], 6.0)
        axis = 2.4 + 3.2
        for angle in range(0, 360, 15):
            self.assertFalse(at(2.95 * math.cos(math.radians(angle)), axis + 2.95 * math.sin(math.radians(angle))))
        self.assertAlmostEqual(report["slot_mm"], 4.2)
        # Just above the cable's middle the mouth is narrower than the cable.
        self.assertTrue(at(2.4, axis + 2.9))
        self.assertFalse(at(1.9, axis + 2.9))

    def test_cable_clips_touching_and_with_screws(self):
        for params in ({"gap": 0}, {"gap": 0, "mount": "screw", "cable": 8}, {"count": 12, "gap": 0.5}):
            parts, report = self.build("cable_clip", **params)
            size = parts[0]["mesh"].bounds_mm["size"]
            self.assertTrue(np.allclose([size[0], size[2], size[1]], report["outer_mm"], atol=0.05))
        self.assertTrue(PARTS["cable_clip"]["check"]({"mount": "screw", "length": 6})["errors"])

    def test_desk_edge_fits_the_desk_and_the_cables(self):
        parts, _ = self.build("desk_edge", desk=25, count=2, spacing=16, cable=5, grip=0.8)
        # On its side the desk occupies y 0..25; the lower jaw rises by the squeeze at its tip.
        at = section(parts[0], 1.0)
        self.assertFalse(at(1, 24.9))
        self.assertTrue(at(29.5, 0.7))
        self.assertFalse(at(29.5, 0.9))
        cable_x = -4 - 1.0 - 2.7
        for z in (4 + 2.7, 4 + 2.7 + 16):
            self.assertFalse(section(parts[0], z)(cable_x, 27))
        self.assertTrue(section(parts[0], 4 + 2.7 + 8)(cable_x, 27))
        self.assertTrue(PARTS["desk_edge"]["check"]({"spacing": 6, "cable": 6})["errors"])

    def test_power_box_splits_to_fit_the_printer(self):
        for bed, pieces in ((250, 2), (150, 3), (1000, 1)):
            parts, report = self.build("power_box", bed=bed)
            self.assertEqual(report["pieces"], pieces)
            self.assertEqual(len(parts), 2 * pieces)
            for part in parts:
                self.assertLessEqual(part["mesh"].bounds_mm["size"][0], bed)

    def test_power_box_joint_slides_together_without_overlap(self):
        clearance = 0.25
        parts, _ = self.build("power_box", clearance=clearance)
        left, right = (section(p, 30.0) for p in parts[:2])
        L = power_box_layout({})
        axis = L["iw"] / 2 - 3.7
        self.assertTrue(left(3.5, axis))
        self.assertFalse(right(3.5, axis))
        self.assertFalse(right(4.0 + clearance / 2, axis))
        self.assertTrue(right(4.5, axis))
        for x in np.arange(-11, 11, 0.5):
            for y in np.arange(axis - 5, L["ow"] / 2 + 1, 0.4):
                self.assertFalse(left(x, y) and right(x, y), (x, y))
        # The tongue is wider at its tip, so the halves cannot pull apart sideways.
        self.assertTrue(left(3.9, axis + 2.5) and right(0.3, axis + 2.5))
        self.assertGreater(SEAM_GAP, 0)

    def test_power_box_lid_sits_on_the_rim_inside_the_walls(self):
        parts, _ = self.build("power_box", bed=1000)
        box, lid = parts
        L = power_box_layout({"bed": 1000})
        v = assembled_vertices(lid)
        self.assertAlmostEqual(v[:, 2].min(), L["h"] - LID_LIP, places=4)
        self.assertAlmostEqual(v[:, 2].max(), L["h"] + 2.4, places=4)
        in_lip = v[v[:, 2] < L["h"] - 0.01]
        self.assertAlmostEqual(np.abs(in_lip[:, 1]).max(), L["iw"] / 2 - 0.25, places=4)

    def test_power_box_limits(self):
        check = PARTS["power_box"]["check"]
        self.assertTrue(check({"ends": "none", "back_exits": 0})["errors"])
        self.assertTrue(check({"back_exits": 8, "exit_width": 60})["errors"])
        self.assertTrue(check({"exit_depth": 10})["errors"])
        self.assertTrue(any("overheat" in w for w in check({"vents": False})["warnings"]))


if __name__ == "__main__":
    unittest.main()
