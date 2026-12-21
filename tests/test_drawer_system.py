"""Miniature Drawer System: layout, mechanics, geometry, export and UI wiring.

Mechanical checks run against the generated meshes: the drawer's mesh vertices
are tested against the cabinet's exact solid (and the reverse) along the whole
travel, so clearances, stops and anti-lift are verified on real geometry.
"""
from __future__ import annotations

import json
import math
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from box_studio import drawer_geometry as G  # noqa: E402
from box_studio.drawer_system import (  # noqa: E402
    DEFAULT_DRAWER_SYSTEM,
    FRONT_GAP,
    MIN_ENGAGED_FRACTION,
    REAR_GAP,
    STACK_RAIL_HEIGHT,
    drawer_layout,
    drawer_geometry_params,
    drawer_system_active,
    mechanical_report,
    normalize_drawer_system,
    validate_drawer_system,
)
from box_studio.exporters import write_binary_stl, write_orca_3mf  # noqa: E402
from box_studio.locale_catalog import TRANSLATIONS  # noqa: E402
from box_studio.mesh_generator import (  # noqa: E402
    collect_target_meshes,
    generate_box_mesh,
    mesh_field,
    topology_report,
)
from box_studio.preset_mesh_cache import preset_parameter_key  # noqa: E402
from box_studio.schema import normalize_params, validate_params  # noqa: E402

TOL = 0.03  # mesher tolerance allowed on top of the designed clearance


def design(box=None, **drawer):
    raw = {"width_x": 90, "depth_y": 80, "height_z": 40, **(box or {})}
    raw["drawer_system"] = {"enabled": True, **drawer}
    return normalize_params(raw)


_CACHE: dict = {}


def parts(p):
    """(mesh, exact field) per part, cached per design."""
    key = json.dumps(p, sort_keys=True)
    if key not in _CACHE:
        result = {}
        for name, builder in G.PART_FIELDS.items():
            if name == "drawer_01_stop" and p["drawer_system"]["front_stop"] != "removable":
                continue
            field, bounds, hints = builder(p)
            result[name] = (mesh_field(field, bounds, hints, name), field)
        _CACHE[key] = result
    return _CACHE[key]


def clearance(vertices, field, shift=(0.0, 0.0, 0.0), keep=None):
    v = vertices.astype(float) + np.asarray(shift, dtype=float)
    if keep is not None:
        v = v[keep(v)]
    return float(field(v).min())


CONFIGS = {
    "default_pla": ({}, {}),
    "small_pla": ({"width_x": 42, "depth_y": 45, "height_z": 24}, {"handle_width": 16, "handle_height": 6}),
    "large_petg": ({"width_x": 180, "depth_y": 140, "height_z": 70}, {"clearance_profile": "petg"}),
    "tight_custom": ({}, {"clearance_profile": "custom", "running_clearance": 0.2}),
}


class DrawerParameterTests(unittest.TestCase):
    def test_defaults_and_clamping(self):
        d = normalize_drawer_system({"enabled": True, "rail_engagement": 99, "handle": "bogus",
                                     "running_clearance": "x", "rows": 7})
        self.assertTrue(d["enabled"])
        self.assertEqual(d["rail_engagement"], 4.0)
        self.assertEqual(d["handle"], "pull")  # a pull tab you can grip is the default
        self.assertTrue(d["stackable"])
        self.assertFalse(normalize_drawer_system({"stackable": False})["stackable"])
        self.assertEqual(normalize_drawer_system({"pull_projection": 99})["pull_projection"], 20.0)
        self.assertEqual(d["rows"], 6)
        self.assertEqual(set(d), set(DEFAULT_DRAWER_SYSTEM))

    def test_material_profiles_set_the_running_clearance(self):
        self.assertEqual(normalize_drawer_system({"clearance_profile": "petg"})["running_clearance"], 0.40)
        self.assertEqual(normalize_drawer_system({"clearance_profile": "pla", "running_clearance": 0.9})["running_clearance"], 0.30)
        self.assertEqual(normalize_drawer_system({"clearance_profile": "custom", "running_clearance": 0.22})["running_clearance"], 0.22)

    def test_old_designs_keep_their_parameters_and_preset_keys(self):
        plain = normalize_params({"style": "lip_snap"})
        self.assertNotIn("drawer_system", plain)
        off = normalize_params({"style": "lip_snap", "drawer_system": {"enabled": False}})
        self.assertIn("drawer_system", off)
        self.assertEqual(drawer_geometry_params(off), plain)
        self.assertEqual(preset_parameter_key(off), preset_parameter_key(plain))
        self.assertNotEqual(preset_parameter_key(design()), preset_parameter_key(plain))

    def test_box_validation_is_unchanged_when_disabled(self):
        raw = {"style": "open_bin", "gasket_enabled": True}
        self.assertEqual(validate_params(normalize_params({**raw, "drawer_system": {"enabled": False}})),
                         validate_params(normalize_params(raw)))


class DrawerLayoutTests(unittest.TestCase):
    def test_dimensions_follow_the_enclosure(self):
        for box, drawer in CONFIGS.values():
            p = design(box, **drawer)
            L = drawer_layout(p)
            cab, dr = L["cabinet"], L["drawer"]
            c = L["clearance"]
            self.assertAlmostEqual(cab["inner_x"] - dr["half_width"], c)
            self.assertAlmostEqual(cab["front_y"] - dr["y_panel_back"], FRONT_GAP)
            self.assertAlmostEqual(cab["back_y"] - dr["y_rear"], REAR_GAP)
            self.assertGreaterEqual(cab["side"] - L["engagement"], 1.2 - 1e-9)
            self.assertLess(dr["z_rim"], cab["ceiling"])
            self.assertEqual(validate_drawer_system(p), [], box)

    def test_drawer_adapts_when_the_enclosure_changes(self):
        a, b = drawer_layout(design()), drawer_layout(design({"width_x": 120, "depth_y": 100}))
        self.assertAlmostEqual(b["drawer"]["inner_width"] - a["drawer"]["inner_width"], 30)
        self.assertAlmostEqual(b["drawer"]["depth"] - a["drawer"]["depth"], 20)

    def test_travel_keeps_rails_engaged(self):
        for box, drawer in CONFIGS.values():
            p = design(box, **drawer)
            r = mechanical_report(p)
            self.assertGreaterEqual(r["engaged_at_full_travel"] + 1e-6,
                                    MIN_ENGAGED_FRACTION * r["engaged_closed"], box)
        limited = mechanical_report(design(max_travel=400))
        self.assertTrue(limited["travel_limited"])
        self.assertAlmostEqual(limited["travel"], limited["travel_limit"], places=2)
        self.assertEqual(mechanical_report(design(max_travel=30))["travel"], 30)

    def test_validation_messages(self):
        errors = validate_drawer_system(design({"width_x": 20, "depth_y": 20, "height_z": 12}))
        self.assertIn("Drawer 1: the cabinet is too shallow for a drawer; increase the depth.", errors)
        self.assertIn("Drawer 1: the cabinet is too low for a drawer; increase the height.", errors)
        self.assertIn("Drawer 1: the cabinet is too narrow for a drawer; increase the width.",
                      validate_drawer_system(design({"width_x": 20}, wall_thickness=3)))
        self.assertIn("Drawer 1: the rail height must be at least twice the engagement plus 1 mm.",
                      validate_drawer_system(design(rail_engagement=3, rail_height=6)))
        self.assertIn("Drawer 1: the finger pull is deeper than the front panel allows; make the front thicker or the pull shallower.",
                      validate_drawer_system(design(handle="recessed", front_thickness=3, handle_depth=3)))
        self.assertIn("Drawer 1: running clearance below 0.15 mm will bind on most FDM printers.",
                      validate_drawer_system(design(clearance_profile="custom", running_clearance=0.12)))
        with self.assertRaises(ValueError):
            generate_box_mesh(design({"width_x": 20, "depth_y": 20, "height_z": 12}), "drawer_01_body")

    def test_every_drawer_message_is_translated(self):
        import ast
        tree = ast.parse((ROOT / "src/box_studio/drawer_system.py").read_text(encoding="utf-8"))
        literals = [node.args[0].value for node in ast.walk(tree)
                    if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "_msg"
                    and isinstance(node.args[0], ast.Constant)]
        self.assertGreaterEqual(len(literals), 10)
        for code, catalog in TRANSLATIONS.items():
            for text in literals:
                self.assertIn("msg::" + text, catalog, code)


class DrawerMechanicsTests(unittest.TestCase):
    """Fit, slide, stay aligned and stay retained, on the generated meshes."""

    def test_parts_are_closed_print_ready_solids(self):
        for name, (box, drawer) in CONFIGS.items():
            for part, (mesh, _) in parts(design(box, **drawer)).items():
                report = topology_report(mesh)
                self.assertTrue(report["closed"] and report["oriented"], (name, part))
                self.assertGreater(mesh.volume_cm3, 0)

    def test_running_clearance_along_the_whole_travel(self):
        for name, (box, drawer) in CONFIGS.items():
            p = design(box, **drawer)
            L = drawer_layout(p)
            c = L["clearance"]
            P = parts(p)
            body, body_f = P["drawer_01_body"]
            cab, cab_f = P["drawer_cabinet"]
            rear = L["rail"]["rear"]
            travel = L["stop"]["travel"]
            for t in np.linspace(0.5, travel, 5):
                self.assertGreaterEqual(clearance(body.vertices, cab_f, (0, -t, 0)), c - TOL, (name, t))
                self.assertGreaterEqual(clearance(cab.vertices, lambda v: body_f(v + [0, t, 0])), c - TOL, (name, t))
            # Closed: only the rail ends touch the channel ends (the rear stop).
            away = lambda v: v[:, 1] < rear - (c + 0.02)
            self.assertGreaterEqual(clearance(body.vertices, cab_f, keep=away), min(c, FRONT_GAP) - TOL, name)
            self.assertLess(clearance(body.vertices, cab_f, (0, 0.05, 0)), 0, name)  # rear stop

    def test_rails_are_captive_against_lift_and_tilt(self):
        for name, (box, drawer) in CONFIGS.items():
            p = design(box, **drawer)
            play = mechanical_report(p)["vertical_play"]
            P = parts(p)
            body, _ = P["drawer_01_body"]
            _, cab_f = P["drawer_cabinet"]
            t = drawer_layout(p)["stop"]["travel"] / 2
            self.assertLess(clearance(body.vertices, cab_f, (0, -t, play + 0.15)), 0, name)  # lift
            self.assertLess(clearance(body.vertices, cab_f, (0, -t, -(play + 0.15))), 0, name)  # drop
            self.assertLess(clearance(body.vertices, cab_f, (play + 0.15, -t, 0)), 0, name)  # sideways
            # Tilting the front up (pulling a loaded drawer) also binds on the rails.
            a = math.radians(2.0)
            v = body.vertices.astype(float) + [0, -t, 0]
            pivot = np.array([0, v[:, 1].max(), 0])
            r = v - pivot
            tilted = np.column_stack((r[:, 0], r[:, 1] * math.cos(a) - r[:, 2] * math.sin(a),
                                      r[:, 1] * math.sin(a) + r[:, 2] * math.cos(a))) + pivot
            self.assertLess(float(cab_f(tilted).min()), 0, name)

    def test_front_stop_keys_retain_and_release_the_drawer(self):
        p = design()
        L = drawer_layout(p)
        P = parts(p)
        body, body_f = P["drawer_01_body"]
        keys, keys_f = P["drawer_01_stop"]
        _, cab_f = P["drawer_cabinet"]
        travel = L["stop"]["travel"]
        self.assertGreaterEqual(clearance(body.vertices, keys_f, (0, -travel + 0.02, 0)), -1e-3)
        self.assertLess(clearance(body.vertices, keys_f, (0, -travel - 0.5, 0)), 0)  # stopped
        # Without the keys the drawer slides all the way out (no other obstruction).
        for t in np.linspace(travel, L["drawer"]["depth"] + 5, 6):
            self.assertGreaterEqual(clearance(body.vertices, cab_f, (0, -t, 0)), L["clearance"] - TOL, t)
        # Keys fit their pockets: they rest on the ledge, with side clearance.
        self.assertGreaterEqual(clearance(keys.vertices, cab_f), -1e-3)
        above_ledge = lambda v: v[:, 2] > L["cabinet"]["ceiling"] + 1.2
        self.assertGreaterEqual(clearance(keys.vertices, cab_f, keep=above_ledge), G.key_clearance(p) * 0.6)
        self.assertLess(clearance(keys.vertices, cab_f, (0, 0, -0.3)), 0)  # supported by the ledge

    def test_no_retention_lets_the_drawer_out(self):
        p = design(front_stop="none")
        P = parts(p)
        self.assertNotIn("drawer_01_stop", P)
        body, _ = P["drawer_01_body"]
        _, cab_f = P["drawer_cabinet"]
        L = drawer_layout(p)
        self.assertAlmostEqual(L["stop"]["travel"], L["drawer"]["depth"])
        for t in np.linspace(1, L["drawer"]["depth"] + 5, 6):
            self.assertGreaterEqual(clearance(body.vertices, cab_f, (0, -t, 0)), L["clearance"] - TOL)


class DrawerHandleTests(unittest.TestCase):
    def test_recessed_pull_is_cut_into_the_front(self):
        p = design(handle="recessed")
        L = drawer_layout(p)
        _, body_f = parts(p)["drawer_01_body"]
        hd, dr = L["handle"], L["drawer"]
        z = hd["top"] - 0.5
        inside_pull = np.array([[0.0, dr["y_panel_front"] + hd["depth"] - 0.3, z]])
        behind_pull = np.array([[0.0, dr["y_panel_front"] + hd["depth"] + 0.5, z]])
        self.assertGreater(body_f(inside_pull)[0], 0)  # air: finger space
        self.assertLess(body_f(behind_pull)[0], 0)  # material: panel stays closed

    def test_handle_styles_and_dimensions(self):
        for handle in ("notch", "none"):
            p = design(handle=handle, handle_width=24, handle_height=8)
            field, bounds, hints = G.drawer_body_field(p)
            L = drawer_layout(p)
            probe = np.array([[0.0, (L["drawer"]["y_panel_front"] + L["drawer"]["y_panel_back"]) / 2,
                               L["panel"]["z1"] - 1.0]])
            self.assertEqual(field(probe)[0] > 0, handle == "notch", handle)


class DrawerPullTabTests(unittest.TestCase):
    def test_pull_tab_stands_out_and_prints_without_support(self):
        p = design()
        L = drawer_layout(p)
        hd, dr = L["handle"], L["drawer"]
        self.assertEqual(hd["type"], "pull")
        mesh, body_f = parts(p)["drawer_01_body"]
        yf, top, proj = dr["y_panel_front"], hd["top"], hd["projection"]
        self.assertGreater(proj, 5.0)
        # Solid near the tip, air under the 45-degree underside (finger room).
        self.assertLess(body_f(np.array([[0.0, yf - proj + 0.5, top - 0.5]]))[0], 0)
        self.assertGreater(body_f(np.array([[0.0, yf - proj + 0.5, top - hd["height"] + 1.0]]))[0], 0)
        self.assertAlmostEqual(float(mesh.vertices[:, 1].min()), yf - proj, delta=0.05)
        # Drawer printed on its floor: no face of the tab points down by more than 45 degrees.
        v, t = np.asarray(mesh.vertices, float), np.asarray(mesh.triangles)
        n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        area = np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1) / 2
        tab = v[t].max(axis=1)[:, 1] < yf - 0.2
        self.assertGreater(area[tab].sum(), 100)
        # Only mesher specks where the rounded ends meet the slope (< 1 mm^2).
        self.assertLess(float(area[tab & (n[:, 2] < -0.75)].sum()), 1.0)

    def test_short_fronts_keep_a_printable_tip(self):
        p = design(handle_height=6, pull_projection=15)
        hd = drawer_layout(p)["handle"]
        self.assertLessEqual(hd["projection"], hd["height"] - 2.0 + 1e-9)


class DrawerStackingTests(unittest.TestCase):
    """Cabinets stack: the rails on top of one slide into the grooves under the next."""

    def setUp(self):
        self.p = design()
        self.L = drawer_layout(self.p)
        self.mesh, self.field = parts(self.p)["drawer_cabinet"]
        self.H = self.p["height_z"]

    def upper(self, dx=0.0, dy=0.0, dz=0.0):
        offset = np.array([dx, dy, self.H + dz])
        return lambda v: self.field(v - offset)

    def rail_vertices(self):
        v = np.asarray(self.mesh.vertices, float)
        return v[v[:, 2] > self.H + 0.05]

    def test_rails_on_top_and_grooves_underneath(self):
        st = self.L["stack"]
        self.assertEqual(len(st["rails_x"]), 2)
        for xr in st["rails_x"]:
            self.assertLess(self.field(np.array([[xr, 0.0, self.H + 1.0]]))[0], 0)  # rail
            self.assertGreater(self.field(np.array([[xr, 0.0, 1.0]]))[0], 0)  # groove
        self.assertAlmostEqual(float(self.mesh.vertices[:, 2].max()), self.H + STACK_RAIL_HEIGHT, delta=0.05)
        self.assertGreaterEqual(self.L["cabinet"]["floor"], st["groove_depth"] + 1.2 - 1e-9)

    def test_a_stacked_cabinet_fits_with_clearance(self):
        rails = self.rail_vertices()
        gap = self.L["stack"]["clearance"] / math.sqrt(2)
        self.assertGreater(float(self.upper()(rails).min()), gap - TOL)

    def test_the_joint_locks_sideways_upward_and_at_the_front(self):
        rails = self.rail_vertices()
        c = self.L["stack"]["clearance"]
        # Pushed back against the groove ends, it cannot move sideways, lift
        # off or go further back.
        for shift in ({"dx": 2 * c + 0.3}, {"dx": -(2 * c + 0.3)}, {"dz": c + 0.5}, {"dy": c + 0.3}):
            self.assertLess(float(self.upper(**shift)(rails).min()), 0, shift)
        # Sliding forward along the rails is how it comes off (and goes on).
        self.assertGreater(float(self.upper(dy=-20.0)(rails).min()), 0)

    def test_fronts_line_up_when_stacked(self):
        st = self.L["stack"]
        self.assertAlmostEqual(st["rail_front"] - st["groove_front"], st["clearance"])

    def test_cabinet_prints_on_its_back_without_overhangs(self):
        items = dict(collect_target_meshes(self.p))
        mesh = items["Drawer_Cabinet"]
        v, t = np.asarray(mesh.vertices, float), np.asarray(mesh.triangles)
        n = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        area = np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1) / 2
        # Downward faces off the bed: only the 0.3 mm steps at the groove ends
        # (plus the back fillets' first millimetres, which start on the bed).
        down = (n[:, 2] < -0.75) & (v[t].min(axis=1)[:, 2] > 4.0)
        st = self.L["stack"]
        allowance = len(st["rails_x"]) * (st["base"] + 2 * (st["clearance"] + st["groove_depth"])) * 0.3 + 3.0
        self.assertLess(float(area[down].sum()), allowance)

    def test_every_part_exports_cleanly(self):
        for name, (box, drawer) in CONFIGS.items():
            for part, mesh in collect_target_meshes(design(box, **drawer)):
                with tempfile.TemporaryDirectory() as folder:
                    write_binary_stl(Path(folder) / "p.stl", mesh)  # raises on float32 slivers
                self.assertTrue(topology_report(mesh)["closed"], (name, part))

    def test_stacking_can_be_switched_off(self):
        p = design(stackable=False)
        L = drawer_layout(p)
        self.assertIsNone(L["stack"])
        self.assertEqual(L["cabinet"]["floor"], p["floor_thickness"])
        field, bounds, _ = G.cabinet_field(p)
        self.assertGreater(field(np.array([[self.L["stack"]["rails_x"][0], 0.0, p["height_z"] + 1.0]]))[0], 0)


class DrawerExportTests(unittest.TestCase):
    def test_collects_named_parts_in_print_poses(self):
        items = collect_target_meshes(design())
        self.assertEqual([n for n, _ in items], ["Drawer_Cabinet", "Drawer_01_Body", "Drawer_01_Stop"])
        for name, mesh in items:
            self.assertAlmostEqual(mesh.bounds_mm["min"][2], 0.0, places=3, msg=name)
        cabinet = dict(items)["Drawer_Cabinet"]
        self.assertAlmostEqual(cabinet.bounds_mm["size"][2], 80.0, places=2)  # on its back
        assembled = collect_target_meshes(design(), assembled=True)
        # Assembled: the box height plus the stacking rails on top.
        self.assertAlmostEqual(dict(assembled)["Drawer_Cabinet"].bounds_mm["size"][2],
                               40.0 + STACK_RAIL_HEIGHT, places=2)
        no_keys = collect_target_meshes(design(front_stop="none"))
        self.assertEqual([n for n, _ in no_keys], ["Drawer_Cabinet", "Drawer_01_Body"])

    def test_stl_and_3mf_files(self):
        items = collect_target_meshes(design())
        with tempfile.TemporaryDirectory() as folder:
            stl = Path(folder) / "body.stl"
            write_binary_stl(stl, items[1][1], header_name="OrcaBoxStudio:Drawer_01_Body")
            count = int.from_bytes(stl.read_bytes()[80:84], "little")
            self.assertEqual(count, len(items[1][1].triangles))
            path = Path(folder) / "drawers.3mf"
            write_orca_3mf(path, items, params=design(), host_config={})
            with zipfile.ZipFile(path) as archive:
                model = archive.read("3D/3dmodel.model").decode("utf-8")
            for name in ("Drawer_Cabinet", "Drawer_01_Body", "Drawer_01_Stop"):
                self.assertIn(name, model)

    def test_editable_cad_export_refuses_drawers(self):
        from box_studio.cad_export import build_cad_model

        with self.assertRaises(ValueError) as caught:
            build_cad_model(design())
        message = str(caught.exception)
        for catalog in TRANSLATIONS.values():
            self.assertIn("msg::" + message, catalog)

    def test_export_target_kit_is_refused(self):
        with self.assertRaises(ValueError):
            collect_target_meshes(design(), target="fit_test_kit")


class DrawerUiTests(unittest.TestCase):
    def test_panel_strings_are_in_every_language_pack(self):
        from box_studio.studio_ui import get_studio_html

        html = get_studio_html()
        self.assertIn('id="card-drawers"', html)
        # The cabinet is its own model: a gallery filter and a Construction style.
        self.assertIn('data-cat="drawers"', html)
        self.assertIn('value="drawer_cabinet"', html)
        # Numeric drawer settings use the slider + number rows of the Construction card.
        ranges = re.findall(r'data-drawer-range="(\w+)"', html)
        numbers = re.findall(r'<input class="ctrl-num" data-drawer="(\w+)"', html)
        self.assertEqual(sorted(ranges), sorted(numbers))
        self.assertGreaterEqual(len(ranges), 13)
        block = html[html.index("const DRAWER_TEXT = {"):html.index("const drawerText")]
        english = re.findall(r':\s*\[\s*"((?:[^"\\]|\\.)*)"', block)
        self.assertGreater(len(english), 30)
        for code, catalog in TRANSLATIONS.items():
            for text in english:
                text = json.loads('"' + text + '"')
                self.assertIn("ui:drawers::" + text, catalog, (code, text))


    def test_gallery_cabinets_are_valid_and_translated(self):
        from box_studio.drawer_system import drawer_gallery

        items = drawer_gallery(normalize_params)
        self.assertGreaterEqual(len(items), 6)
        self.assertEqual(len({item["id"] for item in items}), len(items))
        for item in items:
            p = item["params"]
            self.assertTrue(drawer_system_active(p), item["id"])
            self.assertEqual(validate_params(p), [], item["id"])
            for code, catalog in TRANSLATIONS.items():
                self.assertIn("ui:drawers::" + item["name_en"], catalog, (code, item["name_en"]))


GRID = ({"width_x": 130, "depth_y": 80, "height_z": 70}, {"rows": 2, "columns": 2, "compartments_x": 2})
ASYM = ({"width_x": 130, "depth_y": 80, "height_z": 70},
        {"layout": [{"height": 1, "columns": [1, 2]}, {"height": 1.6, "columns": [1]}]})


def grid_parts(box, drawer):
    p = design(box, **drawer)
    key = "grid:" + json.dumps(p, sort_keys=True)
    if key not in _CACHE:
        L = drawer_layout(p)
        result = {"drawer_cabinet": G.cabinet_field(p)}
        for item in L["drawers"]:
            result[f"body{item['index']}"] = G.drawer_body_field(p, item["index"])
            result[f"stop{item['index']}"] = G.stop_keys_field(p, item["index"])
        _CACHE[key] = {k: (mesh_field(*v, k), v[0]) for k, v in result.items()}
    return p, _CACHE[key]


class DrawerArrangementTests(unittest.TestCase):
    def test_layout_normalization(self):
        d = normalize_drawer_system({"rows": 3, "columns": 2})
        self.assertEqual([len(r["columns"]) for r in d["layout"]], [2, 2, 2])
        d = normalize_drawer_system({"layout": [{"height": 2, "columns": [1, 3]}, {"columns": []}, "bad"]})
        self.assertEqual(d["layout"], [{"height": 2.0, "columns": [1.0, 3.0]}, {"height": 1.0, "columns": [1.0]}])
        self.assertEqual((d["rows"], d["columns"]), (2, 2))
        d = normalize_drawer_system({"rows": 6, "columns": 6})
        self.assertEqual(sum(len(r["columns"]) for r in d["layout"]), 16)

    def test_bays_and_fronts_never_overlap(self):
        for box, drawer in (GRID, ASYM):
            p = design(box, **drawer)
            L = drawer_layout(p)
            self.assertEqual(validate_drawer_system(p), [])
            fronts = []
            for item in L["drawers"]:
                pn, xc = item["panel"], item["x_center"]
                fronts.append((xc - pn["left"], xc + pn["right"], pn["z0"], pn["z1"]))
                self.assertGreaterEqual(item["bay"]["x0"], -box["width_x"] / 2 + L["cabinet"]["side"] - 1e-9)
            for i, a in enumerate(fronts):
                for b in fronts[i + 1:]:
                    gap = max(b[0] - a[1], a[0] - b[1], b[2] - a[3], a[2] - b[3])
                    self.assertGreaterEqual(gap, 1.0, (a, b))
            widths = [round(i["drawer"]["inner_width"], 3) for i in L["drawers"]]
            if drawer is ASYM[1]:
                self.assertGreater(widths[1], widths[0] * 1.8)  # 1:2 columns
                self.assertGreater(L["drawers"][2]["drawer"]["inner_height"], L["drawers"][0]["drawer"]["inner_height"])

    def test_export_names_for_every_drawer(self):
        from box_studio.drawer_system import active_drawer_parts

        names = [n for _, n in active_drawer_parts(design(GRID[0], **GRID[1]))]
        self.assertEqual(names[:3], ["Drawer_Cabinet", "Drawer_01_Body", "Drawer_01_Stop"])
        self.assertEqual(names[-1], "Drawer_04_Stop")
        self.assertEqual(len(names), 9)

    def test_every_drawer_slides_independently_without_collisions(self):
        for box, drawer in (GRID, ASYM):
            p, P = grid_parts(box, drawer)
            L = drawer_layout(p)
            c = L["clearance"]
            _, cab_f = P["drawer_cabinet"]
            bodies = [(P[f"body{i['index']}"], i) for i in L["drawers"]]
            for (mesh, field), item in bodies:
                self.assertTrue(topology_report(mesh)["closed"])
                travel = item["stop"]["travel"]
                for t in (0.5, travel / 2, travel):
                    self.assertGreaterEqual(clearance(mesh.vertices, cab_f, (0, -t, 0)), c - TOL, (item["index"], t))
                    for (other, other_f), o in bodies:
                        if o["index"] != item["index"]:
                            self.assertGreater(clearance(mesh.vertices, other_f, (0, -t, 0)), 0.3, (item["index"], o["index"], t))
                keys_mesh, keys_f = P[f"stop{item['index']}"]
                self.assertLess(clearance(mesh.vertices, keys_f, (0, -travel - 0.5, 0)), 0)
                self.assertGreaterEqual(clearance(keys_mesh.vertices, cab_f), -1e-3)

    def test_compartment_dividers(self):
        p, P = grid_parts(*GRID)
        L = drawer_layout(p)
        item = L["drawers"][0]
        _, body_f = P["body1"]
        dr = item["drawer"]
        mid = np.array([[item["x_center"], (dr["y_panel_back"] + dr["y_rear"]) / 2, dr["z_bottom"] + dr["floor"] + 3]])
        self.assertLess(body_f(mid)[0], 0)  # divider wall at the centre
        beside = mid + [dr["inner_width"] / 4, 0, 0]
        self.assertGreater(body_f(beside)[0], 0)  # open compartment

    def test_validation_names_the_drawer(self):
        p = design({"width_x": 130, "depth_y": 80, "height_z": 70},
                   layout=[{"height": 1, "columns": [1, 0.2, 1]}])
        errors = validate_drawer_system(p)
        self.assertIn("Drawer 2: the cabinet is too narrow for a drawer; increase the width.", errors)


if __name__ == "__main__":
    unittest.main()
