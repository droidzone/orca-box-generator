"""Wall mounts and label holders: closed parts, real clearances, page wiring."""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from box_studio import plugin_main
from box_studio.exporters import _extract_mesh_arrays
from box_studio.locale_catalog import TRANSLATIONS
from box_studio.mesh_cleanup import export_safe
from box_studio.mesh_generator import generate_box_mesh, orient_mesh_for_print, topology_report
from box_studio.mounting import mounting_part_key, normalize_mounting
from box_studio.mounting_geometry import mount_part, mounting_parts, mounting_summary
from box_studio.schema import normalize_params
from box_studio.studio_ui import get_studio_html

CABINET = {"enabled": True, "layout": [{"height": 1, "columns": [1]}, {"height": 1, "columns": [1]}]}


def design(style="open_bin", wall="none", label="none", size=(120, 80, 60), wall_extra=None, label_extra=None, **raw):
    p = normalize_params({"style": style, "width_x": size[0], "depth_y": size[1], "height_z": size[2], **raw})
    p["mounting"] = normalize_mounting({"wall": {"type": wall, **(wall_extra or {})},
                                        "labels": {"type": label, "texts": ["M3 screws", "Nuts"], **(label_extra or {})}})
    return p


def build(p, part="base"):
    body = mount_part(generate_box_mesh(p, part), p, part)
    return body, mounting_parts(p, [body])


def surface_samples(mesh, count=700):
    tri = np.asarray(mesh.vertices, float)[mesh.triangles]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    rng = np.random.default_rng(7)
    k = rng.choice(len(area), count, p=area / area.sum())
    r = rng.random((count, 2))
    flip = r.sum(axis=1) > 1
    r[flip] = 1 - r[flip]
    return tri[k, 0] + r[:, :1] * (tri[k, 1] - tri[k, 0]) + r[:, 1:] * (tri[k, 2] - tri[k, 0])


def points_inside(mesh, points):
    """How many points lie inside the closed mesh (ray along +X)."""
    tri = np.asarray(mesh.vertices, float)[mesh.triangles]
    low, high = points.min(axis=0)[1:] - 0.01, points.max(axis=0)[1:] + 0.01
    tri = tri[((tri[:, :, 1:].min(axis=1) <= high) & (tri[:, :, 1:].max(axis=1) >= low)).all(axis=1)]
    yz, x = tri[:, :, 1:], tri[:, :, 0]
    lo, hi = yz.min(axis=1), yz.max(axis=1)
    total = 0
    for q in points + np.array([1.3e-4, 2.1e-4, 0.9e-4]):
        near = ((lo <= q[1:]) & (hi >= q[1:])).all(axis=1)
        a, b, c = yz[near, 0], yz[near, 1], yz[near, 2]
        det = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        det = np.where(np.abs(det) > 1e-14, det, np.inf)
        l1 = ((q[1] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (q[2] - a[:, 1]) * (c[:, 0] - a[:, 0])) / det
        l2 = ((b[:, 0] - a[:, 0]) * (q[2] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (q[1] - a[:, 0])) / det
        hit = (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1) & np.isfinite(det)
        xs = x[near]
        total += int(((xs[:, 0] + l1 * (xs[:, 1] - xs[:, 0]) + l2 * (xs[:, 2] - xs[:, 0]))[hit] > q[0]).sum() % 2)
    return total


class MountingTests(unittest.TestCase):
    def assert_printable(self, mesh, name, components=1):
        report = topology_report(mesh)
        self.assertTrue(report["closed"] and report["oriented"], name)
        self.assertEqual(report["components"], components, name)
        self.assertGreater(mesh.volume_cm3, 0, name)
        _extract_mesh_arrays(mesh)

    def test_every_wall_type_gives_closed_exportable_parts(self):
        expected = {"multiboard": [], "honeycomb": ["mount_connector_1"], "french_cleat": ["mount_plate", "mount_wall_rail"],
                    "screw_plate": ["mount_plate"], "screw_holes": []}
        for wall, wanted in expected.items():
            p = design(wall=wall)
            body, parts = build(p)
            self.assert_printable(orient_mesh_for_print(body, p, "base"), wall)
            names = [m.part for _, m, _ in parts]
            for part in wanted:
                self.assertIn(part, names)
            self.assertEqual(bool(names), bool(wanted))
            for name, placed, posed in parts:
                self.assert_printable(posed, name)
                self.assertAlmostEqual(posed.bounds_mm["min"][2], 0.0, places=4)
                self.assertAlmostEqual(placed.volume_cm3, posed.volume_cm3, places=2)

    def test_lidded_styles_take_a_mount_and_a_label(self):
        for style in ("lip_snap", "sliding_lid", "snap_latch", "stackable_bin", "screw_corner"):
            body, parts = build(design(style, "multiboard", "slide_in"))
            self.assert_printable(body, style)
            self.assertEqual([m.part for _, m, _ in parts], ["label_card_01"])

    def test_box_slides_down_onto_its_parts_without_touching(self):
        for wall in ("french_cleat", "honeycomb", "screw_plate"):
            body, parts = build(design(wall=wall))
            for name, placed, _ in parts[:2]:
                points = surface_samples(placed)
                for drop in (0.0, 4.0, 15.0, 40.0):
                    self.assertEqual(points_inside(body, points - [0, 0, drop]), 0, (name, drop))
            # Pulled straight off the wall, the rails or studs hold.
            hold = surface_samples(parts[0][1]) + [0, 1.5, 0]
            self.assertGreater(points_inside(body, hold), 0, wall)

    def test_cleat_hook_rests_on_the_wall_rail(self):
        _, parts = build(design(wall="french_cleat"))
        plate, rail = parts[0][1], parts[1][1]
        points = surface_samples(plate)
        self.assertEqual(points_inside(rail, points), 0)
        self.assertGreater(points_inside(rail, points - [0, 0, 1.0]), 0)  # carried
        self.assertGreater(points_inside(rail, points - [0, 1.0, 0]), 0)  # cannot be pulled off
        self.assertEqual(points_inside(rail, points + [0, 0, 10.0]), 0)  # lifts out

    def test_screw_holes_go_through_the_wall_only(self):
        p = design(wall="screw_holes", wall_extra={"screw_count": 3}, handles_enabled=False)
        plain = generate_box_mesh(p, "base")
        body, _ = build(p)
        self.assertEqual(topology_report(body)["genus"] - topology_report(plain)["genus"], 3)
        self.assertLess(body.volume_cm3, plain.volume_cm3)
        self.assertEqual(body.bounds_mm, plain.bounds_mm)

    def test_label_card_slides_in_and_is_held(self):
        body, parts = build(design(label="slide_in"))
        name, card, posed = parts[0]
        self.assertEqual(len(posed.inlays), 1)
        self.assert_printable(posed.inlays[0][1], name, topology_report(posed.inlays[0][1])["components"])
        self.assertAlmostEqual(posed.inlays[0][1].bounds_mm["min"][2], 1.0, places=3)
        points = surface_samples(card)
        text = surface_samples(card.inlays[0][1], 300)
        for lift in (0.0, 3.0, 9.0):
            self.assertEqual(points_inside(body, points + [0, 0, lift]), 0)
            self.assertEqual(points_inside(body, text + [0, 0, lift]), 0)
        self.assertGreater(points_inside(body, points - [0, 1.5, 0]), 0)  # held by the lips
        self.assertGreater(points_inside(body, points - [0, 0, 1.0]), 0)  # carried by the frame

    def test_clip_on_holder_fits_the_rim(self):
        p = design(label="clip_on", handles_enabled=False)
        body = generate_box_mesh(p, "base")
        parts = mounting_parts(p, [])
        self.assertEqual([m.part for _, m, _ in parts], ["label_clip", "label_card_01"])
        clip = parts[0][1]
        self.assert_printable(parts[0][2], "clip")
        points = surface_samples(clip)
        for lift in (0.0, 5.0, 30.0):
            self.assertEqual(points_inside(body, points + [0, 0, lift]), 0)
        self.assertGreater(points_inside(body, points + [0, 1.0, 0]), 0)
        with self.assertRaisesRegex(ValueError, "open bins"):
            mounting_parts(design("lip_snap", label="clip_on"), [])

    def test_cabinet_mount_covers_the_back_and_drawers_get_labels(self):
        p = design(wall="screw_plate", label="slide_in", size=(90, 60, 80), drawer_system=CABINET)
        body, parts = build(p, "drawer_cabinet")
        posed = orient_mesh_for_print(body, p, "drawer_cabinet")
        self.assert_printable(posed, "cabinet")
        # It prints lying on the pad: the first layer is most of the back.
        flat = posed.vertices[posed.triangles][:, :, 2].max(axis=1) < 1e-3
        tri = posed.vertices[posed.triangles[flat]]
        contact = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1).sum() / 2
        self.assertGreater(contact, 0.3 * 90 * 80)
        drawer, cards = build(p, "drawer_02_body")
        self.assert_printable(orient_mesh_for_print(drawer, p, "drawer_02_body"), "drawer")
        self.assertEqual([m.part for _, m, _ in cards], ["label_card_02"])
        summary = mounting_summary(p, [body, drawer])
        self.assertEqual(summary["wall"]["type"], "screw_plate")
        self.assertEqual(summary["skipped"], [])
        self.assertIsNone(mounting_part_key(p, "drawer_01_stop"))

    def test_label_comes_out_under_a_pull_tab(self):
        p = design(label="slide_in", size=(130, 90, 46), drawer_system={"enabled": True, "handle": "pull"})
        body, parts = build(p, "drawer_01_body")
        label = body.mount_info.label
        self.assertAlmostEqual(label["u"], 0.0, places=1)  # centred, so below the tab
        self.assertLess(label["side"], label["height"])
        points = surface_samples(parts[0][1], 250)
        self.assertEqual(points_inside(body, points), 0)
        self.assertGreater(points_inside(body, points + [0, -1.2, 0]), 0)  # the sides hold it
        lift = label["side"] + 0.15
        for step in (0.3 * lift, lift):
            self.assertEqual(points_inside(body, points + [0, 0, step]), 0)
        for out in (0.6, 1.2, 4, 10):
            self.assertEqual(points_inside(body, points + [0, -out, lift]), 0, out)

    def test_places_that_do_not_fit_say_so(self):
        bare = {"handles_enabled": False}
        for p in (design(wall="multiboard", size=(120, 80, 20), **bare), design(wall="multiboard", size=(22, 80, 60), **bare),
                  design("rugged_box", "multiboard", size=(160, 95, 35)), design(label="slide_in", size=(25, 25, 10), **bare)):
            with self.assertRaises(ValueError) as caught:
                build(p)
            for catalog in TRANSLATIONS.values():
                self.assertIn("msg::" + str(caught.exception), catalog)

    def test_every_message_is_translated(self):
        source = (ROOT / "src/box_studio/mounting_geometry.py").read_text(encoding="utf-8")
        messages = re.findall(r'raise ValueError\(\s*"([^"]+)"', source)
        self.assertGreaterEqual(len(messages), 10)
        for code, catalog in TRANSLATIONS.items():
            for text in messages:
                self.assertIn("msg::" + text, catalog, (code, text))

    def test_normalize_drops_bad_values(self):
        m = normalize_mounting({"wall": {"type": "glue", "slots": "x", "screw_diameter": 6, "screw_head_diameter": 4},
                                "labels": {"type": "slide_in", "height": 1e9, "texts": [3, " a  b ", ""]}, "junk": 1})
        self.assertEqual(m["wall"]["type"], "none")
        self.assertEqual(m["wall"]["slots"], 0)
        self.assertGreater(m["wall"]["screw_head_diameter"], 6)
        self.assertEqual(m["labels"]["height"], 60)
        self.assertEqual(m["labels"]["texts"], ["", "a b"])
        self.assertEqual(normalize_mounting(m), m)

    def test_flat_triangles_are_repaired(self):
        # A closed box with one top corner's edge split by a point on the edge.
        v = np.array([[x, y, z] for z in (0, 1) for y in (0, 1) for x in (0, 1)] + [[0.5, 0, 1]], float)
        t = np.array([[0, 2, 1], [1, 2, 3], [4, 5, 7], [4, 7, 6], [0, 1, 5], [0, 5, 8], [0, 8, 4], [4, 8, 5],
                      [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]])
        v2, t2 = export_safe(v, t)
        tri = v2[t2]
        self.assertTrue((np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1) > 0).all())
        directed = {(int(a[k]), int(a[(k + 1) % 3])) for a in t2 for k in range(3)}
        self.assertEqual(len(directed), 3 * len(t2))
        self.assertTrue(all((b, a) in directed for a, b in directed))


class MountingPluginTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        original = plugin_main._resolve_storage_dir
        plugin_main._resolve_storage_dir = lambda: Path(folder.name)
        self.addCleanup(setattr, plugin_main, "_resolve_storage_dir", original)
        self.controller = plugin_main.BoxStudioController()

    def test_unused_mounting_changes_nothing(self):
        c = self.controller
        plain = c.normalize({"style": "open_bin"})
        idle = c.normalize({"style": "open_bin", "mounting": {"wall": {"type": "none"}, "labels": {"texts": ["x"]}}})
        self.assertNotIn("mounting", plain)
        self.assertEqual(c._geometry_key(plain), c._geometry_key(idle))

    def test_preview_and_export_carry_the_parts(self):
        c = self.controller
        p = c.normalize({"style": "open_bin", "width_x": 90, "depth_y": 60, "height_z": 50, "mounting": {
            "wall": {"type": "french_cleat"}, "labels": {"type": "slide_in", "texts": ["M3"]}}})
        r = c._preview_payload(p)
        self.assertEqual([m["part"] for m in r["meshes"] if not m.get("role")],
                         ["base", "mount_plate", "mount_wall_rail", "label_card_01"])
        self.assertEqual(sum(m.get("role") == "inlay" for m in r["meshes"]), 1)
        self.assertEqual(r["mounting_report"]["wall"]["type"], "french_cleat")
        sent = []
        c._export_action(p, {"type": "export", "format": "3mf"}, {"bed_x": 256, "bed_y": 256, "max_z": 250}, sent.append)
        self.assertTrue(sent[-1]["ok"], sent[-1]["message"])
        c._export_action(p, {"type": "export", "format": "fusion"}, {}, sent.append)
        self.assertFalse(sent[-1]["ok"])
        for catalog in TRANSLATIONS.values():
            self.assertIn("msg::" + sent[-1]["message"], catalog)

    def test_page_has_the_card_in_every_language(self):
        html = get_studio_html()
        self.assertIn('id="card-mounting"', html)
        self.assertNotIn("__MOUNT_", html)
        ranges = sorted(re.findall(r'data-mount-range="([\w.]+)"', html))
        self.assertEqual(ranges, sorted(re.findall(r'<input class="ctrl-num" data-mount="([\w.]+)"', html)))
        block = html[html.index("const MOUNT_TEXT = {"):html.index("const mountText")]
        entries = re.findall(r'(\w+):\s*\[\s*"((?:[^"\\]|\\.)*)"', block)
        self.assertGreater(len(entries), 40)
        self.assertLessEqual(set(re.findall(r'data-mount-text="(\w+)"', html)), {key for key, _ in entries})
        for code, catalog in TRANSLATIONS.items():
            for _, text in entries:
                self.assertIn("ui:mounting::" + json.loads('"' + text + '"'), catalog, (code, text))


if __name__ == "__main__":
    unittest.main()
