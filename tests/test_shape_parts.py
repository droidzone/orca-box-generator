"""Shape import (SVG, DXF, pictures), the symbol set and the parts made from them."""

import base64
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from box_studio import parts_shapes, shape_import, symbols
from box_studio import plugin_main as bridge
from box_studio.exporters import write_orca_3mf
from box_studio.parts_controller import fp_build_checked, fp_export_items, fp_run_check, verify_fp_export
from box_studio.parts_core import fp_normalize, fp_plain
from box_studio.shape_import import ShapeImportError, import_dxf, import_shape, import_svg
from box_studio.typography_geometry import build_artwork, mesh_is_closed, signed_area

PARTS = {p["id"]: p for p in parts_shapes.SHAPE_PARTS}
BUILDERS = {"keychain": parts_shapes.build_keychain, "shape_solid": parts_shapes.build_shape,
            "cookie_cutter": parts_shapes.build_cutter, "stamp": parts_shapes.build_stamp}


def area(result):
    return sum(signed_area(np.array(l)) for l in result["contours"])


def svg(body, attrs='width="100mm" height="100mm" viewBox="0 0 100 100"'):
    return f'<svg xmlns="http://www.w3.org/2000/svg" {attrs}>{body}</svg>'


def dxf(*entities, units=4, blocks=""):
    text = f"0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n{units}\n0\nENDSEC\n"
    if blocks:
        text += "0\nSECTION\n2\nBLOCKS\n" + blocks + "0\nENDSEC\n"
    return text + "0\nSECTION\n2\nENTITIES\n" + "".join(entities) + "0\nENDSEC\n0\nEOF\n"


def line(x1, y1, x2, y2):
    return f"0\nLINE\n10\n{x1}\n20\n{y1}\n11\n{x2}\n21\n{y2}\n"


def params(part, **changes):
    out = {f["key"]: f["default"] for f in PARTS[part]["fields"]}
    out.update(changes)
    return out


def sym(name):
    return {"source": "symbol", "id": name}


def volume(mesh):
    t = mesh.vertices[mesh.faces]
    return float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6)


class SvgImport(unittest.TestCase):
    def assertArea(self, body, expected, **kw):
        result = import_svg(svg(body, **kw))
        self.assertAlmostEqual(area(result) / expected, 1.0, delta=0.006, msg=body)
        return result

    def test_real_size_orientation_and_centre(self):
        r = self.assertArea('<path d="M10 10h40v20h-20v30h-20z"/>', 1400)
        self.assertAlmostEqual(r["width_mm"], 40, delta=0.05)
        self.assertAlmostEqual(r["height_mm"], 50, delta=0.05)
        pts = np.array(r["contours"][0])
        np.testing.assert_allclose(pts.min(axis=0) + pts.max(axis=0), 0, atol=1e-3)
        # SVG y runs down: the wide bar is at the top of the part.
        self.assertGreater(pts[pts[:, 0] > 15][:, 1].min(), 0)

    def test_shapes_holes_and_fill_rules(self):
        circle = math.pi * 100
        self.assertArea('<circle cx="50" cy="50" r="10"/>', circle)
        self.assertArea('<rect x="5" y="5" width="40" height="20" rx="5"/>', 800 - (4 - math.pi) * 25)
        two = 'M0 0H40V40H0zM10 10H30V30H10z'
        self.assertArea(f'<path d="{two}"/>', 1600)
        r = self.assertArea(f'<path fill-rule="evenodd" d="{two}"/>', 1200)
        self.assertEqual([signed_area(np.array(l)) > 0 for l in r["contours"]].count(False), 1)

    def test_opposite_windings_still_union(self):
        self.assertArea('<path d="M0 0H20V20H0z"/><path d="M10 0V20H30V0z"/>', 600)

    def test_white_on_top_cuts_and_white_only_logo_is_kept(self):
        self.assertArea('<rect width="40" height="40"/><rect x="10" y="10" width="20" height="20" fill="#fff"/>', 1200)
        self.assertArea('<rect width="40" height="40" fill="white"/>', 1600)

    def test_strokes_become_outlines(self):
        self.assertArea('<path d="M10 10H50" fill="none" stroke="#000" stroke-width="4"/>', 160)
        self.assertArea('<path d="M10 10H50" fill="none" stroke="#000" stroke-width="4" stroke-linecap="square"/>', 176)
        self.assertArea('<rect x="10" y="10" width="30" height="30" fill="none" stroke="red" stroke-width="2"/>', 240)

    def test_groups_css_use_and_transforms(self):
        self.assertArea('<style>.a{fill:none}.b{fill:#123}</style><g transform="translate(5 5) scale(2)">'
                        '<path class="b" d="M0 0h10v10h-10z"/><path class="a" d="M0 0h30v30h-30z"/></g>', 400)
        self.assertArea('<defs><path id="p" d="M0 0h10v10h-10z"/></defs><use href="#p"/><use href="#p" x="20"/>', 200)
        self.assertArea('<g display="none"><rect width="90" height="90"/></g><rect width="10" height="10"/>', 100)

    def test_packed_arc_flags(self):
        self.assertArea('<path d="M20 40a10 10 0 1120 0 10 10 0 01-20 0z"/>', math.pi * 100)

    def test_bad_files(self):
        for text in ("", "<svg", "<html/>", svg("")):
            with self.assertRaises(ShapeImportError):
                import_svg(text)
        bomb = '<!DOCTYPE svg [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>' + svg("<path d='&b;'/>")
        with self.assertRaises(ShapeImportError):
            import_svg(bomb)

    def test_text_is_reported(self):
        r = import_svg(svg('<rect width="9" height="9"/><text>Hi</text>'))
        self.assertIn("Convert it to paths", r["warnings"][0])


class DxfImport(unittest.TestCase):
    SQUARE = [line(0, 0, 40, 0), line(40, 20, 40, 0), line(40, 20, 0, 20), line(0, 0, 0, 20)]

    def test_loose_lines_join_and_circles_cut(self):
        r = import_dxf(dxf(*self.SQUARE, "0\nCIRCLE\n10\n20\n20\n10\n40\n5\n"))
        self.assertAlmostEqual(area(r), 800 - 25 * math.pi, delta=2)
        self.assertEqual(r["warnings"], [])

    def test_units(self):
        self.assertAlmostEqual(import_dxf(dxf(*self.SQUARE, units=1))["width_mm"], 1016, delta=1)
        self.assertIn("millimetres were assumed", import_dxf(dxf(*self.SQUARE, units=0))["warnings"][0])

    def test_bulges_and_blocks(self):
        poly = "0\nLWPOLYLINE\n70\n1\n10\n0\n20\n0\n10\n10\n20\n0\n42\n1\n10\n10\n20\n10\n10\n0\n20\n10\n42\n1\n"
        self.assertAlmostEqual(area(import_dxf(dxf(poly))), 100 + 25 * math.pi, delta=0.5)
        block = "0\nBLOCK\n2\nB\n10\n0\n20\n0\n" + "".join(self.SQUARE) + "0\nENDBLK\n"
        r = import_dxf(dxf("0\nINSERT\n2\nB\n10\n5\n20\n5\n41\n2\n42\n2\n50\n30\n", blocks=block))
        self.assertAlmostEqual(area(r), 3200, delta=8)

    def test_open_lines(self):
        r = import_dxf(dxf(*self.SQUARE, line(60, 0, 70, 0)))
        self.assertIn("left out", r["warnings"][0])
        with self.assertRaises(ShapeImportError):
            import_dxf(dxf(line(0, 0, 5, 5)))
        with self.assertRaises(ShapeImportError):
            import_dxf(b"AutoCAD Binary DXF\r\n\x1a\x00")


class PictureImport(unittest.TestCase):
    def picture(self):
        y, x = np.mgrid[0:160, 0:200]
        img = np.full((160, 200), 235.0)
        img[(x - 80) ** 2 + (y - 80) ** 2 < 3600] = 25
        img[60:100, 60:100] = 235
        return np.clip(img + np.random.default_rng(1).normal(0, 12, img.shape), 0, 255).astype(np.uint8)

    def send(self, img, **kw):
        return import_shape({"name": "logo.png", "gray": base64.b64encode(img.tobytes()).decode(),
                             "width": img.shape[1], "height": img.shape[0], **kw})

    def test_traces_noisy_picture(self):
        r = self.send(self.picture())
        self.assertEqual(len(r["contours"]), 2)
        self.assertEqual(r["name"], "logo")
        self.assertAlmostEqual(area(r) * 4, math.pi * 3600 - 1600, delta=150)  # 0.5 mm a pixel

    def test_invert_blank_and_mismatch(self):
        self.assertEqual(len(self.send(self.picture(), invert=True)["contours"]), 3)
        with self.assertRaises(ShapeImportError):
            self.send(np.full((50, 50), 200, np.uint8))
        with self.assertRaises(ShapeImportError):
            import_shape({"name": "a.png", "gray": "AAAA", "width": 9, "height": 9})

    def test_unknown_files(self):
        with self.assertRaises(ShapeImportError):
            import_shape({"name": "a.pdf", "data": base64.b64encode(b"%PDF").decode()})
        with self.assertRaises(ShapeImportError):
            import_shape({"name": "a.svg", "data": "*"})


class Symbols(unittest.TestCase):
    def test_every_symbol_is_usable_artwork(self):
        ids = symbols.symbol_ids()
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreater(len(ids), 150)
        for sid in ids:
            contours = symbols.symbol_contours(sid, 20)
            pts = np.concatenate([np.array(l) for l in contours])
            self.assertAlmostEqual(float(np.ptp(pts, axis=0).max()), 20, delta=0.02, msg=sid)
            self.assertGreater(sum(signed_area(np.array(l)) for l in contours), 5, sid)

    def test_contours_fit_the_surface_engine(self):
        art = build_artwork(symbols.symbol_contours("paw", 20))
        self.assertEqual(len(art.regions), 5)


class Parts(unittest.TestCase):
    def check(self, part, **changes):
        result = BUILDERS[part](params(part, **changes))
        for mesh in result.meshes:
            self.assertTrue(mesh_is_closed(mesh.faces, len(mesh.vertices)), (part, changes, mesh.name))
            self.assertGreater(volume(mesh), 0)
        self.assertAlmostEqual(min(m.vertices[:, 2].min() for m in result.meshes), 0)
        return result

    def test_defaults(self):
        for part in PARTS:
            self.check(part)

    def test_keychain_bodies(self):
        for base in ("tag", "circle", "hexagon", "heart", "star", "shield", "bone", "art"):
            r = self.check("keychain", base=base, width=60, height=45, hole_side="top")
            self.assertLessEqual(r.report["width_mm"], 60.3, base)

    def test_design_sits_in_the_middle_of_a_tag(self):
        body, art = self.check("keychain", base="tag").meshes
        middle = [(m.vertices[:, 1].min() + m.vertices[:, 1].max()) / 2 for m in (body, art)]
        self.assertAlmostEqual(*middle, delta=0.2)

    def test_keychain_styles(self):
        plain = self.check("keychain", base="tag", text="", art=None)
        self.assertEqual(len(plain.meshes), 1)
        cut = self.check("keychain", base="tag", style="engraved")
        self.assertEqual(len(cut.meshes), 1)
        inlay = self.check("keychain", base="tag", style="inlay")
        body, art = inlay.meshes
        self.assertTrue(art.second_color)
        # The second colour fills the pocket exactly and stays flush.
        self.assertAlmostEqual(volume(body) + volume(art), volume(plain.meshes[0]), delta=0.5)
        self.assertAlmostEqual(art.vertices[:, 2].max(), body.vertices[:, 2].max())
        one = self.check("keychain", second_color=False, rim=True)
        self.assertEqual(len(one.meshes), 1)

    def test_hole_is_round_and_goes_through(self):
        for side, x, y in (("left", -25, 0), ("right", 25, 0), ("top", 0, 7.5)):
            mesh = self.check("keychain", base="tag", text="", art=None, hole_side=side, hole_diameter=5).meshes[0]
            rho = np.hypot(mesh.vertices[:, 0] - x, mesh.vertices[:, 1] - y)
            np.testing.assert_allclose(rho[rho < 3.5], 2.5, atol=0.08, err_msg=side)
            self.assertEqual({0.0, 3.0}, set(np.round(mesh.vertices[rho < 3.5][:, 2], 6)))

    def test_imported_outline_and_damage(self):
        ring = {"source": "file", "name": "x", "contours": [[[0, 0], [30, 0], [30, 30], [0, 30]],
                                                            [[10, 10], [10, 20], [20, 20], [20, 10]]]}
        r = self.check("shape_solid", art=ring, size=60, thickness=5)
        self.assertAlmostEqual(volume(r.meshes[0]), (3600 - 400) * 5, delta=60)
        with self.assertRaises(parts_shapes.ShapePartError):
            self.check("shape_solid", art={"source": "file", "contours": [[["a", 1]]]})
        with self.assertRaises(parts_shapes.ShapePartError):
            self.check("shape_solid", art=None)

    def test_plates_and_stamp_mirror(self):
        for plate in ("contour", "rectangle", "circle"):
            for style in ("raised", "engraved", "inlay"):
                self.check("shape_solid", art=sym("wifi"), plate=plate, style=style, hole=True)
            self.check("stamp", plate=plate, invert=True)
        r = self.check("stamp", art=sym("arrow-right-bold"), plate="rectangle")
        v = r.meshes[0].vertices
        top = v[v[:, 2] > 7.9]
        # The arrow points right on paper, so it points left on the stamp.
        self.assertLess(np.ptp(top[top[:, 0] < top[:, 0].min() + 0.2][:, 1]), 2)
        self.assertGreater(np.ptp(top[top[:, 0] > top[:, 0].max() - 0.2][:, 1]), 5)

    def test_cutter_is_open_and_has_size(self):
        r = self.check("cookie_cutter", art=sym("circle-outline"), size=60, round_corners=0)
        mesh = r.meshes[0]
        rho = np.hypot(mesh.vertices[:, 0], mesh.vertices[:, 1])
        self.assertAlmostEqual(rho.min(), 30, delta=0.1)
        self.assertAlmostEqual(rho[mesh.vertices[:, 2] > 13.9].max(), 30.9, delta=0.1)

    def test_many_symbols_close(self):
        for sid in symbols.symbol_ids()[::16]:
            self.check("shape_solid", art=sym(sid), size=25)
            self.check("keychain", art=sym(sid), text="Ab", height=18)


class PartsScreen(unittest.TestCase):
    def items(self, part, **changes):
        p = fp_normalize(PARTS[part], params(part, **changes))
        check = fp_run_check(PARTS[part], p)
        self.assertEqual(check["errors"], [])
        return fp_build_checked(PARTS[part], p), check

    def test_second_color_is_a_volume_of_the_same_object(self):
        for style, touching in (("raised", 3.0), ("inlay", 2.0)):
            (item,), check = self.items("keychain", style=style)
            (name, art), = item["inlays"]
            self.assertAlmostEqual(art.bounds_mm["min"][2], touching, places=4)
            for axis in (0, 1):  # still inside the body after centring
                self.assertGreater(art.bounds_mm["min"][axis], item["mesh"].bounds_mm["min"][axis])
                self.assertLess(art.bounds_mm["max"][axis], item["mesh"].bounds_mm["max"][axis])
            self.assertIn("mm", check["facts"][0][1])
            with tempfile.TemporaryDirectory() as folder:
                path = str(Path(folder) / "k.3mf")
                write_orca_3mf(path, fp_export_items([item]), params={"name": "k"})
                self.assertEqual(len(verify_fp_export([path], ["body", "art"])), 2)

    def test_artwork_in_pieces_is_allowed_with_a_warning(self):
        (item,), check = self.items("shape_solid", art=sym("paw"))
        self.assertGreater(item["shells"], 1)
        self.assertTrue(any("separate pieces" in fp_plain(w) for w in check["warnings"]))

    def test_large_import_survives_and_problems_are_explained(self):
        loop = [[round(30 * math.cos(a / 3000 * math.tau), 4), round(30 * math.sin(a / 3000 * math.tau), 4)]
                for a in range(3000)]
        art = {"source": "file", "name": "big", "contours": [loop] + [
            [[x / 500 + i * .01, y / 500] for x, y in loop] for i in range(8)]}
        self.assertEqual(fp_normalize(PARTS["shape_solid"], params("shape_solid", art=art))["art"], art)
        check = fp_run_check(PARTS["shape_solid"], params("shape_solid", art=None))
        self.assertEqual(fp_plain(check["errors"][0]), "Choose a symbol or import a file first.")

    def test_preview_through_the_bridge(self):
        out = []
        controller = bridge.BoxStudioController()
        controller.handle_message({"type": "fp_preview", "part": "keychain", "params": {"text": "Ana"}}, out.append)
        controller._last_worker.join(60)
        self.assertTrue(out[-1]["ok"], out[-1]["errors"])
        self.assertEqual([bool(m.get("inlay")) for m in out[-1]["meshes"]], [False, True])


if __name__ == "__main__":
    unittest.main()
