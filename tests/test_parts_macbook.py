"""MacBook stands: sizes, balance, and moving parts that must not collide."""

from pathlib import Path
import math
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from box_studio.convex_csg import ConvexModel, convex_box
from box_studio.mesh_generator import topology_report
from box_studio.parts_core import fp_normalize
from box_studio.parts_macbook import (
    MACBOOK_PARTS, MACBOOKS, crossbar_model, dock_layout, macbook_size, open_balance, riser_bars,
    slope_layout, tilt_arm, tilt_layout, tilt_poses, tilt_prop_model, tilt_rail, tilt_rod_model,
)
from test_parts_stands import steep_overhang

DOCK, RISER, TILT, WEDGES = MACBOOK_PARTS


def params(part, **raw):
    return fp_normalize(part, raw)


def surface(mesh):
    """Points just under every triangle, dense enough to find an overlap."""
    vertices, faces = np.asarray(mesh.vertices, float), mesh.triangles
    tri = vertices[faces]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
    n = 12
    mix = np.array([[i, j, n - i - j] for i in range(n + 1) for j in range(n + 1 - i)], float) / n
    mix = 0.98 * mix + 0.02 / 3
    return (np.einsum("kc,fcx->fkx", mix, tri) - 0.02 * normal[:, None]).reshape(-1, 3)


def inside(points, model, pose):
    local = (points - pose[:3, 3]) @ pose[:3, :3]
    low = np.min([solid.low for _, solid in model.steps], axis=0)
    high = np.max([solid.high for _, solid in model.steps], axis=0)
    near = np.all((local >= low) & (local <= high), axis=1)
    return model.contains(local[near])


def world(points, pose):
    return points @ pose[:3, :3].T + pose[:3, 3]


class MacBookStandTests(unittest.TestCase):
    def assert_apart(self, parts, label):
        """No part has surface points inside another one."""
        for i, (name, mesh, _, pose) in enumerate(parts):
            points = world(surface(mesh), pose)
            for j, (other, _, model, place) in enumerate(parts):
                if i != j:
                    self.assertFalse(inside(points, model, place).any(), (label, name, other))

    def test_every_model_builds_solid_parts_without_supports(self):
        for part in MACBOOK_PARTS:
            for model in MACBOOKS:
                p = params(part, model=model)
                report = part["check"](p)
                self.assertEqual((report["errors"], report["warnings"]), ([], []), (part["id"], model))
                for item in part["build"](p):
                    topology = topology_report(item["mesh"])
                    self.assertTrue(topology["closed"] and topology["oriented"], (part["id"], item["name"]))
                    self.assertEqual(topology["components"], 1)
                    if not item["reference"]:
                        self.assertAlmostEqual(item["mesh"].bounds_mm["min"][2], 0, places=4)
                        self.assertLess(max(item["mesh"].bounds_mm["size"]), 218)  # fits a 220 mm bed
                        overhang = steep_overhang(np.asarray(item["mesh"].vertices, float), item["mesh"].triangles)
                        self.assertLess(overhang, 1e-2, (part["id"], item["name"]))

    def test_every_model_exports_on_a_220_mm_bed(self):
        from box_studio.exporters import write_orca_3mf
        from box_studio.parts_controller import fp_export_items, verify_fp_export
        with tempfile.TemporaryDirectory() as folder:
            for part in MACBOOK_PARTS:
                for model in MACBOOKS:
                    items = fp_export_items(part["build"](params(part, model=model)))
                    path = Path(folder) / "stand.3mf"
                    write_orca_3mf(path, items, params={"name": part["name"]}, host_config={"bed_x": 220, "bed_y": 220})
                    self.assertEqual(len(verify_fp_export([str(path)], [n for n, _ in items])), len(items))

    def test_poses_are_rigid_and_never_mirrored(self):
        for part in MACBOOK_PARTS:
            for item in part["build"](params(part)):
                poses = item["assembled"]
                for pose in poses if isinstance(poses, list) else [np.eye(4) if poses is None else poses]:
                    self.assertAlmostEqual(np.linalg.det(np.asarray(pose)[:3, :3]), 1.0)

    def test_slot_takes_the_macbook_with_felt_and_stands_firm(self):
        for model in MACBOOKS:
            for slots in "123":
                p = params(DOCK, model=model, slots=slots)
                lay = dock_layout(p)
                self.assertEqual(len(lay["slots"]), int(slots))
                a, b = lay["slots"][0]
                self.assertAlmostEqual(b - a, macbook_size(p)[2] + 2 * p["liner"] + p["clearance"])
                self.assertGreater(lay["lean"], 14)

    def test_custom_size_is_used(self):
        p = params(DOCK, model="custom", laptop_width=330, laptop_depth=230, laptop_thickness=20)
        self.assertEqual(macbook_size(p), (330, 230, 20))

    def test_open_macbook_stays_over_the_stand(self):
        for model in MACBOOKS:
            for angle in (0, 12, 25):
                lay = slope_layout(params(RISER, model=model, angle=angle))
                self.assertGreaterEqual(lay["rear"] - lay["balance"], 23.9)
            p = params(TILT, model=model)
            lay = tilt_layout(p)
            for a in lay["angles"]:
                self.assertGreater(lay["rear"], open_balance(macbook_size(p)[1], a) + 10)

    def test_riser_joints_fit_and_lock(self):
        for raw in ({}, {"lift": 28, "angle": 0}, {"lift": 140, "bar_height": 60}, {"thickness": 20, "angle": 25}):
            p = params(RISER, **raw)
            self.assertEqual(RISER["check"](p)["errors"], [])
            items = RISER["build"](p)
            left, right, front, rear, mac = items[:5]
            slab = ConvexModel().add(convex_box(-150, 150, 0.0, macbook_size(p)[1], 0.05, 9.0))
            bars = [(i["name"], i["mesh"], crossbar_model(p["width"] - 2 * p["thickness"], h, p["thickness"] / 2),
                     i["assembled"]) for i, (_, _, h) in zip((front, rear), riser_bars(p, slope_layout(p)))]
            for bar in bars:
                points = world(surface(bar[1]), bar[3])
                self.assertFalse(inside(points, slab, mac["assembled"]).any(), raw)
                for side in (left, right):
                    solid = self.side_model(p, side)
                    self.assertFalse(inside(points, solid, side["assembled"]).any(), raw)
                    # Pulling the bar out sideways must jam in the dovetail.
                    direction = 1.0 if side is left else -1.0
                    pulled = points + [direction * 2.0, 0, 0]
                    self.assertTrue(inside(pulled, solid, side["assembled"]).any(), raw)

    @staticmethod
    def side_model(p, item):
        from box_studio import parts_macbook as m
        lay = slope_layout(p)
        panel = m._Panel(-1 if item["name"].startswith("Left") else 1, p["thickness"])
        m._slope_panel(p, lay, panel, m._POST, 14.0)
        for y, z, _ in riser_bars(p, lay):
            panel.slot(y, z, lay["high"] + 20.0, p["clearance"])
        return panel.model

    def test_adjustable_stand_never_collides(self):
        for raw in ({}, {"model": "pro16"}, {"model": "neo", "low_angle": 5, "high_angle": 40},
                    {"model": "custom", "laptop_depth": 300, "low_angle": 20, "high_angle": 40, "positions": 3}):
            p = params(TILT, **raw)
            self.assertEqual(TILT["check"](p)["errors"], [], raw)
            lay = tilt_layout(p)
            items = {i["name"]: i for i in TILT["build"](p)}
            half = p["width"] / 2
            solids = {"Left rail": tilt_rail(p, lay, -1).model, "Right rail": tilt_rail(p, lay, 1).model,
                      "Left arm": tilt_arm(p, lay, -1).model, "Right arm": tilt_arm(p, lay, 1).model,
                      "Left prop": tilt_prop_model(p, lay), "Right prop": tilt_prop_model(p, lay),
                      "Prop rod": tilt_rod_model(p),
                      "Rail crossbar": crossbar_model(2 * half - 20, 11.0, 5.0),
                      "Front arm crossbar": crossbar_model(2 * half - 61.6, 14.0, 5.0),
                      "Rear arm crossbar": crossbar_model(2 * half - 61.6, 14.0, 5.0)}
            for k in range(len(lay["notches"])):
                parts = []
                for name, solid in solids.items():
                    item = items[name]
                    poses = item["assembled"] if isinstance(item["assembled"], list) else [item["assembled"]]
                    step = np.asarray(item["motion"]["steps"][k]) if item["motion"] else np.eye(4)
                    parts += [(name, item["mesh"], solid, step @ pose) for pose in poses]
                self.assert_apart(parts, (raw, k))

    def test_props_reach_every_notch_and_the_angles_match(self):
        for model in MACBOOKS:
            p = params(TILT, model=model)
            lay = tilt_layout(p)
            self.assertAlmostEqual(math.degrees(lay["angles"][0]), 10, places=3)
            self.assertAlmostEqual(math.degrees(lay["angles"][-1]), 30, places=3)
            for k, y in enumerate(lay["notches"]):
                end = tilt_poses(p, lay, k)["prop"] @ np.array([0, lay["prop"], 0, 1])
                np.testing.assert_allclose(end[1:3], [y, 14.0], atol=1e-6)
                # The weight pushes the rod back and down into its notch.
                self.assertGreater(y, lay["pivot"] * math.cos(lay["angles"][k]))

    def test_impossible_sizes_are_refused(self):
        self.assertTrue(TILT["check"](params(TILT, positions=8))["errors"])
        self.assertTrue(TILT["check"](params(TILT, low_angle=20, high_angle=20))["errors"])
        self.assertTrue(RISER["check"](params(RISER, width=340))["errors"])


if __name__ == "__main__":
    unittest.main()
