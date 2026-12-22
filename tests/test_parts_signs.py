"""Signboards and nameboards: geometry, mounting, artwork and export."""

import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from box_studio import parts_signs as signs
from box_studio.exporters import write_orca_3mf
from box_studio.mesh_generator import topology_report
from box_studio.parts_controller import fp_build_checked, fp_export_items, fp_run_check, verify_fp_export
from box_studio.parts_core import fp_mesh, fp_normalize, fp_plain, fp_transform
from box_studio.shape_import import import_svg
from test_hardware_parts import collide

PARTS = {d["id"]: d for d in signs.SIGN_PARTS}


def params(part="signboard", **changes):
    return fp_normalize(PARTS[part], changes)


def plain(**changes):
    """An empty board: nothing on the front, no holes unless asked for."""
    base = dict(text="", art_position="none", border="none", mount="none", board="tag", corner_radius=0, width=100,
                height=60, thickness=4)
    return params(**{**base, **changes})


def volume(p):
    v, f = signs.build_sign(p).board
    return fp_mesh(v, f).volume_cm3 * 1000


def solid(test, arrays, genus=None):
    mesh = fp_mesh(*arrays)
    report = topology_report(mesh)
    test.assertTrue(report["closed"] and report["oriented"], report)
    if genus is not None:
        test.assertEqual((report["components"], report["genus"]), (1, genus))
    return mesh


class Mounting(unittest.TestCase):
    def test_countersunk_holes_are_true_cones(self):
        p = plain(mount="screws", hole_layout="corners", screw_diameter=4, head_diameter=8)
        built = signs.build_sign(p)
        solid(self, built.board, genus=4)
        r, R = 2.25, 4.2
        cone = math.pi * (R - r) / 3 * (R * R + R * r + r * r)
        hole = math.pi * r * r * (4 - 0.2 - (R - r)) + cone + math.pi * R * R * 0.2
        self.assertAlmostEqual((volume(plain()) - volume(p)) / 4, hole, delta=0.5)
        x, y = np.array(built.report["holes"]).T
        self.assertAlmostEqual(np.ptp(x), 100 - 2 * (R + 2.5), delta=0.5)
        self.assertAlmostEqual(np.ptp(y), 60 - 2 * (R + 2.5), delta=0.5)

    def test_every_layout_and_head(self):
        for layout, count in (("sides", 2), ("corners", 4), ("top_1", 1), ("top_2", 2), ("top_bottom", 2)):
            for head in ("countersunk", "pan", "none"):
                with self.subTest(layout=layout, head=head):
                    solid(self, signs.build_sign(plain(mount="screws", hole_layout=layout, screw_head=head)).board, count)

    def test_blind_mounts_leave_the_front_closed(self):
        for mount, removed in (
                ("keyhole", None), ("tape", 2 * 95 * 19 * 0.6), ("magnets", 2 * math.pi * 5.1 ** 2 * 2.2)):
            with self.subTest(mount=mount):
                p = plain(mount=mount, hole_layout="sides", thickness=7)
                built = signs.build_sign(p)
                mesh = solid(self, built.board, genus=0)
                front = np.isclose(mesh.vertices[mesh.triangles][:, :, 2], 7).all(axis=1)
                t = mesh.vertices[mesh.triangles[front]].astype(float)
                area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2
                self.assertAlmostEqual(area / 6000, 1, delta=0.005)
                if removed:
                    self.assertAlmostEqual((volume(plain(thickness=7)) - volume(p)) / removed, 1, delta=0.01)

    def test_keyhole_passes_the_head_and_then_holds_it(self):
        entry, shank = 8 / 2 + 0.5, 4 / 2 + 0.35
        narrow = signs._slot_loop(np.zeros(2), entry, shank, 8.0)
        self.assertAlmostEqual(-narrow[:, 1].min(), entry + 4, places=2)
        slot = narrow[narrow[:, 1] > 1.5]
        self.assertAlmostEqual(np.abs(slot[:, 0]).max(), shank, places=2)
        self.assertLess(shank, 8 / 2)
        self.assertAlmostEqual(slot[:, 1].max(), 4 + shank, places=2)  # the slot runs up: the sign slides down

    def test_paired_holes_are_level_on_uneven_boards(self):
        cloud = {"source": "symbol", "id": "cloud"}
        for board in ("art", "contour", "heart"):
            for mount, layout in (("keyhole", "sides"), ("hang", "top_2")):
                with self.subTest(board=board, mount=mount):
                    p = params(board=board, board_art=cloud, width=200, height=140, thickness=7, mount=mount,
                               hole_layout=layout, text="Welty", border="none")
                    holes = signs.build_sign(p).report["holes"]
                    self.assertAlmostEqual(holes[0][1], holes[1][1], places=6)
                    self.assertGreater(holes[1][0], holes[0][0])

    def test_desk_stand_holds_the_sign_without_touching(self):
        for board, angle in (("tag", 12), ("arch", 0), ("house", 25)):
            with self.subTest(board=board, angle=angle):
                d = PARTS["nameboard"]
                sign, foot = fp_build_checked(d, params("nameboard", board=board, mount="stand", stand_angle=angle,
                                                        border_gap=0))
                placed = [fp_transform(m, sign["assembled"]) for m in [sign["mesh"], *(i[1] for i in sign["inlays"])]]
                base = fp_transform(foot["mesh"], foot["assembled"])
                for mesh in placed:
                    self.assertFalse(collide((mesh.vertices, mesh.triangles), (base.vertices, base.triangles)))
                self.assertAlmostEqual(placed[0].bounds_mm["min"][2], 3, delta=0.3)
                self.assertAlmostEqual(base.bounds_mm["min"][2], 0, places=3)
                # The centre of the board stays above the foot, so it does not tip over.
                middle = (placed[0].bounds_mm["min"][1] + placed[0].bounds_mm["max"][1]) / 2
                self.assertLess(middle, base.bounds_mm["max"][1] - 5)
                self.assertGreater(middle, base.bounds_mm["min"][1] + 5)

    def test_problems_are_explained(self):
        for changes, text in (
                (dict(mount="stand", board="heart"), "straight bottom edge"),
                (dict(mount="keyhole", thickness=3), "at least 5.2 mm thick"),
                (dict(mount="screws", thickness=2), "at least 2.8 mm thick"),
                (dict(mount="screws", width=40, height=20, head_diameter=18), "no room for the holes"),
                (dict(board="contour"), "Add some text"),
                (dict(board="art", board_art=None), "for the board shape")):
            with self.subTest(changes=changes):
                errors = fp_run_check(PARTS["signboard"], plain(**changes))["errors"]
                self.assertEqual(len(errors), 1)
                self.assertIn(text, fp_plain(errors[0]))


class Face(unittest.TestCase):
    def imported(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="40mm" height="40mm" viewBox="0 0 40 40">'
               '<path fill-rule="evenodd" d="M0 0H40V40H0zM10 10H30V30H10z"/></svg>')
        return {"source": "file", "name": "frame.svg", "contours": import_svg(svg)["contours"]}

    def test_imported_shape_lands_where_it_was_placed(self):
        p = plain(extra=True, extra_art=self.imported(), extra_size=20, extra_x=25, extra_y=-10, art_height=3, art_profile="flat",
                  second_color=True)
        built = signs.build_sign(p)
        shape = solid(self, built.front, genus=1)
        np.testing.assert_allclose(shape.bounds_mm["min"], (15, -20, 4), atol=0.1)
        np.testing.assert_allclose(shape.bounds_mm["max"], (35, 0, 7), atol=0.1)
        self.assertAlmostEqual(shape.volume_cm3 * 1000, (400 - 100) * 3, delta=12)

    def test_three_dimensional_profiles(self):
        volumes = {}
        for profile in ("flat", "bevelled", "rounded", "domed"):
            p = plain(extra=True, extra_art={"source": "symbol", "id": "heart"}, extra_size=40, art_height=5,
                      art_profile=profile)
            shape = solid(self, signs.build_sign(p).front, genus=0)
            self.assertAlmostEqual(shape.bounds_mm["max"][2], 9, delta=0.06)
            volumes[profile] = shape.volume_cm3
        self.assertGreater(volumes["flat"], volumes["rounded"])
        self.assertGreater(volumes["rounded"], volumes["domed"])
        self.assertGreater(volumes["flat"], volumes["bevelled"])

    def test_one_filament_gives_one_closed_body(self):
        p = params("nameboard", second_color=False, art_position="left", art_profile="rounded", mount="screws")
        built = signs.build_sign(p)
        self.assertIsNone(built.front)
        solid(self, built.board, genus=2)

    def test_tallest_step_is_kept_for_any_height(self):
        for depth in (1.2345, 0.3337, 5.9808):
            built = signs.build_sign(params(text="A", art_position="none", border="none", depth=depth))
            self.assertAlmostEqual(solid(self, built.front).bounds_mm["max"][2], 4 + depth, places=2)

    def test_engraving_keeps_the_back_closed(self):
        p = params("nameboard", style="engraved", depth=6, thickness=4, border="none")
        built = signs.build_sign(p)
        self.assertIn("so the back stays closed", " ".join(w[0] for w in built.warnings))
        z = np.unique(np.round(solid(self, built.board, genus=0).vertices[:, 2], 3))
        self.assertAlmostEqual(z[z > 0.6 + 1e-6].min() - 0.6, 0.6, places=3)  # tape recess, floor, letters

    def test_inlay_fills_the_engraving_exactly(self):
        p = params("nameboard", style="inlay", border="none", mount="none", depth=1)
        built = signs.build_sign(p)
        flat = signs.build_sign(params("nameboard", text="", detail_1="", divider="none", border="none", mount="none"))
        total = solid(self, built.board).volume_cm3 + solid(self, built.front).volume_cm3
        self.assertAlmostEqual(total, solid(self, flat.board).volume_cm3, places=2)

    def test_details_and_divider_are_added_below_the_name(self):
        warnings = []
        base = dict(text="Name", detail_1="", divider="none", art_position="none")
        name, _ = signs.sign_design(params("nameboard", **base), warnings)
        full, _ = signs.sign_design(params("nameboard", **{**base, "detail_1": "One", "detail_2": "Two",
                                                            "divider": "line"}), warnings)
        self.assertEqual(warnings, [])
        self.assertGreater(len(full), len(name) + 5)
        self.assertGreater(np.ptp(np.concatenate(full)[:, 1]), 2 * np.ptp(np.concatenate(name)[:, 1]))

    def test_curved_text_bends_both_ways(self):
        flat, _ = signs.sign_design(params(text="Welcome home", art_position="none"), [])
        for degrees in (120, -120):
            bent, _ = signs.sign_design(params(text="Welcome home", art_position="none", text_curve=degrees), [])
            points = np.concatenate(bent)
            self.assertGreater(np.ptp(points[:, 1]), 1.8 * np.ptp(np.concatenate(flat)[:, 1]))
            ends = points[np.abs(points[:, 0]) > 0.45 * np.ptp(points[:, 0])][:, 1].mean()
            self.assertEqual(ends < 0, degrees > 0)

    def test_every_board_border_and_background_is_one_solid(self):
        fields = {f["key"]: [o[0] for o in f.get("options", ())] for f in PARTS["signboard"]["fields"]}
        borders, styles = fields["border"], ("raised", "engraved", "inlay")
        backgrounds = fields["background"]
        for i, board in enumerate(fields["board"]):
            for k in range(3):
                p = params(board=board, border=borders[(i + k) % 5], background=backgrounds[(i + 3 * k) % 9],
                           style=styles[k], border_style=("raised", "engraved")[(i + k) % 2], border_gap=(0, 3)[k % 2],
                           height=100, second_color=bool(i % 2))
                with self.subTest(board=board, k=k):
                    built = signs.build_sign(p)
                    report = topology_report(solid(self, built.board))
                    self.assertEqual(report["components"], 1)
                    if built.front is not None:
                        solid(self, built.front)

    def test_a_shape_may_interrupt_a_border_on_the_edge(self):
        for style in ("raised", "engraved"):
            for two in (True, False):
                with self.subTest(style=style, two=two):
                    built = signs.build_sign(plain(border="line", border_gap=0, border_width=4, border_style=style,
                                                   extra=True, extra_size=30, extra_x=40, extra_y=20, second_color=two))
                    solid(self, built.board, genus=0)

    def test_export_has_two_filaments(self):
        d = PARTS["nameboard"]
        items = fp_build_checked(d, params("nameboard"))
        self.assertEqual(len(items[0]["inlays"]), 1)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "name.3mf"
            write_orca_3mf(path, fp_export_items(items), params={"name": "Nameboard"})
            self.assertEqual(len(verify_fp_export([str(path)], ["x"] * 2)), 2)


if __name__ == "__main__":
    unittest.main()
