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
    CLAMP_BOLTS, STAND_PARTS, TILT_RANGE, TRIPOD_THREADS, adjustable_base_model, adjustable_cradle_model,
    adjustable_head_model, adjustable_layout, adjustable_poses, build_adjustable_stand, build_stand, build_tripod_mount, check_stand,
    check_tripod_mount, clamp_layout, stand_layout, tapped_wall,
)
from box_studio.parts_core import fp_normalize, fp_transform

ADJUSTABLE, PHONE, TABLET, MOUNT = STAND_PARTS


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


class AdjustableStandTests(unittest.TestCase):
    SIZES = ({}, {"device_height": 200, "device_width": 110, "device_thickness": 25, "wall": 8},
             {"device_height": 120, "device_width": 60, "device_thickness": 6, "room": 0, "wall": 3})

    @staticmethod
    def samples(model):
        """Points just inside every triangle of the part."""
        vertices, faces = model.mesh()
        tri = vertices[faces]
        normal = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-12)[:, None]
        mix = np.array([[1, 1, 1], [8, 1, 1], [1, 8, 1], [1, 1, 8], [4, 4, 1], [4, 1, 4], [1, 4, 4]], dtype=float)
        mix /= mix.sum(axis=1)[:, None]
        return (np.einsum("kc,fcx->fkx", mix, tri) - 0.02 * normal[:, None]).reshape(-1, 3)

    def assert_apart(self, a, pose_a, b, pose_b, label):
        """Neither part has surface points inside the other."""
        for model, other, frm, to in ((a, b, pose_a, pose_b), (b, a, pose_b, pose_a)):
            move = np.linalg.inv(to) @ frm
            points = model[1] @ move[:3, :3].T + move[:3, 3]
            self.assertFalse(other[0].contains(points).any(), label)

    def test_nothing_collides_over_the_whole_tilt_and_turn(self):
        for raw in self.SIZES:
            p = fp_normalize(ADJUSTABLE, raw)
            lay = adjustable_layout(p)
            models = [f(p, lay) for f in (
                adjustable_base_model, adjustable_head_model, adjustable_cradle_model)]
            base, head, cradle = ((m, self.samples(m)) for m in models)
            for angle in (TILT_RANGE[0], 60, TILT_RANGE[1]):
                for turn in (0, 45, 90):
                    head_at, cradle_at = adjustable_poses(p, lay, angle, turn)
                    self.assert_apart(base, np.eye(4), head, head_at, (raw, angle))
                    self.assert_apart(base, np.eye(4), cradle, cradle_at, (raw, angle, turn))
                    if turn != 45:  # in between, the snap bumps ride on the head
                        self.assert_apart(head, head_at, cradle, cradle_at, (raw, turn))

    def test_stop_pin_blocks_turning_past_both_ends(self):
        p = fp_normalize(ADJUSTABLE, {})
        lay = adjustable_layout(p)
        head, cradle = adjustable_head_model(p, lay), adjustable_cradle_model(p, lay)
        pin = self.samples(cradle)
        pin = pin[pin[:, 2] < 21.2]  # deeper than the snap bumps
        self.assertGreater(len(pin), 0)
        for turn, blocked in ((0, False), (45, False), (90, False), (-4, True), (94, True)):
            head_at, cradle_at = adjustable_poses(p, lay, 65, turn)
            move = np.linalg.inv(head_at) @ cradle_at
            self.assertEqual(bool(head.contains(pin @ move[:3, :3].T + move[:3, 3]).any()), blocked, turn)

    def test_turning_puts_the_side_shelf_at_the_bottom(self):
        p = fp_normalize(ADJUSTABLE, {})
        lay = adjustable_layout(p)
        shelf = np.array([-lay["side"], 0.0, 30.0, 1.0])
        portrait, landscape = (adjustable_poses(p, lay, 65, turn)[1] @ shelf for turn in (0, 90))
        self.assertLess(portrait[0], -30)
        self.assertAlmostEqual(landscape[0], 0, places=6)
        self.assertLess(landscape[2], portrait[2] - 30)

    def test_parts_are_closed_and_print_flat(self):
        for raw in self.SIZES:
            for mode in ("portrait", "landscape"):
                p = fp_normalize(ADJUSTABLE, {**raw, "shown_mode": mode})
                parts = printed(build_adjustable_stand(p))
                self.assertEqual(len(parts), 4)
                for part in parts:
                    self.assertGreater(closed_volume(part["vertices"], part["faces"]) or 0, 0, raw)
                    self.assertAlmostEqual(part["vertices"][:, 2].min(), 0)


if __name__ == "__main__":
    unittest.main()
