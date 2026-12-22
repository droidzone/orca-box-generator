"""Workshop jigs: the holes, angles, centers and curves must land where the user asked."""

import math
import pathlib
import sys
import unittest

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from box_studio.parts_controller import fp_build_checked, fp_run_check  # noqa: E402
from box_studio.parts_core import fp_normalize  # noqa: E402
from box_studio.parts_jigs import JIG_PARTS, jig_clamp_layout, jig_drill_layout, jig_drill_sizes, jig_sand_layout  # noqa: E402
from test_hardware_parts import collide, inside, shifted  # noqa: E402

JIGS = {d["id"]: d for d in JIG_PARTS}


def params(part, **values):
    return fp_normalize(JIGS[part], values)


def build(part, **values):
    return fp_build_checked(JIGS[part], params(part, **values))


def errors(part, **values):
    return fp_run_check(JIGS[part], params(part, **values))["errors"]


def poses(item):
    m = np.eye(4) if item["assembled"] is None else np.asarray(item["assembled"], float)
    return m if m.ndim == 3 else m[None]


def placed(item, move=np.eye(4)):
    """Every copy of an item in the assembled view."""
    return [(item["mesh"].vertices @ (move @ m)[:3, :3].T + (move @ m)[:3, 3], item["mesh"].triangles) for m in poses(item)]


def solid_at(part, points):
    return inside(np.asarray(points, float), part)


class AssemblyTests(unittest.TestCase):
    def test_nothing_overlaps_in_the_assembled_view(self):
        for part, d in JIGS.items():
            for preset in [{"name": "default", "params": {}}, *d.get("presets", ())]:
                bodies = [(i["name"], q) for i in build(part, **preset["params"]) for q in placed(i)]
                for n, (name, a) in enumerate(bodies):
                    for other, b in bodies[:n]:
                        with self.subTest(part=part, preset=preset["name"], pair=(name, other)):
                            self.assertFalse(collide(a, b))


class DrillGuideTests(unittest.TestCase):
    def test_sizes_are_read_from_the_text(self):
        self.assertEqual(jig_drill_sizes(params("drill_guide", sizes=" 3, 4.5;6  8 ")), [3, 4.5, 6, 8])
        for bad in ("", "abc", "0.5", "30", "nan", "3 " * 11):
            self.assertTrue(errors("drill_guide", sizes=bad), bad)

    def test_holes_go_through_at_the_right_place(self):
        for values in ({"sizes": "3 4.5 10"}, {"sizes": "6 8", "sleeves": True, "sleeve_wall": 1.5},
                       {"layout": "row", "bit": 5, "count": 3, "spacing": 32, "fence": True, "edge": 37}):
            p = params("drill_guide", **values)
            q = jig_drill_layout(p)
            guide = placed(build("drill_guide", **values)[0])[0]
            sleeve = 2 * p["sleeve_wall"] if p["sleeves"] else 0
            for x, size in zip(q["xs"], q["sizes"]):
                r = (size + sleeve + p["clearance"]) / 2
                y = p["edge"] if p["fence"] else 0
                for z in (1.5, p["height"] / 2, p["height"] - 1.5):
                    around = [(x + k * math.cos(a), y + k * math.sin(a), z) for k in (r - 0.05, r + 0.05) for a in np.arange(0.1, 6.2, 0.5)]
                    hit = solid_at(guide, around)
                    self.assertFalse(hit[:len(hit) // 2].any(), (values, size))
                    self.assertTrue(hit[len(hit) // 2:].all(), (values, size))
        self.assertEqual(np.diff(q["xs"]).tolist(), [32, 32])

    def test_the_engraved_size_reads_the_right_way_round(self):
        p = params("drill_guide", sizes="7")
        q = jig_drill_layout(p)
        guide = placed(build("drill_guide", sizes="7")[0])[0]
        top, y, z = q["label_y"] + 4.6, q["label_y"] + 1.0, p["height"] - 0.3
        # A 7 has a bar on top and a stroke at the right only
        self.assertEqual(solid_at(guide, [(0, top, z), (1.1, y, z), (-1.1, y, z)]).tolist(), [False, False, True])

    def test_fence_and_spacing_limits(self):
        self.assertTrue(errors("drill_guide", fence=True, edge=3))
        self.assertTrue(errors("drill_guide", layout="row", bit=8, spacing=9))


class CornerTests(unittest.TestCase):
    def test_jaw_moves_back_without_hitting_the_clamp(self):
        for values in ({}, {"angle": 45, "arm": 120}, {"angle": 135, "arm": 90}, {"board_a": 25, "board_b": 10}):
            clamp, jaw = build("corner_clamp", **values)[:2]
            axis, travel = np.array(jaw["motion"]["axis"]), jaw["motion"]["range"][1]
            for amount in (0, travel / 2, travel):
                with self.subTest(values=values, amount=amount):
                    self.assertFalse(collide(placed(clamp)[0], placed(jaw, shifted(*axis * amount))[0]))

    def test_jaw_and_fences_hold_the_boards_on_both_faces(self):
        for values in ({}, {"angle": 60, "board_a": 12, "arm": 110}, {"angle": 120, "board_b": 22, "arm": 90}):
            p = params("corner_clamp", **values)
            q = jig_clamp_layout(p)
            clamp, jaw = (placed(i)[0] for i in build("corner_clamp", **values)[:2])
            z = p["base"] + 5
            u, n = np.array(q["u"]), np.array(q["n"])
            reach = q["jaw"] * 0.7
            a, b = np.array(q["corner"]) + (reach, 0), np.array(q["corner"]) + u * reach
            with self.subTest(values=values):
                # just inside the jaw / just inside the board, for both boards
                self.assertEqual(solid_at(jaw, [(*(a + (0, 0.1)), z), (*(a - (0, 0.1)), z)]).tolist(), [True, False])
                self.assertEqual(solid_at(jaw, [(*(b + n * 0.1), z), (*(b - n * 0.1), z)]).tolist(), [True, False])
                far = p["arm"] - 3
                self.assertEqual(solid_at(clamp, [(far, -0.1, z), (far, 0.1, z)]).tolist(), [True, False])
                self.assertEqual(solid_at(clamp, [(*(u * far - n * 0.1), z), (*(u * far + n * 0.1), z)]).tolist(), [True, False])
                self.assertAlmostEqual(float(n @ q["corner"]), p["board_b"], places=6)

    def test_bolt_passes_straight_into_the_jaw(self):
        p = params("corner_clamp")
        q = jig_clamp_layout(p)
        clamp, jaw = (placed(i)[0] for i in build("corner_clamp")[:2])
        z = p["base"] + p["height"] / 2
        d = np.array([math.cos(q["half"]), math.sin(q["half"])])
        line = [(*(np.array(q["corner"]) + d * t), z) for t in np.linspace(q["depth"] - 4.5, q["post"] + q["post_depth"] + 5, 40)]
        self.assertFalse(solid_at(clamp, line).any() or solid_at(jaw, line).any())
        self.assertGreaterEqual(q["bolt"], 4.5 + q["post"] - q["depth"] + q["post_depth"])

    def test_square_has_the_asked_angle(self):
        for angle in (45, 90, 110, 135):
            square = placed(build("clamping_square", angle=angle, arm=140)[0])[0]
            t = math.radians(angle)
            for along, normal in (((1, 0), (0, 1)), ((math.cos(t), math.sin(t)), (math.sin(t), -math.cos(t)))):
                points = [[k * along[0] + e * normal[0], k * along[1] + e * normal[1], 5] for k in (20, 80, 130) for e in (0.05, -0.05)]
                self.assertEqual(solid_at(square, points).tolist(), [True, False] * 3, angle)


class CenterTests(unittest.TestCase):
    def test_ruler_edge_passes_through_the_center_of_every_size(self):
        p = params("center_finder", diameter=60)
        body = (lambda i: (i["mesh"].vertices, i["mesh"].triangles))(build("center_finder", diameter=60)[0])
        for d in (12, 25, 40, 60):
            c = d / 2 * math.sqrt(2)
            self.assertEqual(solid_at(body, [(c, -0.05, 1), (c, 0.05, 1)]).tolist(), [True, False], d)
            touch = d / 2 / math.sqrt(2)  # where the stock rests on the two fences
            for side in (-1, 1):
                z = p["plate"] + 3
                self.assertEqual(solid_at(body, [(touch - 0.05, side * (touch + 0.05), z), (touch + 0.05, side * (touch - 0.05), z)]).tolist(), [True, False])

    def test_pencil_sits_halfway_between_the_pegs(self):
        p = params("center_line_marker", board=80, peg=10)
        item = build("center_line_marker", board=80, peg=10)[0]
        body = (item["mesh"].vertices, item["mesh"].triangles)
        z = p["bar"] + 4
        self.assertEqual(solid_at(body, [(-40.1, 0, z), (-39.9, 0, z), (39.9, 0, z), (40.1, 0, z)]).tolist(), [True, False, False, True])
        self.assertFalse(solid_at(body, [(0, 0, 1), (p["pencil"] / 2 - 0.05, 0, 3)]).any())


class SandingBlockTests(unittest.TestCase):
    def test_curve_leaves_room_for_the_paper(self):
        for shape, radius, width in (("rod", 25, 55), ("rod", 6, 55), ("rod", 400, 60), ("cove", 25, 55), ("cove", 5, 40), ("cove", 400, 60)):
            values = {"shape": shape, "radius": radius, "width": width, "paper": 0.5}
            p = params("sanding_block", **values)
            q = jig_sand_layout(p)
            item = build("sanding_block", **values)[0]
            body = (item["mesh"].vertices, item["mesh"].triangles)
            sign = 1 if shape == "rod" else -1
            center = -sign * math.sqrt(q["radius"] ** 2 - q["half"] ** 2)
            block = radius + sign * 0.5  # radius of the back of the paper
            for a in np.linspace(-0.9, 0.9, 7) * math.asin(q["half"] / q["radius"]):
                points = [(r * math.sin(a), center + sign * r * math.cos(a), 20) for r in (block + 0.06, block - 0.06)]
                with self.subTest(shape=shape, radius=radius, a=a):
                    self.assertEqual(solid_at(body, points).tolist(), [shape == "rod", shape != "rod"])

    def test_wedges_leave_the_paper_thickness_free(self):
        p = params("sanding_block", paper=0.8)
        q = jig_sand_layout(p)
        block, wedge = build("sanding_block", paper=0.8)[:2]
        self.assertEqual(wedge["count"], 2)
        for side in (1, -1):
            for amount, hits in ((0.85, False), (1.1, True)):
                for w in placed(wedge, shifted(side * amount, 0, 0))[:1] if side == 1 else placed(wedge, shifted(side * amount, 0, 0))[1:]:
                    self.assertEqual(collide(w, placed(block)[0]), hits)
        self.assertGreater(q["strip"], p["width"])

    def test_limits(self):
        self.assertTrue(errors("sanding_block", width=25))
        self.assertFalse(errors("sanding_block", width=25, hold="glue"))
        self.assertTrue(errors("sanding_block", body=10))
        self.assertTrue(errors("sanding_block", shape="cove", radius=3, paper=2))


if __name__ == "__main__":
    unittest.main()
