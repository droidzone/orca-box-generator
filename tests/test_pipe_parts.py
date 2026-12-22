"""Clips, clamps and joints of parts_pipes.py hold their pipe, close, and stay out of each other's way."""

import itertools
import unittest

import numpy as np

from test_hardware_parts import collide, inside, turned
from box_studio.parts_controller import fp_build_checked, fp_run_check
from box_studio.parts_core import fp_normalize
from box_studio.parts_library import FP_BY_ID
from box_studio.parts_pipes import PIPE_BOLTS, PIPE_PARTS, _swivel_layouts


def build(part, **params):
    d = FP_BY_ID[part]
    p = fp_normalize(d, params)
    assert fp_run_check(d, p)["errors"] == [], fp_run_check(d, p)
    return fp_build_checked(d, p)


def all_placed(items, turn=None):
    """[(name, reference, (vertices, triangles))] of every copy in the assembled preview."""
    out = []
    for item in items:
        poses = np.asarray(np.eye(4) if item["assembled"] is None else item["assembled"], float).reshape(-1, 4, 4)
        for m in poses:
            if turn is not None and item["motion"]:
                m = turned(item["motion"], turn) @ m
            out.append((item["name"], item["reference"], (item["mesh"].vertices @ m[:3, :3].T + m[:3, 3], item["mesh"].triangles)))
    return out


class PipePartTests(unittest.TestCase):
    def assert_free(self, placed):
        for (a, _, x), (b, _, y) in itertools.combinations(placed, 2):
            self.assertFalse(collide(x, y), (a, b))

    def test_pipes_and_halves_do_not_run_into_anything(self):
        for d in PIPE_PARTS:
            for preset in [{"params": {}}, *(d.get("presets") or [])]:
                params = dict(preset["params"])
                if d["id"] == "pipe_strap":
                    params["squeeze"] = 0  # the strap grips by being a little lower than the pipe
                with self.subTest(part=d["id"], preset=preset.get("name")):
                    self.assert_free(all_placed(build(d["id"], **params)))

    def test_swivel_joint_turns_freely_with_two_sizes(self):
        items = build("pipe_swivel", pipe="cu22", pipe_b="cam15")
        for angle in (0, 35, 90, 180):
            with self.subTest(angle=angle):
                self.assert_free(all_placed(items, angle))

    def test_pivot_bolt_ends_flush_with_its_nut(self):
        d = FP_BY_ID["pipe_swivel"]
        for pivot, wall, b in itertools.product(("M5", "M6", "M8"), (3, 4.4, 7), ("cam15", "cu28")):
            p = fp_normalize(d, {"pivot": pivot, "wall": wall, "pipe_b": b})
            length, layouts = _swivel_layouts(p)
            material = sum(x["yc"] - x["r"] - x["pocket"][2] for x in layouts)
            self.assertAlmostEqual(material + PIPE_BOLTS[pivot][2], length, places=6)

    def test_mouth_of_a_clip_is_narrower_than_the_pipe(self):
        for mouth in (65, 80, 95):
            item = build("pipe_clip", pipe="custom", diameter=20, gap=0, mouth=mouth, mount="none")[0]
            v = item["mesh"].vertices
            top = v[v[:, 1] > v[:, 1].max() - 3]
            free = top[top[:, 0] > 0][:, 0].min() - top[top[:, 0] < 0][:, 0].max()
            self.assertAlmostEqual(free, 20 * mouth / 100, delta=0.1)

    def test_bolts_and_nuts_have_a_straight_way_through(self):
        for mount in ("surface", "plain", "thread"):
            items = build("pipe_clamp", mount=mount)[:2]
            fact = dict(fp_run_check(FP_BY_ID["pipe_clamp"], fp_normalize(FP_BY_ID["pipe_clamp"], {"mount": mount}))["facts"])
            self.assertRegex(str(fact["Bolts and nuts"]), r"^2 × M4 × \d+ mm$")
            cap, base = ((i["mesh"].vertices, i["mesh"].triangles) for i in items)
            # The bolt axis is where the cap is open from its underside to its top.
            ys = np.linspace(cap[0][:, 1].min(), cap[0][:, 1].max(), 7)[1:-1]
            xs = np.arange(12.5, cap[0][:, 0].max() - 1, 0.25)
            z = cap[0][:, 2].max() / 2
            open_at = [x for x in xs if not inside(np.array([[x + 0.013, y, z + 0.017] for y in ys]), cap).any()]
            self.assertTrue(open_at, mount)
            x = float(np.median(open_at))
            line = np.array([[x + 0.013, y, z + 0.017] for y in np.linspace(0.1, base[0][:, 1].max() - 0.1, 25)])
            self.assertFalse(inside(line, base).any(), mount)

    def test_connector_ends_leave_the_stated_length(self):
        d = FP_BY_ID["tube_connector"]
        for shape in [o[0] for o in d["fields"][0]["options"]]:
            for profile in ("round", "square"):
                with self.subTest(shape=shape, profile=profile):
                    items = build("tube_connector", shape=shape, profile=profile)
                    self.assert_free(all_placed(items))
                    self.assertEqual(sum(i["reference"] for i in items), len({"straight": "ab", "elbow": "ab", "tee": "abc",
                                     "corner": "abc", "tee4": "abcd", "cross": "abcd", "cross5": "abcde"}[shape]))

    def test_impossible_sizes_are_explained(self):
        cases = [("pipe_clip", {"pipe": "custom", "diameter": 5, "screw": "5"}), ("pipe_clamp", {"length": 8, "bolt": "M8"}),
                 ("tube_connector", {"depth": 10}), ("pipe_strap", {"pipe": "custom", "diameter": 5, "gap": 3, "squeeze": 2})]
        for part, params in cases:
            d = FP_BY_ID[part]
            self.assertTrue(fp_run_check(d, fp_normalize(d, params))["errors"], part)


if __name__ == "__main__":
    unittest.main()
