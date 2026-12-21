"""Import 2D artwork (SVG, DXF, pictures) as clean printable outlines.

Every importer returns the same thing: closed loops in millimetres, y up,
centred on the origin, outer loops counter-clockwise and holes clockwise, so a
non-zero fill reproduces the drawing. Sources are painted onto a fine mask
first. That unions overlapping elements, honours even-odd fills, strokes and
white knock-outs, and always yields simple, non-crossing loops.

Only the standard library and numpy are used. Pictures are decoded by the page
(any format the browser reads) and arrive here as 8-bit grey values.
"""

from __future__ import annotations

import base64
import math
import re
import zlib
from typing import Any
from xml.etree import ElementTree

import numpy as np

from .typography_geometry import _dilate, _erode, signed_area, simplify_closed, trace_mask

MAX_IMPORT_BYTES = 8_000_000
MAX_OUTLINE_POINTS = 9000
MAX_DRAWING_ELEMENTS = 20000
_MASK_PIXELS = 4.0e6
_PX_MM = 25.4 / 96.0


class ShapeImportError(ValueError):
    """A file the user can fix or replace; ``template`` is translatable."""

    def __init__(self, message: str, **values):
        super().__init__(message.format(**values) if values else message)
        self.template = message
        self.values = values


# ---------------------------------------------------------------------------
# masks


class MaskGrid:
    """A boolean canvas over a rectangle in drawing units."""

    def __init__(self, lo, hi, pixel, margin=3):
        self.h = float(pixel)
        self.x0 = float(lo[0]) - margin * self.h
        self.y0 = float(lo[1]) - margin * self.h
        self.width = int(math.ceil((hi[0] - lo[0]) / self.h)) + 2 * margin + 1
        self.height = int(math.ceil((hi[1] - lo[1]) / self.h)) + 2 * margin + 1

    def empty(self):
        return np.zeros((self.height, self.width), dtype=bool)

    def window(self, loops):
        """Row/column range of the grid that ``loops`` can touch."""
        lo = np.min([l.min(axis=0) for l in loops], axis=0)
        hi = np.max([l.max(axis=0) for l in loops], axis=0)
        c0 = max(0, int((lo[0] - self.x0) / self.h) - 1)
        r0 = max(0, int((lo[1] - self.y0) / self.h) - 1)
        c1 = min(self.width, int((hi[0] - self.x0) / self.h) + 2)
        r1 = min(self.height, int((hi[1] - self.y0) / self.h) + 2)
        return r0, max(r0, r1), c0, max(c0, c1)

    def fill(self, loops, even_odd=False):
        """(window, mask) of the filled loops; the mask covers the window only."""
        r0, r1, c0, c1 = self.window(loops)
        rows, cols = r1 - r0, c1 - c0
        if rows <= 0 or cols <= 0:
            return (0, 0, 0, 0), np.zeros((0, 0), dtype=bool)
        a = np.concatenate(loops)
        b = np.concatenate([np.roll(l, -1, axis=0) for l in loops])
        winding = _winding(a, b, self.x0 + c0 * self.h, self.y0 + r0 * self.h, self.h, cols, rows)
        return (r0, r1, c0, c1), (winding % 2 != 0) if even_odd else winding != 0

    def paint(self, mask, loops, even_odd=False, value=True):
        if loops:
            (r0, r1, c0, c1), part = self.fill(loops, even_odd)
            view = mask[r0:r1, c0:c1]
            view[part] = value
        return mask

    def loops(self, mask, tolerance_px=0.8, min_area_px=3.0):
        """Simple loops around the mask, outer CCW and holes CW."""
        out = []
        for raw in trace_mask(mask, self.x0, self.y0, self.h):
            loop = simplify_closed(raw, tolerance_px * self.h)
            if abs(signed_area(loop)) > min_area_px * self.h * self.h:
                out.append(loop)
        return out


def _winding(a, b, x0, y0, h, width, height):
    diff = np.zeros((height, width + 1), dtype=np.int32)
    moving = a[:, 1] != b[:, 1]
    a, b = a[moving], b[moving]
    if not len(a):
        return diff[:, :width]
    direction = np.where(b[:, 1] > a[:, 1], 1, -1)
    lo, hi = np.minimum(a[:, 1], b[:, 1]), np.maximum(a[:, 1], b[:, 1])
    first = np.clip(np.ceil((lo - y0) / h - 0.5), 0, height).astype(np.int64)
    last = np.clip(np.ceil((hi - y0) / h - 0.5), 0, height).astype(np.int64)
    counts = np.maximum(last - first, 0)
    total = int(counts.sum())
    if not total:
        return diff[:, :width]
    edge = np.repeat(np.arange(len(a)), counts)
    rows = np.repeat(first, counts) + np.arange(total) - np.repeat(np.cumsum(counts) - counts, counts)
    yc = y0 + (rows + 0.5) * h
    ax, ay, bx, by = a[edge, 0], a[edge, 1], b[edge, 0], b[edge, 1]
    x = ax + (yc - ay) * (bx - ax) / (by - ay)
    cols = np.clip(np.ceil((x - x0) / h - 0.5), 0, width).astype(np.int64)
    np.add.at(diff, (rows, cols), direction[edge])
    return np.cumsum(diff[:, :width], axis=1)


def circle_loop(cx, cy, r, segments=None):
    n = segments or max(16, min(180, int(math.ceil(math.pi / math.acos(max(0.0, 1 - 0.01 / max(r, 0.02)))))))
    t = np.arange(n) * (2 * math.pi / n)
    return np.column_stack((cx + r * np.cos(t), cy + r * np.sin(t)))


def capsule_loops(a, b, r, sides=10):
    """One CCW capsule of radius ``r`` around every segment a[i]-b[i]."""
    d = b - a
    angle = np.arctan2(d[:, 1], d[:, 0])
    half = np.linspace(-math.pi / 2, math.pi / 2, sides + 1)
    # Circumscribe slightly so the polygonal caps do not undercut the radius.
    rr = r / math.cos(math.pi / (4 * sides)) if sides > 1 else r
    t1 = angle[:, None] + half[None, :]
    t0 = t1 + math.pi
    end = np.stack((b[:, 0, None] + rr * np.cos(t1), b[:, 1, None] + rr * np.sin(t1)), axis=2)
    start = np.stack((a[:, 0, None] + rr * np.cos(t0), a[:, 1, None] + rr * np.sin(t0)), axis=2)
    return list(np.concatenate((end, start), axis=1))


def paint_band(grid: MaskGrid, mask, loops, radius, value=True):
    """Paint everything within ``radius`` of the loops' outlines."""
    if radius <= 0 or not loops:
        return mask
    a = np.concatenate(loops)
    b = np.concatenate([np.roll(l, -1, axis=0) for l in loops])
    sides = max(6, min(24, int(math.ceil(math.pi / 2 / math.acos(max(0.0, 1 - 0.3 * grid.h / radius)))) if radius > 0.3 * grid.h else 6))
    for k in range(0, len(a), 600):
        grid.paint(mask, capsule_loops(a[k:k + 600], b[k:k + 600], radius, sides), value=value)
    return mask


def offset_mask(grid: MaskGrid, mask, distance):
    """Round offset of a mask: grow for positive, shrink for negative distance."""
    out = mask.copy()
    if abs(distance) < grid.h * 0.25 or not mask.any():
        return out
    return paint_band(grid, out, grid.loops(mask, min_area_px=0.5), abs(distance), value=distance > 0)


# ---------------------------------------------------------------------------
# finishing: painted mask -> centred loops in mm


def _finish(loops, mm_per_unit, name, source, warnings, flip_y=False):
    if not loops:
        raise ShapeImportError("No filled shapes were found in this file.")
    loops = [np.asarray(l, dtype=float) for l in loops]
    lo = np.min([l.min(axis=0) for l in loops], axis=0)
    hi = np.max([l.max(axis=0) for l in loops], axis=0)
    centre = (lo + hi) / 2
    scale = np.array([mm_per_unit, -mm_per_unit if flip_y else mm_per_unit])
    out = [(l - centre) * scale for l in loops]
    if flip_y:
        out = [l[::-1] for l in out]
    size = (hi - lo) * mm_per_unit
    # Cap the point count by simplifying a little more, never by dropping loops
    # until even that is not enough.
    tol = float(max(size)) / 6000.0
    while sum(map(len, out)) > MAX_OUTLINE_POINTS and tol < max(size) / 100:
        out = [simplify_closed(l, tol) for l in out]
        tol *= 1.6
    if sum(map(len, out)) > MAX_OUTLINE_POINTS:
        out.sort(key=lambda l: -abs(signed_area(l)))
        total = 0
        kept = []
        for l in out:
            total += len(l)
            if total > MAX_OUTLINE_POINTS:
                break
            kept.append(l)
        out = kept
        warnings.append("The drawing is very detailed, so its smallest pieces were left out.")
    digits = max(3, min(6, 4 - int(math.floor(math.log10(max(float(max(size)), 1e-6) / 10)))))
    return {
        "contours": [[[round(float(x), digits), round(float(y), digits)] for x, y in l] for l in out],
        "name": str(name)[:80], "source": source,
        "width_mm": round(float(size[0]), 4), "height_mm": round(float(size[1]), 4),
        "warnings": warnings,
    }


def _paint_items(items, tolerance_px=0.8):
    """Paint (loops, even_odd, value) items in order and trace the result."""
    items = [(loops, eo, v) for loops, eo, v in items if loops]
    solid = [l for loops, _eo, v in items if v for l in loops]
    if not solid:
        return []
    lo = np.min([l.min(axis=0) for l in solid], axis=0)
    hi = np.max([l.max(axis=0) for l in solid], axis=0)
    span = hi - lo
    if not np.isfinite(span).all() or max(span) <= 0:
        return []
    pixel = max(math.sqrt(max(float(span[0] * span[1]), 1e-18) / _MASK_PIXELS), float(max(span)) / 6000.0)
    grid = MaskGrid(lo, hi, pixel)
    mask = grid.empty()
    for loops, even_odd, value in items:
        grid.paint(mask, loops, even_odd, value)
    return grid.loops(mask, tolerance_px)


def orient_contours(contours):
    """Any closed loops (non-zero fill) as clean, simple, oriented loops."""
    loops = [np.asarray(l, dtype=float)[:, :2] for l in contours if len(l) >= 3]
    return _paint_items([(loops, False, True)])


# ---------------------------------------------------------------------------
# SVG


_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")
_ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def _arc_to_cubics(x0, y0, rx, ry, phi, large, sweep, x, y):
    if rx == 0 or ry == 0:
        return [("L", x, y)]
    if x0 == x and y0 == y:
        return []
    rx, ry = abs(rx), abs(ry)
    c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    x1, y1 = c * dx + s * dy, -s * dx + c * dy
    lam = (x1 / rx) ** 2 + (y1 / ry) ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    den = (rx * y1) ** 2 + (ry * x1) ** 2
    co = math.sqrt(max(0.0, ((rx * ry) ** 2 - den) / den)) if den else 0.0
    if bool(large) == bool(sweep):
        co = -co
    cxp, cyp = co * rx * y1 / ry, -co * ry * x1 / rx
    cx, cy = c * cxp - s * cyp + (x0 + x) / 2, s * cxp + c * cyp + (y0 + y) / 2
    t1 = math.atan2((y1 - cyp) / ry, (x1 - cxp) / rx)
    t2 = math.atan2((-y1 - cyp) / ry, (-x1 - cxp) / rx)
    dt = t2 - t1
    if sweep and dt < 0:
        dt += 2 * math.pi
    elif not sweep and dt > 0:
        dt -= 2 * math.pi
    n = max(1, int(math.ceil(abs(dt) / (math.pi / 2) - 1e-9)))
    step = dt / n
    k = 4 / 3 * math.tan(step / 4)
    out = []

    def pt(u, v):
        return (cx + c * rx * u - s * ry * v, cy + s * rx * u + c * ry * v)

    for i in range(n):
        a, b = t1 + i * step, t1 + (i + 1) * step
        p1 = pt(math.cos(a) - k * math.sin(a), math.sin(a) + k * math.cos(a))
        p2 = pt(math.cos(b) + k * math.sin(b), math.sin(b) - k * math.cos(b))
        p3 = (x, y) if i == n - 1 else pt(math.cos(b), math.sin(b))
        out.append(("C", *p1, *p2, *p3))
    return out


def _tokens(d):
    """Path data as (command, args), splitting packed arc flags correctly."""
    pos, n = 0, len(d)
    cmd = None
    sep = re.compile(r"[\s,]*")
    while True:
        pos = sep.match(d, pos).end()
        if pos >= n:
            return
        ch = d[pos]
        if ch.isalpha() and ch not in "eE":
            if ch.upper() not in _ARGS:
                return
            cmd = ch
            pos += 1
            if ch in "Zz":
                yield ch, ()
                cmd = None
                continue
        elif cmd is None:
            return
        args = []
        for k in range(_ARGS[cmd.upper()]):
            pos = sep.match(d, pos).end()
            if cmd in "Aa" and k in (3, 4):
                if pos < n and d[pos] in "01":
                    args.append(float(d[pos]))
                    pos += 1
                    continue
                return
            m = _NUMBER.match(d, pos)
            if not m:
                return  # SVG renders everything before the error
            args.append(float(m.group()))
            pos = m.end()
        yield cmd, tuple(args)
        if cmd == "M":
            cmd = "L"
        elif cmd == "m":
            cmd = "l"


def parse_svg_path(d):
    """Path data to subpaths ``(commands, closed)`` made of M, L and C only."""
    subs = []
    cur = None
    x = y = sx = sy = 0.0
    ctrl = None  # last control point with its kind, for S and T
    for cmd, a in _tokens(d):
        rel = cmd.islower()
        op = cmd.upper()
        ox, oy = (x, y) if rel else (0.0, 0.0)
        if op == "Z":
            if cur is not None:
                cur[1] = True
            x, y = sx, sy
            cur = None
            ctrl = None
            continue
        if op == "M":
            x, y = ox + a[0], oy + a[1]
            sx, sy = x, y
            cur = [[("M", x, y)], False]
            subs.append(cur)
            ctrl = None
            continue
        if cur is None:
            cur = [[("M", x, y)], False]
            sx, sy = x, y
            subs.append(cur)
        out = cur[0]
        new_ctrl = None
        if op == "L":
            nx, ny = ox + a[0], oy + a[1]
            out.append(("L", nx, ny))
        elif op == "H":
            nx, ny = ox + a[0], y
            out.append(("L", nx, ny))
        elif op == "V":
            nx, ny = x, oy + a[0]
            out.append(("L", nx, ny))
        elif op in "CS":
            if op == "C":
                c1 = (ox + a[0], oy + a[1])
                a = a[2:]
            else:
                c1 = (2 * x - ctrl[1], 2 * y - ctrl[2]) if ctrl and ctrl[0] == "C" else (x, y)
            c2 = (ox + a[0], oy + a[1])
            nx, ny = ox + a[2], oy + a[3]
            out.append(("C", *c1, *c2, nx, ny))
            new_ctrl = ("C", *c2)
        elif op in "QT":
            if op == "Q":
                q = (ox + a[0], oy + a[1])
                a = a[2:]
            else:
                q = (2 * x - ctrl[1], 2 * y - ctrl[2]) if ctrl and ctrl[0] == "Q" else (x, y)
            nx, ny = ox + a[0], oy + a[1]
            out.append(("C", x + 2 / 3 * (q[0] - x), y + 2 / 3 * (q[1] - y),
                        nx + 2 / 3 * (q[0] - nx), ny + 2 / 3 * (q[1] - ny), nx, ny))
            new_ctrl = ("Q", *q)
        else:
            nx, ny = ox + a[5], oy + a[6]
            out.extend(_arc_to_cubics(x, y, *a[:5], nx, ny))
        x, y = nx, ny
        ctrl = new_ctrl
    return [(c, closed) for c, closed in subs if len(c) > 1]


def _transform_commands(commands, m):
    a, b, c, d, e, f = m
    out = []
    for cmd in commands:
        pts = []
        for k in range(1, len(cmd), 2):
            px, py = cmd[k], cmd[k + 1]
            pts += [a * px + c * py + e, b * px + d * py + f]
        out.append((cmd[0], *pts))
    return out


def _flatten(commands, tol):
    pts = []
    for cmd in commands:
        if cmd[0] in "ML":
            pts.append((cmd[1], cmd[2]))
            continue
        x0, y0 = pts[-1]
        c1x, c1y, c2x, c2y, x, y = cmd[1:7]
        dd = max(math.hypot(x0 - 2 * c1x + c2x, y0 - 2 * c1y + c2y),
                 math.hypot(c1x - 2 * c2x + x, c1y - 2 * c2y + y))
        n = max(1, min(96, int(math.ceil(math.sqrt(0.75 * dd / tol)))))
        for k in range(1, n + 1):
            t = k / n
            u = 1 - t
            pts.append((u ** 3 * x0 + 3 * t * u * u * c1x + 3 * t * t * u * c2x + t ** 3 * x,
                        u ** 3 * y0 + 3 * t * u * u * c1y + 3 * t * t * u * c2y + t ** 3 * y))
    out = np.array(pts, dtype=float).reshape(-1, 2)
    if len(out) > 1:
        out = out[np.concatenate(([True], np.any(np.diff(out, axis=0) != 0, axis=1)))]
    return out


def _mat_mul(m, n):
    a, b, c, d, e, f = m
    g, h, i, j, k, l = n
    return (a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * l + e, b * k + d * l + f)


def _parse_transform(text):
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    for name, body in re.findall(r"([A-Za-z]+)\s*\(([^)]*)\)", text or ""):
        v = [float(n) for n in _NUMBER.findall(body)]
        if name == "matrix" and len(v) == 6:
            t = tuple(v)
        elif name == "translate" and v:
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0.0)
        elif name == "scale" and v:
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate" and v:
            c, s = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
            t = (c, s, -s, c, 0, 0)
            if len(v) == 3:
                t = _mat_mul(_mat_mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        elif name == "skewX" and v:
            t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == "skewY" and v:
            t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            continue
        m = _mat_mul(m, t)
    return m


_UNITS_MM = {"": _PX_MM, "px": _PX_MM, "mm": 1.0, "cm": 10.0, "in": 25.4, "pt": 25.4 / 72, "pc": 25.4 / 6, "q": 0.25}


def _length(text, percent_of=0.0, default=0.0):
    """A length in user units (px)."""
    m = re.match(r"\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([A-Za-z%]*)", str(text or ""))
    if not m:
        return default
    value, unit = float(m.group(1)), m.group(2).lower()
    if unit == "%":
        return value / 100 * percent_of
    if unit in ("em", "rem"):
        return value * 16
    return value * _UNITS_MM.get(unit, _PX_MM) / _PX_MM


_NAMED_LIGHT = {"white", "snow", "ivory", "azure", "ghostwhite", "whitesmoke", "floralwhite", "mintcream",
                "aliceblue", "seashell", "honeydew", "lightyellow", "lavenderblush"}


def _is_light(paint):
    p = paint.strip().lower()
    if p in _NAMED_LIGHT:
        return True
    m = re.fullmatch(r"#([0-9a-f]{3,8})", p)
    if m:
        s = m.group(1)
        if len(s) in (3, 4):
            s = "".join(ch * 2 for ch in s)
        if len(s) < 6:
            return False
        rgb = [int(s[k:k + 2], 16) / 255 for k in (0, 2, 4)]
    else:
        m = re.match(r"rgba?\(([^)]*)\)", p)
        if not m:
            return False
        parts = re.findall(r"([\d.]+)(%?)", m.group(1))[:3]
        if len(parts) < 3:
            return False
        rgb = [float(v) / (100 if pc else 255) for v, pc in parts]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2] > 0.92


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _declarations(text):
    out = {}
    for item in (text or "").split(";"):
        key, sep, value = item.partition(":")
        if sep:
            out[key.strip().lower()] = value.replace("!important", "").strip()
    return out


def _parse_css(text):
    """Simple selectors only: tag, .class, #id and tag.class."""
    rules = []
    text = re.sub(r"/\*.*?\*/", "", text or "", flags=re.S)
    for selectors, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", text):
        decl = _declarations(body)
        for sel in selectors.split(","):
            m = re.fullmatch(r"([A-Za-z][\w-]*|\*)?((?:[.#][\w-]+)*)", sel.strip())
            if m and sel.strip():
                rules.append((m.group(1), re.findall(r"([.#])([\w-]+)", m.group(2) or ""), decl))
    rules.sort(key=lambda r: sum(100 if k == "#" else 10 for k, _ in r[1]) + (1 if r[0] else 0))
    return rules


_INHERITED = ("fill", "fill-rule", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin",
              "stroke-miterlimit", "visibility", "color")
_SKIPPED = {"defs", "clipPath", "mask", "symbol", "marker", "pattern", "metadata", "title", "desc", "style",
            "script", "linearGradient", "radialGradient", "filter", "foreignObject"}


class _SvgReader:
    def __init__(self, root):
        self.root = root
        self.ids = {}
        css = []
        for el in root.iter():
            if el.get("id"):
                self.ids.setdefault(el.get("id"), el)
            if _local(el.tag) == "style":
                css.append(el.text or "")
        self.rules = _parse_css("\n".join(css))
        self.raw = []  # (subpaths, style) with transformed commands
        self.count = 0
        self.skipped = set()

    def style(self, el, parent):
        tag = _local(el.tag)
        classes = (el.get("class") or "").split()
        out = {k: v for k, v in parent.items() if k in _INHERITED}
        for key in _INHERITED + ("display", "opacity", "fill-opacity", "stroke-opacity", "transform"):
            if el.get(key) is not None:
                out[key] = el.get(key).strip()
        for rtag, conds, decl in self.rules:
            if rtag not in (None, "*", tag):
                continue
            if all((v in classes) if k == "." else el.get("id") == v for k, v in conds):
                out.update(decl)
        out.update(_declarations(el.get("style")))
        for key in _INHERITED:
            if out.get(key) == "inherit":
                out[key] = parent.get(key, "")
        return out

    def walk(self, el, matrix, parent, depth=0, viewport=(100.0, 100.0)):
        tag = _local(el.tag)
        if not tag or tag in _SKIPPED or depth > 60:
            return
        self.count += 1
        if self.count > MAX_DRAWING_ELEMENTS:
            raise ShapeImportError("This drawing has too many elements. Simplify it and try again.")
        style = self.style(el, parent)
        if style.get("display") == "none":
            return
        for key in ("opacity",):
            try:
                if float(style.get(key, 1)) <= 0.02:
                    return
            except ValueError:
                pass
        if style.get("transform"):
            matrix = _mat_mul(matrix, _parse_transform(style["transform"]))
        if tag in ("svg", "g", "a", "switch"):
            if tag == "svg" and depth:
                matrix = _mat_mul(matrix, self.viewbox(el, viewport))
            for child in el:
                self.walk(child, matrix, style, depth + 1, viewport)
            return
        if tag == "use":
            ref = el.get("href") or el.get("{http://www.w3.org/1999/xlink}href") or ""
            target = self.ids.get(ref[1:]) if ref.startswith("#") else None
            if target is None:
                return
            m = _mat_mul(matrix, (1, 0, 0, 1, _length(el.get("x")), _length(el.get("y"))))
            if _local(target.tag) == "symbol":
                box = (_length(el.get("width"), viewport[0], viewport[0]),
                       _length(el.get("height"), viewport[1], viewport[1]))
                m = _mat_mul(m, self.viewbox(target, box))
                inner = self.style(target, style)
                for child in target:
                    self.walk(child, m, inner, depth + 1, viewport)
            else:
                self.walk(target, m, style, depth + 1, viewport)
            return
        if tag in ("text", "tspan", "textPath"):
            self.skipped.add("text")
            return
        if tag == "image":
            self.skipped.add("image")
            return
        if style.get("visibility") in ("hidden", "collapse"):
            return
        subs = self.geometry(tag, el, viewport)
        if subs:
            self.raw.append(([(_transform_commands(c, matrix), closed) for c, closed in subs], style,
                             math.sqrt(abs(matrix[0] * matrix[3] - matrix[1] * matrix[2]))))

    @staticmethod
    def viewbox(el, box):
        vb = [float(n) for n in _NUMBER.findall(el.get("viewBox") or "")]
        x, y = _length(el.get("x")), _length(el.get("y"))
        if _local(el.tag) == "symbol":
            x = y = 0.0
        if len(vb) != 4 or vb[2] <= 0 or vb[3] <= 0:
            return (1, 0, 0, 1, x, y)
        w, h = _length(el.get("width"), box[0], box[0]), _length(el.get("height"), box[1], box[1])
        s = min(w / vb[2], h / vb[3]) or 1.0
        return (s, 0, 0, s, x + (w - s * vb[2]) / 2 - s * vb[0], y + (h - s * vb[3]) / 2 - s * vb[1])

    @staticmethod
    def geometry(tag, el, viewport):
        diag = math.hypot(*viewport) / math.sqrt(2)

        def num(key, ref, default=0.0):
            return _length(el.get(key), ref, default)

        if tag == "path":
            return parse_svg_path(el.get("d") or "")
        if tag == "rect":
            x, y = num("x", viewport[0]), num("y", viewport[1])
            w, h = num("width", viewport[0]), num("height", viewport[1])
            if w <= 0 or h <= 0:
                return []
            rx = num("rx", viewport[0], None) if el.get("rx") else None
            ry = num("ry", viewport[1], None) if el.get("ry") else None
            rx = ry if rx is None else rx
            ry = rx if ry is None else ry
            rx, ry = min(max(rx or 0.0, 0.0), w / 2), min(max(ry or 0.0, 0.0), h / 2)
            if rx <= 0 or ry <= 0:
                return [([("M", x, y), ("L", x + w, y), ("L", x + w, y + h), ("L", x, y + h)], True)]
            arc = f"a{rx} {ry} 0 0 1"
            return parse_svg_path(f"M{x + rx} {y}h{w - 2 * rx}{arc} {rx} {ry}v{h - 2 * ry}{arc} {-rx} {ry}"
                                  f"h{2 * rx - w}{arc} {-rx} {-ry}v{2 * ry - h}{arc} {rx} {-ry}z")
        if tag in ("circle", "ellipse"):
            cx, cy = num("cx", viewport[0]), num("cy", viewport[1])
            rx = num("r", diag) if tag == "circle" else num("rx", viewport[0])
            ry = rx if tag == "circle" else num("ry", viewport[1])
            if rx <= 0 or ry <= 0:
                return []
            return parse_svg_path(f"M{cx - rx} {cy}a{rx} {ry} 0 1 0 {2 * rx} 0a{rx} {ry} 0 1 0 {-2 * rx} 0z")
        if tag == "line":
            return [([("M", num("x1", viewport[0]), num("y1", viewport[1])),
                      ("L", num("x2", viewport[0]), num("y2", viewport[1]))], False)]
        if tag in ("polygon", "polyline"):
            v = [float(n) for n in _NUMBER.findall(el.get("points") or "")]
            pts = list(zip(v[::2], v[1::2]))
            if len(pts) < 2:
                return []
            return [([("M", *pts[0])] + [("L", *p) for p in pts[1:]], tag == "polygon")]
        return []


def _stroke_loops(pts, closed, width, cap, join, miter_limit=4.0):
    """CCW pieces whose union is the stroked polyline."""
    r = width / 2
    if closed and len(pts) > 2 and np.allclose(pts[0], pts[-1]):
        pts = pts[:-1]
    if len(pts) < 2:
        return [circle_loop(pts[0][0], pts[0][1], r, 24)] if cap == "round" and len(pts) else []
    a = pts if closed else pts[:-1]
    b = np.roll(pts, -1, axis=0) if closed else pts[1:]
    d = b - a
    length = np.hypot(d[:, 0], d[:, 1])
    ok = length > 0
    a, b, d = a[ok], b[ok], d[ok] / length[ok][:, None]
    if not len(a):
        return []
    if not closed and cap == "square":
        a, b = a.copy(), b.copy()
        a[0] -= d[0] * r
        b[-1] += d[-1] * r
    n = np.column_stack((-d[:, 1], d[:, 0])) * r
    out = list(np.stack((a - n, b - n, b + n, a + n), axis=1))
    count = len(a)
    for k in range(count if closed else count - 1):
        j = (k + 1) % count
        p = b[k]
        cross = d[k][0] * d[j][1] - d[k][1] * d[j][0]
        dot = float(d[k] @ d[j])
        if abs(cross) < 1e-9 and dot > 0:
            continue
        if join == "round" or dot > 0.9:  # flattened curves always join smoothly
            out.append(circle_loop(p[0], p[1], r, 24))
            continue
        side = -1.0 if cross > 0 else 1.0
        p1, p2 = p + side * n[k], p + side * n[j]
        piece = [p, p1, p2]
        half = math.sqrt(max(0.0, (1 + dot) / 2))  # sin of half the inner angle
        if join != "bevel" and half > 1e-6 and 1 / half <= miter_limit:
            mid = (p1 + p2) / 2 - p
            piece = [p, p1, p + mid / float(np.hypot(*mid)) * (r / half), p2]
        piece = np.array(piece)
        out.append(piece if signed_area(piece) > 0 else piece[::-1])
    if cap == "round" and not closed:
        out += [circle_loop(*pts[0], r, 24), circle_loop(*pts[-1], r, 24)]
    return out


def _svg_text(data):
    if isinstance(data, str):
        return data
    if data[:2] == b"\x1f\x8b":
        try:
            data = zlib.decompressobj(31).decompress(data, MAX_IMPORT_BYTES * 4)
        except zlib.error:
            raise ShapeImportError("The SVG file could not be read. It may be damaged.") from None
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8-sig", "replace")


def import_svg(data, name="SVG"):
    text = _svg_text(data)
    # Entities could expand without limit; drawings do not need them. Adobe
    # files declare namespace entities, so expand those plain ones by hand.
    entities = dict(re.findall(r"<!ENTITY\s+([\w.-]+)\s+\"([^\"&<]{0,300})\"\s*>", text))
    text = re.sub(r"<!DOCTYPE[^>\[]*(\[.*?\]\s*)?>", "", text, count=1, flags=re.S)
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)
    if entities:
        text = re.sub(r"&([\w.-]+);", lambda m: entities.get(m.group(1), m.group(0)), text)
    if "<!ENTITY" in text or len(text) > MAX_IMPORT_BYTES * 4:
        raise ShapeImportError("The SVG file could not be read. It may be damaged.")
    try:
        root = ElementTree.fromstring(text.strip())
    except ElementTree.ParseError:
        raise ShapeImportError("The SVG file could not be read. It may be damaged.") from None
    if _local(root.tag) != "svg":
        raise ShapeImportError("The SVG file could not be read. It may be damaged.")
    vb = [float(n) for n in _NUMBER.findall(root.get("viewBox") or "")]
    has_box = len(vb) == 4 and vb[2] > 0 and vb[3] > 0
    viewport = (vb[2], vb[3]) if has_box else (_length(root.get("width"), 0, 100.0) or 100.0,
                                               _length(root.get("height"), 0, 100.0) or 100.0)
    # One drawing unit in mm, from the stated size of the page when it has one.
    unit_mm = _PX_MM
    for key, k in (("width", 2), ("height", 3)):
        raw = str(root.get(key) or "")
        if has_box and raw and not raw.strip().endswith("%") and _length(raw) > 0:
            unit_mm = _length(raw) * _PX_MM / vb[k]
            break
    reader = _SvgReader(root)
    reader.walk(root, (1.0, 0.0, 0.0, 1.0, 0.0, 0.0), {}, viewport=viewport)
    warnings = []
    if "text" in reader.skipped:
        warnings.append("Text in the SVG was skipped. Convert it to paths (outlines) in your drawing app first.")
    if "image" in reader.skipped:
        warnings.append("Pictures inside the SVG were skipped.")
    coords = [cmd[k] for subs, _s, _f in reader.raw for c, _cl in subs for cmd in c for k in range(1, len(cmd))]
    if not coords:
        raise ShapeImportError("No filled shapes were found in this file.")
    xs = [cmd[k] for subs, _s, _f in reader.raw for c, _cl in subs for cmd in c for k in range(1, len(cmd), 2)]
    ys = [cmd[k] for subs, _s, _f in reader.raw for c, _cl in subs for cmd in c for k in range(2, len(cmd), 2)]
    extent = max(max(xs) - min(xs), max(ys) - min(ys), 1e-9)
    if not math.isfinite(extent):
        raise ShapeImportError("The SVG file could not be read. It may be damaged.")
    tol = extent / 8000.0
    items = []
    for subs, style, factor in reader.raw:
        flat = [(_flatten(c, tol), closed) for c, closed in subs]
        fill = style.get("fill", "black") or "black"
        if fill.lower() == "currentcolor":
            fill = style.get("color") or "black"
        if fill.lower() not in ("none", "transparent") and _opaque(style.get("fill-opacity")):
            loops = [p for p, _closed in flat if len(p) >= 3]
            items.append((loops, style.get("fill-rule") == "evenodd", not _is_light(fill)))
        stroke = style.get("stroke", "none") or "none"
        if stroke.lower() == "currentcolor":
            stroke = style.get("color") or "black"
        if stroke.lower() not in ("none", "transparent") and _opaque(style.get("stroke-opacity")):
            width = _length(style.get("stroke-width"), math.hypot(*viewport) / math.sqrt(2), 1.0) * factor
            if width > 0:
                try:
                    limit = float(style.get("stroke-miterlimit", 4))
                except ValueError:
                    limit = 4.0
                pieces = []
                for p, closed in flat:
                    if len(p):
                        pieces += _stroke_loops(p, closed, width, style.get("stroke-linecap", "butt"),
                                                style.get("stroke-linejoin", "miter"), limit)
                items.append((pieces, False, not _is_light(stroke)))
    loops = _paint_items(items)
    if not loops:  # a white logo meant for a dark page
        loops = _paint_items([(l, eo, True) for l, eo, _v in items])
    return _finish(loops, unit_mm, name, "svg", warnings, flip_y=True)


def _opaque(value):
    try:
        return float(value if value not in (None, "") else 1) > 0.02
    except ValueError:
        return True


def contours_from_svg_path(d, size_mm):
    """One filled path (y down), scaled so its longest side is ``size_mm``."""
    subs = parse_svg_path(d)
    pts = np.array([cmd[k:k + 2] for c, _ in subs for cmd in c for k in range(1, len(cmd), 2)])
    extent = float(np.ptp(pts, axis=0).max())
    loops = _paint_items([([_flatten(c, extent / 6000) for c, _ in subs], False, True)])
    lo = np.min([l.min(axis=0) for l in loops], axis=0)
    hi = np.max([l.max(axis=0) for l in loops], axis=0)
    return _finish(loops, size_mm / float((hi - lo).max()), "", "symbol", [], flip_y=True)["contours"]


# ---------------------------------------------------------------------------
# DXF


_DXF_UNITS_MM = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0, 8: 25.4e-6, 9: 0.0254, 10: 914.4, 13: 0.001, 14: 100.0}


def _dxf_pairs(text):
    lines = text.splitlines()
    out = []
    for k in range(0, len(lines) - 1, 2):
        try:
            out.append((int(lines[k].strip()), lines[k + 1].strip()))
        except ValueError:
            raise ShapeImportError("The DXF file could not be read. Save it as an ASCII DXF and try again.") from None
    return out


class _Entity:
    def __init__(self, kind):
        self.kind = kind
        self.codes = []

    def get(self, code, default=0.0):
        for c, v in self.codes:
            if c == code:
                try:
                    return float(v)
                except ValueError:
                    return default
        return default

    def text(self, code, default=""):
        return next((v for c, v in self.codes if c == code), default)

    def all(self, code):
        return [float(v) for c, v in self.codes if c == code]


def _arc_points(cx, cy, r, a0, a1, tol):
    """Points from angle a0 to a1 (radians, signed sweep)."""
    if r <= 0:
        return np.zeros((0, 2))
    step = 2 * math.acos(max(-1.0, 1 - min(tol / r, 1.0))) or 0.01
    n = max(2, min(720, int(math.ceil(abs(a1 - a0) / max(step, 0.01)))))
    t = np.linspace(a0, a1, n + 1)
    return np.column_stack((cx + r * np.cos(t), cy + r * np.sin(t)))


def _bulge_polyline(points, bulges, closed, tol):
    out = [np.array(points[0], dtype=float)[None, :]]
    count = len(points)
    for k in range(count if closed else count - 1):
        p, q = np.array(points[k], dtype=float), np.array(points[(k + 1) % count], dtype=float)
        bulge = bulges[k]
        chord = float(np.hypot(*(q - p)))
        if abs(bulge) < 1e-9 or chord == 0:
            out.append(q[None, :])
            continue
        theta = 4 * math.atan(bulge)
        r = chord / (2 * math.sin(abs(theta) / 2))
        mid = (p + q) / 2
        normal = np.array([-(q - p)[1], (q - p)[0]]) / chord
        centre = mid + normal * (r * math.cos(theta / 2) * (1 if bulge > 0 else -1))
        a0 = math.atan2(p[1] - centre[1], p[0] - centre[0])
        arc = _arc_points(centre[0], centre[1], r, a0, a0 + theta, tol)
        arc[-1] = q
        out.append(arc[1:])
    return np.concatenate(out)


def _spline_points(degree, knots, control, weights, samples):
    """de Boor evaluation of a (rational) B-spline."""
    n = len(control)
    if n < degree + 1 or len(knots) < n + degree + 1:
        return np.array(control, dtype=float)
    P = np.column_stack((np.asarray(control) * np.asarray(weights)[:, None], weights))
    k = np.asarray(knots, dtype=float)
    out = []
    spans = [(k[i], k[i + 1], i) for i in range(degree, n) if k[i + 1] > k[i]]
    for s, (t0, t1, i) in enumerate(spans):
        steps = np.linspace(t0, t1, samples + 1)
        for t in (steps if s == len(spans) - 1 else steps[:-1]):
            d = [P[j + i - degree] for j in range(degree + 1)]
            for r in range(1, degree + 1):
                for j in range(degree, r - 1, -1):
                    lo, hi = k[j + i - degree], k[j + 1 + i - r]
                    alpha = (t - lo) / (hi - lo) if hi > lo else 0.0
                    d[j] = (1 - alpha) * d[j - 1] + alpha * d[j]
            out.append(d[degree][:2] / (d[degree][2] or 1.0))
    return np.array(out)


def _dxf_curves(entities, blocks, tol, matrix=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0), depth=0):
    """[(points, closed)] for every drawable entity, in drawing coordinates."""
    out = []

    def emit(pts, closed):
        if len(pts) >= 2:
            a, b, c, d, e, f = matrix
            pts = np.asarray(pts, dtype=float)
            out.append((np.column_stack((a * pts[:, 0] + c * pts[:, 1] + e,
                                         b * pts[:, 0] + d * pts[:, 1] + f)), closed))

    index = 0
    while index < len(entities):
        en = entities[index]
        index += 1
        mirror = -1.0 if en.get(230, 1.0) < 0 else 1.0
        if en.kind == "LINE":
            emit([(en.get(10), en.get(20)), (en.get(11), en.get(21))], False)
        elif en.kind == "CIRCLE":
            emit(_arc_points(mirror * en.get(10), en.get(20), en.get(40), 0, 2 * math.pi, tol)[:-1], True)
        elif en.kind == "ARC":
            a0, a1 = math.radians(en.get(50)), math.radians(en.get(51))
            while a1 <= a0:
                a1 += 2 * math.pi
            pts = _arc_points(en.get(10), en.get(20), en.get(40), a0, a1, tol)
            pts[:, 0] *= mirror
            emit(pts, False)
        elif en.kind == "ELLIPSE":
            mx, my, ratio = en.get(11), en.get(21), en.get(40, 1.0)
            t0, t1 = en.get(41, 0.0), en.get(42, 2 * math.pi)
            while t1 <= t0:
                t1 += 2 * math.pi
            full = abs(t1 - t0 - 2 * math.pi) < 1e-6
            major = math.hypot(mx, my)
            unit = _arc_points(0, 0, 1.0, t0, t1, tol / major if major else 1)
            pts = np.column_stack((en.get(10) + unit[:, 0] * mx - unit[:, 1] * my * ratio * mirror,
                                   en.get(20) + unit[:, 0] * my + unit[:, 1] * mx * ratio * mirror))
            emit(pts[:-1] if full else pts, full)
        elif en.kind == "LWPOLYLINE":
            pts, bulges = [], []
            for code, value in en.codes:
                if code == 10:
                    pts.append([float(value), 0.0])
                    bulges.append(0.0)
                elif code == 20 and pts:
                    pts[-1][1] = float(value)
                elif code == 42 and pts:
                    bulges[-1] = float(value)
            closed = bool(int(en.get(70)) & 1)
            if len(pts) >= 2:
                line = _bulge_polyline(pts, bulges, closed, tol)
                line[:, 0] *= mirror
                emit(line, closed)
        elif en.kind == "POLYLINE":
            pts, bulges = [], []
            while index < len(entities) and entities[index].kind == "VERTEX":
                v = entities[index]
                if not int(v.get(70)) & 16:  # spline frame points are not on the curve
                    pts.append((v.get(10), v.get(20)))
                    bulges.append(v.get(42))
                index += 1
            flags = int(en.get(70))
            if len(pts) >= 2 and not flags & (16 | 64):
                line = _bulge_polyline(pts, bulges, bool(flags & 1), tol)
                line[:, 0] *= mirror
                emit(line, bool(flags & 1))
        elif en.kind == "SPLINE":
            control = list(zip(en.all(10), en.all(20)))
            closed = bool(int(en.get(70)) & 1)
            if control:
                weights = en.all(41)
                if len(weights) != len(control):
                    weights = [1.0] * len(control)
                emit(_spline_points(int(en.get(71, 3)), en.all(40), control, weights, 16), closed)
            else:
                emit(list(zip(en.all(11), en.all(21))), closed)
        elif en.kind == "INSERT" and depth < 12:
            block = blocks.get(en.text(2))
            if block:
                base, inner = block
                sx, sy = en.get(41, 1.0) or 1.0, en.get(42, 1.0) or 1.0
                c, s = math.cos(math.radians(en.get(50))), math.sin(math.radians(en.get(50)))
                cols, rows = max(1, min(100, int(en.get(70, 1)))), max(1, min(100, int(en.get(71, 1))))
                for row in range(rows):
                    for col in range(cols):
                        dx, dy = col * en.get(44), row * en.get(45)
                        m = (c * sx, s * sx, -s * sy, c * sy, en.get(10) + c * dx - s * dy, en.get(20) + s * dx + c * dy)
                        m = _mat_mul(m, (1, 0, 0, 1, -base[0], -base[1]))
                        if mirror < 0:
                            m = _mat_mul((-1, 0, 0, 1, 0, 0), m)
                        out += _dxf_curves(inner, blocks, tol, _mat_mul(matrix, m), depth + 1)
                        if len(out) > MAX_DRAWING_ELEMENTS:
                            raise ShapeImportError("This drawing has too many elements. Simplify it and try again.")
    return out


def _chain(curves, gap):
    """Join open curves end to end; returns (closed loops, count left open)."""
    loops = [p for p, closed in curves if closed and len(p) >= 3]
    paths = []
    for p, closed in curves:
        if closed:
            continue
        if len(p) >= 4 and np.hypot(*(p[0] - p[-1])) <= gap:
            loops.append(p[:-1])
        elif np.hypot(*(p[0] - p[-1])) > gap or len(p) > 2:
            paths.append(p)
    # Endpoint lookup in cells of the joining gap.
    cells: dict[tuple[int, int], list] = {}

    def key(q):
        return (int(math.floor(q[0] / gap)), int(math.floor(q[1] / gap)))

    for i, p in enumerate(paths):
        cells.setdefault(key(p[0]), []).append((i, 0))
        cells.setdefault(key(p[-1]), []).append((i, 1))
    used = [False] * len(paths)

    def nearest(q):
        cx, cy = key(q)
        best = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for i, end in cells.get((cx + dx, cy + dy), ()):
                    if used[i]:
                        continue
                    dist = float(np.hypot(*(paths[i][-1 if end else 0] - q)))
                    if dist <= gap and (best is None or dist < best[0]):
                        best = (dist, i, end)
        return best

    left_open = 0
    for i, p in enumerate(paths):
        if used[i]:
            continue
        used[i] = True
        chain = [p]
        head = p[0]
        for direction in (0, 1):
            while True:
                tail = chain[-1][-1]
                if len(chain) > 1 and np.hypot(*(tail - head)) <= gap:
                    break
                found = nearest(tail)
                if found is None:
                    break
                _dist, j, end = found
                used[j] = True
                chain.append(paths[j][::-1] if end else paths[j])
            merged = np.concatenate([chain[0]] + [c[1:] for c in chain[1:]])
            if np.hypot(*(merged[0] - merged[-1])) <= gap or direction:
                break
            chain = [merged[::-1]]  # extend from the other end
            head = chain[0][0]
        if np.hypot(*(merged[0] - merged[-1])) <= gap and len(merged) >= 4:
            loops.append(merged[:-1])
        else:
            left_open += 1
    return loops, left_open


def import_dxf(data, name="DXF"):
    if isinstance(data, bytes):
        if data.startswith(b"AutoCAD Binary DXF"):
            raise ShapeImportError("The DXF file could not be read. Save it as an ASCII DXF and try again.")
        data = data.decode("utf-8-sig", "replace")
    pairs = _dxf_pairs(data)
    units = None
    entities: list[_Entity] = []
    blocks: dict[str, tuple] = {}
    section = ""
    block = None
    header_var = ""
    current = None
    for k, (code, value) in enumerate(pairs):
        if code == 0:
            current = None
            if value == "SECTION":
                section = pairs[k + 1][1] if k + 1 < len(pairs) else ""
            elif value == "ENDSEC":
                section = ""
            elif section == "BLOCKS" and value == "BLOCK":
                block = [_Entity("BLOCK"), []]
                current = block[0]
            elif section == "BLOCKS" and value == "ENDBLK" and block:
                blocks[block[0].text(2)] = ((block[0].get(10), block[0].get(20)), block[1])
                block = None
            elif section == "ENTITIES" or (section == "BLOCKS" and block):
                current = _Entity(value)
                (entities if section == "ENTITIES" else block[1]).append(current)
        elif section == "HEADER":
            if code == 9:
                header_var = value
            elif header_var == "$INSUNITS" and code == 70:
                try:
                    units = int(value)
                except ValueError:
                    units = None
            elif header_var == "$MEASUREMENT" and code == 70 and units in (None, 0) and value == "0":
                units = units or -1
        elif current is not None:
            current.codes.append((code, value))
    if not pairs or (not entities and not blocks):
        raise ShapeImportError("The DXF file could not be read. Save it as an ASCII DXF and try again.")
    warnings = []
    if units in _DXF_UNITS_MM:
        unit_mm = _DXF_UNITS_MM[units]
    else:
        unit_mm = 1.0
        warnings.append("The DXF file does not say which units it uses, so millimetres were assumed.")
    try:
        rough = _dxf_curves(entities, blocks, 1.0)
        if not rough:
            raise ShapeImportError("No closed outlines were found in this DXF file.")
        allpts = np.concatenate([p for p, _c in rough])
        extent = float(np.ptp(allpts, axis=0).max())
        curves = _dxf_curves(entities, blocks, max(extent / 8000.0, 1e-9))
    except (ValueError, IndexError, OverflowError) as exc:
        if isinstance(exc, ShapeImportError):
            raise
        raise ShapeImportError("The DXF file could not be read. Save it as an ASCII DXF and try again.") from None
    loops, left_open = _chain(curves, max(extent * 2e-4, 1e-9))
    if not loops:
        raise ShapeImportError("No closed outlines were found in this DXF file.")
    if left_open:
        warnings.append("Some lines do not form a closed outline and were left out.")
    if {e.kind for e in entities} & {"TEXT", "MTEXT"}:
        warnings.append("Text in the DXF was skipped. Convert it to outlines in your drawing app first.")
    # Nested outlines alternate between solid and hole, as in a cut file.
    traced = _paint_items([(loops, True, True)])
    return _finish(traced, unit_mm, name, "dxf", warnings)


# ---------------------------------------------------------------------------
# pictures


def otsu_threshold(gray):
    hist = np.bincount(np.asarray(gray, dtype=np.uint8).ravel(), minlength=256).astype(float)
    total = hist.sum()
    below = np.cumsum(hist)
    above = total - below
    mean = np.cumsum(hist * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        spread = (mean[-1] * below / total - mean) ** 2 / (below * above)
    spread = np.nan_to_num(spread, nan=0.0, posinf=0.0)
    best = np.nonzero(spread >= spread.max() * (1 - 1e-9))[0]  # centre of a flat optimum
    return int(round(float(best.mean()))) if spread.max() > 0 else 127


def _blur(img, passes):
    for _ in range(passes):
        p = np.pad(img, 1, mode="edge")
        img = (p[:-2, 1:-1] + 2 * p[1:-1, 1:-1] + p[2:, 1:-1]) / 4
        p = np.pad(img, 1, mode="edge")
        img = (p[1:-1, :-2] + 2 * p[1:-1, 1:-1] + p[1:-1, 2:]) / 4
    return img


def _resample(img, height, width):
    ys = (np.arange(height) + 0.5) * img.shape[0] / height - 0.5
    xs = (np.arange(width) + 0.5) * img.shape[1] / width - 0.5
    y0 = np.clip(np.floor(ys).astype(int), 0, img.shape[0] - 1)
    x0 = np.clip(np.floor(xs).astype(int), 0, img.shape[1] - 1)
    y1, x1 = np.minimum(y0 + 1, img.shape[0] - 1), np.minimum(x0 + 1, img.shape[1] - 1)
    fy = np.clip(ys - y0, 0, 1)[:, None]
    fx = np.clip(xs - x0, 0, 1)[None, :]
    top = img[y0][:, x0] * (1 - fx) + img[y0][:, x1] * fx
    low = img[y1][:, x0] * (1 - fx) + img[y1][:, x1] * fx
    return top * (1 - fy) + low * fy


def import_gray(gray, name="Image", threshold=None, invert=False, smooth=1, despeckle=True):
    """Trace the dark areas of a grey picture (row 0 on top) as outlines.

    ``threshold`` 0-255 (None = automatic), ``invert`` traces the light areas,
    ``smooth`` 0-4 rounds pixel steps. The size is nominal: 100 mm wide or high.
    """
    img = np.asarray(gray)
    if img.ndim != 2 or min(img.shape) < 4 or img.size > 6_000_000:
        raise ShapeImportError("This picture could not be read.")
    if threshold is None:
        threshold = otsu_threshold(img)
    threshold = min(254, max(1, int(threshold)))
    work = img[::-1].astype(np.float32)
    factor = max(1, min(4, int(1600 / max(work.shape))))
    if factor > 1:
        work = _resample(work, work.shape[0] * factor, work.shape[1] * factor)
    work = _blur(work, max(0, min(4, int(smooth))) * factor * factor // 2 + (factor > 1))
    mask = (work > threshold + 0.5) if invert else (work <= threshold + 0.5)
    if despeckle:
        mask = _dilate(_erode(mask, 1), 1)
        mask = _erode(_dilate(mask, 1), 1)
    fraction = float(mask.mean())
    if fraction < 0.0005 or fraction > 0.9995:
        raise ShapeImportError("No clear shape was found in this picture. Change the threshold or invert it.")
    pixel = 100.0 / max(mask.shape)
    grid = MaskGrid((0, 0), (1, 1), pixel)
    grid.x0 = grid.y0 = 0.0
    smallest = (0.004 * max(mask.shape)) ** 2 if despeckle else 3.0
    warnings = []
    loops = grid.loops(mask, 0.75, smallest)
    if fraction > 0.75 and not invert:
        warnings.append("Most of the picture is dark, so the background may have been traced. Try inverting it.")
    result = _finish(loops, 1.0, name, "image", warnings)
    result["threshold"] = threshold
    return result


# ---------------------------------------------------------------------------
# entry point for the page


def import_shape(payload: dict[str, Any]) -> dict[str, Any]:
    """Import a file sent by the page.

    ``{"name", "data": base64}`` for SVG and DXF files, or
    ``{"name", "gray": base64, "width", "height", "threshold", "invert", "smooth"}``
    for a picture the page has already decoded.
    """
    name = str(payload.get("name") or "Shape")
    label = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", name.replace("\\", "/").rsplit("/", 1)[-1]) or "Shape"
    field = "gray" if payload.get("gray") else "data"
    raw = str(payload.get(field) or "")
    if len(raw) > MAX_IMPORT_BYTES * 4 // 3 + 8:
        raise ShapeImportError("This file is too large. The limit is {limit} MB.", limit=MAX_IMPORT_BYTES // 1_000_000)
    try:
        data = base64.b64decode(raw, validate=True)
    except ValueError:
        raise ShapeImportError("This file could not be read.") from None
    if field == "gray":
        try:
            width, height = int(payload.get("width")), int(payload.get("height"))
            threshold = payload.get("threshold")
            threshold = None if threshold is None else int(threshold)
            smooth = int(payload.get("smooth", 1))
        except (TypeError, ValueError):
            raise ShapeImportError("This picture could not be read.") from None
        if width < 1 or height < 1 or width * height != len(data):
            raise ShapeImportError("This picture could not be read.")
        return import_gray(np.frombuffer(data, dtype=np.uint8).reshape(height, width), label,
                           threshold, payload.get("invert") is True, smooth)
    if not data:
        raise ShapeImportError("This file is empty.")
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    ext = name.lower().rsplit(".", 1)[-1]
    if ext == "dxf" or head.startswith(b"autocad binary dxf"):
        return import_dxf(data, label)
    if ext in ("svg", "svgz") or b"<svg" in head:
        return import_svg(data, label)
    raise ShapeImportError("This file type is not supported. Use SVG, DXF, PNG or JPG.")
