"""Offline font reading for the Typography & Graphics Studio.

Pure Python, no dependencies: reads TrueType (glyf), OpenType/CFF and TrueType
collections, returns glyph outlines as path commands in font units, horizontal
advances, legacy ``kern`` and GPOS pair kerning, and the naming/classification
data used by the font browser. Variable fonts are read at their default
instance. CFF2 outlines are reported as unsupported instead of guessed.
"""

from __future__ import annotations

import json
import math
import os
import struct
import sys
import threading
from pathlib import Path
from typing import Any

BUNDLED_FAMILY = "Roboto"
_FONT_EXTENSIONS = (".ttf", ".otf", ".ttc", ".otc")


class FontError(ValueError):
    pass


def _u16(b, o):
    return (b[o] << 8) | b[o + 1]


def _i16(b, o):
    v = (b[o] << 8) | b[o + 1]
    return v - 0x10000 if v & 0x8000 else v


def _u32(b, o):
    return (b[o] << 24) | (b[o + 1] << 16) | (b[o + 2] << 8) | b[o + 3]


def _table_directory(data: bytes, offset: int) -> dict[str, tuple[int, int]]:
    if len(data) < offset + 12:
        raise FontError("Font file is truncated.")
    tag = data[offset:offset + 4]
    if tag not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
        raise FontError("Not a TrueType/OpenType font.")
    count = _u16(data, offset + 4)
    tables = {}
    for i in range(count):
        rec = offset + 12 + 16 * i
        name = data[rec:rec + 4].decode("latin-1")
        start, length = _u32(data, rec + 8), _u32(data, rec + 12)
        if start + length > len(data):
            raise FontError("Font table '%s' is truncated." % name)
        tables[name] = (start, length)
    return tables


def collection_offsets(data: bytes) -> list[int]:
    if data[:4] in (b"ttcf",):
        count = _u32(data, 8)
        return [_u32(data, 12 + 4 * i) for i in range(min(count, 512))]
    return [0]


# ---------------------------------------------------------------------------
# naming / classification (also used by the fast directory scanner)


def _decode_name(platform: int, encoding: int, raw: bytes) -> str | None:
    try:
        if platform == 3 or platform == 0:
            return raw.decode("utf-16-be")
        if platform == 1 and encoding == 0:
            return raw.decode("mac_roman")
    except UnicodeDecodeError:
        return None
    return None


def _read_names(data: bytes, start: int) -> dict[int, str]:
    count, string_offset = _u16(data, start + 2), _u16(data, start + 4)
    best: dict[int, tuple[int, str]] = {}
    for i in range(count):
        rec = start + 6 + 12 * i
        platform, encoding, language, name_id = (_u16(data, rec + k) for k in (0, 2, 4, 6))
        length, offset = _u16(data, rec + 8), _u16(data, rec + 10)
        if name_id not in (1, 2, 4, 6, 16, 17):
            continue
        raw = data[start + string_offset + offset:start + string_offset + offset + length]
        text = _decode_name(platform, encoding, raw)
        if not text:
            continue
        # Prefer Windows English, then any Windows, then Unicode, then Mac.
        rank = 0 if (platform == 3 and language == 0x409) else 1 if platform == 3 else 2 if platform == 0 else 3
        if name_id not in best or rank < best[name_id][0]:
            best[name_id] = (rank, text.strip())
    return {k: v for k, (_, v) in best.items()}


def classify_font(names: dict[int, str], os2: bytes | None, fixed_pitch: bool) -> str:
    family = (names.get(16) or names.get(1) or "").lower()
    if fixed_pitch or any(w in family for w in ("mono", "code", "courier", "consol", "menlo")):
        return "monospace"
    if os2 is not None and len(os2) >= 42:
        family_class = os2[30]
        panose_family, panose_serif = os2[32], os2[33]
        if panose_family == 3 or family_class == 10:
            return "script"
        if panose_family in (4, 5) or family_class in (9, 12):
            return "display"
        if family_class == 8 or panose_serif in (11, 12, 13):
            return "sans"
        if family_class in (1, 2, 3, 4, 5, 7) or (panose_family == 2 and 2 <= panose_serif <= 10):
            return "serif"
    if any(w in family for w in ("serif", "times", "georgia", "garamond", "roman", "book")) and "sans" not in family:
        return "serif"
    if any(w in family for w in ("script", "hand", "brush", "comic")):
        return "script"
    return "sans"


def _read_at(handle, offset, length):
    handle.seek(offset)
    return handle.read(length)


def scan_font_file(path: str | Path) -> list[dict[str, Any]]:
    """Read only the names and classification tables of every face in a file."""
    path = str(path)
    faces = []
    with open(path, "rb") as handle:
        head = handle.read(12)
        if head[:4] == b"ttcf":
            count = min(_u32(head, 8), 512)
            raw = handle.read(4 * count)
            offsets = [_u32(raw, 4 * i) for i in range(count)]
        else:
            offsets = [0]
        for index, offset in enumerate(offsets):
            header = _read_at(handle, offset, 12)
            if len(header) < 12:
                continue
            count = _u16(header, 4)
            directory = header + _read_at(handle, offset + 12, 16 * count)
            if header[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
                continue
            tables = {}
            for i in range(count):
                rec = 12 + 16 * i
                tables[directory[rec:rec + 4].decode("latin-1")] = (
                    _u32(directory, rec + 8), _u32(directory, rec + 12))
            if "name" not in tables or "cmap" not in tables:
                continue
            outline = "glyf" if "glyf" in tables else "CFF " if "CFF " in tables else None
            if outline is None:
                continue  # bitmap-only, CFF2 or SVG/emoji faces cannot become geometry
            name_data = _read_at(handle, *tables["name"])
            names = _read_names(name_data, 0)
            os2 = _read_at(handle, *tables["OS/2"]) if "OS/2" in tables else None
            post = _read_at(handle, tables["post"][0], 16) if "post" in tables else b""
            fixed = len(post) >= 16 and _u32(post, 12) != 0
            weight = _u16(os2, 4) if os2 and len(os2) >= 6 else 400
            selection = _u16(os2, 62) if os2 and len(os2) >= 64 else 0
            family = names.get(16) or names.get(1)
            if not family or family.startswith("."):
                continue  # hidden system UI faces
            style = names.get(17) or names.get(2) or "Regular"
            faces.append({
                "path": path,
                "index": index,
                "family": family,
                "style": style,
                "full_name": names.get(4) or (family + " " + style),
                "postscript": names.get(6) or "",
                "weight": int(weight),
                "italic": bool(selection & 1) or "italic" in style.lower() or "oblique" in style.lower(),
                "category": classify_font(names, os2, fixed),
                "variable": "fvar" in tables,
            })
    return faces


# ---------------------------------------------------------------------------
# glyph outlines


class Font:
    """One face of a font file, parsed lazily."""

    def __init__(self, data: bytes, index: int = 0, source: str = ""):
        self.data = data
        self.source = source
        offsets = collection_offsets(data)
        if index >= len(offsets):
            raise FontError("Font collection has no face %d." % index)
        self.tables = _table_directory(data, offsets[index])
        for required in ("head", "hhea", "hmtx", "maxp", "cmap"):
            if required not in self.tables:
                raise FontError("Font is missing its '%s' table." % required)
        head = self._table("head")
        self.units_per_em = _u16(head, 18) or 1000
        self.index_to_loc_long = _i16(head, 50) == 1
        maxp = self._table("maxp")
        self.num_glyphs = _u16(maxp, 4)
        hhea = self._table("hhea")
        self.ascender = _i16(hhea, 4)
        self.descender = _i16(hhea, 6)
        self.line_gap = _i16(hhea, 8)
        self.num_hmetrics = _u16(hhea, 34)
        names_start = self.tables.get("name")
        self.names = _read_names(data, names_start[0]) if names_start else {}
        self.family = self.names.get(16) or self.names.get(1) or "Font"
        self.style = self.names.get(17) or self.names.get(2) or "Regular"
        self.cap_height = None
        self.x_height = None
        if "OS/2" in self.tables:
            os2 = self._table("OS/2")
            version = _u16(os2, 0)
            if len(os2) >= 78:
                typo_asc, typo_desc, typo_gap = _i16(os2, 68), _i16(os2, 70), _i16(os2, 72)
                if _u16(os2, 62) & (1 << 7):  # USE_TYPO_METRICS
                    self.ascender, self.descender, self.line_gap = typo_asc, typo_desc, typo_gap
            if version >= 2 and len(os2) >= 90:
                self.x_height = _i16(os2, 86) or None
                self.cap_height = _i16(os2, 88) or None
        self._cmap = None
        self._advances = None
        self._loca = None
        self._cff = None
        self._kern = None
        self._gpos = None
        self._glyph_cache: dict[int, list] = {}
        if "glyf" in self.tables and "loca" in self.tables:
            self.outline_format = "glyf"
        elif "CFF " in self.tables:
            self.outline_format = "cff"
        elif "CFF2" in self.tables:
            raise FontError("CFF2 variable OpenType fonts are not supported yet.")
        else:
            raise FontError("Font has no vector outlines.")
        if self.cap_height is None:
            box = self.glyph_bounds(self.glyph_index(ord("H")))
            self.cap_height = box[3] if box else int(self.units_per_em * 0.7)

    def _table(self, tag):
        start, length = self.tables[tag]
        return self.data[start:start + length]

    # --- character map -----------------------------------------------------
    def glyph_index(self, codepoint: int) -> int:
        if self._cmap is None:
            self._cmap = self._read_cmap()
        return self._cmap(codepoint)

    def _read_cmap(self):
        data = self.data
        start = self.tables["cmap"][0]
        count = _u16(data, start + 2)
        subtables = {}
        for i in range(count):
            rec = start + 4 + 8 * i
            platform, encoding = _u16(data, rec), _u16(data, rec + 2)
            subtables[(platform, encoding)] = start + _u32(data, rec + 4)
        for key in ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 2), (0, 1), (0, 0), (3, 0), (1, 0)):
            if key in subtables:
                offset = subtables[key]
                fmt = _u16(data, offset)
                if fmt == 12:
                    return self._cmap12(offset)
                if fmt == 4:
                    return self._cmap4(offset, symbol=key == (3, 0))
                if fmt == 0:
                    table = data[offset + 6:offset + 262]
                    return lambda c: table[c] if 0 <= c < 256 else 0
                if fmt == 6:
                    first, n = _u16(data, offset + 6), _u16(data, offset + 8)
                    return lambda c: _u16(data, offset + 10 + 2 * (c - first)) if first <= c < first + n else 0
        raise FontError("Font has no usable Unicode character map.")

    def _cmap4(self, offset, symbol=False):
        data = self.data
        segx2 = _u16(data, offset + 6)
        ends = offset + 14
        starts = ends + segx2 + 2
        deltas = starts + segx2
        ranges = deltas + segx2
        n = segx2 // 2
        end_codes = [_u16(data, ends + 2 * i) for i in range(n)]
        cache: dict[int, int] = {}

        def lookup(c):
            if c in cache:
                return cache[c]
            if symbol and c < 0x100:
                c2 = 0xF000 + c
            else:
                c2 = c
            result = 0
            if c2 <= 0xFFFF:
                lo, hi = 0, n - 1
                while lo < hi:
                    mid = (lo + hi) // 2
                    if end_codes[mid] < c2:
                        lo = mid + 1
                    else:
                        hi = mid
                start = _u16(data, starts + 2 * lo)
                if start <= c2 <= end_codes[lo]:
                    delta = _u16(data, deltas + 2 * lo)
                    ro = _u16(data, ranges + 2 * lo)
                    if ro == 0:
                        result = (c2 + delta) & 0xFFFF
                    else:
                        at = ranges + 2 * lo + ro + 2 * (c2 - start)
                        g = _u16(data, at) if at + 1 < len(data) else 0
                        result = (g + delta) & 0xFFFF if g else 0
            cache[c] = result
            return result

        return lookup

    def _cmap12(self, offset):
        data = self.data
        groups = _u32(data, offset + 12)
        starts, ends, glyphs = [], [], []
        for i in range(groups):
            rec = offset + 16 + 12 * i
            starts.append(_u32(data, rec))
            ends.append(_u32(data, rec + 4))
            glyphs.append(_u32(data, rec + 8))

        def lookup(c):
            lo, hi = 0, len(starts) - 1
            while lo <= hi:
                mid = (lo + hi) // 2
                if c < starts[mid]:
                    hi = mid - 1
                elif c > ends[mid]:
                    lo = mid + 1
                else:
                    return glyphs[mid] + c - starts[mid]
            return 0

        return lookup

    # --- metrics ------------------------------------------------------------
    def advance(self, glyph: int) -> int:
        if self._advances is None:
            start = self.tables["hmtx"][0]
            self._advances = [_u16(self.data, start + 4 * i) for i in range(self.num_hmetrics)]
        if not self._advances:
            return self.units_per_em // 2
        return self._advances[min(glyph, len(self._advances) - 1)]

    def kerning(self, left: int, right: int) -> int:
        if self._gpos is None:
            self._gpos = self._read_gpos_kerning()
        if self._gpos:
            for subtable in self._gpos:
                value = subtable(left, right)
                if value is not None:
                    return value
            return 0
        if self._kern is None:
            self._kern = self._read_kern()
        return self._kern.get((left, right), 0)

    def _read_kern(self):
        pairs: dict[tuple[int, int], int] = {}
        if "kern" not in self.tables:
            return pairs
        data = self.data
        start = self.tables["kern"][0]
        if _u16(data, start) != 0:
            return pairs  # Apple 'kern' version 1 tables are rare; ignore.
        n, at = _u16(data, start + 2), start + 4
        for _ in range(n):
            length, coverage = _u16(data, at + 2), _u16(data, at + 4)
            if coverage >> 8 == 0 and coverage & 1:
                count = _u16(data, at + 6)
                for i in range(count):
                    rec = at + 14 + 6 * i
                    pairs[(_u16(data, rec), _u16(data, rec + 2))] = _i16(data, rec + 4)
            at += length
        return pairs

    def _coverage(self, offset):
        data = self.data
        fmt = _u16(data, offset)
        table: dict[int, int] = {}
        if fmt == 1:
            for i in range(_u16(data, offset + 2)):
                table[_u16(data, offset + 4 + 2 * i)] = i
        elif fmt == 2:
            for i in range(_u16(data, offset + 2)):
                rec = offset + 4 + 6 * i
                start, end, index = _u16(data, rec), _u16(data, rec + 2), _u16(data, rec + 4)
                for g in range(start, end + 1):
                    table[g] = index + g - start
        return table

    def _class_def(self, offset):
        data = self.data
        fmt = _u16(data, offset)
        table: dict[int, int] = {}
        if fmt == 1:
            first = _u16(data, offset + 2)
            for i in range(_u16(data, offset + 4)):
                table[first + i] = _u16(data, offset + 6 + 2 * i)
        elif fmt == 2:
            for i in range(_u16(data, offset + 2)):
                rec = offset + 4 + 6 * i
                start, end, cls = _u16(data, rec), _u16(data, rec + 2), _u16(data, rec + 4)
                for g in range(start, end + 1):
                    table[g] = cls
        return table

    @staticmethod
    def _value_size(fmt):
        return 2 * bin(fmt & 0xFF).count("1")

    def _x_advance(self, at, fmt):
        if not fmt & 0x0004:
            return 0
        skip = 2 * bin(fmt & 0x0003).count("1")
        return _i16(self.data, at + skip)

    def _read_gpos_kerning(self):
        if "GPOS" not in self.tables:
            return []
        data = self.data
        base = self.tables["GPOS"][0]
        try:
            feature_list = base + _u16(data, base + 6)
            lookup_list = base + _u16(data, base + 8)
            lookups = set()
            for i in range(_u16(data, feature_list)):
                rec = feature_list + 2 + 6 * i
                if data[rec:rec + 4] == b"kern":
                    feature = feature_list + _u16(data, rec + 4)
                    for k in range(_u16(data, feature + 2)):
                        lookups.add(_u16(data, feature + 4 + 2 * k))
            subtables = []
            for index in sorted(lookups):
                lookup = lookup_list + _u16(data, lookup_list + 2 + 2 * index)
                kind = _u16(data, lookup)
                for k in range(_u16(data, lookup + 4)):
                    sub = lookup + _u16(data, lookup + 6 + 2 * k)
                    sub_kind = kind
                    if kind == 9:
                        sub_kind = _u16(data, sub + 2)
                        sub = sub + _u32(data, sub + 4)
                    if sub_kind == 2:
                        subtables.append(self._pair_subtable(sub))
            return subtables
        except (IndexError, struct.error):
            return []

    def _pair_subtable(self, sub):
        data = self.data
        fmt = _u16(data, sub)
        coverage = self._coverage(sub + _u16(data, sub + 2))
        vf1, vf2 = _u16(data, sub + 4), _u16(data, sub + 6)
        size1, size2 = self._value_size(vf1), self._value_size(vf2)
        if fmt == 1:
            set_offsets = [sub + _u16(data, sub + 10 + 2 * i) for i in range(_u16(data, sub + 8))]
            cache: dict[int, dict[int, int]] = {}

            def pair1(left, right):
                index = coverage.get(left)
                if index is None or index >= len(set_offsets):
                    return None
                table = cache.get(index)
                if table is None:
                    at = set_offsets[index]
                    table = {}
                    record = 2 + size1 + size2
                    for i in range(_u16(data, at)):
                        rec = at + 2 + record * i
                        table[_u16(data, rec)] = self._x_advance(rec + 2, vf1)
                    cache[index] = table
                return table.get(right)

            return pair1
        if fmt == 2:
            class1 = self._class_def(sub + _u16(data, sub + 8))
            class2 = self._class_def(sub + _u16(data, sub + 10))
            count1, count2 = _u16(data, sub + 12), _u16(data, sub + 14)
            record = size1 + size2

            def pair2(left, right):
                if left not in coverage:
                    return None
                c1, c2 = class1.get(left, 0), class2.get(right, 0)
                if c1 >= count1 or c2 >= count2:
                    return None
                rec = sub + 16 + (c1 * count2 + c2) * record
                return self._x_advance(rec, vf1)

            return pair2
        return lambda left, right: None

    # --- outlines -----------------------------------------------------------
    def glyph_path(self, glyph: int) -> list[tuple]:
        """Path commands (M, L, Q, C, Z) in font units, y up."""
        if glyph in self._glyph_cache:
            return self._glyph_cache[glyph]
        if self.outline_format == "glyf":
            path = self._glyf_path(glyph, 0)
        else:
            path = self._cff_path(glyph)
        self._glyph_cache[glyph] = path
        return path

    def glyph_bounds(self, glyph):
        xs, ys = [], []
        for cmd in self.glyph_path(glyph):
            pts = cmd[1:]
            xs.extend(pts[0::2])
            ys.extend(pts[1::2])
        if not xs:
            return None
        return (min(xs), min(ys), max(xs), max(ys))

    def _glyph_offset(self, glyph):
        if self._loca is None:
            start, length = self.tables["loca"]
            if self.index_to_loc_long:
                self._loca = struct.unpack(">%dI" % (length // 4), self.data[start:start + length - length % 4])
            else:
                self._loca = [2 * v for v in struct.unpack(">%dH" % (length // 2), self.data[start:start + length - length % 2])]
        if glyph + 1 >= len(self._loca):
            return None
        a, b = self._loca[glyph], self._loca[glyph + 1]
        if b <= a:
            return None
        return self.tables["glyf"][0] + a

    def _glyf_path(self, glyph, depth):
        if depth > 8 or glyph >= self.num_glyphs:
            return []
        offset = self._glyph_offset(glyph)
        if offset is None:
            return []
        data = self.data
        contours = _i16(data, offset)
        if contours >= 0:
            return self._glyf_simple(offset, contours)
        path = []
        at = offset + 10
        while True:
            flags, child = _u16(data, at), _u16(data, at + 2)
            at += 4
            if flags & 0x0001:
                a1, a2 = _i16(data, at), _i16(data, at + 2)
                at += 4
            else:
                a1, a2 = data[at], data[at + 1]
                a1 = a1 - 256 if a1 > 127 else a1
                a2 = a2 - 256 if a2 > 127 else a2
                at += 2
            dx, dy = (a1, a2) if flags & 0x0002 else (0, 0)
            xx, xy, yx, yy = 1.0, 0.0, 0.0, 1.0
            if flags & 0x0008:
                xx = yy = _i16(data, at) / 16384.0
                at += 2
            elif flags & 0x0040:
                xx, yy = _i16(data, at) / 16384.0, _i16(data, at + 2) / 16384.0
                at += 4
            elif flags & 0x0080:
                xx, xy, yx, yy = (_i16(data, at + 2 * k) / 16384.0 for k in range(4))
                at += 8
            for cmd in self._glyf_path(child, depth + 1):
                if cmd[0] == "Z":
                    path.append(cmd)
                    continue
                coords = []
                for k in range(1, len(cmd), 2):
                    x, y = cmd[k], cmd[k + 1]
                    coords.extend((xx * x + yx * y + dx, xy * x + yy * y + dy))
                path.append((cmd[0], *coords))
            if not flags & 0x0020:
                break
        return path

    def _glyf_simple(self, offset, contours):
        data = self.data
        if contours == 0:
            return []
        ends = [_u16(data, offset + 10 + 2 * i) for i in range(contours)]
        count = ends[-1] + 1
        at = offset + 10 + 2 * contours
        at += 2 + _u16(data, at)
        flags = []
        while len(flags) < count:
            f = data[at]
            at += 1
            flags.append(f)
            if f & 8:
                repeat = data[at]
                at += 1
                flags.extend([f] * repeat)
        flags = flags[:count]
        xs, ys = [], []
        value = 0
        for f in flags:
            if f & 2:
                d = data[at]
                at += 1
                value += d if f & 16 else -d
            elif not f & 16:
                value += _i16(data, at)
                at += 2
            xs.append(value)
        value = 0
        for f in flags:
            if f & 4:
                d = data[at]
                at += 1
                value += d if f & 32 else -d
            elif not f & 32:
                value += _i16(data, at)
                at += 2
            ys.append(value)
        path = []
        start = 0
        for end in ends:
            pts = [(xs[i], ys[i], bool(flags[i] & 1)) for i in range(start, end + 1)]
            start = end + 1
            if len(pts) < 2:
                continue
            path.extend(_quadratic_contour(pts))
        return path

    # --- CFF ----------------------------------------------------------------
    def _cff_path(self, glyph):
        if self._cff is None:
            self._cff = _CFF(self.data, *self.tables["CFF "])
        return self._cff.glyph_path(glyph)


def _quadratic_contour(pts):
    n = len(pts)
    first_on = next((i for i, p in enumerate(pts) if p[2]), None)
    if first_on is None:
        # All off-curve: start at the implied midpoint of the first two.
        x = (pts[0][0] + pts[1][0]) / 2
        y = (pts[0][1] + pts[1][1]) / 2
        pts = [(x, y, True)] + pts[1:] + [pts[0]]
        first_on = 0
        n = len(pts)
    order = pts[first_on:] + pts[:first_on]
    out = [("M", order[0][0], order[0][1])]
    control = None
    for x, y, on in order[1:] + [order[0]]:
        if on:
            if control is None:
                out.append(("L", x, y))
            else:
                out.append(("Q", control[0], control[1], x, y))
                control = None
        else:
            if control is not None:
                mx, my = (control[0] + x) / 2, (control[1] + y) / 2
                out.append(("Q", control[0], control[1], mx, my))
            control = (x, y)
    out.append(("Z",))
    return out


class _CFF:
    def __init__(self, data, start, length):
        self.data = data[start:start + length]
        d = self.data
        header_size = d[2]
        at, _names = self._index(header_size)
        at, top_dicts = self._index(at)
        at, self.strings = self._index(at)
        at, self.global_subrs = self._index(at)
        top = self._dict(top_dicts[0])
        if 17 not in top:
            raise FontError("CFF font has no CharStrings.")
        _, self.charstrings = self._index(int(top[17][0]))
        self.cid = (12, 30) in top
        self.private = []
        if self.cid:
            _, fds = self._index(int(top[(12, 36)][0]))
            for fd in fds:
                self.private.append(self._private(self._dict(fd)))
            self.fd_select = self._fd_select(int(top[(12, 37)][0]))
        else:
            self.private.append(self._private(top))
            self.fd_select = None

    def _private(self, top):
        if 18 not in top:
            return []
        size, offset = int(top[18][0]), int(top[18][1])
        private = self._dict(self.data[offset:offset + size])
        if 19 in private:
            _, subrs = self._index(offset + int(private[19][0]))
            return subrs
        return []

    def _fd_select(self, offset):
        d = self.data
        fmt = d[offset]
        if fmt == 0:
            return lambda g: d[offset + 1 + g]
        if fmt == 3:
            n = _u16(d, offset + 1)
            ranges = [(_u16(d, offset + 3 + 3 * i), d[offset + 5 + 3 * i]) for i in range(n)]

            def select(g):
                fd = 0
                for first, value in ranges:
                    if first > g:
                        break
                    fd = value
                return fd

            return select
        return lambda g: 0

    def _index(self, at):
        d = self.data
        count = _u16(d, at)
        if count == 0:
            return at + 2, []
        size = d[at + 2]
        offsets = []
        for i in range(count + 1):
            o = at + 3 + i * size
            v = 0
            for k in range(size):
                v = (v << 8) | d[o + k]
            offsets.append(v)
        base = at + 3 + (count + 1) * size - 1
        items = [d[base + offsets[i]:base + offsets[i + 1]] for i in range(count)]
        return base + offsets[-1], items

    @staticmethod
    def _dict(raw):
        out, stack, i = {}, [], 0
        while i < len(raw):
            b0 = raw[i]
            if b0 <= 21:
                if b0 == 12:
                    key = (12, raw[i + 1])
                    i += 2
                else:
                    key = b0
                    i += 1
                out[key] = stack
                stack = []
            elif b0 == 28:
                stack.append(_i16(raw, i + 1))
                i += 3
            elif b0 == 29:
                v = _u32(raw, i + 1)
                stack.append(v - (1 << 32) if v & 0x80000000 else v)
                i += 5
            elif b0 == 30:
                i += 1
                text = ""
                done = False
                while not done:
                    byte = raw[i]
                    i += 1
                    for nib in (byte >> 4, byte & 15):
                        if nib == 15:
                            done = True
                            break
                        text += "0123456789.EE?-"[nib] + ("-" if nib == 12 else "")
                try:
                    stack.append(float(text.replace("E-", "e-").replace("E", "e")))
                except ValueError:
                    stack.append(0.0)
            elif 32 <= b0 <= 246:
                stack.append(b0 - 139)
                i += 1
            elif 247 <= b0 <= 250:
                stack.append((b0 - 247) * 256 + raw[i + 1] + 108)
                i += 2
            elif 251 <= b0 <= 254:
                stack.append(-(b0 - 251) * 256 - raw[i + 1] - 108)
                i += 2
            else:
                i += 1
        return out

    @staticmethod
    def _bias(subrs):
        n = len(subrs)
        return 107 if n < 1240 else 1131 if n < 33900 else 32768

    def glyph_path(self, glyph):
        if glyph >= len(self.charstrings):
            return []
        fd = self.fd_select(glyph) if self.fd_select else 0
        local = self.private[fd] if fd < len(self.private) else []
        state = {"x": 0.0, "y": 0.0, "path": [], "stems": 0, "open": False, "width_done": False}
        stack: list[float] = []
        self._run(self.charstrings[glyph], local, state, stack, 0)
        if state["open"]:
            state["path"].append(("Z",))
        return state["path"]

    def _run(self, code, local, s, stack, depth):
        if depth > 12:
            return True
        path = s["path"]
        i = 0

        def move(dx, dy):
            if s["open"]:
                path.append(("Z",))
            s["x"] += dx
            s["y"] += dy
            path.append(("M", s["x"], s["y"]))
            s["open"] = True

        def line(dx, dy):
            s["x"] += dx
            s["y"] += dy
            path.append(("L", s["x"], s["y"]))

        def curve(d1x, d1y, d2x, d2y, d3x, d3y):
            x1, y1 = s["x"] + d1x, s["y"] + d1y
            x2, y2 = x1 + d2x, y1 + d2y
            s["x"], s["y"] = x2 + d3x, y2 + d3y
            path.append(("C", x1, y1, x2, y2, s["x"], s["y"]))

        def strip_width(expected):
            # The first stack-clearing operator may carry an extra width operand.
            if not s["width_done"]:
                s["width_done"] = True
                extra = (len(stack) % 2 == 1) if expected == "even" else (len(stack) > expected)
                if extra and stack:
                    stack.pop(0)

        while i < len(code):
            b0 = code[i]
            if b0 >= 32 or b0 == 28:
                if b0 == 28:
                    stack.append(_i16(code, i + 1))
                    i += 3
                elif b0 <= 246:
                    stack.append(b0 - 139)
                    i += 1
                elif b0 <= 250:
                    stack.append((b0 - 247) * 256 + code[i + 1] + 108)
                    i += 2
                elif b0 <= 254:
                    stack.append(-(b0 - 251) * 256 - code[i + 1] - 108)
                    i += 2
                else:
                    v = _u32(code, i + 1)
                    v = v - (1 << 32) if v & 0x80000000 else v
                    stack.append(v / 65536.0)
                    i += 5
                continue
            i += 1
            if b0 in (1, 3, 18, 23):  # stems
                strip_width("even")
                s["stems"] += len(stack) // 2
                stack.clear()
            elif b0 in (19, 20):  # hintmask / cntrmask
                strip_width("even")
                s["stems"] += len(stack) // 2
                stack.clear()
                i += (s["stems"] + 7) // 8
            elif b0 == 21:
                strip_width(2)
                move(stack[-2], stack[-1])
                stack.clear()
            elif b0 == 22:
                strip_width(1)
                move(stack[-1], 0)
                stack.clear()
            elif b0 == 4:
                strip_width(1)
                move(0, stack[-1])
                stack.clear()
            elif b0 == 5:
                for k in range(0, len(stack) - 1, 2):
                    line(stack[k], stack[k + 1])
                stack.clear()
            elif b0 in (6, 7):
                horizontal = b0 == 6
                for v in stack:
                    line(v, 0) if horizontal else line(0, v)
                    horizontal = not horizontal
                stack.clear()
            elif b0 == 8:
                for k in range(0, len(stack) - 5, 6):
                    curve(*stack[k:k + 6])
                stack.clear()
            elif b0 == 24:  # rcurveline
                k = 0
                while k + 6 <= len(stack) - 2:
                    curve(*stack[k:k + 6])
                    k += 6
                line(stack[-2], stack[-1])
                stack.clear()
            elif b0 == 25:  # rlinecurve
                k = 0
                while k + 2 <= len(stack) - 6:
                    line(stack[k], stack[k + 1])
                    k += 2
                curve(*stack[-6:])
                stack.clear()
            elif b0 == 26:  # vvcurveto
                k, dx1 = 0, 0
                if len(stack) % 2:
                    dx1 = stack[0]
                    k = 1
                while k + 4 <= len(stack):
                    curve(dx1, stack[k], stack[k + 1], stack[k + 2], 0, stack[k + 3])
                    dx1 = 0
                    k += 4
                stack.clear()
            elif b0 == 27:  # hhcurveto
                k, dy1 = 0, 0
                if len(stack) % 2:
                    dy1 = stack[0]
                    k = 1
                while k + 4 <= len(stack):
                    curve(stack[k], dy1, stack[k + 1], stack[k + 2], stack[k + 3], 0)
                    dy1 = 0
                    k += 4
                stack.clear()
            elif b0 in (30, 31):  # vhcurveto / hvcurveto
                vertical = b0 == 30
                k = 0
                n = len(stack)
                while k + 4 <= n:
                    last = k + 4 == n - 1
                    extra = stack[k + 4] if last else 0
                    if vertical:
                        curve(0, stack[k], stack[k + 1], stack[k + 2], stack[k + 3], extra)
                    else:
                        curve(stack[k], 0, stack[k + 1], stack[k + 2], extra, stack[k + 3])
                    vertical = not vertical
                    k += 4 + (1 if last else 0)
                stack.clear()
            elif b0 == 10 or b0 == 29:  # callsubr / callgsubr
                subrs = local if b0 == 10 else self.global_subrs
                index = int(stack.pop()) + self._bias(subrs)
                if 0 <= index < len(subrs):
                    if self._run(subrs[index], local, s, stack, depth + 1):
                        return True
            elif b0 == 11:
                return False
            elif b0 == 14:  # endchar
                if not s["width_done"]:
                    s["width_done"] = True
                    if len(stack) in (1, 5):
                        stack.pop(0)
                if s["open"]:
                    path.append(("Z",))
                    s["open"] = False
                stack.clear()
                return True
            elif b0 == 12:
                b1 = code[i]
                i += 1
                a = stack
                if b1 == 35 and len(a) >= 12:
                    curve(*a[0:6])
                    curve(*a[6:12])
                elif b1 == 34 and len(a) >= 7:  # hflex
                    curve(a[0], 0, a[1], a[2], a[3], 0)
                    curve(a[4], 0, a[5], -a[2], a[6], 0)
                elif b1 == 36 and len(a) >= 9:  # hflex1
                    curve(a[0], a[1], a[2], a[3], a[4], 0)
                    curve(a[5], 0, a[6], a[7], a[8], -(a[1] + a[3] + a[7]))
                elif b1 == 37 and len(a) >= 11:  # flex1
                    dx = a[0] + a[2] + a[4] + a[6] + a[8]
                    dy = a[1] + a[3] + a[5] + a[7] + a[9]
                    curve(*a[0:6])
                    if abs(dx) > abs(dy):
                        curve(a[6], a[7], a[8], a[9], a[10], -dy)
                    else:
                        curve(a[6], a[7], a[8], a[9], -dx, a[10])
                stack.clear()
            else:
                stack.clear()
        return False


# ---------------------------------------------------------------------------
# registry of available faces


def _bundled_font_dir() -> Path:
    return Path(__file__).resolve().with_name("fonts")


_BUNDLED_FONT_DATA: dict[str, bytes] = {}  # filled by the single-file bundle


def bundled_faces() -> list[dict[str, Any]]:
    faces = []
    for name, style, weight in (("Roboto-Regular.ttf", "Regular", 400), ("Roboto-Bold.ttf", "Bold", 700)):
        faces.append({
            "path": "bundled:" + name,
            "index": 0,
            "family": BUNDLED_FAMILY,
            "style": style,
            "full_name": BUNDLED_FAMILY + " " + style,
            "postscript": "Roboto-" + style,
            "weight": weight,
            "italic": False,
            "category": "sans",
            "variable": False,
            "source": "bundled",
        })
    return faces


def read_font_bytes(path: str) -> bytes:
    if path.startswith("bundled:"):
        name = path.split(":", 1)[1]
        if name in _BUNDLED_FONT_DATA:
            return _BUNDLED_FONT_DATA[name]
        return (_bundled_font_dir() / name).read_bytes()
    return Path(path).read_bytes()


def system_font_dirs(platform_name: str | None = None) -> list[Path]:
    platform_name = platform_name or sys.platform
    home = Path.home()
    if platform_name == "darwin":
        dirs = [Path("/System/Library/Fonts"), Path("/System/Library/Fonts/Supplemental"),
                Path("/Library/Fonts"), home / "Library/Fonts"]
    elif platform_name.startswith("win"):
        windir = Path(os.environ.get("WINDIR", r"C:\Windows"))
        dirs = [windir / "Fonts"]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            dirs.append(Path(local) / "Microsoft/Windows/Fonts")
    else:
        dirs = [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
                home / ".local/share/fonts", home / ".fonts"]
    return dirs


class FontRegistry:
    """Lists bundled, user-imported and installed faces; caches parsed fonts."""

    def __init__(self, user_font_dir: Path | None = None, cache_path: Path | None = None,
                 scan_system: bool = False):
        self.user_font_dir = user_font_dir
        self.cache_path = cache_path
        self.scan_system = scan_system
        self._faces: list[dict[str, Any]] | None = None
        self._fonts: dict[tuple[str, int], Font] = {}
        self._lock = threading.Lock()

    def _scan_dir(self, folder: Path, source: str, cache: dict, seen: set, limit=6000):
        faces = []
        try:
            entries = list(folder.rglob("*")) if folder.is_dir() else []
        except OSError:
            return faces
        for path in entries[:limit]:
            if path.suffix.lower() not in _FONT_EXTENSIONS:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            key = str(path)
            if key in seen:
                continue
            seen.add(key)
            token = [stat.st_size, int(stat.st_mtime)]
            cached = cache.get(key)
            if cached and cached.get("token") == token:
                found = cached["faces"]
            else:
                try:
                    found = scan_font_file(path)
                except Exception:
                    continue  # unreadable now (denied, offline): try again next time, never cache it
                cache[key] = {"token": token, "faces": found}
            for face in found:
                faces.append({**face, "source": source})
        return faces

    def faces(self, refresh: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            if self._faces is not None and not refresh:
                return self._faces
            cache = {}
            if self.cache_path and self.cache_path.exists() and not refresh:
                try:
                    cache = json.loads(self.cache_path.read_text(encoding="utf-8")).get("files", {})
                except Exception:
                    cache = {}
            seen: set = set()
            faces = bundled_faces()
            if self.user_font_dir is not None:
                faces += self._scan_dir(self.user_font_dir, "imported", cache, seen)
            if self.scan_system:
                for folder in system_font_dirs():
                    faces += self._scan_dir(folder, "system", cache, seen)
            if self.cache_path:
                try:
                    self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                    live = {k: v for k, v in cache.items() if k in seen}
                    self.cache_path.write_text(json.dumps({"version": 1, "files": live}), encoding="utf-8")
                except OSError:
                    pass
            unique = {}
            for face in faces:
                unique.setdefault((face["family"], face["style"]), face)
            self._faces = sorted(unique.values(), key=lambda f: (f["family"].lower(), f["italic"], abs(f["weight"] - 400), f["style"]))
            return self._faces

    def families(self) -> list[dict[str, Any]]:
        grouped: dict[str, dict[str, Any]] = {}
        for face in self.faces():
            entry = grouped.setdefault(face["family"], {
                "family": face["family"], "category": face["category"], "source": face["source"], "styles": []})
            entry["styles"].append({"style": face["style"], "weight": face["weight"], "italic": face["italic"]})
        return list(grouped.values())

    def resolve(self, family: str | None, style: str | None = None, bold: bool = False, italic: bool = False) -> dict[str, Any]:
        if family in (None, "", BUNDLED_FAMILY) and self._faces is None:
            faces = bundled_faces()  # no directory scan for the default font
        else:
            faces = [f for f in self.faces() if f["family"] == family] if family else []
        if not faces:
            faces = [f for f in self.faces() if f["family"] == BUNDLED_FAMILY]
        if style:
            exact = [f for f in faces if f["style"].lower() == style.lower()]
            if exact:
                return exact[0]
        target = 700 if bold else 400
        return min(faces, key=lambda f: (f["italic"] != italic, abs(f["weight"] - target)))

    def font(self, face: dict[str, Any]) -> Font:
        key = (face["path"], int(face.get("index", 0)))
        with self._lock:
            font = self._fonts.get(key)
        if font is None:
            font = Font(read_font_bytes(face["path"]), key[1], face["path"])
            with self._lock:
                if len(self._fonts) > 24:
                    self._fonts.pop(next(iter(self._fonts)))
                self._fonts[key] = font
        return font
