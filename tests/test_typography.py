"""Typography & Graphics Studio: fonts, outlines, face merge, controller and UI."""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from box_studio.typography import (  # noqa: E402
    MAX_OBJECTS,
    apply_design_objects,
    layout_text,
    mesh_volume_cm3,
    normalize_design_objects,
    font_preview,
)
from box_studio.typography_fonts import FontRegistry, bundled_faces, read_font_bytes, Font  # noqa: E402
from box_studio.typography_geometry import (  # noqa: E402
    build_artwork,
    mesh_is_closed,
    signed_area,
    triangulate,
)
from box_studio.studio_ui import get_studio_html  # noqa: E402


def cube(w=80.0, d=50.0, h=30.0):
    V = np.array([[x, y, z] for z in (0, h) for y in (-d / 2, d / 2) for x in (-w / 2, w / 2)], float)
    T = np.array([(0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
                  (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5)])
    tri = V[T]
    N = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    N /= np.linalg.norm(N, axis=1)[:, None]
    return SimpleNamespace(vertices=V, triangles=T, face_normals=N)


def tube(R=30.0, r=27.0, h=60.0, n=128):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    V = np.array([[rad * np.cos(t), rad * np.sin(t), z] for rad in (R, r) for z in (0, h) for t in a])
    o = lambda ring, i: ring * n + i % n  # noqa: E731
    T = []
    for i in range(n):
        T += [(o(0, i), o(0, i + 1), o(1, i + 1)), (o(0, i), o(1, i + 1), o(1, i))]
        T += [(o(2, i), o(3, i + 1), o(2, i + 1)), (o(2, i), o(3, i), o(3, i + 1))]
        T += [(o(1, i), o(1, i + 1), o(3, i + 1)), (o(1, i), o(3, i + 1), o(3, i))]
        T += [(o(0, i), o(2, i + 1), o(0, i + 1)), (o(0, i), o(2, i), o(2, i + 1))]
    T = np.array(T)
    tri = V[T]
    N = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    N /= np.linalg.norm(N, axis=1)[:, None]
    return SimpleNamespace(vertices=V, triangles=T, face_normals=N, interface_error_mm=0.0)


def registry():
    return FontRegistry(user_font_dir=None, cache_path=None, scan_system=False)


class FontTests(unittest.TestCase):
    def test_bundled_roboto_parses_with_kerning(self):
        faces = bundled_faces()
        self.assertEqual({f["style"] for f in faces}, {"Regular", "Bold"})
        font = Font(read_font_bytes(faces[0]["path"]), 0)
        a, v = font.glyph_index(ord("A")), font.glyph_index(ord("V"))
        self.assertGreater(a, 0)
        self.assertLess(font.kerning(a, v), 0)
        self.assertTrue(font.glyph_path(font.glyph_index(ord("O"))))

    def test_layout_reports_missing_characters(self):
        obj = normalize_design_objects([{"text": "AB\u0f00", "size": 10}])[0]
        layout = layout_text(obj, registry(), 0.05)
        self.assertIn("\u0f00", layout.missing)
        self.assertTrue(layout.loops)

    def test_font_preview_returns_svg_path(self):
        pv = font_preview("Roboto", "Aa", False, False, registry())
        self.assertTrue(pv["d"].startswith("M"))
        self.assertEqual(len(pv["box"]), 4)


class OutlineTests(unittest.TestCase):
    def test_letter_o_keeps_its_hole(self):
        obj = normalize_design_objects([{"text": "O", "size": 12}])[0]
        art = build_artwork(layout_text(obj, registry(), 0.05).loops)
        self.assertEqual(len(art.regions), 1)
        self.assertEqual(len(art.regions[0].holes), 1)

    def test_triangulation_area_matches_polygon_with_hole(self):
        outer = np.array([[0, 0], [10, 0], [10, 10], [0, 10]], float)
        hole = np.array([[3, 3], [3, 7], [7, 7], [7, 3]], float)
        P = np.vstack([outer, hole])
        tris = np.asarray(triangulate(P, list(range(4)), [list(range(4, 8))]))
        a = P[tris]
        e1, e2 = a[:, 1] - a[:, 0], a[:, 2] - a[:, 0]
        area = 0.5 * np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]).sum()
        self.assertAlmostEqual(area, abs(signed_area(outer)) - abs(signed_area(hole)), places=6)


class MergeTests(unittest.TestCase):
    def setUp(self):
        self.mesh = cube()
        self.base_volume = mesh_volume_cm3(self.mesh.vertices, self.mesh.triangles)

    def merge(self, **obj):
        objs = normalize_design_objects([{"text": "Box 08", "size": 6, "normal": [0, -1, 0], **obj}])
        return apply_design_objects(self.mesh, "base", objs, registry(), 0.4)

    def test_emboss_engrave_and_inlay_stay_closed(self):
        volumes = {}
        for op in ("emboss", "engrave", "inlay"):
            V, T, _N, inlays, reports, _overlays = self.merge(operation=op, separate=False)
            self.assertTrue(reports[0].ok, (op, reports[0].code))
            self.assertTrue(mesh_is_closed(T, len(V)), op)
            volumes[op] = mesh_volume_cm3(V, T) - self.base_volume
            if op == "inlay":
                self.assertEqual(len(inlays), 1)
                iV, iT = inlays[0][1], inlays[0][2]
                self.assertTrue(mesh_is_closed(iT, len(iV)))
                self.assertAlmostEqual(mesh_volume_cm3(iV, iT), -volumes[op], places=4)
        self.assertGreater(volumes["emboss"], 0)
        self.assertLess(volumes["engrave"], 0)

    def test_separate_emboss_leaves_the_body_and_adds_a_part(self):
        V, T, _N, inlays, reports, _overlays = self.merge(operation="emboss", depth=1.0)
        self.assertTrue(reports[0].ok, reports[0].code)
        self.assertEqual(len(T), len(self.mesh.triangles))
        self.assertAlmostEqual(mesh_volume_cm3(V, T), self.base_volume, places=6)
        self.assertEqual(len(inlays), 1)
        iV, iT = inlays[0][1], inlays[0][2]
        self.assertTrue(mesh_is_closed(iT, len(iV)))
        self.assertGreater(mesh_volume_cm3(iV, iT), 0)
        self.assertGreaterEqual(float(-iV[:, 1].min()), 25 - 1e-6)  # stands on the front face (y = -25)
        self.assertAlmostEqual(float(-iV[:, 1].min()), 26.0, places=4)

    def test_text_off_the_face_is_reported_not_raised(self):
        V, T, _N, _inl, reports, _ov = self.merge(u=300)
        self.assertFalse(reports[0].ok)
        self.assertEqual(len(T), len(self.mesh.triangles))

    def test_engraving_never_breaks_through_a_thin_wall(self):
        thin = cube(80, 1.5, 30)
        objs = normalize_design_objects([{"text": "THIN", "size": 6, "normal": [0, -1, 0],
                                          "operation": "engrave", "depth": 3}])
        V, T, _N, _inl, reports, _ov = apply_design_objects(thin, "base", objs, registry(), 0.4)
        rep = reports[0]
        self.assertTrue(rep.ok, rep.code)
        self.assertLessEqual(rep.depth_used, 1.5 - 0.6 + 1e-6)
        self.assertTrue(any("depth_capped" in str(w) for w in rep.warnings) or rep.depth_used < 3)
        self.assertTrue(mesh_is_closed(T, len(V)))


    def test_raised_text_on_the_bed_face_is_flagged(self):
        from box_studio.typography import bed_normal_for, _mesh_data

        def flip(m):  # lid-style print pose: mirrored in Z, dropped to the bed
            v = np.asarray(m.vertices, float).copy()
            v[:, 2] *= -1
            v[:, 2] -= v[:, 2].min()
            return _mesh_data(v, np.asarray(m.triangles)[:, [0, 2, 1]], m.part)

        np.testing.assert_allclose(bed_normal_for(flip), [0, 0, 1], atol=1e-9)
        codes = {}
        for normal in ([0, 0, 1], [0, -1, 0]):
            objs = normalize_design_objects([{"text": "TOP", "size": 6, "normal": normal}])
            *_rest, reports, _ov = apply_design_objects(self.mesh, "lid", objs, registry(), 0.4, [0, 0, 1])
            codes[tuple(normal)] = [w["code"] for w in reports[0].warnings]
        self.assertIn("bed_face", codes[(0, 0, 1)])
        self.assertNotIn("bed_face", codes[(0, -1, 0)])


class RegistryTests(unittest.TestCase):
    def test_unreadable_font_files_are_not_cached_as_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "fonts"
            folder.mkdir()
            font = folder / "Later.ttf"
            font.write_bytes(read_font_bytes(bundled_faces()[0]["path"]))
            from box_studio import typography_fonts

            original = typography_fonts.scan_font_file

            def denied(path):
                raise PermissionError("audit permission required")

            typography_fonts.scan_font_file = denied
            try:
                FontRegistry(user_font_dir=folder, cache_path=Path(tmp) / "index.json").faces()
            finally:
                typography_fonts.scan_font_file = original
            index = Path(tmp) / "index.json"
            self.assertNotIn(str(font), json.loads(index.read_text())["files"])
            FontRegistry(user_font_dir=folder, cache_path=index).faces()
            self.assertTrue(json.loads(index.read_text())["files"][str(font)]["faces"])


class NormalizeTests(unittest.TestCase):
    def test_values_are_clamped_and_count_is_limited(self):
        objs = normalize_design_objects([{"text": "x", "size": 9999, "depth": -1, "normal": [0, 0, 5]}] * 50)
        self.assertEqual(len(objs), MAX_OBJECTS)
        self.assertEqual(objs[0]["size"], 200)
        self.assertEqual(objs[0]["depth"], 0.2)
        self.assertEqual(objs[0]["normal"], [0, 0, 1])
        self.assertEqual(len({o["id"] for o in objs}), MAX_OBJECTS)


class ControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = cls.tmp.name
        from box_studio import plugin_main

        cls.pm = plugin_main
        cls.controller = plugin_main.BoxStudioController()
        cls.controller.get_export_dir = lambda: Path(tempfile.mkdtemp(dir=cls.tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_message(self, msg):
        out = []
        self.controller.handle_message(msg, out.append)
        worker = getattr(self.controller, "_last_worker", None)
        if worker is not None:
            worker.join(180)
        return out

    def params(self):
        p = self.controller.current_params()
        p["design_objects"] = [
            {"id": "t1", "text": "ORCA", "operation": "emboss", "normal": [0, -1, 0], "part": "base", "size": 6},
            {"id": "t2", "text": "v2", "operation": "inlay", "normal": [0, 0, 1], "part": "lid", "size": 5},
        ]
        return p

    def test_empty_design_objects_keep_the_legacy_geometry_key(self):
        p = self.controller.current_params()
        p.pop("design_objects", None)
        key_without = self.controller._geometry_key(self.controller.normalize(p))
        p["design_objects"] = []
        self.assertEqual(key_without, self.controller._geometry_key(self.controller.normalize(p)))

    def test_preview_carries_overlays_and_reports(self):
        out = self.run_message({"type": "preview", "params": self.params(), "request_id": 7})
        result = [m for m in out if m["type"] == "preview_result"][-1]
        self.assertTrue(result["ok"], result.get("message"))
        reports = {r["id"]: r for r in result["design_reports"]}
        self.assertTrue(reports["t1"]["ok"] and reports["t2"]["ok"])
        roles = [m.get("role") for m in result["meshes"]]
        self.assertEqual(roles.count("inlay"), 2)  # separate raised text + inlay

    def test_3mf_export_puts_inlay_on_second_filament(self):
        out = self.run_message({"type": "export_file", "params": self.params(), "format": "3mf"})
        result = out[-1]
        self.assertTrue(result["ok"], result.get("message"))
        with zipfile.ZipFile(result["paths"][0]) as z:
            model = z.read("3D/3dmodel.model").decode()
            settings = z.read("Metadata/model_settings.config").decode()
        self.assertIn("<components>", model)
        self.assertGreaterEqual(model.count("<components>"), 2)  # base raised text + lid inlay
        self.assertRegex(settings, r'key="extruder" value="2"')

    def test_stl_export_keeps_text_inside_its_part_file(self):
        out = self.run_message({"type": "export_file", "params": self.params(), "format": "stl"})
        result = out[-1]
        self.assertTrue(result["ok"], result.get("message"))
        names = [Path(x).name for x in result["paths"]]
        self.assertFalse([n for n in names if "inlay" in n or "text" in n], names)
        self.assertIn("Export 3MF to print it in a second filament.", result["message"])

    def test_curved_engraving_is_a_negative_part_in_3mf_and_left_out_of_stl(self):
        p = self.controller.current_params()
        p.update(width_x=120, depth_y=100, height_z=50, corner_radius=20)
        a = -np.pi / 4
        anchor = [40 + 20 * np.cos(a), -30 + 20 * np.sin(a), 30]
        p["design_objects"] = [{"id": "c1", "text": "ENG", "size": 5, "operation": "engrave", "part": "base",
                                "normal": [0.7071, -0.7071, 0], "anchor": anchor,
                                "anchor_normal": [np.cos(a), np.sin(a), 0]}]
        out = self.run_message({"type": "export_file", "params": p, "format": "3mf"})
        self.assertTrue(out[-1]["ok"], out[-1].get("message"))
        with zipfile.ZipFile(out[-1]["paths"][0]) as z:
            settings = z.read("Metadata/model_settings.config").decode()
        self.assertIn('subtype="negative_part"', settings)
        out = self.run_message({"type": "export_file", "params": p, "format": "stl"})
        self.assertTrue(out[-1]["ok"], out[-1].get("message"))
        self.assertIn("STL cannot cut engraving into a curved surface", out[-1]["message"])

    def test_fonts_never_read_the_system_font_folders(self):
        # OrcaSlicer's plugin sandbox asks permission for each file outside the
        # plugin's storage, so the plugin must not scan installed fonts itself.
        from box_studio import typography_fonts

        calls = []
        original = typography_fonts.system_font_dirs
        typography_fonts.system_font_dirs = lambda *a: calls.append(a) or []
        try:
            self.run_message({"type": "rescan_fonts"})
            time.sleep(0.5)
        finally:
            typography_fonts.system_font_dirs = original
        self.assertFalse(calls)
        self.assertFalse(self.controller.ensure_fonts().scan_system)

    def test_batch_font_import_acks_each_file_and_skips_bad_ones(self):
        import base64

        data = base64.b64encode(read_font_bytes(bundled_faces()[0]["path"])).decode()
        fonts_dir = Path(tempfile.mkdtemp(dir=self.tmp.name))
        self.controller.get_fonts_dir = lambda: fonts_dir
        out = []
        self.controller.handle_message({"type": "import_font", "batch": True, "name": "Batch.ttf", "data": data}, out.append)
        self.controller.handle_message({"type": "import_font", "batch": True, "name": "bad.ttf", "data": "AAAA"}, out.append)
        self.assertEqual([(m["type"], m["ok"]) for m in out], [("font_import_ack", True), ("font_import_ack", False)])
        self.assertTrue((fonts_dir / "Batch.ttf").exists())
        del self.controller.get_fonts_dir

    def test_font_import_rejects_non_font_files(self):
        out = []
        self.controller.handle_message({"type": "import_font", "name": "x.txt", "data": ""}, out.append)
        self.assertTrue(out and not out[-1].get("ok", True))


class CurvedSurfaceTests(unittest.TestCase):
    A = 0.3

    def curved(self, operation, separate=True, text="JAR 42"):
        from box_studio.typography import decorate_part

        a = self.A
        objs = normalize_design_objects([{
            "text": text, "size": 8, "operation": operation, "separate": separate, "depth": 1.0,
            "anchor": [30 * np.cos(a), 30 * np.sin(a), 30], "anchor_normal": [np.cos(a), np.sin(a), 0],
            "normal": [0, -1, 0],
        }])
        return decorate_part(tube(), "base", objs, 0.42)

    def test_text_wraps_around_a_cylinder_as_a_closed_solid(self):
        from box_studio.typography_surface import map_text

        m = tube()
        obj = normalize_design_objects([{"text": "JAR 42", "size": 8}])[0]
        art = build_artwork(layout_text(obj, registry()).loops)
        a = self.A
        ct = map_text(m.vertices, m.triangles, m.face_normals, art, [30 * np.cos(a), 30 * np.sin(a), 30],
                      [np.cos(a), np.sin(a), 0], measure_thickness=True)
        self.assertEqual(ct.surface.kind, "cylinder")
        self.assertAlmostEqual(ct.surface.radius, 30.0, delta=0.2)
        self.assertAlmostEqual(ct.thickness, 3.0, delta=0.2)
        sV, sT = ct.solid(0.8, -0.3)
        self.assertTrue(mesh_is_closed(sT, len(sV)))
        r = np.hypot(sV[:, 0], sV[:, 1])
        self.assertGreater(r.min(), 29.5)
        self.assertLess(r.max(), 30.9)

    def test_raised_inlay_and_engraved_text_on_a_curved_face(self):
        for op, sep, subtype in (("emboss", True, "normal_part"), ("inlay", True, "normal_part"),
                                 ("engrave", True, "negative_part")):
            d = self.curved(op, sep)
            r = d.design_reports[0]
            self.assertTrue(r["ok"], (op, r))
            self.assertEqual((r["surface"] or {}).get("kind"), "cylinder")
            self.assertEqual(len(d.inlays), 1)
            name, piece, _ = d.inlays[0]
            self.assertEqual(getattr(piece, "subtype", "normal_part"), subtype)
            self.assertTrue(mesh_is_closed(piece.triangles, len(piece.vertices)))

    def test_merged_raised_text_on_a_curved_face_joins_the_body(self):
        d = self.curved("emboss", separate=False)
        self.assertTrue(d.design_reports[0]["ok"])
        self.assertFalse(d.inlays)
        self.assertGreater(len(d.triangles), len(tube().triangles))

    def test_text_that_wraps_all_the_way_round_is_refused(self):
        d = self.curved("emboss", text="WRAPPED ALL THE WAY AROUND THIS LITTLE TUBE AND BEYOND")
        r = d.design_reports[0]
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "wraps_around")

    def test_jar_side_text(self):
        from box_studio.threaded_geometry import container_mesh, generate_tc_part, tc_layout, validate_tc
        from box_studio.threaded_schema import TC_DEFAULTS

        p = dict(TC_DEFAULTS)
        p.update(body_text="JAM", body_shape="round")
        errors, warnings = validate_tc(p)
        self.assertFalse(errors)
        self.assertFalse(warnings)
        base = container_mesh(tc_layout(p))
        part = generate_tc_part(p, "container")
        self.assertGreater(part.volume_cm3, base.volume_cm3)


class ShapeTests(unittest.TestCase):
    def shape(self, **kw):
        raw = {"kind": "shape", "normal": [0, -1, 0]}
        raw.update(kw)
        return normalize_design_objects([raw])[0]

    def test_every_built_in_shape_lays_out_at_its_size(self):
        from box_studio.typography import layout_object
        from box_studio.typography_shapes import SHAPES

        for name in SHAPES:
            if name == "custom":
                continue
            o = self.shape(shape=name, size=10, shape_height=6)
            box = layout_object(o).box
            self.assertAlmostEqual(box[2] - box[0], 10.0, delta=0.05, msg=name)

    def test_staggered_hexagons_keep_the_gap_and_stay_inside_the_area(self):
        from box_studio.typography import layout_object

        o = self.shape(shape="hexagon", size=5, pattern="staggered", gap=1.5, area_width=40, area_height=30)
        loops = layout_object(o).loops
        self.assertGreater(len(loops), 20)
        pts = np.vstack(loops)
        self.assertLessEqual(np.abs(pts[:, 0]).max(), 20 + 1e-6)
        self.assertLessEqual(np.abs(pts[:, 1]).max(), 15 + 1e-6)
        centres = np.array([l.mean(axis=0) for l in loops])
        d = np.linalg.norm(centres[:, None] - centres[None], axis=2)
        np.fill_diagonal(d, np.inf)
        self.assertAlmostEqual(float(d.min()), 6.5, delta=0.05)  # flats 5 + gap 1.5

    def test_lattice_turns_the_shapes_into_holes(self):
        o = self.shape(shape="circle", size=4, pattern="grid", gap=2, area_width=30, area_height=20, invert=True)
        art = build_artwork(__import__("box_studio.typography", fromlist=["x"]).layout_object(o).loops)
        self.assertEqual(len(art.loops), 1 + 4 * 3)  # plate + 4x3 holes
        area = sum(signed_area(l) for l in art.loops)
        self.assertAlmostEqual(area, 30 * 20 - 12 * math.pi * 4, delta=6)

    def test_patterns_go_on_flat_and_curved_faces(self):
        from box_studio.typography import decorate_part

        for op in ("emboss", "engrave", "inlay"):
            o = self.shape(shape="hexagon", size=5, pattern="staggered", gap=1.2, area_width=40, area_height=20,
                           operation=op)
            d = decorate_part(cube(), "base", [o], 0.42)
            self.assertTrue(d.design_reports[0]["ok"], (op, d.design_reports[0]))
            self.assertTrue(mesh_is_closed(d.triangles, len(d.vertices)))
        a = 0.3
        o = self.shape(shape="circle", size=3, pattern="staggered", gap=1, area_width=30, area_height=20,
                       area_shape="ellipse", anchor=[30 * np.cos(a), 30 * np.sin(a), 30],
                       anchor_normal=[np.cos(a), np.sin(a), 0])
        d = decorate_part(tube(), "base", [o], 0.42)
        r = d.design_reports[0]
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["surface"]["kind"], "cylinder")
        name, piece, _ = d.inlays[0]
        self.assertIn("shape)", name)
        self.assertTrue(mesh_is_closed(piece.triangles, len(piece.vertices)))

    def test_imported_outlines_become_a_shape_object(self):
        from box_studio.typography import decorate_part, shape_object

        frame = [[[0, 0], [10, 0], [10, 10], [0, 10]], [[3, 3], [3, 7], [7, 7], [7, 3]]]
        o = shape_object(frame, "Frame", 15, normal=[0, -1, 0])
        self.assertEqual((o["kind"], o["shape"], o["size"], o["shape_height"]), ("shape", "custom", 15.0, 15.0))
        d = decorate_part(cube(), "base", [o], 0.42)
        self.assertTrue(d.design_reports[0]["ok"])
        self.assertEqual(d.inlays[0][0], "Frame (Base shape)")

    def test_too_many_or_no_shapes_are_reported(self):
        from box_studio.typography import decorate_part

        many = self.shape(shape="circle", size=0.5, pattern="grid", gap=0.2, area_width=300, area_height=300)
        none = self.shape(shape="circle", size=50, pattern="grid", area_width=20, area_height=20)
        d = decorate_part(cube(200, 50, 200), "base", [many, none], 0.42)
        self.assertEqual([r["code"] for r in d.design_reports], ["too_many", "pattern_empty"])

    def test_text_objects_ignore_shape_fields(self):
        o = normalize_design_objects([{"text": "A", "contours": [[[0, 0], [1, 0], [0, 1]]]}])[0]
        self.assertEqual((o["kind"], o["contours"]), ("text", None))


class UiTests(unittest.TestCase):
    def setUp(self):
        self.html = get_studio_html()
        self.script = re.search(r"<script>(.*?)</script>", self.html, re.S).group(1)

    def test_panel_and_font_browser_are_present(self):
        for element in ("card-typography", "typo-add", "typo-list", "typo-props", "typo-font-browser",
                        "typo-font-search", "typo-font-list", "typo-font-import"):
            self.assertIn(f'id="{element}"', self.html)
        self.assertIn("data-typo-add", self.html)

    def test_every_ui_string_is_in_every_language_pack(self):
        block = self.script[self.script.index("const TYPO_PT = {"):]
        block = block[: block.index("};")]
        keys = re.findall(r'^\s*"((?:[^"\\]|\\.)*)":', block, re.M)
        self.assertGreater(len(keys), 80)
        for pack in (ROOT / "src" / "box_studio" / "locales").glob("*.json"):
            translations = json.loads(pack.read_text(encoding="utf-8"))["translations"]
            missing = [k for k in keys if "ui:typography::" + k not in translations]
            self.assertFalse(missing, (pack.name, missing[:5]))

    def test_typing_text_does_not_rebuild_until_editing_ends(self):
        start = self.script.index("    area.oninput = () => {")
        handler = self.script[start:self.script.index("    };", start)]
        self.assertNotIn("requestPreview", handler)
        self.assertIn("area.onblur = applyText", self.script)

    @unittest.skipUnless(shutil.which("node"), "Node.js required for face basis")
    def test_js_face_basis_matches_python(self):
        start = self.script.index("  function typoBasis(n) {")
        end = self.script.index("  function typoFaceName(", start)
        check = """
for (const n of [[0,-1,0],[0,0,1],[1,0,0],[0,0.6,0.8]]) {
  const b = typoBasis(n);
  console.log(JSON.stringify([b.u, b.v]));
}
"""
        result = subprocess.run([shutil.which("node"), "-e", self.script[start:end] + check],
                                capture_output=True, text=True, encoding="utf-8", timeout=15, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        from box_studio.typography_geometry import face_basis

        for line, n in zip(result.stdout.strip().splitlines(), [[0, -1, 0], [0, 0, 1], [1, 0, 0], [0, 0.6, 0.8]]):
            u, v = json.loads(line)
            pu, pv = face_basis(np.array(n, float))[:2]
            np.testing.assert_allclose(u, pu, atol=1e-9)
            np.testing.assert_allclose(v, pv, atol=1e-9)


if __name__ == "__main__":
    unittest.main()
