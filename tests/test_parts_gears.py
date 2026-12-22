"""Gears run together without jamming, belts fit their pulleys, and every size is printable."""
from __future__ import annotations

import math
from pathlib import Path
import random
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from box_studio.parts_core import fp_normalize, fp_transform  # noqa: E402
from box_studio.parts_gears import (  # noqa: E402
    BELT_PROFILES, BELT_PULLEY, BELT_WHEEL, DOUBLE_GEAR, GEAR, GEAR_PARTS, RACK, belt_choice, belt_wheel_sizes,
    gear_half_tooth, gear_pair, gear_sizes, pulley_sizes, rack_outline)


def outline(g):
    """The whole gear, one tooth centred on +x."""
    side = [(r * math.cos(a), r * math.sin(a)) for r, a in gear_half_tooth(g)]
    tooth = np.array([(x, -y) for x, y in side] + side[::-1])
    return np.concatenate([turned(tooth, 2 * math.pi * k / g["teeth"]) for k in range(g["teeth"])])


def turned(points, angle, move=(0, 0)):
    c, s = math.cos(angle), math.sin(angle)
    return np.asarray(points) @ np.array([[c, s], [-s, c]]) + move


def within(points, polygon):
    a, b = polygon, np.roll(polygon, -1, axis=0)
    lo, hi = polygon.min(axis=0), polygon.max(axis=0)
    near = points[np.all((points > lo) & (points < hi), axis=1)]
    x, y = near[:, :1], near[:, 1:2]
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return int((np.sum(cross & (x < at), axis=1) % 2).sum())


def touch(a, b):
    return within(a, b) + within(b, a) > 0


def closed(mesh):
    t = np.asarray(mesh.triangles, dtype=np.int64)
    e = np.concatenate((t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]))
    n = len(mesh.vertices)
    ahead, back = np.sort(e[:, 0] * n + e[:, 1]), np.sort(e[:, 1] * n + e[:, 0])
    return np.array_equal(ahead, back) and bool(np.all(np.diff(ahead) > 0))


def section(mesh, z):
    """Segments where the plane at height z cuts the mesh."""
    tri = np.asarray(mesh.vertices, float)[mesh.triangles]
    out = []
    for t in tri[(tri[:, :, 2].min(axis=1) < z) & (tri[:, :, 2].max(axis=1) > z)]:
        # Lower corner first, so that neighbouring triangles get exactly the same point.
        ends = [(p, q) if p[2] < q[2] else (q, p) for p, q in zip(t, np.roll(t, -1, axis=0)) if (p[2] < z) != (q[2] < z)]
        cut = [p + (q - p) * (z - p[2]) / (q[2] - p[2]) for p, q in ends]
        out.append((cut[0][:2], cut[1][:2]))
    return np.array(out)


def in_section(points, segments):
    a, b = segments[:, 0], segments[:, 1]
    x, y = points[:, :1], points[:, 1:2]
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
    return np.sum(cross & (x < at), axis=1) % 2 == 1


def build(d, raw=None):
    p = fp_normalize(d, raw or {})
    found = d["check"](p)
    assert not found["errors"], (d["id"], raw, found["errors"])
    return p, {i["name"]: i for i in d["build"](p)}


class GearTests(unittest.TestCase):
    PAIRS = [(24, 48, 20, 0), (12, 12, 20, 0), (8, 40, 20, 0), (6, 30, 20, 0), (10, 20, 20, 0.4), (17, 23, 14.5, 0),
             (9, 60, 25, 0.2), (12, 100, 14.5, 0), (120, 31, 20, 0)]

    def test_pairs_turn_freely_with_exactly_the_chosen_play(self):
        for n1, n2, pressure, shift in self.PAIRS:
            for play in (0.05, 0.3):
                p = fp_normalize(GEAR, {"teeth": n1, "mate_teeth": n2, "pressure": f"{pressure}", "shift": shift,
                                        "module": 2, "play": play, "mate": "print"})
                q = gear_pair(p)
                a, b = outline(q["first"]), outline(q["second"])
                slack = play / (n2 * 2 / 2)
                start = math.pi * (0 if n2 % 2 else 1 / n2)
                for k in range(8):
                    angle = 2 * math.pi / n1 * k / 8
                    first = turned(a, angle)

                    def second(extra):
                        return turned(b, start - angle * n1 / n2 + extra, (q["distance"], 0))

                    with self.subTest(pair=(n1, n2, pressure, shift), play=play, step=k):
                        self.assertFalse(touch(first, second(0)))
                        self.assertFalse(touch(first, second(0.40 * slack)) or touch(first, second(-0.40 * slack)))
                        # The flanks are close: a little more than the play and they collide.
                        if min(n1, n2) >= 17 or shift:
                            self.assertTrue(touch(first, second(0.75 * slack)))
                            self.assertTrue(touch(first, second(-0.75 * slack)))

    def test_rack_and_gear_turn_freely(self):
        for teeth, count in ((20, 9), (7, 8), (45, 11)):
            p = fp_normalize(RACK, {"teeth": teeth, "rack_teeth": count, "module": 2, "play": 0.1})
            g = gear_sizes(teeth, 2, 20, 0, 0.1)
            bar, wheel = np.array(rack_outline(p)), outline(g)
            corners = np.linspace(0, 1, 30)[:, None, None]
            bar_points = (bar * (1 - corners) + np.roll(bar, -1, axis=0) * corners).reshape(-1, 2)
            start = -math.pi / 2 + (math.pi / teeth if count % 2 else 0)
            for k in range(8):
                angle = 2 * math.pi / teeth * k / 8
                w = turned(wheel, start + angle)
                for extra, hit in ((0, False), (0.03, False), (0.08, True), (-0.08, True)):
                    move = np.array([angle * g["r"] + extra, -g["r"]])
                    with self.subTest(teeth=teeth, step=k, extra=extra):
                        if hit and teeth < 17:
                            continue
                        self.assertEqual(within(bar_points + move, w) + within(w, bar + move) > 0, hit)

    def test_sizes_from_measurements(self):
        g = gear_pair(fp_normalize(GEAR, {"size_by": "outside", "outside": 26, "teeth": 24}))
        self.assertAlmostEqual(g["module"], 1.0)
        for shift in (0, 0.3):
            g = gear_pair(fp_normalize(GEAR, {"size_by": "distance", "distance": 50, "teeth": 20, "mate_teeth": 30, "shift": shift}))
            self.assertAlmostEqual(g["distance"], 50)
        _, items = build(DOUBLE_GEAR, {"large_outside": 50, "small_outside": 16})
        section_radius = lambda z: np.hypot(*section(items["Double gear"]["mesh"], z).reshape(-1, 2).T).max()  # noqa: E731
        self.assertAlmostEqual(section_radius(3), 25, delta=0.02)
        self.assertAlmostEqual(section_radius(12), 8, delta=0.02)

    def test_printed_pairs_mesh_in_the_preview_at_every_height(self):
        """The real meshes, posed and turned as the preview does it."""
        for style in ("straight", "helical", "herringbone"):
            for teeth in ((16, 33), (13, 24)):
                p, items = build(GEAR, {"mate": "print", "style": style, "teeth": teeth[0], "mate_teeth": teeth[1], "play": 0.2})
                a, b = items["Gear"], items["Second gear"]
                for share in (0, 0.13, 0.41):
                    placed = []
                    for item in (a, b):
                        m, mesh = item["motion"], fp_transform(item["mesh"], item["assembled"])
                        turn = math.radians(share * m["range"][1])
                        placed.append((mesh, turn, np.array(m["origin"][:2])))
                    for z in (0.7, 3.1, 5.3, 7.6):
                        cut = []
                        for mesh, turn, centre in placed:
                            s = section(mesh, z)
                            cut.append(turned((s - centre).reshape(-1, 2), turn, centre).reshape(-1, 2, 2))
                        with self.subTest(style=style, teeth=teeth, share=share, z=z):
                            self.assertFalse(in_section(cut[0].reshape(-1, 2), cut[1]).any())
                            self.assertFalse(in_section(cut[1].reshape(-1, 2), cut[0]).any())

    def test_ratio_and_facts(self):
        p = fp_normalize(GEAR, {"mate": "print"})
        facts = dict(GEAR["check"](p)["facts"])
        self.assertEqual((facts["Distance between shafts"], facts["Gear ratio"]), ("54.00 mm", "1 : 2"))
        self.assertTrue(GEAR["check"](fp_normalize(GEAR, {"size_by": "distance"}))["errors"])


class ShaftTests(unittest.TestCase):
    """A shaft of the stated size enters; one slightly larger does not."""
    SHAPES = {
        "round": lambda a: (5 * np.cos(a), 5 * np.sin(a)),
        "d": lambda a: (np.minimum(5 * np.cos(a), 4), 5 * np.sin(a)),
        "flats": lambda a: (np.clip(5 * np.cos(a), -4.5, 4.5), 5 * np.sin(a)),
        "square": lambda a: (5 * np.cos(a) / np.maximum(abs(np.cos(a)), abs(np.sin(a))), 5 * np.sin(a) / np.maximum(abs(np.cos(a)), abs(np.sin(a)))),
        "hex": lambda a: tuple(5 / np.cos((a + math.pi / 6) % (math.pi / 3) - math.pi / 6) * f(a) for f in (np.cos, np.sin)),
    }

    def test_shaft_shapes(self):
        a = np.linspace(0, 2 * math.pi, 721)
        for kind, shape in self.SHAPES.items():
            for part, d, raw in ((GEAR, "Gear", {"teeth": 30}), (BELT_PULLEY, "Pulley", {"teeth": 60}), (BELT_WHEEL, "Pulley", {})):
                _, items = build(part, {**raw, "shaft": kind, "shaft_d": 10, "flat": 9, "shaft_fit": 0.2})
                cut = section(items[d]["mesh"], 4)
                shaft = np.column_stack(shape(a))
                with self.subTest(kind=kind, part=part["id"]):
                    self.assertFalse(in_section(shaft * 1.004, cut).any())
                    self.assertTrue(in_section(shaft * 1.035, cut).all())

    def test_bearing_pocket_is_open_at_the_top(self):
        for raw in ({"teeth": 40, "width": 9}, {"teeth": 20, "width": 9, "module": 1.5, "hub_d": 40, "hub_h": 6}):
            _, items = build(GEAR, {**raw, "shaft": "bearing"})
            mesh = items["Gear"]["mesh"]
            top = mesh.bounds_mm["max"][2]
            ring = np.column_stack([f(np.linspace(0, 6, 60)) for f in (np.cos, np.sin)])
            for z in (top - 0.1, top - 6.9):
                self.assertFalse(in_section(ring * 11, section(mesh, z)).any())
            self.assertTrue(in_section(ring * 10, section(mesh, top - 7.3)).all())

    def test_set_screw_reaches_the_shaft_and_the_nut_can_drop_in(self):
        _, items = build(GEAR, {"teeth": 16, "shaft": "d", "hub_d": 20, "hub_h": 9, "set_screw": "M3"})
        mesh = items["Gear"]["mesh"]
        z = 8 + 4.5
        x = np.linspace(2.5, 10.5, 50)
        self.assertFalse(in_section(np.column_stack((x, x * 0 + 0.01)), section(mesh, z + 0.01)).any())
        nut = np.array([(px, py) for px in np.linspace(3.5, 5.9, 8) for py in np.linspace(-2.75, 2.75, 9)])
        for h in np.linspace(z - 2.7, 16.9, 8):
            hit = in_section(nut + (0.1, 0.003), section(mesh, h))
            self.assertFalse(hit.any(), h)


class PulleyTests(unittest.TestCase):
    def test_known_outside_diameters(self):
        for belt, teeth, size in (("GT2", 20, 12.22), ("GT2", 36, 22.41), ("5M", 30, 46.60), ("3M", 20, 18.34), ("T5", 20, 31.0),
                                  ("T5", 40, 62.85), ("T2.5", 20, 15.40), ("XL", 20, 31.83)):
            self.assertAlmostEqual(2 * pulley_sizes(fp_normalize(BELT_PULLEY, {"belt": belt, "teeth": teeth}))["outer"], size, delta=0.03)

    def test_belt_teeth_fit_the_grooves(self):
        # Half the width of the belt's tooth at a depth below the land.
        def curved(tip, side, offset, height):
            low = height - tip
            c = low - math.sqrt((side - tip) ** 2 - offset ** 2)
            meet = c + side * (low - c) / math.hypot(low - c, offset)
            return lambda y: math.sqrt(side ** 2 - (y - c) ** 2) - offset if y < meet else math.sqrt(max(0, tip ** 2 - (y - low) ** 2))

        teeth = {"GT2": (curved(0.555, 1.0, 0.40, 0.75), 0.75), "GT3": (curved(0.85, 1.52, 0.61, 1.14), 1.14),
                 "3M": (lambda y: math.sqrt(max(0, 0.89 ** 2 - max(0, y - 0.33) ** 2)), 1.22),
                 "5M": (lambda y: math.sqrt(max(0, 1.49 ** 2 - max(0, y - 0.57) ** 2)), 2.06),
                 "T2.5": (lambda y: 0.75 - y * math.tan(math.radians(20)), 0.7),
                 "T5": (lambda y: 1.325 - y * math.tan(math.radians(20)), 1.2),
                 "MXL": (lambda y: 0.57 - y * math.tan(math.radians(20)), 0.51),
                 "XL": (lambda y: 1.285 - y * math.tan(math.radians(25)), 1.27)}
        self.assertEqual(set(teeth), set(BELT_PROFILES))
        for belt, (half, height) in teeth.items():
            _, items = build(BELT_PULLEY, {"belt": belt, "teeth": 30, "groove_fit": 0.1})
            d = pulley_sizes(fp_normalize(BELT_PULLEY, {"belt": belt, "teeth": 30}))
            cut = section(items["Pulley"]["mesh"], (d["z0"] + d["z1"]) / 2)
            y = np.linspace(0.02, height, 25)
            tooth = np.array([(d["outer"] - q, s * half(q)) for q in y for s in (-1, 1)])
            with self.subTest(belt=belt):
                self.assertFalse(in_section(tooth, cut).any())
                wide = np.array([(d["outer"] - q, s * (half(q) + 0.33 * d["pitch"] / 2)) for q in y[:12] for s in (-1, 1)])
                self.assertTrue(in_section(wide, cut).any(), "groove far too wide")

    def test_belt_length(self):
        self.assertEqual(belt_choice(2, 20, 20, 80)[0], 100)
        self.assertAlmostEqual(belt_choice(2, 20, 20, 80)[1], 80, places=6)
        teeth, c = belt_choice(2, 20, 60, 100)
        r1, r2 = 20 / math.pi, 60 / math.pi
        a = math.asin((r2 - r1) / c)
        self.assertAlmostEqual(teeth * 2, 2 * c * math.cos(a) + r1 * (math.pi - 2 * a) + r2 * (math.pi + 2 * a), places=6)
        self.assertLess(abs(c - 100), 1)

    def test_v_belt_halves_meet_and_bolts_line_up(self):
        for section_name, size in (("Z", 84), ("A", 130), ("B", 200)):
            _, items = build(BELT_WHEEL, {"groove": "v", "section": section_name, "outside": size, "shaft_d": 14})
            a, b = (fp_transform(items[k]["mesh"], items[k]["assembled"]) for k in ("Half for the nuts", "Half for the screw heads"))
            half = a.bounds_mm["max"][2]
            self.assertAlmostEqual(half, b.bounds_mm["min"][2], places=4)
            angle = 2 * math.pi * np.arange(3600) / 3600
            low, high = section(a, half - 0.5), section(b, half + 0.5)
            for r in np.linspace(5, size / 2, 40):
                ring = np.column_stack((r * np.cos(angle), r * np.sin(angle)))
                self.assertLess(np.mean(in_section(ring, low) != in_section(ring, high)), 0.01)

    def test_grooves_print_without_supports(self):
        """Outside the grooves of a V-belt half nothing hangs over more than 45 degrees."""
        for raw in ({}, {"cord": 12, "outside": 100}, {"groove": "flat"}, {"groove": "v", "outside": 84}):
            _, items = build(BELT_WHEEL, raw)
            for item in items.values():
                mesh = item["mesh"]
                tri = np.asarray(mesh.vertices, float)[mesh.triangles]
                outside = (np.hypot(tri[:, :, 0], tri[:, :, 1]).min(axis=1) > belt_wheel_sizes(fp_normalize(BELT_WHEEL, raw))["root"] - 0.1)
                above = tri[:, :, 2].min(axis=1) > 0.01
                normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[outside & above]
                slope = normals[:, 2] / np.maximum(np.linalg.norm(normals, axis=1), 1e-12)
                self.assertGreater(slope.min(), -math.cos(math.radians(44)))


class EverySizeTests(unittest.TestCase):
    def test_defaults_and_presets_have_no_errors(self):
        for d in GEAR_PARTS:
            for preset in [{"params": {}}, *d["presets"]]:
                _, items = build(d, preset["params"])
                for item in items.values():
                    self.assertTrue(closed(item["mesh"]), (d["id"], preset))

    def random_sizes(self, d, seed=7, wanted=15):
        """Some fields changed at random; combinations the form refuses are skipped."""
        rng, built = random.Random(seed), 0
        for _ in range(40 * wanted):
            raw = {}
            for f in d["fields"]:
                if rng.random() > 0.35:
                    continue
                if f["type"] == "select":
                    raw[f["key"]] = rng.choice(f["options"])[0]
                elif f["type"] == "toggle":
                    raw[f["key"]] = rng.random() < 0.5
                else:
                    top = min(f["max"], 70) if f["type"] == "integer" else min(f["max"], 3 * f["default"] + 1)
                    raw[f["key"]] = rng.uniform(f["min"], top)
            p = fp_normalize(d, raw)
            if d["check"](p)["errors"]:
                continue
            for item in d["build"](p):
                with self.subTest(part=d["id"], raw=raw, item=item["name"]):
                    mesh = item["mesh"]
                    self.assertTrue(closed(mesh))
                    self.assertGreater(mesh.volume_cm3, 0)
                    self.assertAlmostEqual(mesh.bounds_mm["min"][2], 0, places=4)
            built += 1
            if built == wanted:
                return
        self.fail(f"{d['id']}: only {built} usable sizes")

    def test_random_gears(self):
        self.random_sizes(GEAR)

    def test_very_large_slanted_gears_and_a_second_gear_smaller_than_the_shaft(self):
        for raw in ({"teeth": 55, "module": 8.3, "style": "herringbone", "width": 50, "mate": "print", "mate_teeth": 80},
                    {"teeth": 60, "style": "helical", "mate": "have", "mate_teeth": 6, "shaft_d": 20},
                    {"teeth": 60, "width": 9, "mate": "have", "mate_teeth": 6, "shaft": "bearing"}):
            for item in build(GEAR, raw)[1].values():
                self.assertTrue(closed(item["mesh"]), (raw, item["name"]))

    def test_random_double_gears(self):
        self.random_sizes(DOUBLE_GEAR)

    def test_random_racks(self):
        self.random_sizes(RACK)

    def test_random_belt_pulleys(self):
        self.random_sizes(BELT_PULLEY)
        self.random_sizes(BELT_WHEEL)


if __name__ == "__main__":
    unittest.main()
