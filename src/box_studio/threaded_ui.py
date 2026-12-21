"""Threaded Container Designer page: markup, styles and script.

Injected into the studio document as a full-window overlay.  It talks to Python
only through ``tc_*`` messages and renders the real meshes sent back.  Texts are
English source strings translated through ``ui:threaded::<English>`` keys.
"""

from __future__ import annotations

_TC_BUTTON = (
    '<button id="btn-threaded" class="btn btn-soft" data-tc-open title="Threaded containers">'
    '<span aria-hidden="true">&#9673;</span> <span data-tc-text="Threaded containers">Threaded containers</span>'
    "</button>"
)

_TC_HTML = r"""
<style>
#tc-root{position:fixed;inset:0;z-index:900;display:none;flex-direction:column;background:var(--bg-app);color:var(--text-main);font:12px/1.35 system-ui,-apple-system,"Segoe UI",sans-serif}
#tc-root.open{display:flex}
#tc-root .tc-head{display:flex;align-items:center;gap:10px;padding:8px 12px;border-bottom:1px solid var(--border-subtle);background:var(--bg-panel)}
#tc-root .tc-title{font-weight:700;font-size:14px}
#tc-root .tc-status{margin-left:auto;color:var(--text-muted);max-width:50%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#tc-root .tc-status.err{color:var(--status-crit)}
#tc-root .tc-body{flex:1;display:grid;grid-template-columns:300px 1fr 300px;min-height:0}
#tc-root .tc-col{overflow:auto;padding:10px;background:var(--bg-panel);border-right:1px solid var(--border-subtle)}
#tc-root .tc-col.right{border-right:0;border-left:1px solid var(--border-subtle)}
#tc-root .tc-card{background:var(--bg-card);border:1px solid var(--border-subtle);border-radius:8px;padding:8px 10px;margin-bottom:10px}
#tc-root .tc-card h3{margin:0 0 6px;font-size:11px;text-transform:uppercase;letter-spacing:.04em;color:var(--text-muted)}
#tc-root .tc-hint{margin:0 0 6px;font-size:11px;color:var(--text-muted);line-height:1.35}
#tc-root .tc-card h4{margin:10px 0 4px;font-size:11px;color:var(--text-muted);font-weight:600}
#tc-root ul.tc-list{list-style:none;margin:4px 0 0;padding:0;font-size:11px}
#tc-root ul.tc-list li{display:flex;align-items:center;gap:4px;padding:3px 0;border-top:1px solid var(--border-strong)}
#tc-root ul.tc-list li span{flex:1;min-width:0;overflow-wrap:anywhere}
#tc-root ul.tc-list li.on span{color:var(--accent,#2bb3a3)}
#tc-root ul.tc-list li .btn{padding:2px 6px;font-size:11px}
#tc-root label.tc-row{display:grid;grid-template-columns:1fr 112px;align-items:center;gap:6px;margin:4px 0}
#tc-root label.tc-row input,#tc-root label.tc-row select{width:100%;box-sizing:border-box;background:var(--bg-input);color:var(--text-main);border:1px solid var(--border-strong);border-radius:5px;padding:3px 5px;font:inherit}
#tc-root .tc-unit{color:var(--text-dim)}
#tc-root .tc-btns{display:flex;flex-wrap:wrap;gap:6px}
#tc-root .tc-btns .btn{flex:1 1 auto}
#tc-root .tc-view{position:relative;min-width:0;min-height:0;background:linear-gradient(var(--bg-viewport-top),var(--bg-viewport-bot))}
#tc-root canvas#tc-gl{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none}
#tc-root .tc-toolbar{position:absolute;left:10px;right:10px;top:10px;display:flex;flex-wrap:wrap;gap:6px;pointer-events:none}
#tc-root .tc-toolbar>*{pointer-events:auto}
#tc-root .tc-toolbar .btn.on{background:var(--orca-accent-soft);border-color:var(--orca-accent-border);color:var(--orca-accent)}
#tc-root .tc-motion{position:absolute;left:10px;right:10px;bottom:10px;display:flex;align-items:center;gap:8px;background:var(--bg-hud);border:1px solid var(--border-subtle);border-radius:8px;padding:6px 10px}
#tc-root .tc-motion input[type=range]{flex:1}
#tc-root dl.tc-facts{display:grid;grid-template-columns:1fr auto;gap:2px 8px;margin:0}
#tc-root dl.tc-facts dt{color:var(--text-muted)}
#tc-root dl.tc-facts dd{margin:0;text-align:right;font-variant-numeric:tabular-nums}
#tc-root ul.tc-msgs{margin:0;padding-left:16px}
#tc-root ul.tc-msgs li.err{color:var(--status-crit)}
#tc-root ul.tc-msgs li.warn{color:var(--status-warn)}
#tc-root .tc-closure{padding:6px 8px;border-radius:6px;background:var(--orca-accent-soft);border:1px solid var(--orca-accent-border)}
#tc-root canvas#tc-profile{width:100%;height:170px;display:block;background:var(--bg-input);border-radius:6px}
#tc-root .tc-presets button{display:block;width:100%;text-align:left;margin:3px 0}
#tc-root .tc-hidden{display:none!important}
@media (max-width:900px){#tc-root .tc-body{grid-template-columns:1fr;grid-auto-rows:auto minmax(320px,60vh) auto;overflow:auto}#tc-root .tc-col{border:0}}
</style>
<div id="tc-root" role="dialog" aria-modal="true" aria-labelledby="tc-title">
  <div class="tc-head">
    <button class="btn btn-soft" id="tc-back" data-tc-text="Back to boxes">Back to boxes</button>
    <span class="tc-title" id="tc-title" data-tc-text="Threaded Container Designer">Threaded Container Designer</span>
    <span class="tc-status" id="tc-status"></span>
  </div>
  <div class="tc-body">
    <div class="tc-col" id="tc-controls">
      <div class="tc-card tc-presets"><h3 data-tc-text="Presets">Presets</h3><div id="tc-preset-list"></div>
        <div class="tc-btns" style="margin-top:6px"><input id="tc-save-name" maxlength="64" style="flex:1;min-width:0" /><button class="btn btn-soft" id="tc-save" data-tc-text="Save design">Save design</button></div>
      </div>
      <div class="tc-card"><h3 data-tc-text="Container">Container</h3><div id="tc-body-fields"></div></div>
      <div class="tc-card"><h3 data-tc-text="Thread">Thread</h3><div id="tc-thread-fields"></div></div>
      <div class="tc-card"><h3 data-tc-text="Screw cap">Screw cap</h3><div id="tc-lid-fields"></div></div>
      <div class="tc-card"><h3 data-tc-text="Seal">Seal</h3><div id="tc-seal-fields"></div></div>
      <div class="tc-card"><h3 data-tc-text="Internal organization">Internal organization</h3><div id="tc-org-fields"></div></div>
      <div class="tc-card"><h3 data-tc-text="Print and export">Print and export</h3><div id="tc-export-fields"></div>
        <div class="tc-btns">
          <button class="btn btn-soft" data-tc-export="stl" data-tc-text="Export STL">Export STL</button>
          <button class="btn btn-soft" data-tc-export="3mf" data-tc-text="Export 3MF">Export 3MF</button>
          <button class="btn btn-accent" id="tc-plater" data-tc-text="Send to OrcaSlicer">Send to OrcaSlicer</button>
        </div>
      </div>
      <div class="tc-card"><h3 data-tc-text="Thread fit">Thread fit</h3>
        <p class="tc-hint" data-tc-text="Print the stub and the caps. Find the cap that turns smoothly without wobbling, count its grooves and use its clearance.">Print the stub and the caps. Find the cap that turns smoothly without wobbling, count its grooves and use its clearance.</p>
        <label class="tc-row"><span data-tc-text="Test caps">Test caps</span><input type="number" id="tc-kit-steps" min="3" max="8" step="1" value="5" /></label>
        <label class="tc-row"><span data-tc-text="Clearance step (mm)">Clearance step (mm)</span><input type="number" id="tc-kit-step" min="0.02" max="0.2" step="0.01" value="0.05" /></label>
        <div class="tc-btns">
          <button class="btn btn-soft" id="tc-kit-export" data-tc-text="Export fit test kit">Export fit test kit</button>
          <button class="btn btn-soft" id="tc-kit-plater" data-tc-text="Send kit to OrcaSlicer">Send kit to OrcaSlicer</button>
        </div>
        <ul class="tc-list" id="tc-kit-list"></ul>
        <h4 data-tc-text="Saved fits">Saved fits</h4>
        <label class="tc-row"><span data-tc-text="Printer">Printer</span><input id="tc-fit-printer" maxlength="120" /></label>
        <label class="tc-row"><span data-tc-text="Material">Material</span><input id="tc-fit-material" maxlength="120" /></label>
        <label class="tc-row"><span data-tc-text="Print orientation">Print orientation</span><select id="tc-fit-orientation"><option value="upright" data-tc-text="Upright (axis vertical)">Upright (axis vertical)</option><option value="on_side" data-tc-text="On its side (axis horizontal)">On its side (axis horizontal)</option></select></label>
        <div class="tc-btns"><button class="btn btn-soft" id="tc-fit-save" data-tc-text="Save current clearances">Save current clearances</button></div>
        <ul class="tc-list" id="tc-fit-list"></ul>
      </div>
    </div>
    <div class="tc-view">
      <canvas id="tc-gl"></canvas>
      <div class="tc-toolbar">
        <button class="btn btn-soft" data-tc-view="assembled" data-tc-text="Assembled">Assembled</button>
        <button class="btn btn-soft" data-tc-view="exploded" data-tc-text="Exploded">Exploded</button>
        <button class="btn btn-soft" id="tc-section" data-tc-text="Cross-section">Cross-section</button>
        <button class="btn btn-soft" id="tc-zoom-thread" data-tc-text="Zoom to thread">Zoom to thread</button>
        <button class="btn btn-soft" id="tc-reset-view" data-tc-text="Reset view">Reset view</button>
      </div>
      <div class="tc-motion">
        <button class="btn btn-soft" id="tc-play" data-tc-text="Open and close">Open and close</button>
        <span data-tc-text="Closed">Closed</span>
        <input type="range" id="tc-turns" min="0" max="1000" value="0" aria-label="Cap turns" />
        <span data-tc-text="Released">Released</span>
        <span id="tc-turn-readout" class="tc-unit"></span>
      </div>
    </div>
    <div class="tc-col right">
      <div class="tc-card"><h3 data-tc-text="Closure">Closure</h3><div class="tc-closure" id="tc-closure"></div></div>
      <div class="tc-card"><h3 data-tc-text="Checks">Checks</h3><ul class="tc-msgs" id="tc-msgs"></ul></div>
      <div class="tc-card"><h3 data-tc-text="Dimensions">Dimensions</h3><dl class="tc-facts" id="tc-dims"></dl></div>
      <div class="tc-card"><h3 data-tc-text="Thread data">Thread data</h3><dl class="tc-facts" id="tc-thread-facts"></dl></div>
      <div class="tc-card" id="tc-org-card" hidden><h3 data-tc-text="Internal organization">Internal organization</h3><dl class="tc-facts" id="tc-org-facts"></dl></div>
      <div class="tc-card" id="tc-seal-card" hidden><h3 data-tc-text="Seal">Seal</h3><dl class="tc-facts" id="tc-seal-facts"></dl></div>
      <div class="tc-card"><h3 data-tc-text="Thread profile (axial section)">Thread profile (axial section)</h3>
        <canvas id="tc-profile"></canvas>
        <label class="tc-row"><span data-tc-text="Profile zoom">Profile zoom</span><input type="range" id="tc-profile-zoom" min="1" max="8" step="0.5" value="1" /></label>
      </div>
    </div>
  </div>
</div>
"""

_TC_SCRIPT = r"""
// ---- Threaded Container Designer (threaded_ui.py) ----
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const root = $("tc-root");
  if (!root) return;
  const T = (english) => (typeof localeText === "function" ? localeText(english, english, null, "ui:threaded") : english);
  const M = (message) => (typeof localeMessage === "function" ? localeMessage(message) : String(message || ""));
  const clone = (x) => JSON.parse(JSON.stringify(x));
  let params = null, presets = [], userPresets = [], summary = null, initialized = false;
  let fits = [], kit = [], fontFamilies = [];
  let requestId = 0, latest = 0, debounce = 0, meshes = [], view = "assembled", section = false;
  let turns = 0, playing = false, playDir = 1, lastFrame = 0, lastWarnings = [];

  function send(m) {
    if (window.orca && typeof window.orca.postMessage === "function") { window.orca.postMessage(m); return true; }
    if (window.chrome?.webview) { window.chrome.webview.postMessage(m); return true; }
    if (window.wx?.postMessage) { window.wx.postMessage(JSON.stringify(m)); return true; }
    return false;
  }
  function status(text, error = false) {
    const el = $("tc-status");
    el.textContent = text;
    el.classList.toggle("err", !!error);
  }
  function translateStatic() {
    root.querySelectorAll("[data-tc-text]").forEach((el) => { el.textContent = T(el.dataset.tcText); });
    document.querySelectorAll("[data-tc-open] [data-tc-text]").forEach((el) => { el.textContent = T(el.dataset.tcText); });
    $("tc-save-name").placeholder = T("Design name");
  }

  // ---------------------------------------------------------------- controls
  const FIELDS = {
    body: [
      { key: "body_shape", label: "Body shape", type: "select", options: [["round", "Round"], ["rounded_square", "Square"], ["rectangle", "Rectangular"], ["polygon", "Polygon"]] },
      { key: "size_mode", label: "Dimensions", type: "select", options: [["outer", "Outer size"], ["inner", "Inner size"]] },
      { key: "outer_diameter", label: "Outer diameter", unit: "mm", show: (p) => p.size_mode === "outer" && p.body_shape === "round" },
      { key: "outer_diameter", label: "Across flats", unit: "mm", show: (p) => p.size_mode === "outer" && p.body_shape === "polygon" },
      { key: "width", label: "Width", unit: "mm", show: (p) => p.size_mode === "outer" && ["rounded_square", "rectangle"].includes(p.body_shape) },
      { key: "length", label: "Length", unit: "mm", show: (p) => p.size_mode === "outer" && p.body_shape === "rectangle" },
      { key: "height", label: "Height", unit: "mm", show: (p) => p.size_mode === "outer" },
      { key: "inner_diameter", label: "Inner diameter", unit: "mm", show: (p) => p.size_mode === "inner" && p.body_shape === "round" },
      { key: "inner_diameter", label: "Inner across flats", unit: "mm", show: (p) => p.size_mode === "inner" && p.body_shape === "polygon" },
      { key: "inner_width", label: "Inner width", unit: "mm", show: (p) => p.size_mode === "inner" && ["rounded_square", "rectangle"].includes(p.body_shape) },
      { key: "inner_length", label: "Inner length", unit: "mm", show: (p) => p.size_mode === "inner" && p.body_shape === "rectangle" },
      { key: "inner_depth", label: "Inner depth", unit: "mm", show: (p) => p.size_mode === "inner" },
      { key: "polygon_sides", label: "Sides", step: 1, show: (p) => p.body_shape === "polygon" },
      { key: "corner_radius", label: "Corner radius", unit: "mm", step: 0.5, show: (p) => p.body_shape !== "round" },
      { key: "wall_thickness", label: "Wall thickness", unit: "mm", step: 0.1 },
      { key: "bottom_thickness", label: "Bottom thickness", unit: "mm", step: 0.1 },
      { key: "neck_wall", label: "Neck wall", unit: "mm", step: 0.1 },
      { key: "thread_diameter", label: "Thread diameter (0 = flush cap)", unit: "mm", step: 0.5 },
      { key: "shoulder_gap", label: "Gap under cap", unit: "mm", step: 0.1 },
      { key: "body_text", label: "Side text", type: "text" },
      { key: "body_text_font", label: "Font", type: "select", show: (p) => !!p.body_text.trim(),
        options: (p) => { const names = fontFamilies.length ? fontFamilies : ["Roboto"]; return (names.includes(p.body_text_font) ? names : [p.body_text_font, ...names]).map((n) => [n, n]); } },
      { key: "body_text_bold", label: "Bold", type: "toggle", show: (p) => !!p.body_text.trim() },
      { key: "body_text_size", label: "Text height", unit: "mm", step: 0.5, show: (p) => !!p.body_text.trim() },
      { key: "body_text_depth", label: "Text relief", unit: "mm", step: 0.1, show: (p) => !!p.body_text.trim() },
      { key: "body_text_angle", label: "Position around", unit: "°", step: 15, show: (p) => !!p.body_text.trim() },
      { key: "body_text_height", label: "Position up the side", unit: "%", step: 5, show: (p) => !!p.body_text.trim() },
    ],
    thread: [
      { key: "profile", label: "Profile", type: "select", options: [["fdm_round", "Rounded FDM"], ["iso_metric", "Metric ISO"], ["trapezoidal", "Trapezoidal"], ["buttress", "Buttress"], ["square", "Square"], ["custom", "Custom"]] },
      { key: "pitch", label: "Pitch", unit: "mm", step: 0.25 },
      { key: "depth", label: "Thread depth (0 = auto)", unit: "mm", step: 0.05 },
      { key: "starts", label: "Starts", step: 1 },
      { key: "hand", label: "Direction", type: "select", options: [["right", "Right-hand"], ["left", "Left-hand"]] },
      { key: "engagement", label: "Engagement length", unit: "mm", step: 0.5 },
      { key: "radial_clearance", label: "Radial clearance", unit: "mm", step: 0.05 },
      { key: "axial_clearance", label: "Axial clearance", unit: "mm", step: 0.05 },
      { key: "lead_in", label: "Lead-in chamfer", unit: "mm", step: 0.1 },
      { key: "runout_deg", label: "Thread runout", unit: "°", step: 5 },
      { key: "lower_flank", label: "Lower flank angle", unit: "°", step: 1, show: (p) => p.thread.profile === "custom" },
      { key: "upper_flank", label: "Upper flank angle", unit: "°", step: 1, show: (p) => p.thread.profile === "custom" },
      { key: "crest_share", label: "Crest share", step: 0.05, show: (p) => p.thread.profile === "custom" },
      { key: "rounding", label: "Corner rounding", step: 0.05, show: (p) => p.thread.profile === "custom" },
    ],
    lid: [
      { key: "lid_height", label: "Cap height", unit: "mm", step: 0.5 },
      { key: "lid_wall", label: "Cap wall", unit: "mm", step: 0.1 },
      { key: "lid_top_thickness", label: "Cap top thickness", unit: "mm", step: 0.1 },
      { key: "lid_top", label: "Cap top", type: "select", options: [["flat", "Flat"], ["domed", "Domed"], ["recessed", "Recessed"]] },
      { key: "dome_height", label: "Dome height", unit: "mm", step: 0.5, show: (p) => p.lid_top === "domed" },
      { key: "recess_depth", label: "Recess depth", unit: "mm", step: 0.1, show: (p) => p.lid_top === "recessed" },
      { key: "recess_margin", label: "Recess margin", unit: "mm", step: 0.5, show: (p) => p.lid_top === "recessed" },
      { key: "lid_grip", label: "Grip", type: "select", options: [["smooth", "Smooth"], ["straight_knurl", "Straight knurling"], ["diamond_knurl", "Diamond knurling"], ["vertical_ribs", "Vertical ribs"], ["horizontal_grooves", "Horizontal grooves"], ["custom", "Custom pattern"]] },
      { key: "grip_count", label: "Pattern count (0 = auto)", step: 1, show: (p) => p.lid_grip !== "smooth" },
      { key: "grip_depth", label: "Pattern depth (0 = auto)", unit: "mm", step: 0.1, show: (p) => p.lid_grip !== "smooth" },
      { key: "grip_relief", label: "Relief", type: "select", options: [["raised", "Raised"], ["cut", "Cut in"]], show: (p) => p.lid_grip === "custom" },
      { key: "grip_profile", label: "Pattern profile", type: "select", options: [["round", "Rounded"], ["triangle", "Triangular"], ["square", "Square"]], show: (p) => p.lid_grip === "custom" },
      { key: "grip_angle", label: "Pattern angle", unit: "°", step: 5, show: (p) => p.lid_grip === "custom" },
      { key: "grip_width", label: "Pattern width share", step: 0.05, show: (p) => p.lid_grip === "custom" },
      { key: "cap_text", label: "Cap text", type: "text" },
      { key: "cap_text_font", label: "Font", type: "select", show: (p) => !!p.cap_text.trim(),
        options: (p) => { const names = fontFamilies.length ? fontFamilies : ["Roboto"]; return (names.includes(p.cap_text_font) ? names : [p.cap_text_font, ...names]).map((n) => [n, n]); } },
      { key: "cap_text_bold", label: "Bold", type: "toggle", show: (p) => !!p.cap_text.trim() },
      { key: "cap_text_size", label: "Text height", unit: "mm", step: 0.5, show: (p) => !!p.cap_text.trim() },
      { key: "cap_text_depth", label: "Text depth", unit: "mm", step: 0.1, show: (p) => !!p.cap_text.trim() },
      { key: "cap_text_operation", label: "Text style", type: "select", options: [["engrave", "Engraved"], ["emboss", "Raised"]], show: (p) => !!p.cap_text.trim() },
      { key: "cap_text_rotation", label: "Text rotation", unit: "°", step: 15, show: (p) => !!p.cap_text.trim() },
    ],
    seal: [
      { key: "seal_type", label: "Seal", type: "select", options: [["none", "No seal"], ["o_ring", "O-ring"], ["flat_gasket", "Printed flat gasket"]] },
      { key: "seal_position", label: "Seal position", type: "select", options: [["rim", "Cap ceiling, on the rim"], ["shoulder", "Container shoulder, under the cap"]], show: (p) => p.seal_type !== "none" },
      { key: "seal_size", label: "O-ring cord or gasket thickness", unit: "mm", step: 0.1, show: (p) => p.seal_type !== "none" },
      { key: "seal_compression", label: "Target compression", unit: "%", step: 1, show: (p) => p.seal_type !== "none" },
      { key: "seal_groove_width", label: "Groove width (0 = auto)", unit: "mm", step: 0.1, show: (p) => p.seal_type !== "none" },
      { key: "seal_groove_depth", label: "Groove depth (0 = auto)", unit: "mm", step: 0.1, show: (p) => p.seal_type !== "none" },
    ],
    org: [
      { key: "org_trays", label: "Stacking trays", step: 1, rerender: true },
      { key: "tray_height", label: "Tray height", unit: "mm", step: 1, show: (p) => p.org_trays > 0 },
      { key: "tray_wall", label: "Tray wall", unit: "mm", step: 0.1, show: (p) => p.org_trays > 0 },
      { key: "tray_floor", label: "Tray floor", unit: "mm", step: 0.1, show: (p) => p.org_trays > 0 },
      { key: "org_divider_walls", label: "Divider walls (0 = none)", step: 1, rerender: true },
      { key: "divider_height", label: "Divider height", unit: "mm", step: 1, show: (p) => p.org_divider_walls >= 2 },
      { key: "divider_thickness", label: "Divider thickness", unit: "mm", step: 0.1, show: (p) => p.org_divider_walls >= 2 },
      { key: "org_desiccant", label: "Desiccant cup", type: "toggle" },
      { key: "desiccant_diameter", label: "Desiccant cup diameter", unit: "mm", step: 1, show: (p) => p.org_desiccant },
      { key: "desiccant_height", label: "Desiccant cup height", unit: "mm", step: 1, show: (p) => p.org_desiccant },
      { key: "desiccant_slots", label: "Air slots", step: 1, show: (p) => p.org_desiccant },
      { key: "org_clearance", label: "Clearance to the neck", unit: "mm", step: 0.1, show: (p) => p.org_trays > 0 || p.org_divider_walls >= 2 || p.org_desiccant },
      { key: "pour_insert", label: "Pour insert", type: "select", options: [["none", "No insert"], ["pour", "Pour opening"], ["shaker", "Shaker holes"], ["pour_and_shaker", "Pour opening and shaker holes"]] },
      { key: "pour_angle", label: "Pour opening angle", unit: "°", step: 5, show: (p) => p.pour_insert === "pour" || p.pour_insert === "pour_and_shaker" },
      { key: "shaker_hole", label: "Shaker hole size", unit: "mm", step: 0.5, show: (p) => p.pour_insert === "shaker" || p.pour_insert === "pour_and_shaker" },
      { key: "pour_insert_thickness", label: "Insert thickness", unit: "mm", step: 0.1, show: (p) => p.pour_insert !== "none" },
      { key: "scale_step_ml", label: "Measuring scale step (ml, 0 = none)", step: 10, rerender: true },
      { key: "scale_major_every", label: "Long tick every", step: 1, show: (p) => p.scale_step_ml > 0 },
    ],
    export: [
      { key: "quality", label: "Quality", type: "select", options: [["standard", "Standard"], ["fine", "Fine"]] },
      { key: "export_target", label: "Export", type: "select", options: [["container_and_lid", "Container and cap (print layout)"], ["container", "Container only"], ["lid", "Cap only"], ["assembly", "Positioned assembly (3MF)"], ["organization", "Internal parts only"]] },
    ],
  };
  const INTEGER_KEYS = new Set(["starts", "polygon_sides", "grip_count", "org_trays", "org_divider_walls", "desiccant_slots", "scale_major_every"]);
  const THREAD_KEYS = new Set(FIELDS.thread.map((f) => f.key));
  const getValue = (key) => (THREAD_KEYS.has(key) ? params.thread[key] : params[key]);
  function setValue(key, value) {
    if (THREAD_KEYS.has(key)) params.thread[key] = value; else params[key] = value;
  }
  function renderFields() {
    if (!params) return;
    for (const [group, list] of Object.entries(FIELDS)) {
      const host = $("tc-" + group + "-fields");
      host.textContent = "";
      for (const f of list) {
        if (f.show && !f.show(params)) continue;
        const row = document.createElement("label");
        row.className = "tc-row";
        const span = document.createElement("span");
        span.textContent = T(f.label) + (f.unit ? " (" + f.unit + ")" : "");
        row.appendChild(span);
        let input;
        if (f.type === "select" || f.type === "toggle") {
          input = document.createElement("select");
          let options = f.type === "toggle" ? [["0", "No"], ["1", "Yes"]] : f.options;
          if (typeof options === "function") options = options(params);
          for (const [value, text] of options) {
            const o = document.createElement("option");
            o.value = value; o.textContent = T(text);
            input.appendChild(o);
          }
          input.value = f.type === "toggle" ? (getValue(f.key) ? "1" : "0") : getValue(f.key);
          input.addEventListener("change", () => {
            setValue(f.key, f.type === "toggle" ? input.value === "1" : input.value);
            renderFields(); schedule();
          });
        } else if (f.type === "text") {
          input = document.createElement("input");
          input.type = "text";
          input.maxLength = 120;
          input.value = String(getValue(f.key) ?? "");
          input.addEventListener("change", () => { setValue(f.key, input.value); renderFields(); schedule(); });
        } else {
          input = document.createElement("input");
          input.type = "number";
          input.step = String(f.step ?? 0.5);
          input.value = Number(getValue(f.key)).toString();
          input.addEventListener("change", () => {
            const v = Number(input.value);
            if (!Number.isFinite(v)) return;
            setValue(f.key, INTEGER_KEYS.has(f.key) ? Math.round(v) : v);
            if (f.rerender) renderFields();
            schedule();
          });
        }
        input.dataset.tcKey = f.key;
        row.appendChild(input);
        host.appendChild(row);
      }
    }
    $("tc-save-name").value = params.name;
  }
  function renderPresets() {
    const host = $("tc-preset-list");
    host.textContent = "";
    const add = (item, user) => {
      const b = document.createElement("button");
      b.className = "btn btn-soft";
      b.textContent = user ? item.name : T(item.name);
      b.addEventListener("click", () => { params = clone(item.params); renderFields(); requestPreview(); });
      host.appendChild(b);
    };
    presets.forEach((x) => add(x, false));
    userPresets.forEach((x) => add(x, true));
  }
  function schedule() {
    clearTimeout(debounce);
    debounce = setTimeout(requestPreview, 250);
  }
  function requestPreview() {
    if (!params) return;
    latest = ++requestId;
    status(T("Generating…"));
    if (!send({ type: "tc_preview", params, request_id: latest })) status(T("Preview needs OrcaSlicer."), true);
  }

  // ---------------------------------------------------------------- info panel
  function fact(host, label, value) {
    const dt = document.createElement("dt"); dt.textContent = T(label);
    const dd = document.createElement("dd"); dd.textContent = value;
    host.append(dt, dd);
  }
  const mm = (v) => Number(v).toFixed(2) + " mm";
  function renderInfo(m) {
    const msgs = $("tc-msgs");
    msgs.textContent = "";
    const list = [...(m.errors || []).map((x) => ["err", x]), ...(m.warnings || []).map((x) => ["warn", x])];
    if (!list.length) list.push(["ok", "All geometry checks passed."]);
    for (const [kind, text] of list) {
      const li = document.createElement("li"); li.className = kind; li.textContent = M(text);
      msgs.appendChild(li);
    }
    if (!m.summary) return;
    const s = (summary = m.summary);
    $("tc-closure").textContent = s.seal
      ? T("Closed with a seal. Not verified watertight; test before trusting it with liquids.")
      : T("Mechanically closed. Not tested for watertightness; test before trusting it with liquids.");
    const dims = $("tc-dims"); dims.textContent = "";
    const size = (v) => v[0].toFixed(1) + " × " + v[1].toFixed(1) + " mm";
    if (s.body_shape === "round") {
      fact(dims, "Outer diameter", mm(s.outer_diameter_mm));
      fact(dims, "Inner diameter", mm(s.inner_diameter_mm));
    } else {
      fact(dims, "Outer size", size(s.outer_size_mm));
      fact(dims, "Inner size", size(s.inner_size_mm));
    }
    fact(dims, "Opening diameter", mm(s.opening_diameter_mm));
    fact(dims, "Inner depth", mm(s.inner_depth_mm));
    fact(dims, "Capacity", s.capacity_ml.toFixed(0) + " ml");
    fact(dims, "Cap diameter", mm(s.cap_outer_diameter_mm));
    fact(dims, "Cap height", mm(s.cap_height_mm));
    fact(dims, "Closed height", mm(s.assembled_height_mm));
    const th = $("tc-thread-facts"); th.textContent = "";
    const t = s.thread;
    fact(th, "Pitch", mm(t.pitch_mm));
    fact(th, "Lead", mm(t.lead_mm) + " (" + t.starts + " × " + t.pitch_mm + ")");
    fact(th, "Direction", T(t.hand === "right" ? "Right-hand" : "Left-hand"));
    fact(th, "Thread depth", mm(t.depth_mm));
    fact(th, "Container major / minor", t.major_diameter_mm.toFixed(2) + " / " + t.minor_diameter_mm.toFixed(2));
    fact(th, "Cap major / minor", t.female_major_diameter_mm.toFixed(2) + " / " + t.female_minor_diameter_mm.toFixed(2));
    fact(th, "Helix angle", t.helix_angle_deg.toFixed(2) + "°");
    fact(th, "Effective engagement", mm(s.effective_engagement_mm) + " (" + s.engaged_turns.toFixed(1) + " " + T("turns") + ")");
    fact(th, "Turns to close", s.closing_turns.toFixed(2));
    const org = s.organization, orgFacts = $("tc-org-facts");
    orgFacts.textContent = "";
    $("tc-org-card").hidden = !(org && (org.parts.length || org.scale.length));
    if (org) {
      if (org.parts.length) {
        fact(orgFacts, "Parts", org.parts.join(", "));
        fact(orgFacts, "Largest part through the neck", mm(org.insert_max_diameter_mm));
        fact(orgFacts, "Stack height / inside height", org.stack_height_mm.toFixed(1) + " / " + mm(org.inside_height_mm));
      }
      if (org.scale.length) {
        fact(orgFacts, "Measuring scale", org.scale.filter((x) => x.major).map((x) => x.ml + " ml").join(", ") || (org.scale[0].ml + " ml"));
      }
    }
    const seal = s.seal, sealFacts = $("tc-seal-facts");
    sealFacts.textContent = "";
    $("tc-seal-card").hidden = !seal;
    if (seal) {
      fact(sealFacts, "Groove diameter (inner / outer)", seal.groove_inner_diameter_mm.toFixed(2) + " / " + seal.groove_outer_diameter_mm.toFixed(2));
      fact(sealFacts, "Groove width × depth", seal.groove_width_mm.toFixed(2) + " × " + mm(seal.groove_depth_mm));
      fact(sealFacts, "Compression when closed", seal.compression_pct.toFixed(0) + " %");
      fact(sealFacts, "Groove fill when closed", seal.fill_pct.toFixed(0) + " %");
      if (seal.type === "o_ring") {
        fact(sealFacts, "O-ring to fit (ID × cord)", seal.o_ring_inner_diameter_mm.toFixed(1) + " × " + seal.size_mm.toFixed(2) + " mm");
      } else {
        fact(sealFacts, "Gasket (ID / OD × thickness)", seal.gasket_inner_diameter_mm.toFixed(2) + " / " + seal.gasket_outer_diameter_mm.toFixed(2) + " × " + mm(seal.gasket_thickness_mm));
      }
    }
    drawProfile();
  }
  function drawProfile() {
    const cv = $("tc-profile");
    if (!summary || !cv.clientWidth) return;
    const dpr = window.devicePixelRatio || 1;
    cv.width = cv.clientWidth * dpr; cv.height = cv.clientHeight * dpr;
    const ctx = cv.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = cv.clientWidth, h = cv.clientHeight;
    ctx.clearRect(0, 0, w, h);
    const male = summary.profiles.male, female = summary.profiles.female;
    const zoom = Number($("tc-profile-zoom").value) || 1;
    const axMax = male.axial[male.axial.length - 1] / zoom;
    const rMin = Math.min(...male.radius) - 0.3, rMax = Math.max(...female.radius) + 0.3;
    const sx = (a) => 10 + (a / axMax) * (w - 20);
    const sy = (r) => h - 14 - ((r - rMin) / (rMax - rMin)) * (h - 28);
    const css = getComputedStyle(document.documentElement);
    const line = (prof, color, fillTo) => {
      ctx.beginPath();
      prof.axial.forEach((a, i) => { if (a <= axMax * 1.001) (i ? ctx.lineTo : ctx.moveTo).call(ctx, sx(a), sy(prof.radius[i])); });
      const last = prof.axial.filter((a) => a <= axMax * 1.001).length - 1;
      ctx.lineTo(sx(prof.axial[last]), fillTo); ctx.lineTo(sx(0), fillTo); ctx.closePath();
      ctx.fillStyle = color + "55"; ctx.fill();
      ctx.strokeStyle = color; ctx.lineWidth = 1.5; ctx.stroke();
    };
    line(male, "#3fa7ff", h - 14);
    line(female, "#ff9f43", 0);
    ctx.fillStyle = css.getPropertyValue("--text-muted") || "#999";
    ctx.font = "10px system-ui";
    ctx.fillText(T("Cap"), 12, 12);
    ctx.fillText(T("Container"), 12, h - 3);
    ctx.fillText(axMax.toFixed(2) + " mm", w - 60, h - 3);
  }

  // ---------------------------------------------------------------- renderer
  const canvas = $("tc-gl");
  let gl = null, program = null;
  const cam = { yaw: -0.6, pitch: 0.35, dist: 160, target: [0, 0, 35] };
  function initGL() {
    if (gl) return true;
    gl = canvas.getContext("webgl2", { antialias: true, alpha: false });
    if (!gl) { status(T("WebGL 2 is not available."), true); return false; }
    const vs = `#version 300 es
      in vec3 aPos; uniform mat4 uMvp; uniform mat4 uModel; out vec3 vWorld;
      void main(){ vec4 w = uModel * vec4(aPos,1.0); vWorld = w.xyz; gl_Position = uMvp * w; }`;
    const fs = `#version 300 es
      precision highp float; in vec3 vWorld; uniform vec3 uColor; uniform vec3 uEye; uniform int uSection;
      uniform vec3 uCut; out vec4 o;
      void main(){
        if (uSection == 1 && vWorld.y < 0.0) discard;
        vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
        if (!gl_FrontFacing) { o = vec4(uCut, 1.0); return; }
        vec3 v = normalize(uEye - vWorld);
        if (dot(n, v) < 0.0) n = -n;
        vec3 l1 = normalize(vec3(0.4, -0.6, 0.8)), l2 = normalize(vec3(-0.7, 0.4, 0.3));
        float d = 0.25 + 0.6 * max(dot(n, l1), 0.0) + 0.25 * max(dot(n, l2), 0.0);
        float s = pow(max(dot(reflect(-l1, n), v), 0.0), 40.0) * 0.35;
        o = vec4(uColor * d + vec3(s), 1.0);
      }`;
    const compile = (type, src) => {
      const sh = gl.createShader(type); gl.shaderSource(sh, src); gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(sh));
      return sh;
    };
    program = gl.createProgram();
    gl.attachShader(program, compile(gl.VERTEX_SHADER, vs));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(program);
    gl.enable(gl.DEPTH_TEST);
    return true;
  }
  function decode(b64, Type) {
    const bin = atob(b64), bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new Type(bytes.buffer);
  }
  function loadMeshes(list) {
    if (!initGL()) return;
    for (const m of meshes) { gl.deleteBuffer(m.vbo); gl.deleteBuffer(m.ibo); gl.deleteVertexArray(m.vao); }
    meshes = list.map((m) => {
      const v = decode(m.vertices, Float32Array), t = decode(m.triangles, Uint32Array);
      const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
      const vbo = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, vbo); gl.bufferData(gl.ARRAY_BUFFER, v, gl.STATIC_DRAW);
      const loc = gl.getAttribLocation(program, "aPos"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 3, gl.FLOAT, false, 0, 0);
      const ibo = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ibo); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, t, gl.STATIC_DRAW);
      gl.bindVertexArray(null);
      return { part: m.part, vao, vbo, ibo, count: t.length, bounds: m.bounds };
    });
    window.__tcMeshStats = list.map((m) => ({ part: m.part, triangles: m.triangle_count }));
  }
  function mat4Mul(a, b) {
    const o = new Float32Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
      let s = 0; for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k];
      o[c * 4 + r] = s;
    }
    return o;
  }
  function perspective(fov, aspect, near, far) {
    const f = 1 / Math.tan(fov / 2), nf = 1 / (near - far);
    return new Float32Array([f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0]);
  }
  function lookAt(eye, at, up) {
    const z = norm(sub(eye, at)), x = norm(cross(up, z)), y = cross(z, x);
    return new Float32Array([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, eye), -dot(y, eye), -dot(z, eye), 1]);
  }
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => { const l = Math.hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };
  function lidPose() {
    // Returns [angle (rad), lift (mm)] for the current turns and view mode.
    if (!summary) return [0, 0];
    const mo = summary.motion;
    let t = turns;
    let extra = 0;
    if (view === "exploded") { t = mo.turns_to_release; extra = 0.25 * summary.cap_height_mm + 10; }
    return [(mo.unscrew_deg_per_turn * t * Math.PI) / 180, mo.lift_mm_per_turn * t + extra];
  }
  window.__tcLidPose = () => lidPose();
  const PART_COLORS = {
    lid: [[0.95, 0.6, 0.25], [0.75, 0.4, 0.1]],
    container: [[0.25, 0.62, 0.95], [0.1, 0.4, 0.75]],
    gasket: [[0.2, 0.2, 0.22], [0.45, 0.45, 0.5]],
    org: [[0.55, 0.8, 0.45], [0.3, 0.55, 0.25]],
    o_ring: [[0.2, 0.2, 0.22], [0.45, 0.45, 0.5]],
  };
  // A seal in the cap ceiling turns and lifts with the cap.
  const movesWithCap = (part) => part === "lid" || ((part === "gasket" || part === "o_ring") && summary?.seal?.position === "rim");
  function modelMatrix(part) {
    if (!movesWithCap(part)) return new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
    const [a, lift] = lidPose(), c = Math.cos(a), s = Math.sin(a);
    return new Float32Array([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, lift, 1]);
  }
  function eye() {
    const cp = Math.cos(cam.pitch);
    return [cam.target[0] + cam.dist * cp * Math.cos(cam.yaw), cam.target[1] + cam.dist * cp * Math.sin(cam.yaw), cam.target[2] + cam.dist * Math.sin(cam.pitch)];
  }
  function render() {
    if (!gl || !root.classList.contains("open")) return;
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(1, canvas.clientWidth * dpr | 0), h = Math.max(1, canvas.clientHeight * dpr | 0);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    gl.viewport(0, 0, w, h);
    const light = document.documentElement.dataset.theme === "light";
    gl.clearColor(light ? 0.93 : 0.09, light ? 0.94 : 0.1, light ? 0.96 : 0.12, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (!meshes.length) return;
    gl.useProgram(program);
    const e = eye();
    const proj = perspective(0.75, w / h, Math.max(0.05, cam.dist / 500), cam.dist * 20 + 1000);
    const vp = mat4Mul(proj, lookAt(e, cam.target, [0, 0, 1]));
    gl.uniform3fv(gl.getUniformLocation(program, "uEye"), e);
    gl.uniform1i(gl.getUniformLocation(program, "uSection"), section ? 1 : 0);
    gl.disable(gl.CULL_FACE);
    for (const m of meshes) {
      const model = modelMatrix(m.part);
      gl.uniformMatrix4fv(gl.getUniformLocation(program, "uModel"), false, model);
      gl.uniformMatrix4fv(gl.getUniformLocation(program, "uMvp"), false, vp);
      const colors = PART_COLORS[m.part] || (m.part === "container" ? PART_COLORS.container : PART_COLORS.org);
      gl.uniform3fv(gl.getUniformLocation(program, "uColor"), colors[0]);
      gl.uniform3fv(gl.getUniformLocation(program, "uCut"), colors[1]);
      gl.bindVertexArray(m.vao);
      gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0);
    }
    gl.bindVertexArray(null);
  }
  function frame(time) {
    if (playing && summary) {
      const dt = Math.min(0.1, (time - (lastFrame || time)) / 1000);
      const max = summary.motion.turns_to_release;
      turns += playDir * dt * Math.max(0.6, max / 3);
      if (turns >= max) { turns = max; playDir = -1; }
      if (turns <= 0) { turns = 0; playDir = 1; playing = false; $("tc-play").classList.remove("on"); }
      syncTurns();
    }
    lastFrame = time;
    render();
    if (root.classList.contains("open")) requestAnimationFrame(frame);
  }
  function syncTurns() {
    if (!summary) return;
    const max = summary.motion.turns_to_release;
    $("tc-turns").value = String(Math.round((turns / max) * 1000));
    $("tc-turn-readout").textContent = turns.toFixed(2) + " / " + max.toFixed(2);
  }
  function resetView() {
    if (!summary) return;
    const lift = view === "exploded" ? lidPose()[1] : 0;
    const h = summary.assembled_height_mm + lift, d = Math.max(summary.outer_diameter_mm, summary.cap_outer_diameter_mm);
    cam.target = [0, 0, h / 2]; cam.dist = Math.max(h, d) * 2.2; cam.yaw = -0.6; cam.pitch = 0.35;
  }
  function zoomToThread() {
    if (!summary) return;
    // Look at the section plane (y = 0) where both threads are cut.
    const t = summary.thread, r = (t.major_diameter_mm + t.minor_diameter_mm) / 4;
    cam.target = [r, 0, summary.height_mm - Math.min(summary.effective_engagement_mm / 2, 3 * t.pitch_mm)];
    cam.dist = Math.max(6, t.pitch_mm * 7);
    cam.yaw = -Math.PI / 2; cam.pitch = 0.02;
    section = true; $("tc-section").classList.add("on");
  }
  let drag = null;
  canvas.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, pan: e.button !== 0 || e.shiftKey }; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener("pointerup", (e) => { drag = null; canvas.releasePointerCapture(e.pointerId); });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag.x = e.clientX; drag.y = e.clientY;
    if (drag.pan) {
      const k = cam.dist / 600, s = Math.sin(cam.yaw), c = Math.cos(cam.yaw);
      cam.target[0] += (dx * s) * k; cam.target[1] -= (dx * c) * k; cam.target[2] += dy * k;
    } else {
      cam.yaw -= dx * 0.008; cam.pitch = Math.max(-1.5, Math.min(1.5, cam.pitch + dy * 0.008));
    }
  });
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); cam.dist = Math.max(1.5, Math.min(3000, cam.dist * Math.exp(e.deltaY * 0.0012))); }, { passive: false });
  canvas.addEventListener("contextmenu", (e) => e.preventDefault());

  // ---------------------------------------------------------------- wiring
  function open() {
    root.classList.add("open");
    translateStatic();
    if (!initialized) { initialized = true; send({ type: "tc_init" }); }
    initGL();
    requestAnimationFrame(frame);
  }
  function close() { root.classList.remove("open"); playing = false; }
  document.querySelectorAll("[data-tc-open]").forEach((b) => b.addEventListener("click", open));
  $("tc-back").addEventListener("click", close);
  root.querySelectorAll("[data-tc-view]").forEach((b) => b.addEventListener("click", () => {
    view = b.dataset.tcView;
    root.querySelectorAll("[data-tc-view]").forEach((x) => x.classList.toggle("on", x === b));
    resetView();
  }));
  $("tc-section").addEventListener("click", () => { section = !section; $("tc-section").classList.toggle("on", section); });
  $("tc-zoom-thread").addEventListener("click", zoomToThread);
  $("tc-reset-view").addEventListener("click", resetView);
  $("tc-play").addEventListener("click", () => {
    playing = !playing; $("tc-play").classList.toggle("on", playing);
    view = "assembled"; root.querySelectorAll("[data-tc-view]").forEach((x) => x.classList.toggle("on", x.dataset.tcView === "assembled"));
  });
  $("tc-turns").addEventListener("input", () => {
    if (!summary) return;
    playing = false; $("tc-play").classList.remove("on");
    turns = (Number($("tc-turns").value) / 1000) * summary.motion.turns_to_release;
    syncTurns();
  });
  $("tc-profile-zoom").addEventListener("input", drawProfile);
  root.querySelectorAll("[data-tc-export]").forEach((b) => b.addEventListener("click", () => {
    status(T("Exporting…"));
    send({ type: "tc_export", params, format: b.dataset.tcExport, export_target: params.export_target });
  }));
  $("tc-plater").addEventListener("click", () => {
    status(T("Sending to OrcaSlicer…"));
    send({ type: "tc_send_to_plater", params, export_target: params.export_target === "assembly" ? "assembly" : params.export_target });
  });
  const kitRequest = (toPlater) => {
    if (!params) return;
    status(T("Exporting…"));
    send({ type: "tc_fit_kit", params, steps: Number($("tc-kit-steps").value) || 5,
           step: Number($("tc-kit-step").value) || 0.05, send_to_plater: toPlater });
  };
  $("tc-kit-export").addEventListener("click", () => kitRequest(false));
  $("tc-kit-plater").addEventListener("click", () => kitRequest(true));
  $("tc-fit-save").addEventListener("click", () => {
    if (!params) return;
    send({ type: "tc_save_fit", params, printer: $("tc-fit-printer").value, material: $("tc-fit-material").value,
           orientation: $("tc-fit-orientation").value });
  });
  $("tc-save").addEventListener("click", () => {
    const name = $("tc-save-name").value.trim() || params.name;
    params.name = name;
    send({ type: "tc_save_preset", params, name });
  });
  const translateButton = () => document.querySelectorAll("[data-tc-open] [data-tc-text]").forEach((el) => { el.textContent = T(el.dataset.tcText); });
  translateButton();
  new MutationObserver(() => {
    translateButton();
    if (root.classList.contains("open")) { translateStatic(); renderFields(); renderPresets(); if (summary) renderInfo({ summary, errors: [], warnings: lastWarnings }); }
  }).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });

  function useClearance(radial, axial) {
    params.thread.radial_clearance = radial;
    if (axial !== undefined) params.thread.axial_clearance = axial;
    renderFields(); requestPreview(); renderFits();
  }
  function listItem(host, text, buttons) {
    const li = document.createElement("li");
    const span = document.createElement("span"); span.textContent = text; li.appendChild(span);
    for (const [label, fn] of buttons) {
      const b = document.createElement("button"); b.className = "btn btn-soft"; b.textContent = T(label);
      b.addEventListener("click", fn); li.appendChild(b);
    }
    host.appendChild(li);
    return li;
  }
  function renderKit() {
    const host = $("tc-kit-list"); host.textContent = "";
    for (const k of kit) {
      const text = T("Grooves") + " " + k.grooves + ": " + k.radial_clearance.toFixed(2) + " mm";
      listItem(host, text, [["Use", () => useClearance(k.radial_clearance)]]);
    }
  }
  const ORIENTATION_LABELS = { upright: "Upright (axis vertical)", on_side: "On its side (axis horizontal)" };
  const PROFILE_LABELS = { fdm_round: "Rounded FDM", iso_metric: "Metric ISO", trapezoidal: "Trapezoidal", buttress: "Buttress", square: "Square", custom: "Custom" };
  function renderFits() {
    const host = $("tc-fit-list"); host.textContent = "";
    if (!params) return;
    for (const f of fits) {
      const text = f.printer + " · " + f.material + " · " + T(PROFILE_LABELS[f.profile] || f.profile) + " · " + T(ORIENTATION_LABELS[f.orientation] || f.orientation)
        + ": " + f.radial_clearance.toFixed(2) + " / " + f.axial_clearance.toFixed(2) + " mm";
      const li = listItem(host, text, [
        ["Apply", () => { params.thread.profile = f.profile; useClearance(f.radial_clearance, f.axial_clearance); }],
        ["Delete", () => send({ type: "tc_delete_fit", fit_id: f.id })],
      ]);
      li.classList.toggle("on", f.profile === params.thread.profile);
    }
  }
  function receive(m) {
    if (m.type === "tc_init_state") {
      params = clone(m.params); presets = m.presets || []; userPresets = m.user_presets || [];
      fits = m.fits || [];
      fontFamilies = (m.font_families || []).slice(0, 400);
      if (!$("tc-fit-printer").value) $("tc-fit-printer").value = m.printer_name || "";
      if (!$("tc-fit-material").value) $("tc-fit-material").value = m.filament_name || "";
      renderFields(); renderPresets(); renderFits(); requestPreview();
      return;
    }
    if (m.type === "tc_fits_result") { fits = m.fits || []; renderFits(); status(T("Saved fits updated.")); return; }
    if (m.type === "tc_presets_result") { userPresets = m.user_presets || []; renderPresets(); status(T("Design saved.")); return; }
    if (m.type === "tc_preview_result") {
      if (m.request_id && m.request_id !== latest) return;
      renderInfo(m);
      lastWarnings = m.warnings || [];
      if (!m.ok) { status(M(m.message), true); return; }
      const first = !summary || !meshes.length;
      params = clone(m.params);
      renderFields();
      loadMeshes(m.meshes);
      summary = m.summary;
      if (first) resetView();
      turns = Math.min(turns, summary.motion.turns_to_release);
      syncTurns();
      status(T("Ready"));
      return;
    }
    if (m.type === "tc_action_result") {
      if (m.ok && m.kit) { kit = m.kit; renderKit(); }
      status(m.ok ? M(m.message) + (m.paths?.length ? " " + m.paths.join(", ") : "") : M(m.message), !m.ok);
    }
  }
  window.TC_DESIGNER = { receive, open, close, state: () => ({ params, summary, view, section, turns }) };
})();
"""


def get_threaded_button_html() -> str:
    return _TC_BUTTON


def get_threaded_designer_html() -> str:
    """Markup and styles; must precede the studio script."""
    return _TC_HTML


def get_threaded_designer_script() -> str:
    """Script body appended inside the studio's single script element."""
    return _TC_SCRIPT
