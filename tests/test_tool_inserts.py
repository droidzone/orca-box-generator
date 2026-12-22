"""Tool holders, custom-fit inserts and the spaces they are sized to."""

from __future__ import annotations

import base64
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from box_studio.mesh_generator import topology_report  # noqa: E402
from box_studio.parts_core import fp_normalize, fp_plain  # noqa: E402
from box_studio.parts_customfit import (  # noqa: E402
    build_custom_fit,
    check_fit_params,
    fit_clean_outline,
    fit_layout,
    fit_long_axis,
    fit_read_drawings,
)
from box_studio.parts_fit import FIT_INSERT_GAP, fit_insert_targets  # noqa: E402
from box_studio.parts_library import FP_PARTS  # noqa: E402
from box_studio.parts_pocket import PocketError, pocket_circle, pocket_field_outlines, pocket_distance  # noqa: E402
from box_studio.parts_tools import (  # noqa: E402
    TOOL_ITEMS,
    build_tool_holder,
    check_tool_params,
    tool_sizes,
    tool_layout,
)
from box_studio.schema import DEFAULT_PARAMS, normalize_params  # noqa: E402
from box_studio.typography_geometry import signed_area  # noqa: E402

WRENCH = [(0, 8), (20, 14), (30, 6), (120, 5), (128, 12), (142, 12), (136, 3), (136, -3), (142, -12), (128, -12),
          (120, -5), (30, -6), (20, -14), (0, -8)]
HOOK = [(0, 0), (60, 0), (60, 10), (10, 10), (10, 30), (40, 30), (40, 40), (0, 40)]


class MeshChecks(unittest.TestCase):
    def assert_printable(self, mesh):
        report = topology_report(mesh)
        self.assertTrue(report["closed"] and report["oriented"])
        self.assertAlmostEqual(mesh.bounds_mm["min"][2], 0.0, places=5)
        self.assertGreater(mesh.volume_cm3, 0)


class ToolHolderTests(MeshChecks):
    def test_every_item_builds_a_closed_mesh(self):
        for item in TOOL_ITEMS:
            with self.subTest(item=item):
                self.assertEqual(check_tool_params({"item": item})["errors"], [])
                self.assert_printable(build_tool_holder({"item": item})[0]["mesh"])

    def test_volume_is_block_minus_holes(self):
        params = {"item": "custom_rect", "item_width": 20, "item_thickness": 5, "clearance": 0.25, "count": 6,
                  "depth": 15, "chamfer": 0, "corner_radius": 0, "width": 80, "length": 60, "height": 20}
        mesh = build_tool_holder(params)[0]["mesh"]
        foot = 80 * 60 * 20 - (0.4 * (80 * 60 + 79.2 * 59.2 + math.sqrt(80 * 60 * 79.2 * 59.2)) / 3 + 80 * 60 * 19.6)
        expected = 80 * 60 * 20 - foot - 6 * 20.5 * 5.5 * 15
        self.assertAlmostEqual(mesh.volume_cm3 * 1000, expected, delta=1.0)

    def test_sizes_text(self):
        self.assertEqual(tool_sizes("5, 6.5 mm; 1/4", "drill")[0], [("5", 5.0), ("6.5", 6.5), ("1/4", 6.35)])
        self.assertEqual(tool_sizes("10, 13=19.2", "socket_1_4")[0], [("10", 14.5), ("13", 19.2)])
        self.assertEqual(tool_sizes("ten, 99, 1/4", "socket_1_4"), ([], ["ten", "99", "1/4"]))
        self.assertTrue(check_tool_params({"item": "drill", "sizes": "abc"})["errors"])

    def test_fill_uses_the_whole_outline_and_no_more(self):
        lay = tool_layout({"item": "battery_aa", "fill": True, "width": 100, "length": 70, "count": 1})
        self.assertEqual((lay.width, lay.length), (100, 70))
        # 15 mm holes with 2.4 mm walls inside 3 mm margins: 5 x 3.
        self.assertEqual(len(lay.holes), 15)
        for h in lay.holes:
            self.assertLessEqual(abs(h.x) + h.size[0] / 2, 47 + 1e-6)
            self.assertLessEqual(abs(h.y) + h.size[1] / 2, 32 + 1e-6)

    def test_holes_keep_their_walls(self):
        for item in ("socket_3_8", "drill", "nozzle_m6", "card_sd"):
            holes = tool_layout({"item": item}).holes
            for i, a in enumerate(holes):
                for b in holes[i + 1:]:
                    gap_x = abs(a.x - b.x) - (a.size[0] + b.size[0]) / 2
                    gap_y = abs(a.y - b.y) - (a.size[1] + b.size[1]) / 2
                    self.assertGreaterEqual(max(gap_x, gap_y), 2.4 - 1e-6, item)

    def test_impossible_requests_are_refused(self):
        for params in ({"width": 20, "length": 20}, {"depth": 30, "height": 20}, {"spacing": 0.8, "chamfer": 0},
                       {"bottom": 0.3}, {"spacing": 1.4, "chamfer": 1}, {"fill": True},
                       {"width": 70, "length": 70, "corner_radius": 35, "count": 49}):
            with self.subTest(params=params):
                self.assertTrue(check_tool_params(params)["errors"])
                with self.assertRaises(PocketError):
                    build_tool_holder(params)

    def test_bad_input_falls_back(self):
        lay = tool_layout({"item": "nope", "count": "x", "clearance": float("nan"), "spacing": None})
        self.assertEqual(len(lay.holes), 12)
        self.assertEqual(tool_layout(None).errors, [])


class CustomFitTests(MeshChecks):
    def test_offset_outline_is_accurate(self):
        loop = pocket_circle(0, 0, 20)
        grown = pocket_field_outlines(lambda q: pocket_distance(q, loop), [-20, -20], [20, 20], 0.25, [0.5])[0]
        radii = np.hypot(*grown.T)
        self.assertAlmostEqual(radii.min(), 20.5, delta=0.04)
        self.assertAlmostEqual(radii.max(), 20.5, delta=0.04)

    def test_pocket_clears_the_tool_and_mesh_is_closed(self):
        for extra in ({}, {"smoothing": 0}, {"chamfer": 0}, {"notches": "one"}, {"notches": "none"},
                      {"clearance": 0}, {"clearance": 2, "notch_width": 40}):
            with self.subTest(extra=extra):
                params = {"tools": [{"points": WRENCH}, {"points": HOOK, "rotation": 30, "mirror": True, "depth": 20}], **extra}
                self.assertEqual(check_fit_params(params)["errors"], [])
                self.assert_printable(build_custom_fit(params)[0]["mesh"])
                for tool in fit_layout(params).tools:
                    clear = -pocket_distance(tool.outline, tool.pocket).max()
                    self.assertGreaterEqual(clear, params.get("clearance", 0.5) - (0.07 if params.get("clearance", 1) else 0.2))

    def test_finger_notch_reaches_past_the_tool(self):
        plain = fit_layout({"tools": [{"points": WRENCH}], "notches": "none"}).tools[0]
        both = fit_layout({"tools": [{"points": WRENCH}]}).tools[0]
        middle = np.array([[plain.outline[:, 0].min() + 71, y] for y in (-16.0, 16.0)])
        self.assertTrue((pocket_distance(middle, plain.pocket) > 0).all())
        self.assertTrue((pocket_distance(middle, both.pocket) < 0).all())

    def test_problems_are_reported(self):
        self.assertTrue(check_fit_params({})["errors"])
        self.assertTrue(check_fit_params({"tools": [{"points": [[0, 0], [1, 1]]}]})["errors"])
        self.assertTrue(check_fit_params({"tools": [{"points": WRENCH}], "width": 100, "length": 60})["errors"])
        self.assertTrue(check_fit_params({"tools": [{"points": WRENCH}], "height": 10})["errors"])
        overlap = {"arrange": "manual", "tools": [{"points": WRENCH}, {"points": HOOK}]}
        self.assertTrue(any("close together" in fp_plain(e) for e in check_fit_params(overlap)["errors"]))

    def test_outline_cleanup(self):
        self.assertIsNone(fit_clean_outline("x"))
        self.assertIsNone(fit_clean_outline([[0, 0], [float("nan"), 1], [2, 2]]))
        self.assertGreater(signed_area(fit_clean_outline(HOOK[::-1])), 0)
        self.assertEqual(fit_long_axis(fit_clean_outline(WRENCH)), 0.0)
        self.assertEqual(fit_long_axis(fit_clean_outline([(y, x) for x, y in WRENCH])), 90.0)


class InsertTargetTests(unittest.TestCase):
    def test_box_floor_leaves_a_gap(self):
        p = normalize_params(DEFAULT_PARAMS)
        target = fit_insert_targets(p)[0]
        inner = p["width_x"] - 2 * p["wall_thickness"]
        self.assertEqual(target["kind"], "box")
        self.assertAlmostEqual(target["values"]["width"], inner - 2 * FIT_INSERT_GAP, delta=0.11)

    def test_drawers_are_offered(self):
        p = normalize_params({**DEFAULT_PARAMS, "style": "open_bin", "width_x": 160, "depth_y": 140, "height_z": 90,
                              "drawer_system": {"enabled": True, "layout": [{"height": 1, "columns": [1, 2]}]}})
        targets = fit_insert_targets(p)
        self.assertEqual([t["kind"] for t in targets], ["drawer", "drawer"])
        self.assertLess(targets[0]["values"]["width"], targets[1]["values"]["width"])


class DesignerActionTests(unittest.TestCase):
    def test_fit_buttons_walk_through_the_spaces(self):
        box = normalize_params({**DEFAULT_PARAMS, "style": "open_bin", "width_x": 160, "depth_y": 140, "height_z": 90,
                                "drawer_system": {"enabled": True, "layout": [{"height": 1, "columns": [1, 2]}]}})
        part = next(p for p in FP_PARTS if p["id"] == "tool_holder")
        run = next(a["run"] for a in part["actions"] if a["id"] == "fit_drawer")
        params = fp_normalize(part, {})
        first = run(params, box)
        second = run({**params, **first}, box)
        self.assertLess(first["width"], second["width"])
        self.assertEqual(run({**params, **second}, box), first)
        with self.assertRaisesRegex(ValueError, "no space of that kind"):
            run(params, normalize_params(DEFAULT_PARAMS))

    def test_height_that_does_not_fit_is_reported(self):
        warnings = check_tool_params({"item": "battery_aa", "space_height": 20})["warnings"]
        self.assertTrue(any("mm is free" in fp_plain(w) for w in warnings))

    def test_drawing_becomes_an_outline(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="80mm" height="20mm" viewBox="0 0 80 20">' \
              b'<path d="M0 0H80V20H0Z"/></svg>'
        tools = fit_read_drawings({"tools": [{"name": "key.svg", "file": base64.b64encode(svg).decode()}]})["tools"]
        self.assertEqual([t["name"] for t in tools], ["key"])
        np.testing.assert_allclose(np.ptp(np.array(tools[0]["points"]), axis=0), [80, 20], atol=0.05)
        self.assertEqual(check_fit_params({"tools": tools})["errors"], [])


if __name__ == "__main__":
    unittest.main()
