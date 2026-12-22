"""Page control for choosing artwork: built-in symbols or an imported file.

``shapeArtControl(host, value, onChange, T, options)`` draws itself into any
element. The value is ``{source: "symbol", id}``, ``{source: "file", name,
contours, width_mm, height_mm}`` or ``null``. SVG and DXF files go to Python as
they are; pictures are decoded by the browser and sent as grey values, so any
format it can show works. ``options.resolve`` also returns a symbol's outlines
as ``contours``, for callers that place artwork on a surface.
"""

from __future__ import annotations

_SHAPES_JS = r"""
  // --- symbols and imported shapes -------------------------------------------
  let shapeCatalog = null;
  const shapeText = (s) => localeText(s, s, lang, "ui:shapes");
  let shapeSerial = 0;
  const shapePending = new Map();
  const shapeCatalogWaiters = [];
  const shapePictures = new Map(); // file name -> decoded picture, for re-tracing
  function shapeEl(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }
  function shapeAsk(message, done) {
    const id = "shape-" + ++shapeSerial;
    shapePending.set(id, done);
    send({ ...message, request_id: id });
  }
  function shapeReceive(m) {
    if (m.type === "shape_symbols_result") {
      shapeCatalog = m.categories || [];
      for (const cb of shapeCatalogWaiters.splice(0)) cb();
      return true;
    }
    if (m.type === "shape_import_result" || m.type === "shape_outline_result") {
      const done = shapePending.get(m.request_id);
      shapePending.delete(m.request_id);
      if (done) done(m);
      return true;
    }
    return false;
  }
  function shapeWithCatalog(cb) {
    if (shapeCatalog) return cb();
    shapeCatalogWaiters.push(cb);
    if (shapeCatalogWaiters.length === 1) send({ type: "shape_symbols" });
  }
  function shapeSvg(d, box, evenOdd) {
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", box);
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", d);
    if (evenOdd) path.setAttribute("fill-rule", "evenodd");
    svg.append(path);
    return svg;
  }
  function shapeContoursSvg(contours) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity, d = "";
    for (const loop of contours) {
      loop.forEach((p, i) => {
        x0 = Math.min(x0, p[0]); x1 = Math.max(x1, p[0]);
        y0 = Math.min(y0, -p[1]); y1 = Math.max(y1, -p[1]);
        d += (i ? "L" : "M") + p[0] + " " + -p[1];
      });
      d += "z";
    }
    const pad = Math.max(x1 - x0, y1 - y0) * 0.04;
    return shapeSvg(d, [x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad].join(" "), true);
  }
  function shapeReadFile(file, asPicture) {
    return new Promise((resolve, reject) => {
      if (!asPicture) {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || "").split(",")[1] || "");
        reader.onerror = () => reject(new Error("read"));
        reader.readAsDataURL(file);
        return;
      }
      const url = URL.createObjectURL(file);
      const img = new Image();
      img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("picture")); };
      img.onload = () => {
        const scale = Math.min(1, 1000 / Math.max(img.naturalWidth, img.naturalHeight));
        const w = Math.max(1, Math.round(img.naturalWidth * scale)), h = Math.max(1, Math.round(img.naturalHeight * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w; canvas.height = h;
        const ctx = canvas.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(img, 0, 0, w, h);
        URL.revokeObjectURL(url);
        const px = ctx.getImageData(0, 0, w, h).data;
        let clear = 0;
        for (let i = 3; i < px.length; i += 4) if (px[i] < 128) clear++;
        // A cut-out picture (transparent background) is traced by its shape.
        const cutout = clear > w * h * 0.02;
        const gray = new Uint8Array(w * h);
        for (let i = 0, k = 0; k < gray.length; i += 4, k++)
          gray[k] = cutout ? 255 - px[i + 3] : Math.round(0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2]);
        let bin = "";
        for (let i = 0; i < gray.length; i += 32768) bin += String.fromCharCode.apply(null, gray.subarray(i, i + 32768));
        resolve({ gray: btoa(bin), width: w, height: h });
      };
      img.src = url;
    });
  }
  function shapeArtControl(host, value, onChange, T, options = {}) {
    const t = T || shapeText;
    const st = options.state || {}; // survives a redraw of the surrounding panel
    let busy = false, note = st.note || "", failed = false, timer = 0;
    host.classList.add("shape-art");
    function set(next) { value = next; draw(); onChange(next); }
    function finish(m, name, picture) {
      busy = false;
      failed = !m.ok;
      note = m.ok ? (m.warnings || []).map((w) => localeMessage(w, lang)).join(" ") : localeMessage(m.message || "", lang);
      st.note = m.ok ? note : "";
      if (!m.ok) return draw();
      const next = { source: "file", name: m.name || name, contours: m.contours, width_mm: m.width_mm, height_mm: m.height_mm };
      if (picture) next.picture = { ...picture, threshold: m.threshold };
      set(next);
    }
    function trace(picture, key, name) {
      busy = true;
      const px = shapePictures.get(key);
      shapeAsk({ type: "shape_import", name, ...px, threshold: picture.threshold, invert: picture.invert, smooth: picture.smooth },
        (m) => finish(m, name, { key, invert: picture.invert, smooth: picture.smooth }));
    }
    async function load(file) {
      if (!file) return;
      if (file.size > 8000000 && !file.type.startsWith("image/")) { failed = true; note = t("This file is too large."); return draw(); }
      const vector = /\.(svgz?|dxf)$/i.test(file.name) || file.type === "image/svg+xml";
      busy = true; failed = false; note = ""; draw();
      try {
        const data = await shapeReadFile(file, !vector);
        if (vector) return shapeAsk({ type: "shape_import", name: file.name, data }, (m) => finish(m, file.name, null));
        const key = file.name + "#" + ++shapeSerial;
        shapePictures.set(key, data);
        while (shapePictures.size > 6) shapePictures.delete(shapePictures.keys().next().value);
        trace({ threshold: null, invert: false, smooth: 1 }, key, file.name);
      } catch (e) {
        busy = false; failed = true;
        note = t("This file type is not supported. Use SVG, DXF, PNG or JPG.");
        draw();
      }
    }
    function pick(item) {
      note = st.note = ""; failed = false; st.open = false;
      if (!options.resolve) return set({ source: "symbol", id: item.id });
      shapeAsk({ type: "shape_outline", id: item.id }, (m) => { if (m.ok) set({ source: "symbol", id: item.id, name: item.label, contours: m.contours }); });
    }
    function drawGrid(grid) {
      grid.textContent = "";
      const q = (st.query || "").trim().toLowerCase();
      let shown = 0;
      for (const cat of shapeCatalog || []) {
        const items = cat.items.filter((i) => !q || (i.label + " " + i.id + " " + cat.category + " " + t(cat.category)).toLowerCase().includes(q));
        if (!items.length) continue;
        grid.append(shapeEl("div", "shape-cat", t(cat.category)));
        const row = shapeEl("div", "shape-row");
        for (const item of items) {
          const b = shapeEl("button", "shape-cell" + (value?.source === "symbol" && value.id === item.id ? " selected" : ""));
          b.type = "button"; b.title = item.label; b.setAttribute("aria-label", item.label);
          b.append(shapeSvg(item.path, "0 0 24 24"));
          b.onclick = () => pick(item);
          row.append(b); shown++;
        }
        grid.append(row);
      }
      if (!shown) grid.append(shapeEl("div", "shape-note", t("No symbol matches your search.")));
    }
    function draw() {
      host.textContent = "";
      const head = shapeEl("div", "shape-head");
      const view = shapeEl("div", "shape-view");
      let label = t("None");
      if (value?.source === "symbol") {
        label = value.id;
      } else if (value?.source === "file" && Array.isArray(value.contours)) {
        view.append(shapeContoursSvg(value.contours));
        label = value.name || t("Imported shape");
      }
      const name = shapeEl("span", "shape-name", busy ? t("Reading the file…") : label);
      head.append(view, name);
      if (value && options.allowNone !== false) {
        const none = shapeEl("button", "btn", "×");
        none.type = "button"; none.title = t("Remove"); none.setAttribute("aria-label", t("Remove"));
        none.onclick = () => { note = st.note = ""; set(null); };
        head.append(none);
      }
      const bar = shapeEl("div", "shape-bar");
      const sym = shapeEl("button", "btn" + (st.open ? " on" : ""), t("Symbols"));
      sym.type = "button"; sym.setAttribute("aria-expanded", String(!!st.open));
      sym.onclick = () => { st.open = !st.open; draw(); };
      const imp = shapeEl("button", "btn", t("Import a file…"));
      imp.type = "button"; imp.disabled = busy;
      const file = shapeEl("input");
      file.type = "file"; file.hidden = true; file.accept = ".svg,.svgz,.dxf,image/*";
      file.onchange = () => { load(file.files[0]); file.value = ""; };
      imp.onclick = () => file.click();
      bar.append(sym, imp, file);
      if (value || busy || !options.compact) host.append(head);
      host.append(bar);
      if (value?.source === "symbol") shapeWithCatalog(() => {
        const item = (shapeCatalog || []).flatMap((c) => c.items).find((i) => i.id === value?.id);
        if (!item || !host.contains(view)) return;
        view.replaceChildren(shapeSvg(item.path, "0 0 24 24"));
        if (!busy) name.textContent = item.label;
      });
      if (note) host.append(shapeEl("div", "shape-note" + (failed ? " err" : ""), note));
      const pic = value?.source === "file" ? value.picture : null;
      if (pic && shapePictures.has(pic.key)) {
        const box = shapeEl("div", "shape-picture");
        const again = (change) => { clearTimeout(timer); timer = setTimeout(() => trace({ ...pic, ...change }, pic.key, value.name), 200); };
        const th = shapeEl("input"); th.type = "range"; th.min = 1; th.max = 254; th.value = pic.threshold ?? 128;
        th.onchange = () => again({ threshold: Number(th.value) });
        const l1 = shapeEl("label", "", t("Threshold")); l1.append(th);
        const sm = shapeEl("input"); sm.type = "range"; sm.min = 0; sm.max = 4; sm.value = pic.smooth ?? 1;
        sm.onchange = () => again({ smooth: Number(sm.value) });
        const l2 = shapeEl("label", "", t("Smoothing")); l2.append(sm);
        const inv = shapeEl("input"); inv.type = "checkbox"; inv.checked = !!pic.invert;
        inv.onchange = () => again({ invert: inv.checked });
        const l3 = shapeEl("label", "check", ""); l3.append(inv, " " + t("Trace the light areas instead"));
        box.append(l1, l2, l3);
        host.append(box);
      }
      if (st.open) {
        const search = shapeEl("input", "shape-search");
        search.type = "search"; search.placeholder = t("Search symbols"); search.value = st.query || "";
        search.setAttribute("aria-label", t("Search symbols"));
        const grid = shapeEl("div", "shape-grid");
        search.oninput = () => { st.query = search.value; drawGrid(grid); };
        host.append(search, grid);
        shapeWithCatalog(() => drawGrid(grid));
      }
    }
    host.ondragover = (e) => { e.preventDefault(); host.classList.add("drop"); };
    host.ondragleave = () => host.classList.remove("drop");
    host.ondrop = (e) => { e.preventDefault(); host.classList.remove("drop"); load(e.dataTransfer?.files?.[0]); };
    draw();
  }
  // For the Functional parts screen, which is a separate script.
  window.BOX_SHAPES = { artControl: shapeArtControl, text: shapeText, pickFont: (pick) => openFontBrowser(pick) };
"""

SHAPE_CONTROL_SCRIPT = r"""
{
  const artStates = {};
  const partNow = () => window.FP_DESIGNER.state().part;
  FP_CONTROLS.shapeArt = (host, value, onChange) => {
    const part = partNow();
    // A slow import must not land in another part that was opened meanwhile.
    window.BOX_SHAPES.artControl(host, value, (v) => { if (partNow() === part) onChange(v); },
      window.BOX_SHAPES.text, { state: (artStates[part] ||= {}) });
  };
  FP_CONTROLS.shapeFont = (host, value, onChange, api) => {
    const b = api.el("button", "btn btn-soft", value);
    b.type = "button";
    b.style.width = "100%";
    b.addEventListener("click", () => window.BOX_SHAPES.pickFont({ family: value, text: api.params().text, done: (family) => {
      value = b.textContent = family;
      onChange(family);
    } }));
    host.append(b);
  };
}
"""

_SHAPES_CSS = r"""
.shape-art { display: flex; flex-direction: column; gap: 6px; border-radius: 8px; }
.shape-art.drop { outline: 2px dashed var(--orca-accent); outline-offset: 2px; }
.shape-head { display: flex; align-items: center; gap: 8px; }
.shape-view { width: 44px; height: 44px; flex: none; padding: 3px; box-sizing: border-box; background: var(--bg-input); border: 1px solid var(--border-subtle); border-radius: 6px; }
.shape-art svg { width: 100%; height: 100%; display: block; fill: currentColor; }
.shape-name { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; }
.shape-bar { display: flex; gap: 6px; }
.shape-bar .btn { flex: 1; }
.shape-bar .btn.on { background: var(--orca-accent-soft); border-color: var(--orca-accent-border); color: var(--orca-accent); }
.shape-search { width: 100%; box-sizing: border-box; background: var(--bg-input); color: var(--text-main); border: 1px solid var(--border-strong); border-radius: 5px; padding: 4px 6px; font: inherit; }
.shape-grid { max-height: 260px; overflow: auto; }
.shape-cat { margin: 6px 0 3px; font-size: 11px; color: var(--text-muted); }
.shape-row { display: grid; grid-template-columns: repeat(auto-fill, minmax(34px, 1fr)); gap: 4px; }
.shape-cell { aspect-ratio: 1; padding: 5px; background: var(--bg-input); color: var(--text-main); border: 1px solid var(--border-subtle); border-radius: 6px; cursor: pointer; }
.shape-cell:hover, .shape-cell:focus-visible { border-color: var(--orca-accent); }
.shape-cell.selected { background: var(--orca-accent-soft); border-color: var(--orca-accent); color: var(--orca-accent); }
.shape-note { font-size: 11px; line-height: 1.35; color: var(--text-muted); }
.shape-note.err { color: var(--status-crit); }
.shape-picture { display: flex; flex-direction: column; gap: 4px; font-size: 11px; }
.shape-picture label { display: grid; grid-template-columns: 80px 1fr; align-items: center; gap: 6px; }
.shape-picture label.check { display: block; }
"""


def get_shapes_script() -> str:
    return _SHAPES_JS


def get_shapes_css() -> str:
    return _SHAPES_CSS
