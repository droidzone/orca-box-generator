"""Pen & stationery holders inside suspended trays and on the box floor."""
from __future__ import annotations

import ast
import math
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from box_studio import plugin_main as bridge
from box_studio.internal_trays import holder_layouts, tray_layouts, tray_part_names
from box_studio.locale_catalog import TRANSLATIONS
from box_studio.mesh_generator import collect_target_meshes, generate_box_mesh, np, topology_report
from box_studio.schema import normalize_params, validate_params
from box_studio.stationery import HOLDER_PRESETS, normalize_holder

PACKAGE = ROOT / "src" / "box_studio"


def design(trays=None, floor=None, style="lip_snap", **extra):
    raw = {"style": style, "width_x": 200, "depth_y": 120, "height_z": 80, **extra}
    raw["internal_organization"] = {
        "enabled": True,
        "trays": trays if trays is not None else [{}],
        "floor_holders": floor or [],
    }
    return normalize_params(raw)


def groups(p):
    return [g for _, gs in holder_layouts(p) for g in gs]


class HolderModelTests(unittest.TestCase):
    def test_normalization_and_presets(self):
        g = normalize_holder({"type": "bogus", "count": 999, "rotation": 100, "diameters": [8, "x", 12],
                              "preset": "marker", "retention": -1})
        self.assertEqual(g["type"], "channel")
        self.assertEqual(g["count"], 48)
        self.assertEqual(g["rotation"], 90)
        self.assertEqual(g["diameters"], [8.0, 7.5, 12.0])
        self.assertEqual(g["preset"], "marker")
        self.assertEqual(g["retention"], 0.0)
        self.assertEqual(normalize_holder({})["preset"], "pencil")
        self.assertEqual(set(HOLDER_PRESETS), {"pencil", "ballpoint", "gel", "highlighter", "marker", "paintbrush"})
        self.assertLess(HOLDER_PRESETS["pencil"]["diameter"], HOLDER_PRESETS["marker"]["diameter"])
        empty = design(trays=[{}])
        self.assertEqual(groups(empty), [])
        self.assertEqual(tray_part_names(empty), [("tray_1", "Tray_01")])

    def test_row_of_mixed_diameters_keeps_the_wall_between_holes(self):
        p = design(trays=[{"holders": [{"type": "round", "diameters": [7.5, 10, 12, 16], "spacing": 2, "wall": 2,
                                        "retention": 0.3, "depth": 15}]}])
        self.assertEqual(validate_params(p), [])
        g = groups(p)[0]
        holes = [it["hole"] for it in g["items"]]
        self.assertEqual(holes, [8.1, 10.6, 12.6, 16.6])
        xs = [it["x"] for it in g["items"]]
        for a, b, ha, hb in zip(xs, xs[1:], holes, holes[1:]):
            self.assertAlmostEqual(b - a - (ha + hb) / 2, 2.0)
        self.assertAlmostEqual(g["x1"] - g["x0"], sum(holes) + 3 * 2 + 2 * 2)
        self.assertAlmostEqual(g["y1"] - g["y0"], 16.6 + 4)
        self.assertAlmostEqual((g["x0"] + g["x1"]) / 2, 0)
        lay = tray_layouts(p)[0]
        self.assertAlmostEqual(g["floor"], lay["z_floor"])
        self.assertAlmostEqual(g["top"], lay["z_floor"] + 1.2 + 15)

    def test_rotation_grid_and_channel_layouts(self):
        p = design(trays=[{"holders": [
            {"type": "round", "count": 6, "layout": "grid", "rows": 2, "rotation": 90, "x": -40},
            {"type": "channel", "count": 3, "diameter": 10, "x": 40},
            {"type": "clip", "count": 2, "diameter": 10, "length": 60, "y": 0, "x": 0, "rotation": 90, "insert": True},
        ]}])
        grid, channel, clip = groups(p)
        self.assertEqual(len({round(it["x"], 3) for it in grid["items"]}), 2)  # rows run along X after 90°
        self.assertEqual(len({round(it["y"], 3) for it in grid["items"]}), 3)
        lay = tray_layouts(p)[0]
        self.assertAlmostEqual(channel["length"], 2 * lay["iy"] - 2)
        self.assertAlmostEqual(channel["top"] - channel["floor"], 1.2 + 10.6 / 2)
        self.assertAlmostEqual(clip["x1"] - clip["x0"], 60)  # lying along X after the turn
        self.assertAlmostEqual(clip["top"] - clip["floor"], 1.2 + 5.3 * 1.6 - 0.3)


class HolderValidationTests(unittest.TestCase):
    def test_mechanical_checks(self):
        cases = {
            "Holder group 1 does not fit in its space; move it or make it smaller.": {"type": "round", "count": 20, "diameter": 12},
            "Holder group 1: leave at least 1.2 mm of wall around and between the holes.": {"type": "round", "spacing": 0.8},
            "Holder group 1: the clip arms must be at least 1.2 mm thick.": {"type": "clip", "wall": 1.0},
            "Holder group 1: the bottom must be at least 0.8 mm thick.": {"type": "round", "bottom": 0.5},
            "Holder group 1: diameters must be 2–40 mm.": {"type": "round", "count": 1, "diameter": 45, "wall": 3},
            "Holder group 1: retention clearance must be 0.1–1.5 mm.": {"type": "round", "retention": 2},
            "Holder group 1: the entry chamfer and taper must leave a wall between holes.": {"type": "round", "chamfer": 1.5},
            "Holder group 1 is too tall for the space above it; reduce its height.": {"type": "round", "depth": 30},
            "Holder group 1: the holes are deeper than the holder; reduce the hole depth.": {"type": "round", "height": 8},
            "Holder group 1: the items stick out above the lid; use shorter items or a channel holder.": {"type": "round", "item_length": 175},
            "Holder group 1: the items are longer than the channel.": {"type": "channel", "length": 80, "item_length": 175},
        }
        for message, holder in cases.items():
            with self.subTest(message=message):
                self.assertIn(message, validate_params(design(trays=[{"holders": [holder]}])))

    def test_dividers_overlaps_and_floor_obstacles(self):
        p = design(trays=[{"dividers": [{"axis": "x", "position": 0}],
                           "holders": [{"type": "round", "count": 3}, {"type": "round", "count": 2, "x": 5}]}])
        errors = validate_params(p)
        self.assertIn("Holder group 1 crosses divider 1 of tray 1; move the group or the divider.", errors)
        self.assertIn("Holder group 1 overlaps holder group 2.", errors)
        floor = design(trays=[], floor=[{"type": "round", "count": 2}], standoffs=[{"x": 0, "y": 0, "height": 5}])
        self.assertIn("Holder group 1 reaches a standoff; move it.", validate_params(floor))
        boxdiv = design(trays=[], floor=[{"type": "round", "count": 2}], dividers_x=[0])
        self.assertIn("Holder group 1 crosses a box divider; move it.", validate_params(boxdiv))
        # Groups are numbered across trays, then the floor.
        both = design(height_z=90, trays=[{"holders": [{"type": "round", "count": 2}]}],
                      floor=[{"type": "round", "count": 2, "depth": 200}])
        self.assertIn("Holder group 2 is too tall for the space above it; reduce its height.", validate_params(both))

    def test_inserts_keep_the_fit_clearance_to_the_walls(self):
        lay = tray_layouts(design())[0]
        # 10 mm item + 2 x 0.3 retention + 2 x 2 mm wall = 14.6 mm, flush with the right tray wall.
        holder = {"type": "round", "count": 1, "diameter": 10, "retention": 0.3, "wall": 2, "x": lay["ix"] - 7.3}
        self.assertEqual(validate_params(design(trays=[{"holders": [holder]}])), [])
        self.assertIn("Holder group 1 does not fit in its space; move it or make it smaller.",
                      validate_params(design(trays=[{"holders": [{**holder, "insert": True}]}])))


class HolderGeometryTests(unittest.TestCase):
    def test_integrated_sockets_are_drilled_into_one_closed_tray(self):
        p = design(trays=[{"holders": [{"type": "round", "diameters": [7.5, 12], "depth": 12, "chamfer": 0, "taper": 0,
                                        "y": -20}]}])
        mesh = generate_box_mesh(p, "tray_1")
        report = topology_report(mesh)
        self.assertTrue(report["closed"] and report["oriented"])
        self.assertEqual(report["components"], 1)
        g = groups(p)[0]
        v = mesh.vertices.astype(float)
        for it in g["items"]:
            mid = (g["hole_bottom"] + g["top"]) / 2
            near = (np.abs(v[:, 2] - mid) < 4) & (np.hypot(v[:, 0] - it["x"], v[:, 1] - it["y"]) < it["hole"] / 2 + 0.3)
            radius = np.hypot(v[near, 0] - it["x"], v[near, 1] - it["y"])
            self.assertGreater(len(radius), 8)
            self.assertAlmostEqual(float(radius.max()), it["hole"] / 2, delta=0.05)
            floor = ((np.hypot(v[:, 0] - it["x"], v[:, 1] - it["y"]) < it["hole"] / 2 - 1)
                     & (v[:, 2] < g["top"] - 1) & (v[:, 2] > g["floor"] + 0.1))
            self.assertAlmostEqual(float(v[floor, 2].min()), g["hole_bottom"], places=3)

    def test_inserts_are_closed_named_parts_with_exact_volume(self):
        holder = {"type": "round", "count": 3, "diameter": 10, "depth": 10, "chamfer": 0, "taper": 0,
                  "corner_radius": 0, "insert": True}
        p = design(trays=[{"holders": [holder, {"type": "slot", "count": 3, "diameter": 3, "width": 20, "insert": True,
                                                "x": 50, "chamfer": 0.5},
                                       {"type": "clip", "count": 2, "diameter": 10, "length": 50, "insert": True,
                                        "x": -50, "rotation": 90}]}],
                   floor=[{"type": "round", "count": 2, "bottom_shape": "round", "depth": 10},
                          {"type": "round", "count": 2, "bottom_shape": "cone", "depth": 10, "y": 30}])
        self.assertEqual(validate_params(p), [])
        names = [n for _, n in tray_part_names(p)]
        self.assertEqual(names, ["Tray_01", "Tray_01_Insert_01", "Tray_01_Insert_02", "Tray_01_Insert_03",
                                 "Box_Insert_01", "Box_Insert_02"])
        for part, name in tray_part_names(p)[1:]:
            with self.subTest(part=name):
                report = topology_report(generate_box_mesh(p, part))
                self.assertTrue(report["closed"] and report["oriented"])
                self.assertEqual(report["components"], 1)
        mesh = generate_box_mesh(p, "tray_1_insert_1")
        g = groups(p)[0]
        block = (g["x1"] - g["x0"]) * (g["y1"] - g["y0"]) * g["height"]
        holes = sum(math.pi * (it["hole"] / 2) ** 2 * (g["top"] - g["hole_bottom"]) for it in g["items"])
        self.assertAlmostEqual(mesh.volume_cm3, (block - holes) / 1000, delta=(block - holes) / 1000 * 0.01)

    def test_channels_hold_items_below_the_top(self):
        p = design(trays=[{"holders": [{"type": "channel", "count": 2, "diameter": 10, "insert": True, "length": 60}]}])
        mesh = generate_box_mesh(p, "tray_1_insert_1")
        self.assertTrue(topology_report(mesh)["closed"])
        g = groups(p)[0]
        v = mesh.vertices.astype(float)
        it = g["items"][0]
        inside = (np.abs(v[:, 0] - it["x"]) < 0.2) & (np.abs(v[:, 1]) < 20) & (v[:, 2] > g["floor"] + 0.1)
        self.assertAlmostEqual(float(v[inside, 2].min()), g["top"] - it["hole"] / 2, delta=0.05)


class DoubleDeckerAcceptanceTests(unittest.TestCase):
    def test_double_decker_pencil_box_with_mixed_pen_row_exports_every_part(self):
        row = {"type": "channel", "diameters": [7.5, 10, 11, 16, 19], "spacing": 2.5, "item_length": 150,
               "x": -10, "preset": "custom"}
        p = design(width_x=220, depth_y=180, height_z=95, lang="en",
                   trays=[{"depth": 26, "holders": [row, {"type": "slot", "count": 3, "diameter": 4, "width": 30,
                                                          "x": 75, "insert": True}]},
                          {"depth": 30, "dividers": [{"axis": "x", "position": 0}]}])
        self.assertEqual(validate_params(p), [])
        upper, lower = tray_layouts(p)
        self.assertGreater(upper["z_bottom"], lower["rim"])
        g = groups(p)[0]
        self.assertEqual([it["d"] for it in g["items"]], [7.5, 10, 11, 16, 19])
        # Adjusting spacing and position moves every holder consistently.
        moved = design(width_x=220, depth_y=180, height_z=95, lang="en",
                       trays=[{"depth": 26, "holders": [{**row, "spacing": 4, "x": 0}]}, {"depth": 30}])
        g2 = groups(moved)[0]
        self.assertAlmostEqual((g2["x0"] + g2["x1"]) / 2, 0)
        self.assertAlmostEqual(g2["x1"] - g2["x0"] - (g["x1"] - g["x0"]), 4 * 1.5)
        with tempfile.TemporaryDirectory() as folder:
            controller = bridge.BoxStudioController()
            controller.get_export_dir = lambda: Path(folder)
            results = []
            host = {"bed_x": 256, "bed_y": 256, "max_z": 256}
            controller._export_action(p, {"type": "export", "format": "3mf", "export_target": "base_and_lid"},
                                      host, results.append)
            self.assertTrue(results[0]["ok"], results)
            with zipfile.ZipFile(results[0]["paths"][0]) as archive:
                model = archive.read("3D/3dmodel.model").decode()
        self.assertEqual(re.findall(r'<object id="\d+"[^>]*name="([^"]+)"', model),
                         ["Base", "Lid", "Tray_01", "Tray_01_Insert_01", "Tray_02"])

    def test_preview_payload_lists_holder_footprints(self):
        p = design(trays=[{"holders": [{"type": "round", "count": 2, "insert": True}]}])
        payload = bridge.BoxStudioController()._preview_payload(p)
        self.assertIn("tray_1_insert_1", [m["part"] for m in payload["meshes"]])
        info = payload["holders"][0]
        self.assertEqual((info["parent"], info["index"], info["number"], info["insert"]), ("tray_1", 0, 1, True))


class HolderMessageTests(unittest.TestCase):
    def test_every_holder_message_is_translated_in_every_language(self):
        messages = set()
        for module in ("stationery.py", "internal_trays.py"):
            tree = ast.parse((PACKAGE / module).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.JoinedStr):
                    text = "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
                    if text.startswith("Holder group"):
                        messages.add(text)
        self.assertGreaterEqual(len(messages), 15)
        for code, catalog in TRANSLATIONS.items():
            known = {re.sub(r"\{\w+\}", "{}", key[5:]) for key in catalog if key.startswith("msg::")}
            for text in messages:
                self.assertIn(text, known, f"{code}: {text}")


if __name__ == "__main__":
    unittest.main()
