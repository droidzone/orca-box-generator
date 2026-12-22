"""Moving and mating parts of parts_hardware.py must not run into each other."""

import math
import pathlib
import sys
import unittest

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from box_studio.parts_controller import fp_build_checked, fp_run_check  # noqa: E402
from box_studio.parts_core import fp_normalize  # noqa: E402
from box_studio.parts_library import FP_BY_ID  # noqa: E402


def build(part, **params):
    d = FP_BY_ID[part]
    return {item["name"]: item for item in fp_build_checked(d, fp_normalize(d, params))}


def pose(item):
    m = item["assembled"]
    m = np.eye(4) if m is None else np.asarray(m, float)
    return m if m.ndim == 2 else m[0]


def placed(item, move=np.eye(4)):
    m = move @ pose(item)
    return item["mesh"].vertices @ m[:3, :3].T + m[:3, 3], item["mesh"].triangles


def surface_points(part):
    """Corners and centres of all faces, pulled 0.01 mm inwards so touching faces do not count."""
    vertices, triangles = part
    a, b, c = (vertices[triangles[:, i]] for i in range(3))
    normal = np.cross(b - a, c - a)
    length = np.linalg.norm(normal, axis=1)
    keep = length > 1e-3
    a, b, c, normal = a[keep], b[keep], c[keep], normal[keep] / length[keep, None]
    weights = [(1 / 3, 1 / 3, 1 / 3), (.9, .05, .05), (.05, .9, .05), (.05, .05, .9), (.47, .47, .06), (.06, .47, .47), (.47, .06, .47)]
    return np.concatenate([a * u + b * v + c * w - normal * 0.01 for u, v, w in weights])


def inside(points, part):
    """Counts the faces crossed along a skew ray. Turned so the ray is z, most faces are ruled out by x and y."""
    vertices, triangles = part
    z = np.array([0.5377, 0.2913, 0.7911])
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1])
    x /= np.linalg.norm(x)
    frame = np.stack([x, np.cross(z, x), z], axis=1)
    points, faces = points @ frame, (vertices @ frame)[triangles]
    lo, hi = faces.min(axis=1), faces.max(axis=1)
    order = np.lexsort((points[:, 1], np.round(points[:, 0] / 3)))
    result = np.zeros(len(points), bool)
    for start in range(0, len(points), 60):
        chunk = order[start:start + 60]
        p = points[chunk]
        near = ((lo[:, :2] <= p[:, :2].max(axis=0)) & (hi[:, :2] >= p[:, :2].min(axis=0))).all(axis=1) & (hi[:, 2] >= p[:, 2].min())
        a, b, c = (faces[near, k] for k in range(3))
        side = [(q[:, 0] - o[:, 0]) * (p[:, 1, None] - o[:, 1]) - (q[:, 1] - o[:, 1]) * (p[:, 0, None] - o[:, 0])
                for o, q in ((b, c), (c, a), (a, b))]
        area = sum(side)
        hit = (((side[0] >= 0) & (side[1] >= 0) & (side[2] >= 0)) | ((side[0] <= 0) & (side[1] <= 0) & (side[2] <= 0))) & (np.abs(area) > 1e-12)
        height = sum(w * o[:, 2] for w, o in zip(side, (a, b, c))) / np.where(area == 0, 1, area)
        result[chunk] = (hit & (height > p[:, 2, None])).sum(axis=1) % 2 == 1
    return result


def enters(a, b):
    points = surface_points(a)
    lo, hi = b[0].min(axis=0), b[0].max(axis=0)
    points = points[((points > lo) & (points < hi)).all(axis=1)]
    return bool(len(points) and inside(points, b).any())


def collide(a, b):
    return enters(a, b) or enters(b, a)


def turned(motion, degrees):
    x, y, z = np.asarray(motion["axis"], float)
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    k = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    m = np.eye(4)
    m[:3, :3] = np.eye(3) + s * k + (1 - c) * k @ k
    origin = np.asarray(motion["origin"], float)
    m[:3, 3] = origin - m[:3, :3] @ origin
    return m


def shifted(*offset):
    m = np.eye(4)
    m[:3, 3] = offset
    return m


class MatingTests(unittest.TestCase):
    def test_the_check_itself_sees_an_overlap(self):
        plate = build("joining_plate")["Joining plate"]
        self.assertTrue(collide(placed(plate), placed(plate, shifted(3, 2, 1))))
        self.assertFalse(collide(placed(plate), placed(plate, shifted(0, 0, 30))))

    def test_hinge_opens_from_shut_to_flat(self):
        for preset in FP_BY_ID["butt_hinge"]["presets"]:
            items = build("butt_hinge", **preset["params"])
            a, b, pin = items["Leaf A"], items["Leaf B"], items.get("Hinge pin")  # or a bought rod
            motion = a["motion"] or b["motion"]
            moving, fixed = (a, b) if a["motion"] else (b, a)
            if pin:
                self.assertFalse(collide(placed(pin), placed(fixed)), preset["name"])
            for angle in np.linspace(*motion["range"], 4):
                with self.subTest(preset=preset["name"], angle=angle):
                    leaf = placed(moving, turned(motion, angle))
                    self.assertFalse(collide(leaf, placed(fixed)))
                    if pin:
                        self.assertFalse(collide(leaf, placed(pin)))

    def test_bolt_slides_into_the_keeper(self):
        items = build("bolt_latch")
        bolt, travel = items["Bolt"], max(items["Bolt"]["motion"]["range"])
        for x in np.linspace(0, travel, 4):
            part = placed(bolt, shifted(x, 0, 0))
            self.assertFalse(collide(part, placed(items["Bolt housing"])), x)
            self.assertFalse(collide(part, placed(items["Keeper"])), x)
        keeper = placed(items["Keeper"])[0]
        self.assertLess(placed(bolt)[0][:, 0].max(), keeper[:, 0].min())
        self.assertGreater(placed(bolt)[0][:, 0].max() + travel, keeper[:, 0].min() + 5)

    def test_mounts_leave_room_for_what_they_hold(self):
        for part in ("desk_cradle", "desk_rails", "headphone_hook", "door_hook"):
            for preset in FP_BY_ID[part].get("presets") or [{"name": "", "params": {}}]:
                items = build(part, **preset["params"])
                for held in (i for i in items.values() if i["reference"]):
                    for own in (i for i in items.values() if not i["reference"]):
                        with self.subTest(part=part, preset=preset["name"], own=own["name"], held=held["name"]):
                            self.assertFalse(collide(placed(own), placed(held)))

    def test_front_lip_needs_a_holder_long_enough(self):
        d = FP_BY_ID["desk_cradle"]
        self.assertTrue(fp_run_check(d, fp_normalize(d, {"length": 20, "lip": 6, "screws": 1}))["errors"])


if __name__ == "__main__":
    unittest.main()
