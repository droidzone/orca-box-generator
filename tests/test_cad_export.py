"""Editable CAD exports (SolidCraft command scripts, Autodesk Fusion scripts)."""

import ast
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from box_studio import plugin_main as bridge
from box_studio.cad_export import (
    build_cad_model,
    fusion_script_text,
    solidcraft_commands,
    write_fusion_script,
    write_solidcraft_script,
)
from box_studio.schema import VALID_STYLES, normalize_params, validate_params

RICH = {
    "dividers_x": [-25, 5],
    "dividers_y": [0],
    "standoffs": [{"x": 20, "y": 12}],
    "cutouts": [
        {"face": "front", "kind": "usb_c", "u": 5},
        {"face": "right", "kind": "dc"},
        {"face": "back", "kind": "hex", "u": -10},
        {"face": "left", "kind": "hdmi"},
    ],
    "gasket_enabled": True,
}
_NAME = re.compile(r"[A-Za-z_]\w*")
_FUNCS = {"max", "mm"}


def _evaluate(text, values):
    """Evaluate an exported expression with Python, units stripped."""
    expr = text.replace(" mm", "")
    for name in sorted(set(_NAME.findall(expr)) - _FUNCS, key=len, reverse=True):
        if name not in values:
            raise AssertionError(f"unknown parameter {name!r} in {text!r}")
    return eval(expr, {"__builtins__": {}, "max": max}, dict(values))


def _cases():
    yield "open_bin+handles", {"style": "open_bin", "handles_enabled": True,
                               "dividers_x": [-15, 15], "dividers_y": [0]}
    for style in VALID_STYLES:
        yield style, {"style": style}
        rich = {"style": style, **RICH}
        if style in ("open_bin", "stackable_bin"):
            rich.pop("gasket_enabled")
        if not validate_params(normalize_params(rich)):
            yield style + "+rich", rich


class CadModelTests(unittest.TestCase):
    def test_every_style_builds_a_consistent_parametric_model(self):
        for label, raw in _cases():
            with self.subTest(label):
                model = build_cad_model(raw)
                names = [p["name"] for p in model["parameters"]]
                self.assertEqual(len(names), len(set(names)))
                values = {p["name"]: p["value_mm"] for p in model["parameters"]}
                self.assertIn("box_width", values)
                self.assertEqual(model["bodies"][0], "Box base")
                for feature in model["features"]:
                    self.assertIn(feature["body"], model["bodies"])
                    stack = [feature]
                    while stack:
                        item = stack.pop()
                        for key, value in item.items():
                            if isinstance(value, dict):
                                stack.append(value)
                            elif isinstance(value, list) and len(value) == 2 and isinstance(value[0], str):
                                # Each expression must evaluate to the value it carries.
                                self.assertTrue(
                                    math.isclose(_evaluate(value[0], values), value[1], abs_tol=1e-6),
                                    (label, feature["name"], key, value),
                                )

    def test_rich_designs_are_covered(self):
        labels = {label for label, _ in _cases()}
        self.assertTrue({"lip_snap+rich", "screw_corner+rich", "stackable_bin+rich", "open_bin+handles"} <= labels, labels)

    def test_lids_and_mechanism_notes_follow_the_style(self):
        self.assertEqual(build_cad_model({"style": "open_bin"})["bodies"], ["Box base"])
        self.assertEqual(build_cad_model({"style": "lip_snap"})["bodies"], ["Box base", "Box lid"])
        self.assertTrue(build_cad_model({"style": "rugged_box"})["notes"])
        self.assertEqual(build_cad_model({"style": "screw_corner"})["notes"], [])

    def test_user_values_become_parameters(self):
        model = build_cad_model({"style": "lip_snap", "width_x": 123.4, "dividers_x": [7]})
        values = {p["name"]: p["value_mm"] for p in model["parameters"]}
        self.assertEqual(values["box_width"], 123.4)
        self.assertEqual(values["divider_x1"], 7)

    def test_invalid_designs_are_refused(self):
        with self.assertRaises(ValueError):
            build_cad_model({"style": "rugged_box", "width_x": 60})


class SolidCraftScriptTests(unittest.TestCase):
    def test_script_is_a_parameter_driven_command_list(self):
        for label, raw in _cases():
            with self.subTest(label), tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "box.json"
                model = write_solidcraft_script(path, raw)
                document = json.loads(path.read_text(encoding="utf-8"))
                commands = document["commands"]
                ids = {c["command"] for c in commands}
                self.assertLessEqual(ids, {
                    "parameters.add", "sketch.create", "sketch.rectangle.rounded",
                    "sketch.rectangle.two_point", "sketch.circle.center", "sketch.ellipse",
                    "sketch.line", "sketch.finish", "solid.extrude", "solid.box", "solid.cylinder",
                })
                adds = [c for c in commands if c["command"] == "parameters.add"]
                self.assertEqual(len(adds), len(model["parameters"]))
                self.assertTrue(all(c["params"]["expression"].endswith(" mm") for c in adds))
                self.assertEqual(
                    sum(c["command"] == "sketch.create" for c in commands),
                    sum(c["command"] == "sketch.finish" for c in commands),
                )
                named = [c["params"]["name"] for c in commands if "name" in c["params"]
                         and c["command"] != "parameters.add"]
                self.assertEqual(len(named), len(set(named)))
                values = {p["name"]: p["value_mm"] for p in model["parameters"]}
                for c in commands:
                    if c["command"] == "solid.extrude":
                        self.assertGreater(_evaluate(c["params"]["distance"], values), 0)
                for c in commands:
                    if c["command"] == "sketch.rectangle.rounded":
                        self.assertGreaterEqual(_evaluate(c["params"]["radius"], values), 0.2)

    def test_wall_cuts_start_on_the_matching_outer_wall(self):
        commands = solidcraft_commands(build_cad_model({"style": "lip_snap", **RICH}))
        planes = {c["params"]["name"]: (c["params"]["plane"], c["params"]["offset"])
                  for c in commands if c["command"] == "sketch.create"}
        self.assertEqual(planes["Cutout 1 front sketch"], ("XZ", "-(box_depth / 2)"))
        self.assertEqual(planes["Cutout 2 right sketch"], ("YZ", "box_width / 2"))
        cuts = {c["params"]["name"]: c["params"]["direction"] for c in commands
                if c["command"] == "solid.extrude" and "direction" in c["params"]}
        self.assertEqual(cuts["Cutout 1 front"], "positive")
        self.assertEqual(cuts["Cutout 2 right"], "negative")


class FusionScriptTests(unittest.TestCase):
    def test_script_folder_is_runnable_python_with_its_manifest(self):
        for label, raw in _cases():
            with self.subTest(label), tempfile.TemporaryDirectory() as folder:
                target = Path(folder) / "Box_fusion"
                model = write_fusion_script(target, raw)
                source = (target / "Box_fusion.py").read_text(encoding="utf-8")
                tree = ast.parse(source)
                functions = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
                self.assertIn("run", functions)
                manifest = json.loads((target / "Box_fusion.manifest").read_text(encoding="utf-8"))
                self.assertEqual(manifest["type"], "script")
                namespace = {}
                exec(compile(source.split("import adsk.core")[0], "fusion", "exec"), namespace)
                self.assertEqual(namespace["MODEL"], json.loads(json.dumps(model)))

    def test_box_names_cannot_break_out_of_the_embedded_model(self):
        name = "a''' \\ \"b\" ü"
        text = fusion_script_text(build_cad_model({"name": name}))
        namespace = {}
        exec(compile(text.split("import adsk.core")[0], "fusion", "exec"), namespace)
        self.assertEqual(namespace["MODEL"]["name"], name)


class ControllerTests(unittest.TestCase):
    def test_controller_writes_both_cad_formats_without_meshing(self):
        controller = bridge.BoxStudioController()
        for fmt, suffix in (("solidcraft", "_solidcraft.json"), ("fusion", "_fusion")):
            output = []
            with (
                tempfile.TemporaryDirectory() as folder,
                patch.object(controller, "get_export_dir", return_value=Path(folder)),
                patch.object(controller, "_geometry", side_effect=AssertionError("meshed")),
            ):
                controller._export_action(
                    normalize_params({"style": "lip_snap"}),
                    {"type": "export_file", "format": fmt}, {}, output.append,
                )
                self.assertTrue(output[-1]["ok"], output[-1])
                path = Path(output[-1]["paths"][0])
                self.assertTrue(path.name.endswith(suffix))
                self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
