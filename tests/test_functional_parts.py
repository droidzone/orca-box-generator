"""Functional Parts designer: every registered part, its translations and the bridge."""
from __future__ import annotations

import json
import math
from pathlib import Path
import random
import re
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from box_studio import plugin_main as bridge  # noqa: E402
from box_studio.mesh_generator import topology_report  # noqa: E402
from box_studio.parts_controller import fp_build_checked, fp_export_items, fp_run_check, verify_fp_export  # noqa: E402
from box_studio.parts_core import (  # noqa: E402
    FP_LANGUAGES, fp_defaults, fp_definition_texts, fp_item, fp_msg, fp_normalize, fp_plain, fp_pose)
from box_studio.parts_library import FP_BY_ID, FP_PARTS, FP_TEXTS  # noqa: E402
from box_studio.parts_solid import FpSolid, fp_arc, fp_move, fp_rounded, fp_strip  # noqa: E402


def random_params(definition, rng):
    """Mostly near the defaults, sometimes anywhere in the allowed range."""
    raw = fp_defaults(definition)
    wild = rng.random() < 0.3
    for f in definition["fields"]:
        kind = f.get("type", "number")
        if kind in ("number", "integer") and "min" in f and "max" in f:
            if wild:
                raw[f["key"]] = rng.uniform(f["min"], f["max"])
            elif rng.random() < 0.5:
                raw[f["key"]] = f["default"] * rng.uniform(0.7, 1.4)
        elif kind == "select":
            raw[f["key"]] = rng.choice(f["options"])[0]
        elif kind == "toggle":
            raw[f["key"]] = rng.random() < 0.5
    return fp_normalize(definition, raw)


class SolidModellerTests(unittest.TestCase):
    def assert_solid(self, mesh, volume=None, genus=0, places=3):
        report = topology_report(mesh)
        self.assertTrue(report["closed"] and report["oriented"], report)
        self.assertEqual((report["components"], report["genus"]), (1, genus))
        if volume is not None:
            self.assertAlmostEqual(mesh.volume_cm3, volume, places=places)

    def test_shared_faces_overlaps_and_holes(self):
        s = FpSolid()
        s.add(s.box(0, 40, 0, 20, 0, 4), s.box(0, 4, 0, 20, 0, 30), s.box(4, 10, 5, 15, 4, 9))
        self.assert_solid(s.mesh(), (40 * 20 * 4 + 4 * 20 * 26 + 6 * 10 * 5) / 1000)
        s.cut(s.cylinder("z", (30, 10), 3, -1, 5, 32), s.box(20, 41, -1, 5, 2, 5))
        area = 32 / 2 * 9 * math.sin(2 * math.pi / 32)
        self.assert_solid(s.mesh(), (40 * 20 * 4 + 4 * 20 * 26 + 6 * 10 * 5 - area * 4 - 20 * 5 * 2) / 1000, genus=1)

    def test_later_pieces_win(self):
        s = FpSolid()
        s.add(s.box(0, 20, 0, 20, 0, 20)).cut(s.box(5, 15, 5, 15, -1, 21)).add(s.box(-0.0, 20, 9, 11, 0, 20))
        self.assert_solid(s.mesh(), (400 - 100 + 10 * 2) * 20 / 1000, genus=2)

    def test_curves_strips_and_rotated_cutters(self):
        s = FpSolid()
        path = [(0, 0), (0, 40)] + fp_arc(12, 40, 12, 180, 0) + [(24, 30)]
        s.add(s.prism("x", fp_strip(path, 5), 0, 15))
        s.cut(fp_move(s.cylinder("z", (0, 0), 2, -20, 20), fp_pose(rx=90, move=(7.5, 0, 10))))
        self.assert_solid(s.mesh(), genus=1)
        ring = FpSolid()
        ring.add(ring.prism("z", fp_rounded([(0, 0), (30, 0), (30, 20), (0, 20)], 5), 0, 3))
        self.assert_solid(ring.mesh(), (600 - (4 - math.pi) * 25) * 3 / 1000, places=2)
        ball = FpSolid()
        self.assert_solid(ball.add(ball.sphere((1, 2, 3), 10)).mesh(), 4 / 3 * math.pi, places=1)

    def test_random_unions_and_cuts_stay_closed(self):
        rng = random.Random(4)
        for _ in range(40):
            s = FpSolid()
            s.add(s.box(0, 30, 0, 30, 0, 10))
            for _ in range(rng.randint(2, 7)):
                x, y, z = (rng.choice([0, 5, 10, rng.uniform(0, 25)]) for _ in range(3))
                shape = rng.choice([
                    lambda: s.box(x, x + 5, y, y + 5, z - 3, z + 8),
                    lambda: s.cylinder(rng.choice("xyz"), (x + 3, y + 3), rng.uniform(1, 6), -2, 14),
                    lambda: s.cone("z", (x, y), 4, 1, 3, 13)])()
                rng.choice([s.add, s.cut])(shape)
            s.add(s.box(-1, 31, -1, 31, -4, -2.5), s.box(12.3, 17.7, 12.3, 17.7, -3, 11.1))
            report = topology_report(s.mesh())
            self.assertTrue(report["oriented"], report)


class PartDefinitionTests(unittest.TestCase):
    def test_definitions_are_complete(self):
        self.assertEqual(len(FP_BY_ID), len(FP_PARTS))
        for d in FP_PARTS:
            with self.subTest(part=d["id"]):
                self.assertRegex(d["id"], r"^[a-z][a-z0-9_]*$")
                keys = [f["key"] for f in d["fields"]]
                self.assertEqual(len(keys), len(set(keys)))
                json.dumps({k: d.get(k) for k in ("fields", "presets", "icon", "slicer")})
                for f in d["fields"]:
                    self.assertLessEqual(set(f.get("show_if", {})), set(keys))
                    for fill in f.get("fills", {}).values():
                        self.assertLessEqual(set(fill), set(keys))
                for preset in d.get("presets") or ():
                    self.assertLessEqual(set(preset["params"]), set(keys))
                    params = fp_normalize(d, preset["params"])
                    for key, value in preset["params"].items():
                        self.assertEqual(params[key], value, (preset["name"], key))
                self.assertEqual(fp_normalize(d, {"nope": 1}), fp_normalize(d, None))

    def test_defaults_and_presets_build_clean_printable_solids(self):
        for d in FP_PARTS:
            for preset in [{"name": "default", "params": {}}, *(d.get("presets") or ())]:
                with self.subTest(part=d["id"], preset=preset["name"]):
                    params = fp_normalize(d, preset["params"])
                    check = fp_run_check(d, params)
                    self.assertEqual(check["errors"], [])
                    for item in fp_build_checked(d, params):
                        if not item["reference"]:
                            self.assertAlmostEqual(item["mesh"].bounds_mm["min"][2], 0, places=3)
                            self.assertLess(len(item["mesh"].triangles), 400_000)

    def test_random_sizes_build_or_explain_and_every_message_is_translated(self):
        for d in FP_PARTS:
            rng = random.Random(d["id"])
            built = 0
            for _ in range(40):
                params = random_params(d, rng)
                check = fp_run_check(d, params)
                for message in check["errors"] + check["warnings"] + [f[0] for f in check["facts"]]:
                    text = message["text"] if isinstance(message, dict) else message
                    self.assertIn(text, FP_TEXTS, d["id"])
                if not check["errors"]:
                    with self.subTest(part=d["id"], params=params):
                        fp_build_checked(d, params)
                        built += 1
            self.assertGreater(built, 4, d["id"])

    def test_every_text_is_translated(self):
        placeholder = re.compile(r"\{\w+\}")
        for d in FP_PARTS:
            for text in fp_definition_texts(d):
                self.assertIn(text, FP_TEXTS, d["id"])
        for text, row in FP_TEXTS.items():
            self.assertEqual(set(row), set(FP_LANGUAGES), text)
            for code, value in row.items():
                self.assertTrue(value.strip(), (text, code))
                self.assertEqual(sorted(placeholder.findall(value)), sorted(placeholder.findall(text)), (text, code))

    def test_message_values(self):
        self.assertEqual(fp_plain(fp_msg("Use {n} mm.", n=2.50)), "Use 2.5 mm.")


class BridgeTests(unittest.TestCase):
    def run_message(self, controller, message):
        out = []
        controller.handle_message(message, out.append)
        worker = getattr(controller, "_last_worker", None)
        if worker is not None:
            worker.join(120)
        return out[-1]

    def test_preview_export_save_and_box_design_untouched(self):
        controller = bridge.BoxStudioController()
        before = controller.current_params()
        with tempfile.TemporaryDirectory() as folder:
            controller.get_presets_dir = lambda: Path(folder) / "presets"
            controller.get_export_dir = lambda: Path(folder)
            state = self.run_message(controller, {"type": "fp_init"})
            self.assertEqual([p["id"] for p in state["parts"]], [d["id"] for d in FP_PARTS])
            json.dumps(state)
            preview = self.run_message(controller, {"type": "fp_preview", "part": "knob", "request_id": 3,
                                                    "params": {"diameter": 40, "quantity": 2}})
            self.assertTrue(preview["ok"], preview)
            self.assertEqual((preview["request_id"], preview["params"]["diameter"]), (3, 40))
            json.dumps(preview)
            for fmt, count in (("3mf", 1), ("stl", 1)):
                result = self.run_message(controller, {"type": "fp_export", "part": "knob", "format": fmt,
                                                       "params": {"quantity": 2}})
                self.assertTrue(result["ok"], result)
                self.assertEqual(len(result["paths"]), count)
                self.assertEqual(len(result["integrity"]), 2 if fmt == "3mf" else 1)
            saved = self.run_message(controller, {"type": "fp_save_design", "part": "knob", "name": "Mine",
                                                  "params": {"diameter": 50}})
            self.assertEqual(saved["designs"][0]["params"]["diameter"], 50)
            gone = self.run_message(controller, {"type": "fp_delete_design", "design_id": saved["designs"][0]["id"]})
            self.assertEqual(gone["designs"], [])
            self.assertFalse(self.run_message(controller, {"type": "fp_preview", "part": "nope"})["ok"])
        self.assertEqual(controller.current_params(), before)

    def test_invalid_sizes_report_errors_instead_of_meshes(self):
        out = self.run_message(bridge.BoxStudioController(), {
            "type": "fp_preview", "part": "knob", "params": {"diameter": 12, "stem_diameter": 30}})
        self.assertFalse(out["ok"])
        self.assertTrue(out["errors"])
        self.assertEqual(out["meshes"], [])

    def test_second_filament_volume_and_copies_reach_the_3mf(self):
        from box_studio.exporters import write_orca_3mf

        s, t = FpSolid(), FpSolid()
        item = fp_item("Tag", s.add(s.box(0, 30, 0, 10, 0, 2)).mesh(), count=2,
                       inlays=[("Text", t.add(t.box(5, 25, 3, 7, 2, 2.6)).mesh())])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "tag.3mf"
            write_orca_3mf(path, fp_export_items([item]), params={"name": "Tag"})
            self.assertEqual(len(verify_fp_export([str(path)], ["x"] * 4)), 4)

    def test_studio_page_includes_the_designer(self):
        html = bridge.get_studio_html("page", bridge.BoxStudioController().build_initial_context("page"))
        for text in ('id="fp-root"', 'id="btn-parts"', 'data-cat="parts"', "window.FP_DESIGNER"):
            self.assertIn(text, html)
        self.assertNotIn("__FP_", html)

    def test_every_pack_translates_the_fixed_texts(self):
        ui = (ROOT / "src" / "box_studio" / "parts_ui.py").read_text(encoding="utf-8")
        used = set(re.findall(r'data-fp-text="([^"]+)"', ui)) | set(re.findall(r'\bT\("([^"]+)"\)', ui))
        used |= set(re.findall(r'm\.deleted \? "([^"]+)" : "([^"]+)"', ui)[0]) | {"Size", "Material (solid)"}
        for pack in (ROOT / "src" / "box_studio" / "locales").glob("*.json"):
            known = json.loads(pack.read_text(encoding="utf-8"))["translations"]
            self.assertEqual({u for u in used if "ui:parts::" + u not in known}, set(), pack.name)


if __name__ == "__main__":
    unittest.main()
