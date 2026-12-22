"""Phone and tablet stands, tripod clamp, and the convex boolean modeller."""

from pathlib import Path
import math
import random
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from box_studio.convex_csg import ConvexModel, circle_outline, convex_box, convex_prism
from box_studio.parts_stands import (
    CLAMP_BOLTS, STAND_PARTS, TRIPOD_THREADS, build_stand, build_tripod_mount, check_stand,
    check_tripod_mount, clamp_layout, stand_layout, tapped_wall,
)
from box_studio.parts_core import fp_normalize, fp_transform

PHONE, TABLET, MOUNT = STAND_PARTS


def printed(items):
    """The exported parts as plain arrays, in print and assembled position."""
    out = []
    for item in items:
        if not item["reference"]:
            mesh = item["mesh"]
            pose = np.eye(4) if item["assembled"] is None else item["assembled"]
            out.append({"vertices": np.asarray(mesh.vertices, dtype=float), "faces": mesh.triangles,
                        "assembled": np.asarray(fp_transform(mesh, pose).vertices, dtype=float)})
    return out


def closed_volume(vertices, faces):
    """Volume of the mesh, or None unless every edge is shared exactly once each way."""
    edges = np.concatenate((faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]])).astype(np.int64)
    n = len(vertices)
    forward = np.sort(edges[:, 0] * n + edges[:, 1])
    back = np.sort(edges[:, 1] * n + edges[:, 0])
    if not np.array_equal(forward, back) or np.any(np.diff(forward) == 0):
        return None
    a, b, c = (vertices[faces[:, k]] for k in range(3))
    return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6)


def piece_count(vertices, faces):
    parent = np.arange(len(vertices))
    while True:
        low = parent[faces].min(axis=1)
        updated = parent.copy()
        for k in range(3):
            np.minimum.at(updated, faces[:, k], low)
        if np.array_equal(updated, parent):
            return len(np.unique(parent))
        parent = updated


def steep_overhang(vertices, faces):
    """Area facing down more than 46 degrees past vertical, off the bed."""
    tri = vertices[faces]
    normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(normal, axis=1)
    down = normal[:, 2] < -math.sin(math.radians(46)) * area
    return float(area[down & (tri[:, :, 2].min(axis=1) > 0.01)].sum() / 2)


def random_params(fields, rng):
    out = {}
    for f in fields["fields"]:
        if f["type"] == "number":
            steps = int(round((f["max"] - f["min"]) / f["step"]))
            out[f["key"]] = f["min"] + f["step"] * rng.randint(0, steps)
        elif f["type"] == "toggle":
            out[f["key"]] = rng.random() < 0.6
        else:
            out[f["key"]] = rng.choice(f["options"])[0]
    return out


class ConvexModelTests(unittest.TestCase):
    def test_boolean_volumes_are_exact(self):
        model = ConvexModel().add(convex_box(0, 10, 0, 10, 0, 10), convex_box(5, 15, 0, 10, 0, 10))
        self.assertAlmostEqual(closed_volume(*model.mesh()), 1500, places=6)
        ring = circle_outline(2, 32, 5, 5)
        area = 32 / 2 * 4 * math.sin(2 * math.pi / 32)
        model.cut(convex_prism(ring, -1, 11))
        self.assertAlmostEqual(closed_volume(*model.mesh()), 1500 - 10 * area, places=6)
        model.keep(convex_box(-1, 16, -1, 11, 0, 5))
        self.assertAlmostEqual(closed_volume(*model.mesh()), 750 - 5 * area, places=6)

    def test_slanted_cut_through_a_corner(self):
        wedge = convex_prism([(0, 0), (10, 0), (0, 10)], -1, 11)
        model = ConvexModel().add(convex_box(0, 10, 0, 10, 0, 10)).cut(wedge)
        self.assertAlmostEqual(closed_volume(*model.mesh()), 500, places=6)


class StandTests(unittest.TestCase):
    def test_defaults_are_clean_and_print_without_support(self):
        for fields in (PHONE, TABLET):
            report = check_stand(fp_normalize(fields, {}))
            self.assertEqual((report["errors"], report["warnings"]), ([], []))
            part, = printed(build_stand(fp_normalize(fields, {})))
            self.assertGreater(closed_volume(part["vertices"], part["faces"]), 0)
            self.assertEqual(piece_count(part["vertices"], part["faces"]), 1)
            self.assertLess(steep_overhang(part["vertices"], part["faces"]), 1e-3)
            self.assertAlmostEqual(part["vertices"][:, 2].min(), 0)

    def test_random_sizes_stay_closed(self):
        rng = random.Random(11)
        built = 0
        while built < 25:
            fields = rng.choice((PHONE, TABLET))
            raw = random_params(fields, rng)
            if check_stand(fp_normalize(fields, raw))["errors"]:
                continue
            part, = printed(build_stand(fp_normalize(fields, raw)))
            self.assertIsNotNone(closed_volume(part["vertices"], part["faces"]), raw)
            self.assertEqual(piece_count(part["vertices"], part["faces"]), 1, raw)
            built += 1

    def test_device_leans_at_the_requested_angle_and_stays_behind_the_rear_edge(self):
        for angle in (45, 60, 80):
            p = fp_normalize(PHONE, {"angle": angle})
            lay = stand_layout(p)
            self.assertAlmostEqual(math.degrees(math.atan2(lay["up"][1], lay["up"][0])), angle)
            self.assertGreaterEqual(lay["rear"] - lay["centre"][0], 18)

    def test_bad_sizes_are_refused(self):
        self.assertTrue(check_stand(fp_normalize(PHONE, {"width": 40, "cable_width": 30}))["errors"])
        self.assertTrue(check_stand(fp_normalize(PHONE, {"width": 40, "feet": True,
                                                         "feet_diameter": 18}))["errors"])


class TripodMountTests(unittest.TestCase):
    def test_every_hardware_choice_is_closed(self):
        for thread in TRIPOD_THREADS:
            for kind in ("nut", "printed"):
                for bolt in CLAMP_BOLTS:
                    raw = {"tripod_thread": thread, "thread_kind": kind, "bolt": bolt}
                    self.assertEqual(check_tripod_mount(fp_normalize(MOUNT, raw))["errors"], [])
                    parts = printed(build_tripod_mount(fp_normalize(MOUNT, raw)))
                    self.assertEqual(len(parts), 3)
                    for part in parts:
                        for key in ("vertices", "assembled"):
                            self.assertGreater(closed_volume(part[key], part["faces"]) or 0, 0, raw)
                        self.assertEqual(piece_count(part["vertices"], part["faces"]), 1)
                        self.assertAlmostEqual(part["vertices"][:, 2].min(), 0)

    def test_printed_thread_is_right_handed_and_clears_the_screw(self):
        spec = TRIPOD_THREADS["1/4"]
        points, _ = tapped_wall(spec, 0.3, 10.0, (0, 0, 0), (1, 0, 0), (0, 1, 0))
        rings = points.reshape(-1, 48, 3)
        radius = np.linalg.norm(rings[..., :2], axis=2)
        self.assertAlmostEqual(radius.max(), (spec["major"] + 0.3) / 2)
        self.assertAlmostEqual(radius.min(), (spec["minor"] + 0.3) / 2, places=6)
        # A quarter turn counter-clockwise must raise the groove by a quarter pitch.
        middle = (rings[:, 0, 2] > 3) & (rings[:, 0, 2] < 3 + spec["pitch"])

        def groove(column):
            z, r = rings[middle, column, 2], radius[middle, column]
            angle = 2 * math.pi * z / spec["pitch"]
            weight = r - r.min()
            return math.atan2((weight * np.sin(angle)).sum(), (weight * np.cos(angle)).sum())

        step = (groove(12) - groove(0)) % (2 * math.pi)
        self.assertAlmostEqual(step, math.pi / 2, delta=0.15)

    def test_jaws_hold_the_phone(self):
        raw = {"device_width": 77.5, "pad": 1.0}
        p = fp_normalize(MOUNT, raw)
        self.assertAlmostEqual(clamp_layout(p)["grip"], 79.5)
        body, slider, _ = printed(build_tripod_mount(fp_normalize(MOUNT, raw)))
        self.assertAlmostEqual(slider["assembled"][:, 2].max(), 79.5 + 6, places=4)
        self.assertGreater(body["assembled"][:, 2].max(), 79.5)

    def test_phone_wider_than_the_clamp_is_refused(self):
        self.assertTrue(check_tripod_mount(fp_normalize(MOUNT, {"device_width": 100, "max_width": 90}))["errors"])


if __name__ == "__main__":
    unittest.main()
