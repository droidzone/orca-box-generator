"""Kitchen, bathroom and coaster parts: pieces fit together, water runs out, stacks fit."""

import math
import pathlib
import sys
import unittest

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from box_studio.parts_controller import fp_run_check  # noqa: E402
from box_studio.parts_core import fp_normalize, fp_plain, fp_pose  # noqa: E402
from box_studio.parts_kitchen import bag_clip_pieces  # noqa: E402
from box_studio.parts_library import FP_BY_ID  # noqa: E402
from test_hardware_parts import build, enters, inside, placed  # noqa: E402


def collide(a, b):
    return enters(a, b) or enters(b, a)


def shifted(part, x=0.0, y=0.0, z=0.0):
    return part[0] + np.array([x, y, z]), part[1]


def copies(item):
    return [(item["mesh"].vertices @ m[:3, :3].T + m[:3, 3], item["mesh"].triangles) for m in item["assembled"]]


def solid_at(item, points):
    return inside(np.asarray(points, dtype=float), (item["mesh"].vertices, item["mesh"].triangles))


class BagClipTests(unittest.TestCase):
    def test_rod_slides_in_the_sleeve_and_cannot_be_pulled_out_of_the_slot(self):
        for params in ({}, {"rod": 14, "opening": 80, "film": 1.0}, {"rod": 5, "film": 0.2, "opening": 50}):
            with self.subTest(**params):
                items = build("bag_clip", length=60, **params)
                sleeve, rod = placed(items["Clip sleeve"]), placed(items["Clip rod"])
                for way in (0, 20, 55):
                    self.assertFalse(collide(shifted(rod, -way), sleeve), way)
                self.assertTrue(any(collide(shifted(rod, z=up), sleeve) for up in (1, 2, 3, 4)))

    def test_one_piece_clip_closes_and_its_catch_holds(self):
        d = FP_BY_ID["bag_clip"]
        for params in ({}, {"length": 60, "arm": 2}, {"arm": 5, "gap": 1.5, "length": 200}):
            with self.subTest(**params):
                p = fp_normalize(d, {"kind": "hinged", **params})
                closed = [(m.vertices, m.triangles) for m in bag_clip_pieces(p, 0)]
                tip = p["length"] + 7.0
                hook, arm = closed
                # The spring and arm share material at the ring; look at the catch end only.
                far = np.array([[tip - 0.45, p["gap"] / 2 + p["arm"] + 0.2 + dy, p["depth"] / 2] for dy in (0.2, 0.4, 0.6)])
                self.assertTrue(inside(far, hook).all(), "the catch reaches over the arm")
                self.assertFalse(inside(far, arm).any())
                y = np.linspace(p["gap"] / 2 + 0.05, p["gap"] / 2 + p["arm"] - 0.05, 9)
                edge = np.array([[x, v, p["depth"] / 2] for x in np.linspace(20, tip + 0.3, 40) for v in y])
                self.assertFalse(inside(edge, hook).any(), "nothing of the lower arm is in the way when closed")
                # Opening the arm by 0.8 mm must run into the catch.
                turn = fp_pose(rz=math.degrees(0.8 / tip))
                raised = (arm[0] @ turn[:3, :3].T, arm[1])
                probe = np.array([[tip - 0.3, p["gap"] / 2 + p["arm"] + 0.5, p["depth"] / 2]])
                self.assertTrue(inside(probe, raised)[0] and inside(probe, hook)[0])


class RackTests(unittest.TestCase):
    def test_jars_stand_free_and_every_jar_has_its_place(self):
        for part, name, params in (("spice_rack", "Spice rack", {"count": 3}), ("spice_rack", "Spice rack", {"seats": False, "gap": 1}),
                                   ("spice_steps", "Spice steps", {"count": 2}), ("spice_steps", "Spice steps", {"rows": 5, "rise": 12, "jar": 30})):
            with self.subTest(part=part, **params):
                items = build(part, **params)
                p = fp_normalize(FP_BY_ID[part], params)
                jars, rack = copies(items["Jars"]), placed(items[name])
                self.assertEqual(len(jars), p["count"] * p.get("rows", 1))
                for jar in jars:
                    self.assertFalse(collide(shifted(jar, z=0.03 if not p.get("seats") else 0.05), rack))
                    self.assertTrue(collide(shifted(jar, z=-2.0), rack), "stands on the floor")
                for a, b in zip(jars, jars[1:]):
                    self.assertGreater(np.abs(a[0].mean(axis=0) - b[0].mean(axis=0)).max(), p["jar"])


class SoapDishTests(unittest.TestCase):
    def test_dish_lifts_out_of_its_tray(self):
        for shape in ("rect", "oval"):
            items = build("soap_dish", shape=shape)
            dish, tray = placed(items["Soap dish"]), placed(items["Drip tray"])
            for up in (0.02, 5, 20):
                self.assertFalse(collide(shifted(dish, z=up), tray), (shape, up))
            self.assertTrue(collide(shifted(dish, z=-1), tray), "rests on the tray's ribs")

    def test_tray_version_has_slots_through_the_floor(self):
        dish = build("soap_dish")["Soap dish"]
        slot = [[4.5, 0, z] for z in (0.1, 1.3, 2.5)]
        self.assertFalse(solid_at(dish, slot).any())
        self.assertTrue(solid_at(dish, [[0, 0, 1.3]])[0])

    def test_spout_version_falls_towards_the_sink(self):
        for shape in ("rect", "oval"):
            dish = build("soap_dish", shape=shape, drain="spout")["Soap dish"]
            low = dish["mesh"].bounds_mm["min"][1]
            back = -low - 15
            heights = []
            for y in np.linspace(low + 0.5, back - 4, 40):  # beside the middle rib, along the way of the water
                z = np.arange(0.05, 14, 0.1)
                column = solid_at(dish, np.column_stack((np.full_like(z, 4.5), np.full_like(z, y), z)))
                heights.append(z[column].max())
            self.assertTrue((np.diff(heights) >= -1e-9).all(), heights)
            self.assertGreater(heights[-1] - heights[0], 3)


class BrushTests(unittest.TestCase):
    def test_stand_sits_in_its_tray_and_holes_are_open(self):
        items = build("toothbrush_stand")
        stand, tray = placed(items["Toothbrush stand"]), placed(items["Drip tray"])
        for up in (0.02, 5, 20):
            self.assertFalse(collide(shifted(stand, z=up), tray), up)
        self.assertEqual(round(stand[0][:, 2].min(), 2), 2.4)
        self.assertFalse(solid_at(items["Toothbrush stand"], [[-items["Toothbrush stand"]["mesh"].bounds_mm["max"][0] + 2.4 + 8 + 8.5, 0, z]
                                                              for z in (0.2, 1.2, 2.3, 40)]).any())

    def test_wall_holder_slots_are_open_at_the_front_and_carry_the_head(self):
        item = build("wall_brush_holder", count=1, pitch=30)["Wall holder"]
        low, high = item["mesh"].bounds_mm["min"], item["mesh"].bounds_mm["max"]
        seat = 4 + 20
        y = np.linspace(low[1], high[1], 60)
        for z in np.linspace(seat, high[2] - 0.1, 8):  # the neck slides in from the front
            self.assertFalse(solid_at(item, np.column_stack((np.zeros(60), y, np.full(60, z)))).any())
        beside = solid_at(item, np.column_stack((np.full(60, 6.0), y, np.full(60, seat))))
        self.assertGreaterEqual(beside.sum() * (high[1] - low[1]) / 60, 4)  # shelf under the head


class CoasterTests(unittest.TestCase):
    def test_stack_fits_the_holder(self):
        for shape in ("round", "square", "hexagon"):
            with self.subTest(shape=shape):
                items = build("coaster", shape=shape, quantity=3, design="plain", play=0.3)
                holder, stack = placed(items["Coaster holder"]), copies(items["Coaster"])
                self.assertEqual(items["Coaster"]["count"], 3)
                for coaster in stack:
                    self.assertFalse(collide(coaster, holder))
                self.assertTrue(collide(shifted(stack[0], x=1.0), holder))
                self.assertFalse(collide(stack[0], stack[1]))
                self.assertGreater(holder[0][:, 2].max(), stack[-1][0][:, 2].max())

    def test_second_colour_fills_exactly_what_was_cut(self):
        plain = build("coaster", design="plain", holder=False)["Coaster"]["mesh"].volume_cm3
        for design in ("honeycomb", "dots", "lines", "grid", "rings", "own"):
            with self.subTest(design=design):
                item = build("coaster", design=design, style="inlay", holder=False)["Coaster"]
                (_, art), = item["inlays"]
                self.assertAlmostEqual(item["mesh"].volume_cm3 + art.volume_cm3, plain, delta=0.02)
                self.assertGreater(art.volume_cm3, 0.2)
                raised = build("coaster", design=design, style="raised", holder=False)["Coaster"]
                self.assertAlmostEqual(raised["inlays"][0][1].bounds_mm["min"][2], 3.6, places=4)

    def test_rim_keeps_the_water_in_unless_the_design_is_higher(self):
        d = FP_BY_ID["coaster"]
        check = fp_run_check(d, fp_normalize(d, {"style": "raised", "depth": 3}))
        self.assertTrue(any("higher than the rim" in fp_plain(w) for w in check["warnings"]))
        top = build("coaster", design="honeycomb", holder=False)["Coaster"]
        angles = np.linspace(0, 2 * math.pi, 90)
        ring = np.column_stack((46 * np.cos(angles), 46 * np.sin(angles), np.full(90, 5.0)))
        self.assertTrue(solid_at(top, ring).all())


if __name__ == "__main__":
    unittest.main()
