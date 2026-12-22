"""Project boxes: the board drops in, the lid closes, plugs reach every connector."""
from __future__ import annotations

import math
from pathlib import Path
import re
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from box_studio.parts_controller import fp_build_checked, fp_run_check  # noqa: E402
from box_studio.parts_core import fp_normalize, fp_plain, fp_pose, fp_transform  # noqa: E402
from box_studio.parts_electronics import (  # noqa: E402
    BOX_SCREWS, OPENINGS_CONTROL_SCRIPT, PB_BOARDS, PB_CONNECTORS, PROJECT_BOX, box_layout, box_openings)
from box_studio.parts_library import FP_TEXTS  # noqa: E402


def params(board, **raw):
    fills = PROJECT_BOX["fields"][0]["fills"].get(board, {})
    return fp_normalize(PROJECT_BOX, {"board": board, **fills, **raw})


def surface_points(mesh, count=2500, seed=1):
    rng = np.random.default_rng(seed)
    tri = np.asarray(mesh.vertices, float)[mesh.triangles]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    pick = tri[rng.choice(len(tri), count, p=area / area.sum())]
    return np.concatenate((np.asarray(mesh.vertices, float), np.einsum("ij,ijk->ik", rng.dirichlet((1, 1, 1), count), pick)))


def inside(points, mesh):
    """Points within a closed mesh: odd number of faces above, seen along a skewed axis."""
    points = np.asarray(points, float)
    out = np.zeros(len(points), bool)
    near = np.flatnonzero(np.all((points > mesh.bounds_mm["min"]) & (points < mesh.bounds_mm["max"]), axis=1))
    turn = fp_pose(rx=31.7, ry=17.3, rz=5.9)[:3, :3].T
    tri = (np.asarray(mesh.vertices, float) @ turn)[mesh.triangles]
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    keep = abs(det) > 1e-12
    a, b, c, det = a[keep], b[keep], c[keep], det[keep]
    for chunk in np.array_split(near, max(1, len(near) // 400)):
        p = points[chunk] @ turn
        dx, dy = p[:, :1] - a[:, 0], p[:, 1:2] - a[:, 1]
        u = (dx * (c[:, 1] - a[:, 1]) - dy * (c[:, 0] - a[:, 0])) / det
        v = (dy * (b[:, 0] - a[:, 0]) - dx * (b[:, 1] - a[:, 1])) / det
        z = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2])
        out[chunk] = np.sum((u > 0) & (v > 0) & (u + v < 1) & (z > p[:, 2:3]), axis=1) % 2 == 1
    return out


def hits(a, b, count=2500):
    """Surface points of either mesh that lie within the other."""
    p, q = surface_points(a, count), surface_points(b, count, 2)
    return np.concatenate((p[inside(p, b)], q[inside(q, a)]))


def moved(mesh, x=0.0, y=0.0, z=0.0):
    return fp_transform(mesh, fp_pose(move=(x, y, z)))


class ProjectBoxTests(unittest.TestCase):
    def built(self, p):
        self.assertEqual([fp_plain(e) for e in fp_run_check(PROJECT_BOX, p)["errors"]], [])
        items = {i["name"]: i for i in fp_build_checked(PROJECT_BOX, p)}
        lid = fp_transform(items["Lid"]["mesh"], items["Lid"]["assembled"])
        board = fp_transform(items["Circuit board"]["mesh"], items["Circuit board"]["assembled"])
        return box_layout(p), items["Case"]["mesh"], lid, board

    def test_board_drops_in_and_the_lid_closes(self):
        for name in PB_BOARDS:
            for raw in ({}, {"vents": "both", "extra_length": 15, "extra_width": 10, "pins": True}):
                if raw and name not in ("rpi5", "mega", "esp32_devkitc"):
                    continue
                with self.subTest(board=name, raw=raw):
                    p = params(name, **raw)
                    d, case, lid, board = self.built(p)
                    length, width, _ = d["size"]
                    for z in (0.02, 1, 4, 11):
                        found = hits(moved(board, z=z), case)
                        if d["clip"]:  # only the hooks of the clips are in the way, by the distance they bend
                            found = found[~((found[:, 1] < 0.51) | (found[:, 1] > width - 0.51))]
                        self.assertEqual(len(found), 0, (z, found[:3]))
                    self.assertEqual(len(hits(moved(board, z=0.02), lid)), 0)
                    for z in (0.02, 3, 9):
                        self.assertEqual(len(hits(moved(lid, z=z), case)), 0, z)

    def test_board_rests_on_its_supports_and_clips_hold_it(self):
        for name, b in PB_BOARDS.items():
            with self.subTest(board=name):
                d, case, _, board = self.built(params(name))
                self.assertGreater(len(hits(moved(board, z=-0.1), case)), 10)
                if b.get("clip"):
                    self.assertGreater(len(hits(moved(board, z=0.6), case)), 5)
                    for x, y in ((0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5)):
                        self.assertGreater(len(hits(moved(board, x, y, 0.02), case)), 5, (x, y))

    def test_every_connector_is_open_to_the_outside_with_the_lid_on(self):
        for name, b in PB_BOARDS.items():
            d, case, lid, _ = self.built(params(name))
            length, width, _ = d["size"]
            for side, at, kind in b["ports"]:
                at = width / 2 if b.get("clip") else at
                _, _, _, w, _, high, over = PB_CONNECTORS[kind]
                # A plug as large as the connector itself, from far outside up to its face.
                u, z, out = np.meshgrid(np.linspace(-w / 2, w / 2, 9), np.linspace(0.05, high, 7), np.linspace(over, 30, 60))
                u, z, out = u.ravel(), z.ravel() + d["top"], out.ravel()
                points = {"front": (at + u, -out, z), "right": (length + out, at + u, z), "left": (-out, at + u, z)}[side]
                points = np.column_stack(points)
                with self.subTest(board=name, connector=kind, at=at):
                    self.assertFalse(inside(points, case).any())
                    self.assertFalse(inside(points, lid).any())

    def test_lid_tongues_close_the_openings_above_the_connectors(self):
        d, case, lid, _ = self.built(params("uno"))
        for q in d["ports"]:
            self.assertTrue(q["open"])
            x = (d["out"][0] + d["in"][0]) / 2
            y, z = (q["a"] + q["b"]) / 2, (q["hi"] + d["rim"]) / 2
            self.assertFalse(inside([[x, y, z]], case)[0])
            self.assertTrue(inside([[x, y, z]], lid)[0])

    def test_screw_holes_line_up_and_have_material_around_them(self):
        for name in PB_BOARDS:
            for thread in ("plastic", "inserts"):
                p = params(name, thread=thread, standoff=12, board_screw="2")
                check = fp_run_check(PROJECT_BOX, p)
                if check["errors"]:
                    self.assertTrue(thread == "inserts" and PB_BOARDS[name].get("post"), (name, check))
                    continue
                d, case, lid, _ = self.built(p)
                spots = [(x, y, d["post_hole"], d["rim"] - d["post_depth"], d["rim"]) for x, y in d["posts"]]
                spots += [(x, y, d["hold_hole"], d["board_z"] - d["hold_depth"], d["board_z"]) for x, y in d["holes"]]
                for x, y, hole, low, high in spots:
                    for z in (low + 0.3, high - 0.3):
                        angles = np.linspace(0, 2 * math.pi, 16, endpoint=False)
                        for r, solid in ((hole / 2 - 0.15, False), (hole / 2 + 0.7, True)):
                            ring = np.column_stack((x + r * np.cos(angles), y + r * np.sin(angles), np.full(16, z)))
                            self.assertEqual(set(inside(ring, case)), {solid}, (name, thread, x, y, z))
                    self.assertTrue(inside([[x, y, low - 0.3]], case)[0], "holes must not break through")
                clear = BOX_SCREWS[p["lid_screw"]][0] / 2 - 0.15
                for x, y in d["posts"]:
                    self.assertFalse(inside([[x + clear, y, z] for z in np.linspace(d["rim"], d["rim"] + p["lid"], 9)[1:-1]], lid).any())

    def test_own_openings_are_placed_as_seen_from_outside(self):
        spots = {"front": (10, 14), "right": (12, 14), "back": (15, 14), "left": (18, 14)}
        for shape in ("round", "rect"):
            rows = [{"side": s, "shape": shape, "x": x, "z": z, "w": 7, "h": 5} for s, (x, z) in spots.items()]
            d, case, _, _ = self.built(params("custom", openings=rows))
            x0, x1, y0, y1 = d["out"]
            middles = [(x0 + 10, y0 + 1, 14), (x1 - 1, y0 + 12, 14), (x1 - 15, y1 - 1, 14), (x0 + 1, y1 - 18, 14)]
            self.assertFalse(inside(middles, case).any())
            beside = [(x0 + 15, y0 + 1, 14), (x1 - 1, y0 + 17, 14), (x1 - 20, y1 - 1, 14), (x0 + 1, y1 - 23, 14)]
            self.assertTrue(inside(beside, case).all())

    def test_openings_that_cannot_work_are_explained(self):
        def errors(board, **row):
            row = {"shape": "round", "side": "front", "x": 30, "z": 14, "w": 6, **row}
            return [fp_plain(e) for e in fp_run_check(PROJECT_BOX, params(board, openings=[row]))["errors"]]
        self.assertEqual(errors("custom"), [])
        for bad in ({"x": 1}, {"z": 2}, {"z": 200}, {"x": 400}):
            self.assertEqual(errors("custom", **bad), ["Opening 1 does not fit on its side of the box."])
        self.assertEqual(errors("rpi4", x=14.8, z=12), ["Opening 1 overlaps another opening."])
        self.assertEqual(errors("rpi4", side="left", x=31.6, z=6, w=3), ["Opening 1 overlaps another opening."])
        for junk in (None, "x", [1, None], [{"w": "a", "x": None, "z": float("nan")}], [{}] * 99):
            self.assertLessEqual(len(box_openings(junk)), 24)

    def test_choosing_a_board_sets_sizes_that_work(self):
        fills = PROJECT_BOX["fields"][0]["fills"]
        self.assertEqual(set(fills), set(PB_BOARDS))
        for name, values in fills.items():
            self.assertEqual(fp_run_check(PROJECT_BOX, fp_normalize(PROJECT_BOX, {"board": name, **values}))["errors"], [])

    def test_texts_of_the_openings_editor_are_translated(self):
        used = set(re.findall(r'\bT\("([^"]+)"\)|(?:"[wxzh]"|add\(|"\w+"), "([A-Z][^"]+)"|add\("([^"]+)"', OPENINGS_CONTROL_SCRIPT))
        texts = {t for row in used for t in row if t}
        self.assertGreater(len(texts), 10)
        self.assertEqual({t for t in texts if t not in FP_TEXTS}, set())


if __name__ == "__main__":
    unittest.main()
