"""Mac mini enclosures: the Mac fits and goes in, plugs, button and air get through."""
from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
from box_studio.exporters import write_orca_3mf  # noqa: E402
from box_studio.parts_controller import fp_build_checked, fp_export_items, fp_run_check, verify_fp_export  # noqa: E402
from box_studio.parts_core import fp_normalize, fp_plain, fp_pose, fp_transform  # noqa: E402
from box_studio.parts_macmini import (  # noqa: E402
    MACMINI_CASE, MACMINI_MODELS, MACMINI_MOUNT, MACMINI_PARTS, MACMINI_RACK, MACMINI_TOWER, RACK10, macmini_case_layout,
    macmini_model, macmini_rack_layout)
from test_parts_electronics import inside, surface_points  # noqa: E402

SLEEVES = (MACMINI_TOWER, MACMINI_MOUNT, MACMINI_RACK)


def build(definition, **raw):
    p = fp_normalize(definition, raw)
    check = fp_run_check(definition, p)
    assert not check["errors"], [fp_plain(e) for e in check["errors"]]
    return p, {i["name"]: i for i in fp_build_checked(definition, p)}


def in_mac_frame(items, name):
    """Mesh of a printed part, placed around a Mac that stands at the origin."""
    mac = items["Mac mini"]["assembled"]
    mac = mac[0] if isinstance(mac, list) else mac
    return fp_transform(items[name]["mesh"], np.linalg.inv(mac) @ items[name]["assembled"])


def overlap(a, b):
    p, q = surface_points(a), surface_points(b, seed=2)
    return np.concatenate((p[inside(p, b)], q[inside(q, a)]))


def shifted(mesh, *move):
    return fp_transform(mesh, fp_pose(move=move))


def grid(x0, x1, y0, y1, z0, z1, n=5):
    return np.array(np.meshgrid(*(np.linspace(a, b, n) for a, b in ((x0, x1), (y0, y1), (z0, z1))))).reshape(3, -1).T


class MacMiniTests(unittest.TestCase):
    def test_mac_fits_every_model_and_part(self):
        for definition in MACMINI_PARTS:
            for model in [*MACMINI_MODELS, "custom"]:
                with self.subTest(part=definition["id"], model=model):
                    _, items = build(definition, model=model, vent_size=16)
                    mac = items["Mac mini"]["mesh"]
                    for name in set(items) - {"Mac mini", "Desk"}:
                        self.assertEqual(len(overlap(in_mac_frame(items, name), mac)), 0, name)

    def test_a_mac_too_large_is_noticed(self):
        _, items = build(MACMINI_CASE)
        _, larger = build(MACMINI_CASE, model="custom", custom_width=131)
        self.assertGreater(len(overlap(in_mac_frame(items, "Cover"), larger["Mac mini"]["mesh"])), 0)

    def test_cover_goes_down_and_macs_slide_in(self):
        _, items = build(MACMINI_CASE)
        cover, mac = in_mac_frame(items, "Cover"), items["Mac mini"]["mesh"]
        for up in (5, 20, 45):
            self.assertEqual(len(overlap(shifted(cover, 0, 0, up), mac)), 0)
        for definition in SLEEVES:
            for model in ("2024", "2018", "2005"):
                p, items = build(definition, model=model, vent_size=16, clips=False)
                name = next(iter(items))
                sleeve, mac = in_mac_frame(items, name), items["Mac mini"]["mesh"]
                for back in (10, 60):
                    with self.subTest(part=definition["id"], model=model, back=back):
                        self.assertEqual(len(overlap(sleeve, shifted(mac, 0, back, 0))), 0)

    def test_clips_hold_the_mac(self):
        for definition in SLEEVES:
            _, items = build(definition, vent_size=16)
            name = next(iter(items))
            hit = overlap(in_mac_frame(items, name), shifted(items["Mac mini"]["mesh"], 0, 3, 0))
            self.assertGreater(len(hit), 0)
            self.assertGreater(hit[:, 2].min(), 45)  # only the clips at the upper rear edge
            self.assertGreater(hit[:, 1].min(), 120)

    def test_ports_and_button_are_reachable(self):
        for definition in MACMINI_PARTS:
            for model, m in MACMINI_MODELS.items():
                _, items = build(definition, model=model, vent_size=16)
                parts = [in_mac_frame(items, n) for n in items if n not in ("Mac mini", "Desk")]
                d = m["size"][1]
                with self.subTest(part=definition["id"], model=model):
                    for side, x, z, w, h in m["ports"]:
                        # A plug's grip is about 2 mm larger than the port all round.
                        w, h = max(w - 6, w / 2) if w > 30 else w + 2, h + 2
                        if x > m["size"][0] - 12 or x < 12:
                            w = 3.0  # the old power button, pressed near its middle
                        y = (-12, -0.1) if side == "front" else (d + 0.1, d + 14)
                        if side == "back" and definition is not MACMINI_CASE:
                            y = (d + 0.1, d + 3)
                        points = grid(x - w / 2, x + w / 2, *y, z - h / 2, z + h / 2)
                        for part in parts:
                            self.assertFalse(inside(points, part).any(), (side, x, z))
                    if "button" in m:
                        x, y = m["button"]
                        points = grid(x - 6, x + 6, y - 6, y + 6, -25 if definition is MACMINI_CASE else -7, m["foot"][2])
                        for part in parts:
                            self.assertFalse(inside(points, part).any(), "power button")

    def test_air_gets_in_below(self):
        """Nearly half of the ring around the foot is open, in every part."""
        for definition in MACMINI_PARTS:
            for shape in ("hexagons", "round", "slots"):
                with self.subTest(part=definition["id"], shape=shape):
                    p, items = build(definition, vent_shape=shape)
                    parts = [in_mac_frame(items, n) for n in items if n not in ("Mac mini", "Desk", "Cover")]
                    a, r = np.meshgrid(np.linspace(0, 2 * np.pi, 181)[:-1], (49, 51, 53, 55))
                    depth = -2.0 if definition is MACMINI_CASE else -0.1 - p["wall"] / 2
                    points = np.stack((63.5 + r * np.cos(a), 63.5 + r * np.sin(a), np.full(a.shape, depth)), -1).reshape(-1, 3)
                    self.assertGreater(1 - inside(points, parts[0]).mean(), 0.45)

    def test_four_macs_fit_with_air_between(self):
        _, items = build(MACMINI_TOWER, count=4, vent_size=16)
        poses = items["Mac mini"]["assembled"]
        self.assertEqual(len(poses), 4)
        tower = fp_transform(items["Tower"]["mesh"], items["Tower"]["assembled"])
        self.assertAlmostEqual(tower.bounds_mm["min"][2], 0, places=3)
        for pose in poses:
            self.assertEqual(len(overlap(tower, fp_transform(items["Mac mini"]["mesh"], pose))), 0)

    def test_rack_panel(self):
        for model, units in (("2024", 2), ("2018", 1), ("2005", 2)):
            p = fp_normalize(MACMINI_RACK, {"model": model})
            k = macmini_rack_layout(p)
            self.assertEqual(k["units"], units)
            self.assertLessEqual(k["out"][3] - k["out"][2], k["high"])
            _, items = build(MACMINI_RACK, model=model)
            panel = in_mac_frame(items, "Rack shelf")
            a0, a1, b0, _ = k["panel"]
            self.assertAlmostEqual(a1 - a0, RACK10["width"])
            y = (k["front"] + k["face"]) / 2
            for u in range(units):
                for row in RACK10["rows"]:
                    for side in (-1, 1):
                        hole = [((a0 + a1) / 2 + side * RACK10["holes"] / 2, y, b0 - 0.4 + u * RACK10["unit"] + row)]
                        self.assertFalse(inside(hole, panel).any())
                        self.assertTrue(inside([(hole[0][0] - side * 6.5, y, hole[0][2])], panel).all())
        wide = fp_normalize(MACMINI_RACK, {"model": "custom", "custom_width": 230})
        self.assertTrue(fp_run_check(MACMINI_RACK, wide)["errors"])

    def test_round_corners_of_the_cover_are_closed(self):
        for model in ("2024", "2005", "custom"):
            for corner in (0, 12, 30):
                p, items = build(MACMINI_CASE, model=model, corner=corner, side_vents=False)
                k = macmini_case_layout(p)
                x0, x1, y0, _ = k["out"]
                r = k["radius"]
                for depth in (0.4, 1.0, p["wall"] - 0.4):  # below the outer surface, front right corner
                    a = np.linspace(-np.pi / 2, 0, 24)
                    q = max(r - depth, 0.0)
                    c = max(r, depth)
                    points = np.stack((x1 - c + q * np.cos(a), y0 + c + q * np.sin(a), np.full(24, 30.0)), -1)
                    with self.subTest(model=model, corner=corner, depth=depth):
                        self.assertTrue(inside(points, in_mac_frame(items, "Cover")).all())

    def test_files_read_back_clean(self):
        for definition in MACMINI_PARTS:
            for model, bed in (("2024", 256), ("2018", 256), ("2024", 220)):
                if definition is MACMINI_RACK and bed < 254:
                    continue  # the panel of a 10-inch rack is 254 mm wide
                _, items = build(definition, model=model)
                items = fp_export_items(list(items.values()))
                with self.subTest(part=definition["id"], model=model), tempfile.TemporaryDirectory() as folder:
                    path = Path(folder) / "part.3mf"
                    write_orca_3mf(path, items, params={"name": definition["name"]}, host_config={"bed_x": bed, "bed_y": bed})
                    self.assertEqual(len(verify_fp_export([str(path)], [n for n, _ in items])), len(items))

    def test_a_case_larger_than_the_bed_is_refused(self):
        _, items = build(MACMINI_CASE, model="2018")
        with tempfile.TemporaryDirectory() as folder, self.assertRaisesRegex(ValueError, "do not fit the selected bed"):
            write_orca_3mf(Path(folder) / "part.3mf", fp_export_items(list(items.values())), params={"name": "Case"},
                           host_config={"bed_x": 180, "bed_y": 180})

    def test_custom_size(self):
        m = macmini_model(fp_normalize(MACMINI_CASE, {"model": "custom", "custom_width": 150}))
        self.assertEqual(m["size"], (150, 127, 50))


if __name__ == "__main__":
    unittest.main()
