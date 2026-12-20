"""Internal Organization: suspended removable trays on welded wall supports."""
from __future__ import annotations

import ast
import copy
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from box_studio import plugin_main as bridge
from box_studio.exporters import write_orca_3mf
from box_studio.internal_trays import (
    active_trays,
    enclosure_cavity,
    geometry_params,
    tray_layouts,
    tray_part_names,
    validate_internal_organization,
)
from box_studio.locale_catalog import TRANSLATIONS
from box_studio.mesh_generator import (
    collect_target_meshes,
    generate_box_mesh,
    np,
    topology_report,
)
from box_studio.preset_mesh_cache import preset_parameter_key
from box_studio.presets_catalog import BUILTIN_PRESETS
from box_studio.schema import DEFAULT_PARAMS, normalize_params, validate_params
from box_studio.tray_geometry import generate_tray_mesh, support_overlay_mesh, weld_tray_supports
from box_studio.tray_weld import WallPrism, weld_prisms

PACKAGE = ROOT / "src" / "box_studio"


def design(style="lip_snap", trays=None, **extra):
    raw = {"style": style, "width_x": 160, "depth_y": 80, "height_z": 60, **extra}
    raw["internal_organization"] = {"enabled": True, "trays": trays if trays is not None else [{}]}
    return normalize_params(raw)


def profile_area(profile):
    area = 0.0
    for (u0, z0), (u1, z1) in zip(profile, profile[1:] + profile[:1]):
        area += u0 * z1 - u1 * z0
    return abs(area) / 2


class TrayModelTests(unittest.TestCase):
    def test_designs_without_trays_keep_their_exact_parameters(self):
        plain = normalize_params(DEFAULT_PARAMS)
        self.assertNotIn("internal_organization", plain)
        for preset in BUILTIN_PRESETS:
            params = copy.deepcopy(preset["params"])
            key = preset_parameter_key(params)
            params["internal_organization"] = {"enabled": False, "trays": [{"depth": 30}]}
            self.assertEqual(preset_parameter_key(params), key, preset["id"])
            self.assertEqual(validate_params(normalize_params(params)), validate_params(normalize_params(preset["params"])))
        disabled = normalize_params({**DEFAULT_PARAMS, "internal_organization": {"enabled": False, "trays": [{}]}})
        self.assertEqual(active_trays(disabled), [])
        self.assertNotIn("internal_organization", geometry_params(disabled))
        self.assertEqual(disabled["internal_organization"]["trays"][0]["support"], "ledges")

    def test_normalization_clamps_and_limits(self):
        p = normalize_params({"internal_organization": {"enabled": 1, "trays": [{"depth": "abc", "support": "glue",
                                                                                 "dividers": [{"axis": "z"}] * 40}] * 9}})
        org = p["internal_organization"]
        self.assertTrue(org["enabled"])
        self.assertEqual(len(org["trays"]), 4)
        tray = org["trays"][0]
        self.assertEqual(tray["depth"], 20.0)
        self.assertEqual(tray["support"], "ledges")
        self.assertEqual(len(tray["dividers"]), 16)
        self.assertEqual(tray["dividers"][0]["axis"], "x")

    def test_tray_adapts_to_enclosure_at_several_sizes_and_walls(self):
        for width, depth, height, wall in ((90, 65, 45, 2.4), (160, 80, 60, 1.6), (240, 140, 80, 3.6)):
            with self.subTest(size=(width, depth, height, wall)):
                p = design(width_x=width, depth_y=depth, height_z=height, wall_thickness=wall, floor_thickness=2.0)
                self.assertEqual(validate_params(p), [])
                lay = tray_layouts(p)[0]
                cav = enclosure_cavity(p)
                self.assertAlmostEqual(cav["ax"], width / 2 - wall)
                clearance = 2 * p["fit_clearance"] + 0.2
                self.assertAlmostEqual(lay["fx"], cav["ax"] - clearance)
                self.assertAlmostEqual(lay["fy"], cav["ay"] - clearance)
                # The flange overlaps each ledge, clear of the tray body by the removal clearance.
                for wall_name in lay["walls"]:
                    gap = lay["gaps"][wall_name]
                    self.assertGreaterEqual(lay["ledge_width"] - gap, 1.0)
                    self.assertGreaterEqual(gap + lay["tray"]["flange_width"] - lay["ledge_width"],
                                            lay["tray"]["removal_clearance"] - 1e-9)
                self.assertAlmostEqual(lay["ledge_top"], lay["flange_bottom"])
                self.assertLessEqual(lay["rim"], cav["top"] + 1e-9)
                self.assertGreater(lay["z_bottom"], cav["floor"])

    def test_explicit_elevation_and_dimensions(self):
        p = design(trays=[{"elevation": 25, "width": 120, "length": 70, "depth": 15}])
        lay = tray_layouts(p)[0]
        self.assertAlmostEqual(lay["z_bottom"], enclosure_cavity(p)["floor"] + 25)
        self.assertAlmostEqual(lay["fx"] * 2, 120)
        self.assertAlmostEqual(lay["fy"] * 2, 70)
        # Auto ledges follow the narrower tray until they would reach its walls.
        self.assertIn("Tray 1: the ledges touch the tray walls; narrow the ledges or widen the flange.", validate_params(p))
        narrow = design(trays=[{"elevation": 25, "width": 120, "length": 70, "depth": 15, "ledge_width": 3}])
        self.assertIn("Tray 1: the flange does not rest on the ledges; widen the flange or the ledges.",
                      validate_params(narrow))
        ok = design(trays=[{"elevation": 25, "depth": 15}])
        self.assertEqual(validate_params(ok), [])
        mesh = generate_tray_mesh(ok, tray_layouts(ok)[0])
        self.assertAlmostEqual(mesh.bounds_mm["min"][2], enclosure_cavity(ok)["floor"] + 25, places=3)
        self.assertAlmostEqual(mesh.bounds_mm["max"][2], enclosure_cavity(ok)["floor"] + 40, places=3)


class SupportWeldTests(unittest.TestCase):
    def test_ledges_weld_into_one_closed_shell_for_every_supported_style(self):
        cases = [
            ("lip_snap", {}),
            ("open_bin", {"handles_enabled": False}),
            ("sliding_lid", {}),
            ("stackable_bin", {"trays": [{"support_walls": "left_right"}]}),
            ("snap_latch", {}),
            ("rugged_box", {"width_x": 160, "depth_y": 95, "height_z": 45, "corner_radius": 12, "wall_thickness": 2.5,
                            "floor_thickness": 2.5}),
        ]
        for style, extra in cases:
            with self.subTest(style=style):
                p = design(style, **extra)
                self.assertEqual(validate_params(p), [])
                plain = generate_box_mesh(geometry_params({**p, "internal_organization": {"enabled": False, "trays": []}}), "base")
                welded = generate_box_mesh(p, "base")
                report = topology_report(welded)
                self.assertTrue(report["closed"] and report["oriented"])
                self.assertEqual(report["components"], 1)
                expected = sum(profile_area(list(pr["profile"])) * (pr["s1"] - pr["s0"])
                               for lay in tray_layouts(p) for pr in lay["prisms"]) / 1000
                self.assertAlmostEqual(welded.volume_cm3 - plain.volume_cm3, expected, places=3)

    def test_ledges_are_attached_to_the_inner_walls(self):
        p = design()
        welded = generate_box_mesh(p, "base")
        lay = tray_layouts(p)[0]
        cav = lay["cavity"]
        v = welded.vertices.astype(float)
        top = np.abs(v[:, 2] - lay["ledge_top"]) < 1e-3
        # Ledge top edges: one at the wall plane, one at the ledge width.
        for x in (cav["ax"], cav["ax"] - lay["ledge_width"]):
            self.assertTrue(np.any(top & (np.abs(v[:, 0] - x) < 1e-3)))

    def test_weld_rejects_a_footprint_off_the_flat_wall(self):
        p = design(dividers_x=[0.0])
        self.assertIn("Remove the box dividers to fit an internal tray, or add the dividers to the tray instead.",
                      validate_params(p))
        base = generate_box_mesh(normalize_params({"style": "lip_snap", "width_x": 160, "depth_y": 80, "height_z": 60}), "base")
        with self.assertRaises(ValueError):
            weld_prisms(base, [WallPrism("back", -90, 90, ((0, 30), (3, 30), (3, 28), (0, 25)))])

    def test_snap_and_rail_supports(self):
        snap = design(trays=[{"support": "snap", "snap_tabs": 2}])
        self.assertEqual(validate_params(snap), [])
        lay = tray_layouts(snap)[0]
        self.assertEqual(sum(pr["kind"] == "bump" for pr in lay["prisms"]), 8)
        self.assertTrue(all(pr["profile"][-1][1] > lay["ledge_top"] + lay["tray"]["flange_thickness"]
                            for pr in lay["prisms"] if pr["kind"] == "bump"))
        bump = next(pr for pr in lay["prisms"] if pr["kind"] == "bump")
        self.assertAlmostEqual(bump["profile"][1][0] - lay["gaps"][bump["wall"]], 0.4)
        rail_design = design(depth_y=120, trays=[{"support": "rails", "rail_travel": 30, "length": 40}])
        self.assertEqual(validate_params(rail_design), [])
        for p in (snap, rail_design):
            report = topology_report(generate_box_mesh(p, "base"))
            self.assertTrue(report["closed"] and report["components"] == 1)
            tray = generate_tray_mesh(p, tray_layouts(p)[0])
            self.assertTrue(topology_report(tray)["closed"])
        rails = tray_layouts(rail_design)[0]
        self.assertEqual(rails["walls"], ("left", "right"))
        self.assertEqual(sum(pr["kind"] == "stop" for pr in rails["prisms"]), 4)
        self.assertIn("Tray 1: the sliding travel does not fit; shorten the tray or the travel.",
                      validate_params(design(depth_y=120, trays=[{"support": "rails", "rail_travel": 60, "length": 80}])))


class TrayGeometryTests(unittest.TestCase):
    def test_flange_rests_on_ledges_without_interference(self):
        p = design()
        lay = tray_layouts(p)[0]
        tray = generate_tray_mesh(p, lay)
        report = topology_report(tray)
        self.assertTrue(report["closed"] and report["oriented"])
        self.assertEqual(report["components"], 1)
        v = tray.vertices.astype(float)
        cav = lay["cavity"]
        self.assertAlmostEqual(float(np.abs(v[:, 0]).max()), lay["fx"], places=3)
        self.assertLess(float(np.abs(v[:, 0]).max()), cav["ax"])
        self.assertLess(float(np.abs(v[:, 1]).max()), cav["ay"])
        # Flange underside sits exactly on the ledge top over the overlap band.
        band = (np.abs(v[:, 0]) > cav["ax"] - lay["ledge_width"] + 0.05) & (np.abs(v[:, 1]) < lay["fy"] - 5)
        self.assertTrue(np.any(band))
        self.assertAlmostEqual(float(v[band, 2].min()), lay["ledge_top"], places=3)
        # Nothing of the tray enters the ledge envelope below the flange.
        inside_ledge = (np.abs(v[:, 0]) > cav["ax"] - lay["ledge_width"] - 1e-3) & (v[:, 2] < lay["ledge_top"] - 1e-3)
        self.assertFalse(np.any(inside_ledge & (np.abs(v[:, 1]) < lay["straight"]["left"])))

    def test_dividers_fixed_partial_and_removable(self):
        trays = [{"dividers": [
            {"axis": "x", "position": -30},
            {"axis": "y", "position": 0, "end": 0, "finger_notch": True},
            {"axis": "x", "position": 30, "removable": True, "finger_notch": True, "height": 10},
        ]}]
        p = design(trays=trays)
        self.assertEqual(validate_params(p), [])
        lay = tray_layouts(p)[0]
        plain = generate_tray_mesh(design(), tray_layouts(design())[0])
        divided = generate_tray_mesh(p, lay)
        self.assertTrue(topology_report(divided)["closed"])
        self.assertEqual(topology_report(divided)["components"], 1)
        self.assertGreater(divided.volume_cm3, plain.volume_cm3)
        names = tray_part_names(p)
        self.assertEqual(names, [("tray_1", "Tray_01"), ("tray_1_divider_x_2", "Tray_01_Divider_X_02")])
        plate = generate_box_mesh(p, "tray_1_divider_x_2")
        self.assertTrue(topology_report(plate)["closed"])
        self.assertAlmostEqual(plate.bounds_mm["max"][2] - plate.bounds_mm["min"][2], 10, places=3)
        self.assertAlmostEqual((plate.bounds_mm["min"][0] + plate.bounds_mm["max"][0]) / 2, 30, places=3)
        flat = generate_box_mesh(p, "tray_1_divider_x_2", print_orientation=True)
        self.assertAlmostEqual(flat.bounds_mm["size"][2], 1.6, places=3)

    def test_divider_validation(self):
        bad = design(trays=[{"wall": 1.2, "dividers": [
            {"axis": "x", "position": 0}, {"axis": "x", "position": 1.5},
            {"axis": "y", "position": 0, "removable": True},
            {"axis": "x", "position": 500}, {"axis": "x", "position": 20, "height": 99, "thickness": 0.5},
        ]}])
        errors = validate_params(bad)
        for text in ("Tray 1: dividers 1 and 2 are too close together.",
                     "Tray 1: a removable divider cannot cross divider 1.",
                     "Tray 1: divider 4 is outside the tray.",
                     "Tray 1: divider 5 is taller than the tray or too low.",
                     "Tray 1: divider 5 must be at least 0.8 mm thick.",
                     "Tray 1: removable dividers need tray walls of at least 1.6 mm."):
            self.assertIn(text, errors)


class MultipleTrayTests(unittest.TestCase):
    def test_auto_stacked_trays_clear_each_other_and_the_upper_supports(self):
        p = design(height_z=90, trays=[{"depth": 20}, {"depth": 20}])
        self.assertEqual(validate_params(p), [])
        upper, lower = tray_layouts(p)
        self.assertGreater(upper["z_bottom"], lower["rim"])
        for wall in upper["walls"]:
            self.assertGreaterEqual(lower["gaps"][wall], upper["ledge_width"] + 0.2)
        base = generate_box_mesh(p, "base")
        self.assertTrue(topology_report(base)["closed"])
        self.assertEqual(topology_report(base)["components"], 1)

    def test_collisions_and_blocked_removal_are_reported(self):
        clash = design(height_z=90, trays=[{"depth": 20, "elevation": 40}, {"depth": 20, "elevation": 35}])
        self.assertIn("Trays 1 and 2 collide; separate their heights.", validate_params(clash))
        upper = tray_layouts(design(height_z=90, trays=[{"depth": 20}]))[0]
        blocked = design(height_z=90, trays=[{"depth": 20},
                                             {"depth": 20, "width": 2 * upper["fx"], "length": 2 * upper["fy"]}])
        self.assertIn("Tray 2 cannot be lifted past the supports of tray 1; make it narrower.", validate_params(blocked))

    def test_engineering_limits(self):
        cases = {
            "Tray 1 interferes with the lid; lower it or reduce its depth.": {"elevation": 40, "depth": 30},
            "Tray 1: it does not fit above the floor; reduce its depth or raise it.": {"depth": 80},
            "Tray 1 is larger than the inside of the box.": {"width": 170},
            "Tray 1: the supports must be at least 1.2 mm thick and 1.0 mm wide.": {"ledge_thickness": 0.8},
            "Tray 1: the ledges touch the tray walls; narrow the ledges or widen the flange.": {"ledge_width": 4.6},
            "Tray 1: the ledges are at 30.0 mm but the flange rests at 50.1 mm.": {"ledge_height": 30},
            "Tray 1: snap retention must be 0.2–1.0 mm.": {"support": "snap", "snap_retention": 1.5},
        }
        for message, tray in cases.items():
            with self.subTest(message=message):
                self.assertIn(message, validate_params(design(trays=[tray])))
        self.assertEqual(
            validate_params(design("screw_corner")),
            ["Internal trays need plain inner walls: choose another box style or turn off Internal Organization."],
        )
        self.assertIn("Standoff 1 reaches tray 1: lower the standoff or raise the tray.",
                      validate_params(design(standoffs=[{"x": 0, "y": 0, "height": 40}])))
        self.assertIn("Tray 1: a support does not sit on a flat inner wall; move the tray or choose other support walls.",
                      validate_params(design(cutouts=[{"face": "front", "u": 0, "z": 48, "width": 20, "height": 6}])))


class TrayExportTests(unittest.TestCase):
    def test_collect_adds_named_tray_components_after_the_box(self):
        p = design(trays=[{"dividers": [{"axis": "x", "position": 20, "removable": True}]}], lang="en")
        items = collect_target_meshes(p, "base_and_lid", lang="en")
        self.assertEqual([name for name, _ in items], ["Base", "Lid", "Tray_01", "Tray_01_Divider_X_01"])
        self.assertEqual([name for name, _ in collect_target_meshes(p, "lid_only", lang="en")], ["Lid"])
        for name, mesh in items:
            self.assertAlmostEqual(mesh.bounds_mm["min"][2], 0.0, places=4, msg=name)
            self.assertTrue(topology_report(mesh)["closed"], name)
        assembled = dict(collect_target_meshes(p, "base_only", lang="en", assembled=True))
        lay = tray_layouts(p)[0]
        self.assertAlmostEqual(assembled["Tray_01"].bounds_mm["min"][2], lay["z_bottom"], places=3)

    def test_stl_and_multi_plate_3mf_exports_keep_separate_named_parts(self):
        p = design(width_x=200, height_z=90, lang="en", trays=[{"depth": 20}, {"depth": 20}])
        with tempfile.TemporaryDirectory() as folder:
            controller = bridge.BoxStudioController()
            controller.get_export_dir = lambda: Path(folder)
            results = []
            host = {"bed_x": 256, "bed_y": 256, "max_z": 256}
            for fmt in ("stl", "3mf"):
                controller._export_action(p, {"type": "export", "format": fmt, "export_target": "base_and_lid"},
                                          host, results.append)
            self.assertTrue(all(r["ok"] for r in results), results)
            stl_names = sorted(Path(x).name.split("_", 2)[-1] for x in results[0]["paths"])
            self.assertEqual(len(stl_names), 4)
            self.assertTrue(any(n.endswith("Tray_02.stl") for n in stl_names))
            with zipfile.ZipFile(results[1]["paths"][0]) as archive:
                model = archive.read("3D/3dmodel.model").decode()
                settings = archive.read("Metadata/model_settings.config").decode()
            self.assertEqual(re.findall(r'<object id="\d+"[^>]*name="([^"]+)"', model),
                             ["Base", "Lid", "Tray_01", "Tray_02"])
            plates = settings.count("<plate>")
            self.assertGreaterEqual(plates, 2)
            self.assertEqual(sorted(re.findall(r'object_id" value="(\d+)"', settings)), ["1", "2", "3", "4"])
            cad = []
            controller._export_action(p, {"type": "export", "format": "solidcraft"}, host, cad.append)
            self.assertFalse(cad[0]["ok"])
            self.assertEqual(cad[0]["message"], "Editable CAD export does not include internal trays yet; export STL or 3MF.")

    def test_single_plate_3mf_is_unchanged_for_small_sets(self):
        p = normalize_params({"style": "lip_snap"})
        items = collect_target_meshes(p, "base_and_lid", lang="en")
        with tempfile.TemporaryDirectory() as folder:
            path = write_orca_3mf(Path(folder) / "a.3mf", items, params=p, host_config={"bed_x": 256, "bed_y": 256})
            with zipfile.ZipFile(path) as archive:
                settings = archive.read("Metadata/model_settings.config").decode()
        self.assertEqual(settings.count("<plate>"), 1)

    def test_preview_carries_tray_frames_and_support_highlight(self):
        p = design()
        controller = bridge.BoxStudioController()
        payload = controller._preview_payload(p)
        parts = [m["part"] for m in payload["meshes"]]
        self.assertEqual(parts, ["base", "lid", "tray_1", "supports"])
        self.assertTrue(payload["meshes"][-1]["preview_only"])
        self.assertEqual(payload["trays"][0]["part"], "tray_1")
        overlay = support_overlay_mesh(p)
        self.assertEqual(topology_report(overlay)["components"], 4)


class TrayMessageTests(unittest.TestCase):
    def test_every_tray_message_is_translated_in_every_language(self):
        tree = ast.parse((PACKAGE / "internal_trays.py").read_text(encoding="utf-8"))
        literals = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr):
                literals.add("".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.endswith("."):
                literals.add(node.value)
        messages = {text for text in literals
                    if text.startswith(("Tray ", "Trays ", "Standoff", "Internal", "Remove the box"))}
        messages.add("Editable CAD export does not include internal trays yet; export STL or 3MF.")
        self.assertGreater(len(messages), 25)
        for code, catalog in TRANSLATIONS.items():
            known = {re.sub(r"\{\w+\}", "{}", key[5:]) for key in catalog if key.startswith("msg::")}
            for text in messages:
                self.assertIn(text, known, f"{code}: {text}")

    def test_every_tray_ui_string_is_in_every_language(self):
        source = (PACKAGE / "studio_ui.py").read_text(encoding="utf-8")
        block = source[source.index("const TRAY_TEXT = {"):source.index("const trayText")]
        english = re.findall(r'^\s+\w+: \[\s*"((?:[^"\\]|\\.)*)"', block, re.M)
        self.assertGreater(len(english), 50)
        for code, catalog in TRANSLATIONS.items():
            for text in english:
                self.assertIn("ui:trays::" + text, catalog, code)


if __name__ == "__main__":
    unittest.main()
