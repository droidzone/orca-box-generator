"""Replacement feet, leg caps, plugs and battery covers fit what they are made for."""

import math
import unittest

import numpy as np

from test_hardware_parts import build, collide, placed, shifted

from box_studio.mesh_generator import topology_report
from box_studio.parts_controller import fp_run_check
from box_studio.parts_core import fp_normalize
from box_studio.parts_library import FP_BY_ID
from box_studio.parts_replacement import _BOLTS
from box_studio.parts_solid import FpSolid


def errors(part, **params):
    d = FP_BY_ID[part]
    return fp_run_check(d, fp_normalize(d, params))["errors"]


def pin(r, z0, z1, segments=48):
    mesh = (lambda s: s.add(s.cylinder("z", (0, 0), r, z0, z1, segments)).mesh())(FpSolid())
    return mesh.vertices.astype(float), mesh.triangles


def steepest_overhang(mesh):
    """Largest angle from vertical (degrees) of faces that look down above the bed."""
    tri = mesh.vertices[mesh.triangles].astype(float)
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    faces = mesh.face_normals[(area > 1e-3) & (tri[:, :, 2].min(axis=1) > 1e-3), 2]
    return math.degrees(math.asin(max(0.0, -float(faces.min()))))


class ReplacementPartsTests(unittest.TestCase):
    def test_print_without_supports(self):
        cases = [("furniture_foot", p) for p in ({}, {"pad": 2}, {"fastening": "bolt"}, {"fastening": "peg"},
                                                 {"shape": "rect", "countersunk": False}, {"fastening": "none"})]
        cases += [("leg_cap", {"flare": 6}), ("leg_cap", {"shape": "rect", "tilt": 15}), ("tube_plug", {}),
                  ("tube_plug", {"shape": "rect", "bevel": 0}), ("hole_plug", {}), ("hole_plug", {"shape": "rect"})]
        for part, params in cases:
            with self.subTest(part=part, params=params):
                # The ribs of a square plug flare in two directions at once, but only at the corners.
                limit = 55 if part == "tube_plug" and params else 46
                self.assertLess(steepest_overhang(next(iter(build(part, **params).values()))["mesh"]), limit)

    def test_foot_takes_its_fastener(self):
        foot = build("furniture_foot", height=20, seat=5)["Foot"]
        self.assertFalse(collide(placed(foot), pin(2.0, -30, 40)))
        foot = build("furniture_foot", fastening="bolt", bolt="M8", height=18, seat=5)["Foot"]
        flats, height, _ = _BOLTS["M8"]
        inside = {**foot, "assembled": None}
        head = pin(flats / 2 / math.cos(math.pi / 6), 5.01, 5 + height, 6)  # corners at 30 degrees, pocket at 0
        self.assertTrue(collide(placed(inside), head))
        turned = head[0] @ np.array([[math.cos(math.pi / 6), math.sin(math.pi / 6), 0],
                                     [-math.sin(math.pi / 6), math.cos(math.pi / 6), 0], [0, 0, 1]])
        self.assertFalse(collide(placed(inside), (turned, head[1])))
        self.assertTrue(errors("furniture_foot", height=8))
        self.assertTrue(errors("furniture_foot", diameter=14))

    def test_leg_slides_into_the_cap_and_rests_on_its_floor(self):
        for params in ({}, {"tilt": 12}, {"tilt": 20, "shape": "rect", "width": 30, "length": 18},
                       {"tilt": 12, "level_cut": True}, {"flare": 8}):
            with self.subTest(params=params):
                params = {"material": "rigid", "clearance": 0.2, "base": 4, **params}
                items = build("leg_cap", **params)
                cap, leg = placed(items["Leg cap"]), items["Leg"]
                self.assertFalse(collide(cap, placed(leg)))
                self.assertTrue(collide(cap, placed(leg, shifted(0, 0, -0.5))))
                self.assertAlmostEqual(leg["mesh"].bounds_mm["min"][2], 4, delta=0.1)
        snug = build("leg_cap", clearance=-0.3)["Leg cap"]["mesh"].vertices
        rim = np.hypot(snug[:, 0], snug[:, 1])[np.abs(snug[:, 2] - 4) < 1e-3]
        self.assertAlmostEqual(2 * rim.min(), 24.4, places=2)

    def test_plug_ribs_press_on_the_tube_and_the_core_does_not(self):
        for shape in ("round", "rect"):
            with self.subTest(shape=shape):
                items = build("tube_plug", shape=shape, squeeze=0)
                self.assertFalse(collide(placed(items["Tube plug"]), placed(items["Tube, cut open"])))
                items = build("tube_plug", shape=shape, squeeze=0.3)
                self.assertTrue(collide(placed(items["Tube plug"]), placed(items["Tube, cut open"])))
        for insert in (6, 10, 40):
            mesh = build("tube_plug", insert=insert, squeeze=1)["Tube plug"]["mesh"]
            self.assertAlmostEqual(mesh.bounds_mm["size"][2], 4 + insert, places=3)
            self.assertAlmostEqual(np.hypot(*mesh.vertices[mesh.vertices[:, 2] > 4.5][:, :2].T).max(), 12, places=2)

    def test_hole_plug_holds_the_panel(self):
        for params in ({}, {"shape": "rect"}, {"diameter": 60, "panel": 18, "catch": 1}, {"diameter": 10}):
            with self.subTest(params=params):
                items = build("hole_plug", **params)
                plug, panel = items["Hole plug"], items["Panel, cut open"]
                self.assertEqual(topology_report(plug["mesh"])["components"], 1)
                self.assertFalse(collide(placed(plug), placed(panel)))
                self.assertTrue(collide(placed(plug, shifted(0, 0, 0.6)), placed(panel)))
        self.assertTrue(errors("hole_plug", diameter=8, clip=2))

    def test_battery_cover_locks_into_the_case(self):
        for params in ({}, {"tab_slope": False}, {"edge": 3, "thickness": 1.2}, {"edge": 1, "thickness": 3, "tabs": 1},
                       {"edge": 1, "thickness": 5.5, "tab_slope": False},
                       {"fastening": "screw"}):
            with self.subTest(params=params):
                items = build("battery_cover", **params)
                cover, case = items["Battery cover"], placed(items["Case around the opening"])
                self.assertFalse(collide(placed(cover), case))
                self.assertTrue(collide(placed(cover, shifted(0, 0, -0.6)), case))
        # Pressing the latch by the catch and the clearance frees it, and the gap allows that.
        self.assertTrue(errors("battery_cover", latch_gap=1.2, catch=1))
        self.assertTrue(errors("battery_cover", tabs=4, tab_width=20))


if __name__ == "__main__":
    unittest.main()
