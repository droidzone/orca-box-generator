"""Functional Parts designer page: markup, styles and script.

A full-window overlay like the threaded container designer.  Forms, pickers and
checks are generated from the part definitions Python sends (parts_core.py), so
this file does not change when parts are added.  It talks to Python only through
``fp_*`` messages.  Fixed texts are translated under ``ui:parts::<English>`` in the
language packs; part texts come from the *_i18n.py module beside the definitions.
"""

from __future__ import annotations

from .parts_library import FP_CONTROL_SCRIPTS

_FP_BUTTON = (
    '<button id="btn-parts" class="btn btn-soft" title="Functional parts">'
    '<span aria-hidden="true">&#9881;</span> <span data-fp-text="Functional parts">Functional parts</span>'
    "</button>"
)

_FP_HTML = r"""
<style>
#fp-root{position:fixed;inset:0;z-index:900;display:none;flex-direction:column;background:var(--bg-app);color:var(--text-main);font:12px/1.35 system-ui,-apple-system,"Segoe UI",sans-serif}
#fp-root.open{display:flex}
#fp-root .fp-head{display:flex;align-items:center;gap:10px;padding:8px 12px;border-bottom:1px solid var(--border-subtle);background:var(--bg-panel)}
#fp-root .fp-title{font-weight:700;font-size:14px}
#fp-root .fp-status{margin-inline-start:auto;color:var(--text-muted);max-width:60%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#fp-root .fp-status.err{color:var(--status-crit)}
#fp-root .fp-body{flex:1;display:grid;grid-template-columns:250px 1fr 310px;min-height:0}
#fp-root .fp-col{overflow:auto;padding:10px;background:var(--bg-panel)}
#fp-root .fp-card{background:var(--bg-card);border:1px solid var(--border-subtle);border-radius:8px;padding:8px 10px;margin-bottom:10px}
#fp-root .fp-card h3{margin:0 0 6px;font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--text-muted)}
#fp-root .fp-hint{margin:2px 0 6px;font-size:11px;color:var(--text-muted)}
#fp-root .fp-search{width:100%;margin-bottom:8px}
#fp-root input:not([type=range]):not([type=checkbox]),#fp-root select{box-sizing:border-box;background:var(--bg-input);color:var(--text-main);border:1px solid var(--border-strong);border-radius:5px;padding:3px 5px;font:inherit;min-width:0}
#fp-root .fp-part{display:flex;align-items:center;gap:8px;width:100%;text-align:start;padding:5px 7px;margin:2px 0;border:1px solid transparent;border-radius:7px;background:transparent;color:inherit;font:inherit;cursor:pointer}
#fp-root .fp-part:hover{background:var(--bg-card-hover)}
#fp-root .fp-part.on{background:var(--orca-accent-soft);border-color:var(--orca-accent-border)}
#fp-root .fp-part svg{width:30px;height:30px;flex:none;stroke:var(--orca-accent)}
#fp-root .fp-row{display:grid;grid-template-columns:1fr 74px;align-items:center;gap:2px 8px;margin:6px 0}
#fp-root .fp-row>input[type=range]{grid-column:1/3;width:100%;margin:0}
#fp-root .fp-row.wide{grid-template-columns:1fr}
#fp-root .fp-row.half{grid-template-columns:1fr 130px}
#fp-root input[type=range],#fp-root input[type=checkbox]{accent-color:var(--orca-accent)}
#fp-root input[type=checkbox]{justify-self:end}
#fp-root .fp-unit{color:var(--text-dim)}
#fp-root .fp-btns{display:flex;flex-wrap:wrap;gap:6px}
#fp-root .fp-btns .btn{flex:1 1 auto}
#fp-root .fp-view{position:relative;min-width:0;min-height:0;background:linear-gradient(var(--bg-viewport-top),var(--bg-viewport-bot))}
#fp-root canvas#fp-gl{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none}
#fp-root .fp-toolbar{position:absolute;left:10px;right:10px;top:10px;display:flex;flex-wrap:wrap;gap:6px;pointer-events:none}
#fp-root .fp-toolbar>*{pointer-events:auto}
#fp-root .fp-toolbar .btn.on{background:var(--orca-accent-soft);border-color:var(--orca-accent-border);color:var(--orca-accent)}
#fp-root .fp-motion{position:absolute;left:10px;right:10px;bottom:10px;display:flex;align-items:center;gap:8px;background:var(--bg-hud);border:1px solid var(--border-subtle);border-radius:8px;padding:6px 10px}
#fp-root .fp-motion input{flex:1}
#fp-root dl{display:grid;grid-template-columns:1fr auto;gap:2px 8px;margin:0}
#fp-root dl dt{color:var(--text-muted)}
#fp-root dl dd{margin:0;text-align:end;font-variant-numeric:tabular-nums}
#fp-root ul{margin:0;padding-inline-start:16px}
#fp-root li.err{color:var(--status-crit)}
#fp-root li.warn{color:var(--status-warn)}
#fp-root .fp-saved{display:flex;gap:4px;margin:3px 0}
#fp-root .fp-saved .btn:first-child{flex:1;text-align:start;overflow-wrap:anywhere}
#fp-root [hidden]{display:none!important}
@media (max-width:900px){#fp-root .fp-body{grid-template-columns:1fr;grid-auto-rows:auto minmax(320px,60vh) auto;overflow:auto}}
</style>
<div id="fp-root" role="dialog" aria-modal="true" aria-labelledby="fp-title">
  <div class="fp-head">
    <button class="btn btn-soft" id="fp-back" data-fp-text="Back to boxes">Back to boxes</button>
    <span class="fp-title" id="fp-title" data-fp-text="Functional parts">Functional parts</span>
    <span class="fp-status" id="fp-status" role="status"></span>
  </div>
  <div class="fp-body">
    <div class="fp-col">
      <input type="search" class="fp-search" id="fp-search" />
      <div id="fp-parts"></div>
    </div>
    <div class="fp-view">
      <canvas id="fp-gl"></canvas>
      <div class="fp-toolbar">
        <button class="btn btn-soft" data-fp-view="assembled" data-fp-text="Assembled">Assembled</button>
        <button class="btn btn-soft" data-fp-view="print" data-fp-text="Print layout">Print layout</button>
        <button class="btn btn-soft" id="fp-reset-view" data-fp-text="Reset view">Reset view</button>
      </div>
      <div class="fp-motion" id="fp-motion" hidden>
        <span data-fp-text="Closed">Closed</span>
        <input type="range" id="fp-move" min="0" max="1000" value="0" />
        <span data-fp-text="Open">Open</span>
      </div>
    </div>
    <div class="fp-col">
      <div class="fp-card"><h3 id="fp-part-name"></h3><p class="fp-hint" id="fp-part-hint"></p>
        <div class="fp-btns" id="fp-presets"></div><div class="fp-btns" id="fp-actions"></div></div>
      <div id="fp-fields"></div>
      <div class="fp-card"><h3 data-fp-text="Checks">Checks</h3><ul id="fp-msgs"></ul></div>
      <div class="fp-card" id="fp-facts-card"><h3 data-fp-text="Result">Result</h3><dl id="fp-facts"></dl></div>
      <div class="fp-card"><h3 data-fp-text="Print and export">Print and export</h3>
        <label class="fp-row half" id="fp-slicer-row"><span data-fp-text="Set strong print settings">Set strong print settings</span><input type="checkbox" id="fp-slicer" checked /></label>
        <div class="fp-btns">
          <button class="btn btn-soft" data-fp-export="stl" data-fp-text="Export STL">Export STL</button>
          <button class="btn btn-soft" data-fp-export="3mf" data-fp-text="Export 3MF">Export 3MF</button>
          <button class="btn btn-accent" id="fp-plater" data-fp-text="Send to OrcaSlicer">Send to OrcaSlicer</button>
        </div>
      </div>
      <div class="fp-card"><h3 data-fp-text="Saved designs">Saved designs</h3><div id="fp-saved"></div>
        <div class="fp-btns"><input id="fp-save-name" maxlength="64" style="flex:1" /><button class="btn btn-soft" id="fp-save" data-fp-text="Save design">Save design</button></div>
      </div>
    </div>
  </div>
</div>
"""

_FP_SCRIPT = r"""
// ---- Functional Parts designer (parts_ui.py) ----
// Controls for "custom" fields: FP_CONTROLS[field.control](host, value, onChange, api)
const FP_CONTROLS = {};
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const root = $("fp-root");
  if (!root) return;
  const lang = () => document.documentElement.lang || "en";
  let i18n = {}, parts = [], designs = [], part = null, params = {};
  let initialized = false, wanted = null, latest = 0, debounce = 0, last = null;
  let meshes = [], view = "assembled", move = 0;
  const kept = {};  // params of each part while the page is open
  const T = (text) => i18n[lang()]?.[text] ||
    (typeof localeText === "function" ? localeText(text, text, null, "ui:parts") : text);
  const M = (m) => {
    if (m && typeof m === "object")
      return T(m.text).replace(/\{(\w+)\}/g, (all, k) => (k in (m.values || {}) ? T(m.values[k]) : all));
    const text = String(m ?? "");
    const own = T(text);
    return own !== text || typeof localeMessage !== "function" ? own : localeMessage(text);
  };
  const clone = (x) => JSON.parse(JSON.stringify(x));
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function send(m) {
    if (window.orca && typeof window.orca.postMessage === "function") { window.orca.postMessage(m); return true; }
    if (window.chrome?.webview) { window.chrome.webview.postMessage(m); return true; }
    if (window.wx?.postMessage) { window.wx.postMessage(JSON.stringify(m)); return true; }
    return false;
  }
  function status(text, error = false) {
    $("fp-status").textContent = text;
    $("fp-status").title = text;
    $("fp-status").classList.toggle("err", !!error);
  }
  function translateStatic() {
    document.querySelectorAll("[data-fp-text]").forEach((e) => { e.textContent = T(e.dataset.fpText); });
    $("fp-search").placeholder = T("Search parts");
    $("fp-save-name").placeholder = T("Design name");
    $("fp-move").setAttribute("aria-label", T("Movement"));
  }

  // ---------------------------------------------------------------- part picker
  function icon(p) {
    const svg = el("span");
    svg.innerHTML = '<svg viewBox="0 0 48 48" fill="none" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">' +
      (p.icon || '<rect x="12" y="12" width="24" height="24" rx="4"/>') + "</svg>";
    return svg.firstChild;
  }
  function renderPicker() {
    const host = $("fp-parts"), query = $("fp-search").value.trim().toLowerCase();
    host.replaceChildren();
    const families = [...new Set(parts.map((p) => p.family))];
    for (const family of families) {
      const list = parts.filter((p) => p.family === family &&
        (!query || (T(p.name) + " " + p.name + " " + T(family) + " " + T(p.hint || "")).toLowerCase().includes(query)));
      if (!list.length) continue;
      const card = el("div", "fp-card");
      card.append(el("h3", "", T(family)));
      for (const p of list) {
        const b = el("button", "fp-part" + (p === part ? " on" : ""));
        b.dataset.fpPart = p.id;
        b.append(icon(p), el("span", "", T(p.name)));
        b.addEventListener("click", () => select(p.id));
        card.append(b);
      }
      host.append(card);
    }
  }
  function select(id, values = null) {
    const p = parts.find((x) => x.id === id);
    if (!p) return;
    part = p;
    params = clone(values || kept[id] || p.defaults);
    last = null; move = 0; $("fp-move").value = "0";
    renderPicker(); renderFields(); renderInfo(null);
    loadMeshes([]);
    requestPreview();
  }

  // ---------------------------------------------------------------- form
  // show_if: {key: value or [values]}; every entry must match.
  const visible = (f) => Object.entries(f.show_if || {}).every(([k, v]) => (Array.isArray(v) ? v.includes(params[k]) : params[k] === v));
  function set(field, value, rerender) {
    params[field.key] = value;
    // fills: {option: {other_key: value}} sets other fields when this one changes.
    const fill = field.fills?.[String(value)];
    if (fill) Object.assign(params, clone(fill));
    if (rerender || fill || part.fields.some((f) => f.show_if && field.key in f.show_if)) renderFields();
    clearTimeout(debounce);
    debounce = setTimeout(requestPreview, 220);
  }
  function numberRow(f) {
    const row = el("label", "fp-row");
    const name = el("span", "", T(f.label));
    if (f.unit) name.append(el("span", "fp-unit", " (" + f.unit + ")"));
    const input = el("input");
    const step = f.step ?? (f.type === "integer" ? 1 : 0.5);
    Object.assign(input, { type: "number", step: "any", value: params[f.key] });
    input.dataset.fpKey = f.key;
    if (f.min !== undefined) input.min = f.min;
    if (f.max !== undefined) input.max = f.max;
    const commit = (raw, source) => {
      let v = Number(raw);
      if (raw === "" || !Number.isFinite(v)) { input.value = params[f.key]; return; }
      v = Math.min(f.max ?? v, Math.max(f.min ?? v, v));
      if (f.type === "integer") v = Math.round(v);
      input.value = v; if (range) range.value = v;
      if (v !== params[f.key]) set(f, v, source === "final");
    };
    let range = null;
    row.append(name, input);
    if (f.min !== undefined && f.max !== undefined) {
      range = el("input");
      Object.assign(range, { type: "range", min: f.min, max: f.max, step, value: params[f.key] });
      range.setAttribute("aria-label", T(f.label));
      range.addEventListener("input", () => commit(range.value, "drag"));
      row.append(range);
    }
    input.addEventListener("change", () => commit(input.value, "final"));
    return row;
  }
  function fieldRow(f) {
    const type = f.type || "number";
    if (type === "number" || type === "integer") return numberRow(f);
    if (type === "custom") {
      const row = el("div", "fp-row wide");
      if (f.label) row.append(el("span", "", T(f.label)));
      const host = el("div");
      row.append(host);
      const control = FP_CONTROLS[f.control];
      if (control) control(host, clone(params[f.key]), (v) => set(f, v, false), api);
      return row;
    }
    const row = el("label", "fp-row " + (f.wide ? "wide" : "half"));
    row.append(el("span", "", T(f.label)));
    let input;
    if (type === "select") {
      input = el("select");
      for (const [value, text] of f.options) {
        const o = el("option", "", f.literal_options ? text : T(text));
        o.value = value;
        input.append(o);
      }
      input.value = params[f.key];
      input.addEventListener("change", () => {
        const option = f.options.find((o) => String(o[0]) === input.value);
        set(f, option ? option[0] : input.value, true);
      });
    } else if (type === "toggle") {
      input = el("input");
      input.type = "checkbox"; input.checked = !!params[f.key];
      input.addEventListener("change", () => set(f, input.checked, true));
    } else {
      input = el("input");
      input.type = "text"; input.maxLength = f.max_length || 200; input.value = params[f.key];
      input.addEventListener("change", () => set(f, input.value, false));
    }
    input.dataset.fpKey = f.key;
    row.append(input);
    return row;
  }
  function renderFields() {
    const host = $("fp-fields"), focused = document.activeElement?.dataset?.fpKey;
    host.replaceChildren();
    $("fp-part-name").textContent = T(part.name);
    $("fp-part-hint").textContent = T(part.hint || "");
    const groups = [];
    for (const f of part.fields) {
      if (!visible(f)) continue;
      const title = f.group || "Size";
      let g = groups.find((x) => x.title === title);
      if (!g) groups.push((g = { title, card: el("div", "fp-card") })), g.card.append(el("h3", "", T(title)));
      g.card.append(fieldRow(f));
      if (f.hint) g.card.append(el("p", "fp-hint", T(f.hint)));
    }
    groups.forEach((g) => host.append(g.card));
    if (focused) host.querySelector('[data-fp-key="' + focused + '"]')?.focus();
    const presets = $("fp-presets"), actions = $("fp-actions");
    presets.replaceChildren(); actions.replaceChildren();
    for (const x of part.presets || []) {
      const b = el("button", "btn btn-soft", x.literal ? x.name : T(x.name));
      b.addEventListener("click", () => { params = { ...clone(part.defaults), ...clone(x.params) }; renderFields(); refit = true; requestPreview(); });
      presets.append(b);
    }
    for (const a of (part.actions || []).filter((x) => x.label)) {
      const b = el("button", "btn btn-soft", T(a.label));
      b.addEventListener("click", () => send({ type: "fp_action", part: part.id, action_id: a.id, params }));
      actions.append(b);
    }
  }
  function renderSaved() {
    const host = $("fp-saved");
    host.replaceChildren();
    for (const d of designs) {
      const row = el("div", "fp-saved"), open = el("button", "btn btn-soft", d.name), del = el("button", "btn btn-soft", "×");
      open.addEventListener("click", () => select(d.part, d.params));
      del.title = T("Delete"); del.setAttribute("aria-label", T("Delete"));
      del.addEventListener("click", () => send({ type: "fp_delete_design", design_id: d.id }));
      row.append(open, del);
      host.append(row);
    }
  }
  function requestPreview() {
    if (!part) return;
    clearTimeout(debounce);
    kept[part.id] = params;
    status(T("Generating…"));
    if (!send({ type: "fp_preview", part: part.id, params, request_id: ++latest })) status(T("Preview needs OrcaSlicer."), true);
  }
  function renderInfo(m) {
    const msgs = $("fp-msgs"), facts = $("fp-facts");
    msgs.replaceChildren(); facts.replaceChildren();
    if (!m) { $("fp-facts-card").hidden = true; return; }
    for (const x of m.errors || []) msgs.append(el("li", "err", M(x)));
    for (const x of m.warnings || []) msgs.append(el("li", "warn", M(x)));
    if (!msgs.children.length) msgs.append(el("li", "", T("All checks passed.")));
    const rows = [...(m.facts || [])];
    if (m.ok && m.volume_cm3) rows.push(["Material (solid)", m.volume_cm3.toFixed(1) + " cm³"]);
    for (const [k, v] of rows) facts.append(el("dt", "", M(k)), el("dd", "", M(v)));
    $("fp-facts-card").hidden = !rows.length;
  }

  // ---------------------------------------------------------------- renderer
  const canvas = $("fp-gl");
  let gl = null, program = null, U = {};
  let refit = false; // a preset can change the size a lot: frame it again
  const cam = { yaw: -0.9, pitch: 0.45, dist: 200, target: [0, 0, 20] };
  const COLORS = [[0.0, 0.66, 0.59], [0.95, 0.6, 0.25], [0.35, 0.6, 0.95], [0.75, 0.5, 0.9], [0.55, 0.8, 0.45]];
  function initGL() {
    if (gl) return true;
    gl = canvas.getContext("webgl2", { antialias: true, alpha: false });
    if (!gl) { status(T("WebGL 2 is not available."), true); return false; }
    const vs = `#version 300 es
      in vec3 aPos; uniform mat4 uVp; uniform mat4 uModel; out vec3 vWorld;
      void main(){ vec4 w = uModel * vec4(aPos,1.0); vWorld = w.xyz; gl_Position = uVp * w; }`;
    const fs = `#version 300 es
      precision highp float; in vec3 vWorld; uniform vec4 uColor; uniform vec3 uEye; out vec4 o;
      void main(){
        vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld))), v = normalize(uEye - vWorld);
        if (dot(n, v) < 0.0) n = -n;
        vec3 l1 = normalize(vec3(0.4, -0.6, 0.8)), l2 = normalize(vec3(-0.7, 0.4, 0.3));
        float d = 0.28 + 0.6 * max(dot(n, l1), 0.0) + 0.25 * max(dot(n, l2), 0.0);
        o = vec4(uColor.rgb * d + vec3(pow(max(dot(reflect(-l1, n), v), 0.0), 40.0) * 0.3), uColor.a);
      }`;
    program = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src); gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(sh));
      gl.attachShader(program, sh);
    }
    gl.linkProgram(program);
    for (const n of ["uVp", "uModel", "uColor", "uEye"]) U[n] = gl.getUniformLocation(program, n);
    gl.enable(gl.DEPTH_TEST);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    return true;
  }
  function decode(b64, Type) {
    const bin = atob(b64), bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Type(bytes.buffer);
  }
  function loadMeshes(list) {
    if (list.length && !initGL()) return;
    for (const m of meshes) { gl.deleteBuffer(m.vbo); gl.deleteBuffer(m.ibo); gl.deleteVertexArray(m.vao); }
    let color = -1;
    meshes = list.map((m) => {
      const vao = gl.createVertexArray(), vbo = gl.createBuffer(), ibo = gl.createBuffer();
      const t = decode(m.triangles, Uint32Array), loc = gl.getAttribLocation(program, "aPos");
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, vbo); gl.bufferData(gl.ARRAY_BUFFER, decode(m.vertices, Float32Array), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, t, gl.STATIC_DRAW);
      gl.bindVertexArray(null);
      if (!m.reference && !m.inlay) color++;
      let rgb = m.inlay ? [0.95, 0.9, 0.8] : m.reference ? [0.6, 0.65, 0.7] : COLORS[Math.max(0, color) % COLORS.length];
      if (/^#[0-9a-f]{6}$/i.test(m.color || "")) rgb = [1, 3, 5].map((i) => parseInt(m.color.slice(i, i + 2), 16) / 255);
      return { ...m, vertices: null, triangles: null, vao, vbo, ibo, n: t.length, rgb };
    });
    layoutPrint();
  }
  // Print layout preview: copies in rows. The slicer export does its own packing.
  function layoutPrint() {
    const cells = [];
    for (const m of meshes) {
      m.printPoses = [];
      if (m.reference) continue;
      if (m.inlay) { m.printPoses = cells.filter((c) => c.owner === m.owner).map((c) => c.pose); continue; }
      const [lo, hi] = [m.bounds.min, m.bounds.max];
      for (let i = 0; i < Math.min(m.count, 60); i++) {
        const pose = new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
        cells.push({ pose, w: hi[0] - lo[0], d: hi[1] - lo[1], lo, owner: m });
        m.printPoses.push(pose);
      }
      m.owner = m;
      const next = meshes[meshes.indexOf(m) + 1];
      for (let k = meshes.indexOf(m) + 1; next && k < meshes.length && meshes[k].inlay; k++) meshes[k].owner = m;
    }
    const total = cells.reduce((s, c) => s + (c.w + 6) * (c.d + 6), 0);
    const width = Math.max(Math.sqrt(total) * 1.2, ...cells.map((c) => c.w));
    let x = 0, y = 0, row = 0;
    for (const c of cells) {
      if (x > 0 && x + c.w > width) { x = 0; y += row + 6; row = 0; }
      c.pose[12] = x - c.lo[0]; c.pose[13] = y - c.lo[1];
      x += c.w + 6; row = Math.max(row, c.d);
    }
  }
  const mul = (a, b) => {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++)
      o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
    return o;
  };
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => { const l = Math.hypot(...a) || 1; return a.map((v) => v / l); };
  function motionMatrix(mo) {
    if (mo.type === "steps") {  // rows of 4x4 matrices, column major for WebGL
      const q = mo.steps[Math.round(move * (mo.steps.length - 1))];
      return new Float32Array([0, 1, 2, 3].flatMap((c) => q.map((row) => row[c])));
    }
    const amount = mo.range[0] + (mo.range[1] - mo.range[0]) * move, [x, y, z] = norm(mo.axis);
    if (mo.type === "slide") return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x * amount, y * amount, z * amount, 1]);
    const a = (amount * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a), k = 1 - c, p = mo.origin || [0, 0, 0];
    const r = [[c + x * x * k, x * y * k - z * s, x * z * k + y * s], [y * x * k + z * s, c + y * y * k, y * z * k - x * s], [z * x * k - y * s, z * y * k + x * s, c + z * z * k]];
    const t = r.map((q, i) => p[i] - dot(q, p));
    return new Float32Array([r[0][0], r[1][0], r[2][0], 0, r[0][1], r[1][1], r[2][1], 0, r[0][2], r[1][2], r[2][2], 0, ...t, 1]);
  }
  function posesOf(m) {
    if (view === "print") return m.printPoses;
    return m.motion ? m.poses.map((q) => mul(motionMatrix(m.motion), q)) : m.poses;
  }
  function sceneBounds() {
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (const m of meshes) for (const q of posesOf(m)) for (let i = 0; i < 8; i++) {
      const p = [0, 1, 2].map((k) => (i >> k & 1 ? m.bounds.max : m.bounds.min)[k]);
      for (let r = 0; r < 3; r++) {
        const v = q[r] * p[0] + q[4 + r] * p[1] + q[8 + r] * p[2] + q[12 + r];
        lo[r] = Math.min(lo[r], v); hi[r] = Math.max(hi[r], v);
      }
    }
    return meshes.length && lo[0] < Infinity ? [lo, hi] : null;
  }
  function resetView() {
    const b = sceneBounds();
    if (!b) return;
    cam.target = b[0].map((v, i) => (v + b[1][i]) / 2);
    cam.dist = Math.max(20, Math.hypot(...sub(b[1], b[0])) * 1.65);
    cam.yaw = -0.9; cam.pitch = 0.45;
  }
  function draw() {
    if (!root.classList.contains("open")) return;
    requestAnimationFrame(draw);
    if (!gl) return;
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(1, (canvas.clientWidth * dpr) | 0), h = Math.max(1, (canvas.clientHeight * dpr) | 0);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    gl.viewport(0, 0, w, h);
    const light = document.documentElement.dataset.theme === "light";
    gl.clearColor(...(light ? [0.93, 0.94, 0.96] : [0.09, 0.1, 0.12]), 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const cp = Math.cos(cam.pitch);
    const eye = [cam.target[0] + cam.dist * cp * Math.cos(cam.yaw), cam.target[1] + cam.dist * cp * Math.sin(cam.yaw), cam.target[2] + cam.dist * Math.sin(cam.pitch)];
    const z = norm(sub(eye, cam.target)), x = norm(cross([0, 0, 1], z)), y = cross(z, x);
    const near = Math.max(0.05, cam.dist / 200), far = cam.dist * 20 + 1000, f = 1 / Math.tan(0.375), nf = 1 / (near - far);
    const proj = new Float32Array([f * h / w, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
    const look = new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1]);
    gl.useProgram(program);
    gl.uniformMatrix4fv(U.uVp, false, mul(proj, look));
    gl.uniform3fv(U.uEye, eye);
    for (const ghost of [false, true]) {  // reference bodies last, see-through
      if (ghost) gl.enable(gl.BLEND); else gl.disable(gl.BLEND);
      gl.depthMask(!ghost);
      for (const m of meshes) {
        if (!!m.reference !== ghost) continue;
        gl.uniform4f(U.uColor, ...m.rgb, ghost ? 0.25 : 1);
        gl.bindVertexArray(m.vao);
        for (const pose of posesOf(m)) {
          gl.uniformMatrix4fv(U.uModel, false, pose);
          gl.drawElements(gl.TRIANGLES, m.n, gl.UNSIGNED_INT, 0);
        }
      }
    }
    gl.depthMask(true);
    gl.bindVertexArray(null);
  }
  let drag = null;
  canvas.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, pan: e.button !== 0 || e.shiftKey }; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener("pointerup", () => { drag = null; });
  canvas.addEventListener("pointercancel", () => { drag = null; });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag.x = e.clientX; drag.y = e.clientY;
    if (drag.pan) {
      const k = cam.dist / 600;
      cam.target[0] += dx * Math.sin(cam.yaw) * k; cam.target[1] -= dx * Math.cos(cam.yaw) * k; cam.target[2] += dy * k;
    } else {
      cam.yaw -= dx * 0.008; cam.pitch = Math.max(-1.5, Math.min(1.5, cam.pitch + dy * 0.008));
    }
  });
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); cam.dist = Math.max(3, Math.min(5000, cam.dist * Math.exp(e.deltaY * 0.0012))); }, { passive: false });
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());

  // ---------------------------------------------------------------- wiring
  function syncView() {
    root.querySelectorAll("[data-fp-view]").forEach((b) => b.classList.toggle("on", b.dataset.fpView === view));
    $("fp-motion").hidden = view === "print" || !meshes.some((m) => m.motion);
  }
  function open(id = null) {
    wanted = typeof id === "string" ? id : null;
    const was = root.classList.contains("open");
    root.classList.add("open");
    translateStatic();
    if (!initialized) { initialized = true; status(T("Generating…")); if (!send({ type: "fp_init" })) status(T("Preview needs OrcaSlicer."), true); }
    else if (wanted && parts.length) select(wanted);
    if (!was) requestAnimationFrame(draw);
  }
  $("btn-parts").addEventListener("click", () => open());
  $("fp-back").addEventListener("click", () => root.classList.remove("open"));
  $("fp-search").addEventListener("input", renderPicker);
  $("fp-reset-view").addEventListener("click", resetView);
  $("fp-move").addEventListener("input", () => { move = Number($("fp-move").value) / 1000; });
  root.querySelectorAll("[data-fp-view]").forEach((b) => b.addEventListener("click", () => { view = b.dataset.fpView; syncView(); resetView(); }));
  root.querySelectorAll("[data-fp-export]").forEach((b) => b.addEventListener("click", () => {
    if (!part) return;
    status(T("Exporting…"));
    send({ type: "fp_export", part: part.id, params, format: b.dataset.fpExport });
  }));
  $("fp-plater").addEventListener("click", () => {
    if (!part) return;
    status(T("Sending to OrcaSlicer…"));
    send({ type: "fp_send_to_plater", part: part.id, params, auto_configure: $("fp-slicer").checked });
  });
  $("fp-save").addEventListener("click", () => {
    if (part) send({ type: "fp_save_design", part: part.id, params, name: $("fp-save-name").value.trim() || T(part.name) });
  });
  new MutationObserver(() => {
    translateStatic();
    if (part) { renderPicker(); renderFields(); renderInfo(last); }
  }).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  translateStatic();

  function receive(m) {
    if (m.type === "fp_init_state") {
      i18n = m.i18n || {}; parts = m.parts || []; designs = m.designs || [];
      translateStatic(); renderSaved();
      select(parts.some((p) => p.id === wanted) ? wanted : parts[0]?.id);
    } else if (m.type === "fp_designs_result") {
      designs = m.designs || []; renderSaved();
      status(T(m.deleted ? "Design deleted." : "Design saved."));
    } else if (m.type === "fp_action_values") {
      if (part?.id !== m.part) return;
      params = m.params; renderFields(); requestPreview();
    } else if (m.type === "fp_preview_result") {
      if (m.request_id !== latest || part?.id !== m.part) return;
      const first = !meshes.length;
      last = m;
      renderInfo(m);
      if (!m.ok) { loadMeshes([]); syncView(); status(M(m.errors[0]), true); return; }
      loadMeshes(m.meshes);
      if (first) {
        const start = meshes.find((x) => x.motion)?.motion.start || 0;
        move = start; $("fp-move").value = String(Math.round(start * 1000));
      }
      syncView();
      if (first || refit) resetView();
      refit = false;
      status(T("Ready"));
    } else if (m.type === "fp_action_result") {
      const text = String(m.message || "").split("\n").map(M).join(" ");
      status(text + (m.ok && m.paths?.length ? " " + m.paths.join(", ") : ""), !m.ok);
    }
  }
  const api = { T, M, send, status, el, params: () => clone(params) };
  window.FP_DESIGNER = { receive, open, select, api, state: () => ({ part: part?.id, params, view, last, designs }) };
})();
"""


def get_parts_button_html() -> str:
    return _FP_BUTTON


def get_parts_designer_html() -> str:
    return _FP_HTML


def get_parts_designer_script() -> str:
    return _FP_SCRIPT + "\n".join(FP_CONTROL_SCRIPTS)
