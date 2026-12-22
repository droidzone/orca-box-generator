"""Outline editor for custom-fit inserts: trace a tool from a photo, in the page.

``FIT_EDITOR_SCRIPT`` defines ``fitTracer`` (pure image math: perspective and
scale from a reference sheet, segmentation, outline) and ``fitOutlineControl``
(the tool list plus the photo dialog), registered as the ``fit_outlines`` control
of the Functional Parts designer. Photos never leave the page; only the
resulting outline, in millimetres, is sent to Python.
"""

from __future__ import annotations

import json

FIT_EDITOR_STYLE = r"""
.fit-list{display:flex;flex-direction:column;gap:6px;margin:6px 0}
.fit-tool{border:1px solid var(--border-subtle);border-radius:8px;padding:6px 8px;background:var(--bg-input)}
.fit-tool header{display:flex;align-items:center;gap:8px}
.fit-tool svg{width:64px;height:40px;flex:none}
.fit-tool svg path{fill:var(--orca-accent-soft);stroke:var(--orca-accent);vector-effect:non-scaling-stroke;stroke-width:1.5}
.fit-tool input[type=text]{flex:1;min-width:0}
.fit-tool input{background:var(--bg-card);color:var(--text-main);border:1px solid var(--border-strong);border-radius:5px;padding:3px 5px;font:inherit;box-sizing:border-box}
.fit-tool .fit-size{color:var(--text-muted);font-size:11px;margin:3px 0}
.fit-tool .fit-grid{display:grid;grid-template-columns:minmax(0,1fr) 78px;gap:4px 6px;align-items:center;font-size:12px}
.fit-tool .fit-grid input[type=number]{width:100%}
.fit-buttons{display:flex;flex-wrap:wrap;gap:6px}
.fit-buttons .btn{flex:1 1 auto}
#fit-dialog{position:fixed;inset:0;z-index:1200;display:flex;flex-direction:column;background:var(--bg-app);color:var(--text-main);font:12px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
#fit-dialog .fit-head,#fit-dialog .fit-foot{display:flex;align-items:center;gap:10px;padding:8px 12px;background:var(--bg-panel);border-bottom:1px solid var(--border-subtle)}
#fit-dialog .fit-foot{border:0;border-top:1px solid var(--border-subtle)}
#fit-dialog .fit-head b{font-size:14px}
#fit-dialog .fit-main{flex:1;min-height:0;display:grid;grid-template-columns:270px 1fr}
#fit-dialog .fit-side{overflow:auto;padding:12px;background:var(--bg-panel);border-right:1px solid var(--border-subtle)}
#fit-dialog .fit-side p{margin:0 0 10px;color:var(--text-muted)}
#fit-dialog .fit-side label{display:block;margin:8px 0}
#fit-dialog .fit-side select,#fit-dialog .fit-side input:not([type=range]){width:100%;box-sizing:border-box;background:var(--bg-input);color:var(--text-main);border:1px solid var(--border-strong);border-radius:5px;padding:4px 6px;font:inherit}
#fit-dialog .fit-side input[type=range]{width:100%}
#fit-dialog .fit-side .btn.on{background:var(--orca-accent-soft);border-color:var(--orca-accent-border);color:var(--orca-accent)}
#fit-dialog .fit-stage{position:relative;min-width:0;min-height:0}
#fit-dialog canvas{position:absolute;inset:0;width:100%;height:100%;touch-action:none}
#fit-dialog .fit-note{flex:1;color:var(--text-muted)}
#fit-dialog .fit-note.err{color:var(--status-crit)}
@media (max-width:760px){#fit-dialog .fit-main{grid-template-columns:1fr;grid-template-rows:auto minmax(280px,1fr)}#fit-dialog .fit-side{max-height:38vh}}
"""

FIT_EDITOR_SCRIPT = "document.head.appendChild(document.createElement('style')).textContent = " + json.dumps(FIT_EDITOR_STYLE) + r""";
// ---- Photo outline tracer (customfit_ui.py) ----
const fitTracer = (() => {
  // Projective map taking four source points to four target points.
  function homography(from, to) {
    const m = [];
    for (let i = 0; i < 4; i++) {
      const [x, y] = from[i], [u, v] = to[i];
      m.push([x, y, 1, 0, 0, 0, -u * x, -u * y, u], [0, 0, 0, x, y, 1, -v * x, -v * y, v]);
    }
    for (let c = 0; c < 8; c++) {
      let p = c;
      for (let r = c + 1; r < 8; r++) if (Math.abs(m[r][c]) > Math.abs(m[p][c])) p = r;
      if (Math.abs(m[p][c]) < 1e-10) return null;
      [m[c], m[p]] = [m[p], m[c]];
      for (let r = 0; r < 8; r++) {
        if (r === c) continue;
        const f = m[r][c] / m[c][c];
        if (f) for (let k = c; k < 9; k++) m[r][k] -= f * m[c][k];
      }
    }
    return m.map((row, i) => row[8] / row[i]).concat(1);
  }
  const project = (h, x, y) => {
    const w = h[6] * x + h[7] * y + h[8];
    return [(h[0] * x + h[1] * y + h[2]) / w, (h[3] * x + h[4] * y + h[5]) / w];
  };
  // Corners of a convex quad in order: a photo with crossed handles is refused.
  function convex(q) {
    let sign = 0;
    for (let i = 0; i < 4; i++) {
      const a = q[i], b = q[(i + 1) % 4], c = q[(i + 2) % 4];
      const z = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
      if (Math.abs(z) < 1) return false;
      if (sign && Math.sign(z) !== sign) return false;
      sign = Math.sign(z);
    }
    return true;
  }
  // Straightened view: rgb per cell of `step` mm over box = [x0, y0, x1, y1] (mm, y down).
  function rectify(image, toPhoto, box, step) {
    const w = Math.max(8, Math.round((box[2] - box[0]) / step)), h = Math.max(8, Math.round((box[3] - box[1]) / step));
    const rgb = new Uint8ClampedArray(w * h * 4), valid = new Uint8Array(w * h);
    const { width: iw, height: ih, data } = image;
    for (let r = 0; r < h; r++) for (let c = 0; c < w; c++) {
      const [x, y] = project(toPhoto, box[0] + (c + 0.5) * step, box[1] + (r + 0.5) * step);
      const fx = x - 0.5, fy = y - 0.5, x0 = Math.floor(fx), y0 = Math.floor(fy), k = r * w + c;
      rgb[k * 4 + 3] = 255;
      if (!(x0 >= 0 && y0 >= 0 && x0 < iw - 1 && y0 < ih - 1)) continue;
      valid[k] = 1;
      const ax = fx - x0, ay = fy - y0, i = (y0 * iw + x0) * 4, j = i + iw * 4;
      for (let q = 0; q < 3; q++) {
        rgb[k * 4 + q] = (data[i + q] * (1 - ax) + data[i + 4 + q] * ax) * (1 - ay) + (data[j + q] * (1 - ax) + data[j + 4 + q] * ax) * ay;
      }
    }
    return { w, h, step, box, rgb, valid };
  }
  function solve(a, b) {
    const n = b.length;
    for (let c = 0; c < n; c++) {
      let p = c;
      for (let r = c + 1; r < n; r++) if (Math.abs(a[r][c]) > Math.abs(a[p][c])) p = r;
      [a[c], a[p]] = [a[p], a[c]]; [b[c], b[p]] = [b[p], b[c]];
      if (Math.abs(a[c][c]) < 1e-9) return null;
      for (let r = 0; r < n; r++) if (r !== c) {
        const f = a[r][c] / a[c][c];
        for (let k = c; k < n; k++) a[r][k] -= f * a[c][k];
        b[r] -= f * b[c];
      }
    }
    return b.map((v, i) => v / a[i][i]);
  }
  // How far each cell is from the background colour, 0..255. The background is a
  // smooth colour field, so uneven light does not matter.
  function difference(view) {
    const { w, h, rgb, valid } = view, count = w * h;
    const basis = (k) => { const x = (k % w) / w * 2 - 1, y = Math.floor(k / w) / h * 2 - 1; return [1, x, y, x * x, x * y, y * y]; };
    const strip = Math.max(2, Math.round(Math.min(w, h) * 0.05));
    const every = Math.max(1, Math.floor(count / 40000));
    const cells = [];
    for (let k = 0; k < count; k += every) if (valid[k]) cells.push(k);
    const edge = cells.filter((k) => { const c = k % w, r = Math.floor(k / w); return c < strip || r < strip || c >= w - strip || r >= h - strip; });
    if (edge.length < 20) return null;
    const fit = (list) => [0, 1, 2].map((q) => {
      const a = Array.from({ length: 6 }, () => new Array(6).fill(0)), b = new Array(6).fill(0);
      for (const k of list) {
        const e = basis(k), v = rgb[k * 4 + q];
        for (let i = 0; i < 6; i++) { b[i] += e[i] * v; for (let j = 0; j < 6; j++) a[i][j] += e[i] * e[j]; }
      }
      for (let i = 0; i < 6; i++) a[i][i] += 1e-3 * list.length;
      return solve(a, b);
    });
    const off = (model, k) => {
      const e = basis(k); let light = 0, low = 1e9, high = -1e9;
      for (let q = 0; q < 3; q++) {
        let m = 0; for (let i = 0; i < 6; i++) m += model[q][i] * e[i];
        const d = (rgb[k * 4 + q] - m) / Math.max(60, m);
        light += d / 3; low = Math.min(low, d); high = Math.max(high, d);
      }
      return Math.min(255, 255 * (Math.abs(light) + 1.5 * (high - low)));
    };
    // Start from the typical edge colour, so a tool touching the edge does not bend the fit.
    const median = [0, 1, 2].map((q) => edge.map((k) => rgb[k * 4 + q]).sort((a, b) => a - b)[edge.length >> 1]);
    let model = median.map((m) => [m, 0, 0, 0, 0, 0]);
    let pool = edge, limit = 70;
    for (let pass = 0; pass < 5; pass++) {
      const kept = pool.filter((k) => off(model, k) < limit);
      if (kept.length < pool.length * 0.15 || kept.length < 20) break;
      model = fit(kept);
      if (pass === 1) pool = cells;
      limit = pass < 2 ? 40 : 26;
    }
    const out = new Float32Array(count);
    for (let k = 0; k < count; k++) out[k] = valid[k] ? off(model, k) : 0;
    return blur(out, w, h, 1);
  }
  function blur(src, w, h, r) {
    const pass = (a, n, m, step, jump) => {
      const out = new Float32Array(a.length);
      for (let j = 0; j < m; j++) for (let i = 0; i < n; i++) {
        let s = 0;
        for (let d = -r; d <= r; d++) s += a[j * jump + Math.min(n - 1, Math.max(0, i + d)) * step];
        out[j * jump + i * step] = s / (2 * r + 1);
      }
      return out;
    };
    return pass(pass(src, w, h, 1, w), h, w, w, 1);
  }
  function otsu(values, valid) {
    const bins = new Float64Array(256); let total = 0, sum = 0;
    for (let k = 0; k < values.length; k++) if (valid[k]) { const v = Math.min(255, values[k]) | 0; bins[v]++; total++; sum += v; }
    let count = 0, part = 0, best = -1, at = 40;
    for (let t = 0; t < 255; t++) {
      count += bins[t]; part += t * bins[t];
      if (!count || count === total) continue;
      const d = part / count - (sum - part) / (total - count), score = count * (total - count) * d * d;
      if (score > best) { best = score; at = t; }
    }
    return at;
  }
  // Grow or shrink a mask by r cells (square element, running sums).
  function morph(mask, w, h, r, grow) {
    if (r < 1) return mask;
    const pass = (a, n, m, step, jump) => {
      const out = new Uint8Array(a.length);
      for (let j = 0; j < m; j++) {
        let s = 0;
        const at = (i) => (i < 0 || i >= n ? 0 : a[j * jump + i * step]);
        for (let i = -r; i < r; i++) s += at(i);
        for (let i = 0; i < n; i++) { s += at(i + r); out[j * jump + i * step] = grow ? +(s > 0) : +(s === 2 * r + 1); s -= at(i - r); }
      }
      return out;
    };
    return pass(pass(mask, w, h, 1, w), h, w, w, 1);
  }
  function flood(mask, w, h, start, label, labels) {
    const stack = [start]; labels[start] = label; let size = 0;
    while (stack.length) {
      const k = stack.pop(), c = k % w; size++;
      if (c > 0 && mask[k - 1] && !labels[k - 1]) { labels[k - 1] = label; stack.push(k - 1); }
      if (c < w - 1 && mask[k + 1] && !labels[k + 1]) { labels[k + 1] = label; stack.push(k + 1); }
      if (k >= w && mask[k - w] && !labels[k - w]) { labels[k - w] = label; stack.push(k - w); }
      if (k < w * (h - 1) && mask[k + w] && !labels[k + w]) { labels[k + w] = label; stack.push(k + w); }
    }
    return size;
  }
  // options: {sensitivity 0.3..3, join mm, seed cell or -1, edits, skip: box in mm to ignore}
  function segment(view, score, options) {
    const { w, h, step, valid, box } = view, count = w * h;
    const cut = Math.max(9, otsu(score, valid) * 0.75) / (options.sensitivity || 1);
    let mask = new Uint8Array(count);
    if (!options.manual) {
      const s = options.skip;
      for (let k = 0; k < count; k++) {
        if (!valid[k] || score[k] <= cut) continue;
        if (s) { const x = box[0] + (k % w + 0.5) * step, y = box[1] + (Math.floor(k / w) + 0.5) * step; if (x > s[0] && x < s[2] && y > s[1] && y < s[3]) continue; }
        mask[k] = 1;
      }
      const r = Math.round((options.join || 0) / step / 2);
      if (r > 0) {
        // Work on a padded copy so a tool near the edge is not eaten.
        const W = w + 2 * r, H = h + 2 * r; let big = new Uint8Array(W * H);
        for (let y = 0; y < h; y++) big.set(mask.subarray(y * w, y * w + w), (y + r) * W + r);
        big = morph(morph(big, W, H, r, true), W, H, r, false);
        for (let y = 0; y < h; y++) mask.set(big.subarray((y + r) * W + r, (y + r) * W + r + w), y * w);
      }
    }
    if (options.edits) for (let k = 0; k < count; k++) if (options.edits[k]) mask[k] = options.edits[k] === 1 ? 1 : 0;
    const labels = new Int32Array(count); let next = 0, best = 0, bestSize = 0;
    for (let k = 0; k < count; k++) if (mask[k] && !labels[k]) {
      const size = flood(mask, w, h, k, ++next, labels);
      if (size > bestSize) { bestSize = size; best = next; }
    }
    if (!next) return null;
    if (options.seed >= 0 && labels[options.seed]) best = labels[options.seed];
    // Keep that piece and fill what it encloses.
    const outside = new Uint8Array(count);
    for (let k = 0; k < count; k++) outside[k] = labels[k] === best ? 0 : 1;
    const seen = new Int32Array(count);
    for (let c = 0; c < w; c++) for (const k of [c, (h - 1) * w + c]) if (outside[k] && !seen[k]) flood(outside, w, h, k, 1, seen);
    for (let r = 0; r < h; r++) for (const k of [r * w, r * w + w - 1]) if (outside[k] && !seen[k]) flood(outside, w, h, k, 1, seen);
    const solid = new Uint8Array(count);
    for (let k = 0; k < count; k++) solid[k] = seen[k] ? 0 : 1;
    return solid;
  }
  // Longest outline of a mask, in mm of the view box (y down).
  function contour(mask, w, h, step, box) {
    const W = w + 4, H = h + 4; let f = new Float32Array(W * H);
    for (let r = 0; r < h; r++) for (let c = 0; c < w; c++) f[(r + 2) * W + c + 2] = mask[r * w + c];
    f = blur(f, W, H, 1);
    const next = new Map(), key = (kind, r, c) => (r * W + c) * 2 + kind;
    const table = { 1: [[0, 3]], 2: [[1, 0]], 3: [[1, 3]], 4: [[2, 1]], 6: [[2, 0]], 7: [[2, 3]], 8: [[3, 2]], 9: [[0, 2]], 11: [[1, 2]], 12: [[3, 1]], 13: [[0, 1]], 14: [[3, 0]] };
    for (let r = 0; r < H - 1; r++) for (let c = 0; c < W - 1; c++) {
      const a = f[r * W + c], b = f[r * W + c + 1], d = f[(r + 1) * W + c + 1], e = f[(r + 1) * W + c];
      const code = (a > 0.5) + 2 * (b > 0.5) + 4 * (d > 0.5) + 8 * (e > 0.5);
      if (!code || code === 15) continue;
      const mid = a + b + d + e > 2;
      const segments = code === 5 ? (mid ? [[0, 1], [2, 3]] : [[0, 3], [2, 1]]) : code === 10 ? (mid ? [[3, 0], [1, 2]] : [[1, 0], [3, 2]]) : table[code];
      const edge = [key(0, r, c), key(1, r, c + 1), key(0, r + 1, c), key(1, r, c)];
      for (const [s, t] of segments) next.set(edge[s], edge[t]);
    }
    let best = [];
    while (next.size) {
      const start = next.keys().next().value; const loop = [];
      let k = start;
      while (next.has(k)) {
        const n = next.get(k); next.delete(k);
        const cell = k >> 1, r = Math.floor(cell / W), c = cell % W, p = f[cell], q = k & 1 ? f[cell + W] : f[cell + 1];
        const t = Math.min(0.999, Math.max(0.001, (0.5 - p) / (q - p)));
        loop.push([box[0] + (c - 1.5 + (k & 1 ? 0 : t)) * step, box[1] + (r - 1.5 + (k & 1 ? t : 0)) * step]);
        k = n;
      }
      if (loop.length > best.length) best = loop;
    }
    return best;
  }
  function simplify(loop, tolerance) {
    const n = loop.length; if (n < 5) return loop;
    let far = 0, dist = -1;
    loop.forEach((p, i) => { const d = Math.hypot(p[0] - loop[0][0], p[1] - loop[0][1]); if (d > dist) { dist = d; far = i; } });
    const keep = new Uint8Array(n); keep[0] = keep[far] = 1;
    const stack = [[0, far], [far, n]];
    while (stack.length) {
      const [i, j] = stack.pop(); if (j - i < 2) continue;
      const a = loop[i], b = loop[j % n], dx = b[0] - a[0], dy = b[1] - a[1], len = Math.hypot(dx, dy) || 1e-9;
      let at = -1, worst = tolerance;
      for (let k = i + 1; k < j; k++) { const d = Math.abs(dx * (loop[k][1] - a[1]) - dy * (loop[k][0] - a[0])) / len; if (d > worst) { worst = d; at = k; } }
      if (at >= 0) { keep[at] = 1; stack.push([i, at], [at, j]); }
    }
    return loop.filter((_, i) => keep[i]);
  }
  // Outline for Python: centred, y up, counter-clockwise, 0.01 mm.
  function finish(loop) {
    const xs = loop.map((p) => p[0]), ys = loop.map((p) => p[1]);
    const cx = (Math.min(...xs) + Math.max(...xs)) / 2, cy = (Math.min(...ys) + Math.max(...ys)) / 2;
    const out = loop.map((p) => [Math.round((p[0] - cx) * 100) / 100, Math.round((cy - p[1]) * 100) / 100]);
    let area = 0; out.forEach((p, i) => { const q = out[(i + 1) % out.length]; area += p[0] * q[1] - q[0] * p[1]; });
    return area < 0 ? out.reverse() : out;
  }
  return { homography, project, convex, rectify, difference, segment, contour, simplify, finish };
})();

// Length and width of the tightest box around the outline, whatever its angle.
function fitTightSize(points) {
  let best = [0, 0], area = Infinity;
  for (let step = 0; step < 180; step++) {
    const a = step * Math.PI / 360, c = Math.cos(a), s = Math.sin(a);
    const [w, h] = fitSize(points.map(([x, y]) => [x * c - y * s, x * s + y * c]));
    if (w * h < area) { area = w * h; best = w > h ? [w, h] : [h, w]; }
  }
  return best;
}
function fitSize(points) {
  const xs = points.map((p) => p[0]), ys = points.map((p) => p[1]);
  return [Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)];
}

// Photo dialog. Calls done({name, points}) or nothing when cancelled.
function fitPhotoDialog(file, T, done) {
  const REFERENCES = { a4: [297, 210], letter: [279.4, 215.9], card: [85.6, 53.98], custom: null, line: null };
  const el = document.createElement("div");
  el.id = "fit-dialog"; el.setAttribute("role", "dialog"); el.setAttribute("aria-modal", "true"); el.setAttribute("aria-label", T("Trace a tool from a photo"));
  el.innerHTML = '<div class="fit-head"><b></b></div><div class="fit-main"><div class="fit-side"></div><div class="fit-stage"><canvas></canvas></div></div>' +
    '<div class="fit-foot"><button class="btn btn-soft" data-fit="cancel"></button><span class="fit-note" role="status"></span><button class="btn btn-soft" data-fit="back"></button><button class="btn btn-accent" data-fit="next"></button></div>';
  document.body.appendChild(el);
  const q = (s) => el.querySelector(s), side = q(".fit-side"), canvas = q("canvas"), ctx = canvas.getContext("2d"), note = q(".fit-note");
  q(".fit-head b").textContent = T("Trace a tool from a photo");
  q('[data-fit="cancel"]').textContent = T("Cancel"); q('[data-fit="back"]').textContent = T("Back");
  let step = 1, photo = null, image = null, handles = [], drag = -1, scale = 1, ox = 0, oy = 0;
  let reference = "a4", rotated = false, customW = 200, customH = 150, distance = 100;
  let view = null, score = null, viewCanvas = null, edits = null, outline = null, skip = null;
  let sensitivity = 1, join = 1, seed = -1, tool = "pick", brush = 6, manual = false, polygon = [], pointer = null;
  const say = (text, error) => { note.textContent = text || ""; note.classList.toggle("err", !!error); };
  const observer = new ResizeObserver(() => draw());
  const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } if (e.key === "Enter" && polygon.length > 2) closePolygon(); };
  function close() { observer.disconnect(); document.removeEventListener("keydown", onKey, true); el.remove(); }
  document.addEventListener("keydown", onKey, true);

  const reader = new FileReader();
  reader.onerror = () => say(T("This photo could not be opened."), true);
  reader.onload = () => {
    const img = new Image();
    img.onerror = () => say(T("This photo could not be opened. Use a JPG or PNG file."), true);
    img.onload = () => {
      const k = Math.min(1, 2600 / Math.max(img.naturalWidth, img.naturalHeight));
      photo = document.createElement("canvas"); photo.width = Math.round(img.naturalWidth * k); photo.height = Math.round(img.naturalHeight * k);
      const c = photo.getContext("2d", { willReadFrequently: true }); c.drawImage(img, 0, 0, photo.width, photo.height);
      image = c.getImageData(0, 0, photo.width, photo.height);
      resetHandles(); observer.observe(q(".fit-stage")); showStep(1);
    };
    img.src = reader.result;
  };
  reader.readAsDataURL(file);

  function resetHandles() {
    const w = photo.width, h = photo.height;
    handles = reference === "line" ? [[w * 0.3, h * 0.5], [w * 0.7, h * 0.5]]
      : [[w * 0.12, h * 0.12], [w * 0.88, h * 0.12], [w * 0.88, h * 0.88], [w * 0.12, h * 0.88]];
  }
  function field(label, node) { const l = document.createElement("label"); const s = document.createElement("span"); s.textContent = label; l.append(s, node); return l; }
  function number(value, min, max, onInput) { const i = document.createElement("input"); i.type = "number"; i.min = min; i.max = max; i.step = "0.1"; i.value = value; i.addEventListener("input", () => { const v = parseFloat(i.value); if (v >= min && v <= max) onInput(v); }); return i; }
  function range(value, min, max, stepBy, onInput) { const i = document.createElement("input"); i.type = "range"; i.min = min; i.max = max; i.step = stepBy; i.value = value; i.addEventListener("input", () => onInput(parseFloat(i.value))); return i; }
  function button(text, onClick, on) { const b = document.createElement("button"); b.type = "button"; b.className = "btn btn-soft" + (on ? " on" : ""); b.textContent = text; b.addEventListener("click", onClick); return b; }
  function text(value) { const p = document.createElement("p"); p.textContent = value; return p; }

  function showStep(n) {
    step = n; side.textContent = ""; say("");
    q('[data-fit="back"]').style.visibility = n === 1 ? "hidden" : "";
    q('[data-fit="next"]').textContent = n === 1 ? T("Find the outline") : T("Use this outline");
    if (n === 1) {
      side.append(text(T("Lay the tool on a sheet of paper and take the photo from straight above, as high as you can. Avoid hard shadows.")));
      const pick = document.createElement("select");
      for (const [k, name] of [["a4", T("A4 sheet")], ["letter", T("US Letter sheet")], ["card", T("Bank card next to the tool")], ["custom", T("Other rectangle")], ["line", T("Known distance")]]) pick.add(new Option(name, k, false, k === reference));
      pick.addEventListener("change", () => { reference = pick.value; resetHandles(); showStep(1); });
      side.append(field(T("Size reference in the photo"), pick));
      if (reference === "custom") side.append(field(T("Long side (mm)"), number(customW, 20, 1500, (v) => { customW = v; })), field(T("Short side (mm)"), number(customH, 20, 1500, (v) => { customH = v; })));
      if (reference === "line") {
        side.append(field(T("Distance between the points (mm)"), number(distance, 5, 1500, (v) => { distance = v; })));
        side.append(text(T("Drag the two points onto marks of a ruler. This does not correct a tilted camera; a sheet does.")));
      } else side.append(text(T("Drag the four points onto the corners of the reference.")));
    } else {
      side.append(text(T("Check the green outline. If another object was found, choose Pick and click the tool.")));
      const row = document.createElement("div"); row.className = "fit-buttons";
      for (const [k, name] of [["pick", T("Pick")], ["add", T("Paint in")], ["erase", T("Erase")], ["draw", T("Draw by hand")]]) row.append(button(name, () => { tool = k; polygon = []; showStep(2); }, tool === k));
      side.append(row);
      if (tool === "add" || tool === "erase") side.append(field(T("Brush size"), range(brush, 1, 30, 0.5, (v) => { brush = v; draw(); })));
      if (tool === "draw") side.append(text(T("Click around the tool. Click the first point again to close the shape.")));
      if (!manual) side.append(field(T("Sensitivity"), range(sensitivity, 0.3, 3, 0.05, (v) => { sensitivity = v; trace(); })), field(T("Join gaps (mm)"), range(join, 0, 10, 0.5, (v) => { join = v; trace(); })));
      side.append(button(T("Undo all changes"), () => { edits = new Uint8Array(view.w * view.h); manual = false; seed = -1; polygon = []; trace(); showStep(2); }));
      trace();
    }
    draw();
  }

  function prepare() {
    let toPhoto, box; skip = null;
    if (reference === "line") {
      const [a, b] = handles, px = Math.hypot(a[0] - b[0], a[1] - b[1]) / distance;
      if (!(px > 0.2)) return T("Move the two points further apart.");
      toPhoto = [px, 0, 0, 0, px, 0, 0, 0, 1]; box = [0, 0, photo.width / px, photo.height / px];
    } else {
      if (!fitTracer.convex(handles)) return T("Put each point on its own corner of the reference.");
      const len = (i, j) => Math.hypot(handles[i][0] - handles[j][0], handles[i][1] - handles[j][1]);
      let [long, short] = reference === "custom" ? [Math.max(customW, customH), Math.min(customW, customH)] : REFERENCES[reference];
      const upright = len(0, 1) + len(2, 3) < len(1, 2) + len(3, 0), w = upright ? short : long, h = upright ? long : short;
      toPhoto = fitTracer.homography([[0, 0], [w, 0], [w, h], [0, h]], handles);
      if (!toPhoto) return T("Put each point on its own corner of the reference.");
      if (reference === "card") {
        const back = fitTracer.homography(handles, [[0, 0], [w, 0], [w, h], [0, h]]);
        const reach = 420, corners = [[0, 0], [photo.width, 0], [photo.width, photo.height], [0, photo.height]].map((p) => fitTracer.project(back, p[0], p[1]));
        const xs = corners.map((p) => p[0]), ys = corners.map((p) => p[1]);
        box = [Math.max(-reach, Math.min(...xs)), Math.max(-reach, Math.min(...ys)), Math.min(w + reach, Math.max(...xs)), Math.min(h + reach, Math.max(...ys))];
        skip = [-3, -3, w + 3, h + 3];
      } else box = [2, 2, w - 2, h - 2];
    }
    const cell = Math.max(0.2, Math.max(box[2] - box[0], box[3] - box[1]) / 1100);
    view = fitTracer.rectify(image, toPhoto, box, cell);
    score = fitTracer.difference(view);
    if (!score) return T("The reference does not lie inside the photo.");
    viewCanvas = document.createElement("canvas"); viewCanvas.width = view.w; viewCanvas.height = view.h;
    viewCanvas.getContext("2d").putImageData(new ImageData(view.rgb, view.w, view.h), 0, 0);
    edits = new Uint8Array(view.w * view.h); seed = -1; manual = false; polygon = []; tool = "pick";
    return "";
  }
  function trace() {
    const mask = fitTracer.segment(view, score, { sensitivity, join, seed, edits, skip, manual });
    const loop = mask ? fitTracer.contour(mask, view.w, view.h, view.step, view.box) : [];
    outline = loop.length > 8 ? fitTracer.simplify(loop, 0.12) : null;
    if (outline) { const [w, h] = fitTightSize(outline); say(T("Outline size") + ": " + w.toFixed(1) + " × " + h.toFixed(1) + " mm"); }
    else say(T("No outline found. Raise the sensitivity or draw it by hand."), true);
    q('[data-fit="next"]').disabled = !outline;
    draw();
  }
  function closePolygon() {
    const c = document.createElement("canvas"); c.width = view.w; c.height = view.h; const g = c.getContext("2d");
    g.beginPath(); polygon.forEach((p, i) => g[i ? "lineTo" : "moveTo"](p[0], p[1])); g.fill();
    const d = g.getImageData(0, 0, view.w, view.h).data;
    manual = true; edits = new Uint8Array(view.w * view.h);
    for (let k = 0; k < edits.length; k++) if (d[k * 4 + 3] > 127) edits[k] = 1;
    polygon = []; tool = "add"; seed = -1; showStep(2);
  }

  function draw() {
    if (!photo) return;
    const ratio = window.devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
    if (!W || !H) return;
    canvas.width = Math.round(W * ratio); canvas.height = Math.round(H * ratio);
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0); ctx.clearRect(0, 0, W, H);
    const source = step === 1 ? photo : viewCanvas;
    scale = Math.min((W - 32) / source.width, (H - 32) / source.height); ox = (W - source.width * scale) / 2; oy = (H - source.height * scale) / 2;
    ctx.drawImage(source, ox, oy, source.width * scale, source.height * scale);
    const at = (p) => [ox + p[0] * scale, oy + p[1] * scale];
    const path = (points, closed) => { ctx.beginPath(); points.forEach((p, i) => ctx[i ? "lineTo" : "moveTo"](...at(p))); if (closed) ctx.closePath(); };
    if (step === 1) {
      path(handles, true); ctx.lineWidth = 2; ctx.strokeStyle = "#00bfa5"; ctx.stroke();
      for (const p of handles) { ctx.beginPath(); ctx.arc(...at(p), 9, 0, 7); ctx.fillStyle = "rgba(0,191,165,.25)"; ctx.fill(); ctx.stroke(); }
      if (drag >= 0) { // loupe, away from the pointer
        const p = handles[drag], size = 150, zoom = Math.max(3 * scale, 1.5), [px, py] = at(p), lx = px < W / 2 ? W - size - 12 : 12, ly = 12;
        ctx.save(); ctx.beginPath(); ctx.rect(lx, ly, size, size); ctx.clip(); ctx.fillStyle = "#000"; ctx.fillRect(lx, ly, size, size);
        ctx.drawImage(photo, lx + size / 2 - p[0] * zoom, ly + size / 2 - p[1] * zoom, photo.width * zoom, photo.height * zoom);
        ctx.strokeStyle = "#00bfa5"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(lx + size / 2, ly); ctx.lineTo(lx + size / 2, ly + size); ctx.moveTo(lx, ly + size / 2); ctx.lineTo(lx + size, ly + size / 2); ctx.stroke(); ctx.strokeRect(lx, ly, size, size); ctx.restore();
      }
      return;
    }
    if (outline) {
      path(outline.map((p) => [(p[0] - view.box[0]) / view.step, (p[1] - view.box[1]) / view.step]), true);
      ctx.fillStyle = "rgba(0,200,83,.22)"; ctx.fill(); ctx.lineWidth = 2; ctx.strokeStyle = "#00c853"; ctx.stroke();
    }
    if (polygon.length) {
      path(polygon.concat(pointer ? [pointer] : []), false); ctx.strokeStyle = "#ffb300"; ctx.lineWidth = 2; ctx.stroke();
      ctx.beginPath(); ctx.arc(...at(polygon[0]), 7, 0, 7); ctx.stroke();
    }
    if (pointer && (tool === "add" || tool === "erase")) { ctx.beginPath(); ctx.arc(...at(pointer), brush / 2 / view.step * scale, 0, 7); ctx.strokeStyle = tool === "add" ? "#00c853" : "#ff5252"; ctx.lineWidth = 1.5; ctx.stroke(); }
  }
  const locate = (e) => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left - ox) / scale, (e.clientY - r.top - oy) / scale]; };
  function paint(a, b) {
    const r = Math.max(0.7, brush / 2 / view.step), value = tool === "add" ? 1 : 2, n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / (r / 2)));
    for (let i = 0; i <= n; i++) {
      const x = a[0] + (b[0] - a[0]) * i / n, y = a[1] + (b[1] - a[1]) * i / n;
      for (let R = Math.max(0, Math.floor(y - r)); R <= Math.min(view.h - 1, y + r); R++) for (let C = Math.max(0, Math.floor(x - r)); C <= Math.min(view.w - 1, x + r); C++)
        if ((C + 0.5 - x) ** 2 + (R + 0.5 - y) ** 2 <= r * r) edits[R * view.w + C] = value;
    }
  }
  canvas.addEventListener("pointerdown", (e) => {
    if (!photo) return;
    const p = locate(e); canvas.setPointerCapture(e.pointerId);
    if (step === 1) {
      let near = 32 / scale; drag = -1;
      handles.forEach((h, i) => { const d = Math.hypot(h[0] - p[0], h[1] - p[1]); if (d < near) { near = d; drag = i; } });
    } else if (tool === "pick") {
      const c = Math.floor(p[0]), r = Math.floor(p[1]);
      if (c >= 0 && r >= 0 && c < view.w && r < view.h) { seed = r * view.w + c; trace(); }
    } else if (tool === "draw") {
      if (polygon.length > 2 && Math.hypot(p[0] - polygon[0][0], p[1] - polygon[0][1]) * scale < 12) closePolygon(); else polygon.push(p);
    } else { drag = 0; pointer = p; paint(p, p); }
    draw();
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!photo) return;
    const p = locate(e);
    if (step === 1) { if (drag >= 0) handles[drag] = [Math.min(photo.width, Math.max(0, p[0])), Math.min(photo.height, Math.max(0, p[1]))]; }
    else { if (drag === 0) paint(pointer, p); pointer = p; }
    draw();
  });
  const release = () => { const painted = step === 2 && drag === 0; drag = -1; if (painted) trace(); else draw(); };
  canvas.addEventListener("pointerup", release); canvas.addEventListener("pointercancel", release);
  q('[data-fit="cancel"]').addEventListener("click", close);
  q('[data-fit="back"]').addEventListener("click", () => { q('[data-fit="next"]').disabled = false; showStep(1); });
  q('[data-fit="next"]').addEventListener("click", () => {
    if (!photo) return;
    if (step === 1) { const problem = prepare(); if (problem) say(problem, true); else showStep(2); return; }
    if (!outline) return;
    const points = fitTracer.finish(outline); close();
    done({ name: file.name.replace(/\.[^.]*$/, "").slice(0, 60), points });
  });
}

// Tool list. `tools` is the value of the field; every change calls onChange(new list).
function fitOutlineControl(host, tools, onChange, api) {
  const T = api.T, manual = api.params().arrange === "manual";
  tools = Array.isArray(tools) ? tools : [];
  host.textContent = ""; host.style.minWidth = "0";
  const change = (next) => { onChange(next); fitOutlineControl(host, next, onChange, api); };
  const update = (index, patch) => change(tools.map((t, i) => (i === index ? { ...t, ...patch } : t)));
  const mine = tools.filter((t) => !t.sample);  // the sample goes once a real tool is added
  const list = document.createElement("div"); list.className = "fit-list";
  tools.forEach((tool, index) => {
    const box = document.createElement("div"); box.className = "fit-tool";
    const points = Array.isArray(tool.points) ? tool.points : [], [w, h] = points.length ? fitSize(points) : [0, 0];
    const head = document.createElement("header");
    if (points.length) {
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"), path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      const xs = points.map((p) => p[0]), ys = points.map((p) => -p[1]);
      svg.setAttribute("viewBox", [Math.min(...xs) - w * 0.04, Math.min(...ys) - h * 0.04, w * 1.08, h * 1.08].join(" ")); svg.setAttribute("aria-hidden", "true");
      path.setAttribute("d", "M" + points.map((p) => p[0] + " " + -p[1]).join("L") + "Z"); svg.append(path); head.append(svg);
    }
    const name = document.createElement("input"); name.type = "text"; name.maxLength = 60; name.value = tool.sample ? T(tool.name) : tool.name || ""; name.placeholder = T("Tool") + " " + (index + 1); name.setAttribute("aria-label", T("Name"));
    name.addEventListener("change", () => update(index, { name: name.value }));
    const remove = document.createElement("button"); remove.type = "button"; remove.className = "btn btn-soft"; remove.textContent = "×"; remove.title = T("Remove"); remove.setAttribute("aria-label", T("Remove"));
    remove.addEventListener("click", () => change(tools.filter((_, i) => i !== index)));
    head.append(name, remove);
    const size = document.createElement("div"); size.className = "fit-size"; if (points.length) size.textContent = fitTightSize(points).map((v) => v.toFixed(1)).join(" × ") + " mm";
    const grid = document.createElement("div"); grid.className = "fit-grid";
    const rows = [["depth", T("Pocket depth (0 = same for all)"), 0, 120, 0.5], ["notch", T("Move finger notch (%)"), -45, 45, 5], ["rotation", T("Turn (°)"), -360, 360, 5]];
    if (manual) rows.push(["x", "X (mm)", -300, 300, 1], ["y", "Y (mm)", -300, 300, 1]);
    for (const [key, label, min, max, stepBy] of rows) {
      const input = document.createElement("input"); input.type = "number"; input.min = min; input.max = max; input.step = stepBy; input.value = tool[key] || 0;
      const id = "fit-" + key + "-" + index; input.id = id; const l = document.createElement("label"); l.htmlFor = id; l.textContent = label;
      input.addEventListener("change", () => { const v = parseFloat(input.value); update(index, { [key]: Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : 0 }); });
      grid.append(l, input);
    }
    const mirror = document.createElement("input"); mirror.type = "checkbox"; mirror.checked = !!tool.mirror; mirror.id = "fit-mirror-" + index;
    const ml = document.createElement("label"); ml.htmlFor = mirror.id; ml.textContent = T("Mirror"); mirror.addEventListener("change", () => update(index, { mirror: mirror.checked })); grid.append(ml, mirror);
    box.append(head, size, grid); list.append(box);
  });
  const buttons = document.createElement("div"); buttons.className = "fit-buttons";
  const input = document.createElement("input"); input.type = "file"; input.accept = "image/*"; input.hidden = true; input.dataset.fitPhoto = "1";
  input.addEventListener("change", () => { const file = input.files[0]; input.value = ""; if (file) fitPhotoDialog(file, T, (tool) => change(mine.concat({ depth: 0, x: 0, y: 0, rotation: 0, mirror: false, notch: 0, ...tool }))); });
  const add = document.createElement("button"); add.type = "button"; add.className = "btn btn-accent"; add.textContent = T("Add tool from photo"); add.disabled = tools.length >= 12;
  add.addEventListener("click", () => input.click());
  const drawing = document.createElement("input"); drawing.type = "file"; drawing.accept = ".svg,.svgz,.dxf,image/svg+xml"; drawing.hidden = true; drawing.dataset.fitDrawing = "1";
  drawing.addEventListener("change", () => {
    const file = drawing.files[0]; drawing.value = ""; if (!file) return;
    if (file.size > 1500000) { api.status(T("This drawing is too large. Use a file under 1.5 MB."), true); return; }
    const reader = new FileReader();
    reader.onload = () => api.send({ type: "fp_action", part: "custom_fit", action_id: "read_drawings",
      params: { ...api.params(), tools: mine.concat({ name: file.name, file: String(reader.result).split(",")[1] || "" }) } });
    reader.readAsDataURL(file);
  });
  const vector = document.createElement("button"); vector.type = "button"; vector.className = "btn btn-soft"; vector.textContent = T("Add from SVG or DXF"); vector.disabled = add.disabled;
  vector.addEventListener("click", () => drawing.click());
  buttons.append(add, vector, input, drawing); host.append(list, buttons);
}
FP_CONTROLS.fit_outlines = fitOutlineControl;
"""
