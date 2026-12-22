"""Photo frame: parts fit, the stand locks, and the stated lean angles are real."""
from __future__ import annotations

import math
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from box_studio.parts_core import fp_normalize, fp_pose, fp_transform  # noqa: E402
from box_studio.parts_frames import PHOTO_FRAME, _on_hinge, _upright, frame_layout, frame_positions  # noqa: E402

CASES = [{}, {"size": "5x7", "landscape": True, "fit": 0.1}, {"lock": "bolt"},
         {"size": "8x10", "rail": 22, "step": "5", "stand_width": 40, "corner": 25},
         {"size": "instax", "glass": 0, "rail": 12, "front": 3, "stand_width": 16}]


def params(raw):
    return fp_normalize(PHOTO_FRAME, raw)


def surface_points(mesh, count, seed=1):
    """Vertices plus random points on the surface."""
    rng = np.random.default_rng(seed)
    tri = np.asarray(mesh.vertices, float)[mesh.triangles]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    pick = tri[rng.choice(len(tri), count, p=area / area.sum())]
    u = rng.dirichlet((1, 1, 1), count)
    return np.concatenate((np.asarray(mesh.vertices, float), np.einsum("ij,ijk->ik", u, pick)))


def inside(points, mesh):
    """Points within a closed mesh: odd number of faces above, seen along a skewed axis."""
    lo, hi = np.array(mesh.bounds_mm["min"]), np.array(mesh.bounds_mm["max"])
    out = np.zeros(len(points), bool)
    near = np.flatnonzero(np.all((points > lo) & (points < hi), axis=1))
    turn = fp_pose(rx=31.7, ry=17.3, rz=5.9)[:3, :3].T
    tri = (np.asarray(mesh.vertices, float) @ turn)[mesh.triangles]
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
    keep = abs(det) > 1e-12
    a, b, c, det = a[keep], b[keep], c[keep], det[keep]
    for chunk in np.array_split(near, max(1, len(near) // 500)):
        p = points[chunk] @ turn
        dx, dy = p[:, :1] - a[:, 0], p[:, 1:2] - a[:, 1]
        u = (dx * (c[:, 1] - a[:, 1]) - dy * (c[:, 0] - a[:, 0])) / det
        v = (dy * (b[:, 0] - a[:, 0]) - dx * (b[:, 1] - a[:, 1])) / det
        z = a[:, 2] + u * (b[:, 2] - a[:, 2]) + v * (c[:, 2] - a[:, 2])
        out[chunk] = np.sum((u > 0) & (v > 0) & (u + v < 1) & (z > p[:, 2:3]), axis=1) % 2 == 1
    return out


def overlap(a, b, count=3000):
    return int(inside(surface_points(a, count), b).sum() + inside(surface_points(b, count, 2), a).sum())


class PhotoFrameTests(unittest.TestCase):
    def built(self, raw):
        p = params(raw)
        self.assertEqual(PHOTO_FRAME["check"](p)["errors"], [])
        return frame_layout(p), p, {i["name"]: i for i in PHOTO_FRAME["build"](p)}

    def placed(self, d, p, items, angle):
        """All parts in frame print coordinates with the leg at an angle."""
        out = {"Frame": items["Frame"]["mesh"], "Photo": fp_transform(items["Photo"]["mesh"], fp_pose(move=(0, 0, 0.05))),
               "Back panel": fp_transform(items["Back panel"]["mesh"], fp_pose(move=(0, 0, d["ledge"] + 0.01))),
               "Stand": fp_transform(items["Stand"]["mesh"], _on_hinge(d, angle, -p["stand_width"] / 2))}
        if "Hinge pin" in items:
            pin = fp_transform(items["Hinge pin"]["mesh"], _on_hinge(d, 0, -d["hinge_width"] / 2 - 5.01))
            out["Hinge pin"] = pin
        return out

    def test_parts_do_not_overlap_in_any_position_or_when_folded(self):
        for raw in CASES:
            d, p, items = self.built(raw)
            angles = [a for a, _ in frame_positions(d)]
            for angle in {0, angles[0], angles[len(angles) // 2], angles[-1]}:
                parts = self.placed(d, p, items, angle)
                names = list(parts)
                for i, a in enumerate(names):
                    for b in names[i + 1:]:
                        with self.subTest(raw=raw, angle=angle, pair=(a, b)):
                            self.assertEqual(overlap(parts[a], parts[b]), 0)

    def test_pin_only_enters_at_the_steps_and_then_blocks_the_leg(self):
        for raw in ({}, {"size": "8x10", "step": "5"}):
            d, p, items = self.built(raw)
            step = 360 / d["teeth"]
            for off in (step / 2, step / 4, -step / 4):
                parts = self.placed(d, p, items, 4 * step + off)
                self.assertGreater(overlap(parts["Stand"], parts["Hinge pin"]), 20)

    def test_panel_slides_in_from_the_side_and_is_held_everywhere_else(self):
        d, p, items = self.built({})
        frame, panel = items["Frame"]["mesh"], items["Back panel"]["mesh"]
        # Lifted by half the play, the panel passes the frame at every point of its way.
        for x in (0.0, 20.0, 60.0, 110.0):
            hit = inside(surface_points(panel, 4000) + (x, 0, d["ledge"] + 0.05), frame)
            pts = (surface_points(panel, 4000) + (x, 0, d["ledge"] + 0.05))[hit]
            bump_x = (d["pocket"][0] + d["outer"][0]) / 4
            self.assertTrue(np.all((abs(pts[:, 0] - bump_x) < 3) & (abs(pts[:, 1]) < 13)), (x, pts))
        for move in ((-0.6, 0, 0.05), (0, 0.6, 0.05), (0, -0.6, 0.05), (0, 0, 0.6)):
            moved = fp_transform(panel, fp_pose(move=(move[0], move[1], d["ledge"] + move[2])))
            self.assertGreater(overlap(moved, frame), 10, move)

    def test_photo_drops_in_from_the_back(self):
        d, p, items = self.built({})
        photo = items["Photo"]["mesh"]
        for z in (0.05, 2, 5, 12):
            self.assertEqual(overlap(fp_transform(photo, fp_pose(move=(0, 0, z))), items["Frame"]["mesh"]), 0)

    def test_stated_lean_puts_frame_and_foot_on_the_table(self):
        for raw in CASES:
            d, p, items = self.built(raw)
            for angle, lean in frame_positions(d):
                up = _upright(d, lean)
                parts = self.placed(d, p, items, angle)
                low = {k: fp_transform(m, up).bounds_mm["min"][2] for k, m in parts.items()}
                self.assertAlmostEqual(low["Frame"], 0, delta=0.02)
                self.assertAlmostEqual(low["Stand"], 0, delta=0.03)
                self.assertGreater(min(low.values()), -0.03)
                # The weight stays between the frame's bottom edge and the foot.
                solid = [(parts[k].volume_cm3, k) for k in parts]
                middle = sum(v * np.mean(surface_points(fp_transform(parts[k], up), 4000)[-4000:], axis=0)[1]
                             for v, k in solid) / sum(v for v, _ in solid)
                foot = fp_transform(parts["Stand"], up).bounds_mm["max"][1]
                self.assertLess(middle, foot - 5)
                self.assertGreater(middle, -d["depth"])

    def test_preview_slider_shows_the_real_positions(self):
        for raw in CASES:
            d, p, items = self.built(raw)
            stand, positions = items["Stand"], frame_positions(d)
            self.assertEqual(len(stand["motion"]["steps"]), len(positions))
            for (angle, lean), turn in zip(positions, stand["motion"]["steps"]):
                np.testing.assert_allclose(np.array(turn) @ stand["assembled"],
                                           _upright(d, lean) @ _on_hinge(d, angle, -p["stand_width"] / 2), atol=1e-9)

    def test_leans_are_useful_and_fine_steps_are_finer(self):
        coarse = [t for _, t in frame_positions(frame_layout(params({})))]
        fine = [t for _, t in frame_positions(frame_layout(params({"step": "5"})))]
        self.assertGreaterEqual(len(coarse), 4)
        self.assertGreater(len(fine), len(coarse))
        self.assertTrue(coarse[0] < 10 and coarse[-1] > 30)


if __name__ == "__main__":
    unittest.main()
