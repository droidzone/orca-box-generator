"""Page fragments for wall mounting and label holders.

The card, its styles and its script are injected into studio_ui's page. The
script runs inside the page's main closure and edits ``p.mounting``.
"""

from __future__ import annotations

import json

from .mounting import DEFAULT_MOUNTING, MAX_LABELS, WALL_TYPES

_MOUNT_SLIDERS = {
    # field: (section, unit, min, max, step)
    "slots": ("wall", "", 0, 12, 1),
    "slot_clearance": ("wall", "mm", 0, 0.5, 0.05),
    "cleat_thickness": ("wall", "mm", 5, 20, 0.5),
    "screw_count": ("wall", "", 1, 6, 1),
    "screw_diameter": ("wall", "mm", 2.5, 6.5, 0.1),
    "screw_head_diameter": ("wall", "mm", 4, 14, 0.1),
    "width": ("labels", "mm", 0, 200, 1),
    "height": ("labels", "mm", 6, 60, 1),
    "card_thickness": ("labels", "mm", 0.2, 3, 0.1),
    "text_depth": ("labels", "mm", 0.2, 1, 0.1),
}


def _mount_slider(name: str) -> str:
    section, unit, lo, hi, step = _MOUNT_SLIDERS[name]
    attrs = f'min="{lo}" max="{hi}" step="{step}"'
    key = f"{section}.{name}"
    return (
        f'<div class="ctrl-row" data-mount-row="{key}"><label class="ctrl-top">'
        f'<span class="ctrl-label" data-mount-text="{name}"></span><span class="ctrl-val-wrap">'
        f'<input class="ctrl-num" data-mount="{key}" type="number" {attrs} />'
        f'<span class="ctrl-unit">{unit}</span></span></label>'
        f'<input class="orca-slider" data-mount-range="{key}" type="range" {attrs} /></div>'
    )


def _mount_select(key: str, text: str, options: list[tuple[str, str]]) -> str:
    items = "".join(f'<option value="{value}" data-mount-text="{label}"></option>' for value, label in options)
    return (
        f'<label class="ctrl-row" data-mount-row="{key}"><span class="ctrl-label" data-mount-text="{text}"></span>'
        f'<select class="vp-select box-select" data-mount="{key}">{items}</select></label>'
    )


def get_mounting_card_html() -> str:
    sides = [(side, "side_" + side) for side in ("back", "left", "right")]
    parts = [
        '<div id="card-mounting" class="studio-card"><div class="card-head">',
        '<span class="card-title" data-mount-text="cardTitle">Wall mount &amp; labels</span></div>',
        '<div class="drawer-subhead" data-mount-text="wallHead"></div>',
        _mount_select("wall.type", "wallType", [(t, "wall_" + t) for t in WALL_TYPES]),
        '<p id="mount-wall-help" class="helper-note"></p>',
        _mount_select("wall.face", "wallFace", sides),
        *(_mount_slider(n) for n, v in _MOUNT_SLIDERS.items() if v[0] == "wall"),
        '<div class="drawer-subhead" data-mount-text="labelHead"></div>',
        _mount_select("labels.type", "labelType",
                      [("none", "label_none"), ("slide_in", "label_slide_in"), ("clip_on", "label_clip_on")]),
        '<p id="mount-label-help" class="helper-note"></p>',
        _mount_select("labels.face", "labelFace", [("front", "side_front"), *sides]),
        *(_mount_slider(n) for n in ("width", "height", "card_thickness")),
        '<label class="ctrl-row mount-check" data-mount-row="labels.cards">'
        '<span class="ctrl-label" data-mount-text="cards"></span>'
        '<input type="checkbox" data-mount="labels.cards" /></label>',
        _mount_slider("text_depth"),
        '<div id="mount-label-texts" data-mount-row="labels.texts"></div>',
        '<p id="mount-report" class="helper-note" aria-live="polite"></p></div>',
    ]
    return "".join(parts)


MOUNTING_CSS = """
#card-mounting [data-mount-row][hidden] { display: none; }
#mount-report { white-space: pre-line; }
#card-mounting .helper-note:empty { display: none; }
#card-mounting .mount-check { display: flex; flex-direction: row; align-items: center; justify-content: space-between; }
#card-mounting .mount-check input { width: auto; margin: 0; }
#mount-label-texts label { display: flex; align-items: center; gap: 8px; margin: 4px 0; }
#mount-label-texts label span { flex: 0 0 34%; }
#mount-label-texts label { font-size: 12px; color: var(--text-dim); }
#mount-label-texts input { flex: 1; min-width: 0; background: var(--bg-input); color: var(--text-main); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 5px 7px; font-size: 12px; }
body[data-mode="dock"][data-dock-tab="print"] #card-mounting { display: none; }
"""

_MOUNTING_JS = r"""
  // ---- Wall mounting and label holders ----
  const MOUNT_DEFAULTS = __MOUNT_DEFAULTS__;
  const MOUNT_MAX_LABELS = __MOUNT_MAX_LABELS__;
  const MOUNT_TEXT = {
    cardTitle: ["Wall mount & labels", "Fixação na parede e etiquetas"],
    wallHead: ["Wall mount", "Fixação na parede"],
    wallType: ["Hang on", "Pendurar em"],
    wall_none: ["No wall mount", "Sem fixação"],
    wall_multiboard: ["Multiboard", "Multiboard"],
    wall_honeycomb: ["Honeycomb wall (HSW)", "Parede de colmeia (HSW)"],
    wall_french_cleat: ["French cleat", "Sarrafo francês (French cleat)"],
    wall_screw_plate: ["Screwed plate, box slides on", "Placa parafusada, a caixa desliza"],
    wall_screw_holes: ["Screw holes in the back", "Furos de parafuso no fundo"],
    help_multiboard: [
      "Adds a back with Multiconnect slots, 25 mm apart. Print standard Multiconnect connectors for your Multiboard and slide the box down onto them.",
      "Adiciona um fundo com ranhuras Multiconnect a cada 25 mm. Imprima conectores Multiconnect padrão para o seu Multiboard e deslize a caixa sobre eles.",
    ],
    help_honeycomb: [
      "Adds a slotted back and the connectors that click into the honeycomb wall. Mount them with the flexible tab up. PETG is best for the connectors.",
      "Adiciona um fundo com ranhuras e os conectores que encaixam na parede de colmeia. Monte-os com a lingueta flexível para cima. PETG é melhor para os conectores.",
    ],
    help_french_cleat: [
      "Adds a slotted back, a cleat plate that slides into it, and the cleat you screw to the wall. Other 45° cleats of the same thickness work too.",
      "Adiciona um fundo com ranhuras, uma placa que desliza nele e o sarrafo que se parafusa na parede. Outros sarrafos de 45° da mesma espessura também servem.",
    ],
    help_screw_plate: [
      "Adds a slotted back and a plate you screw to the wall. The box slides down onto the plate, so the screws stay hidden and the box lifts off.",
      "Adiciona um fundo com ranhuras e uma placa que se parafusa na parede. A caixa desliza sobre a placa; os parafusos ficam escondidos e a caixa sai facilmente.",
    ],
    help_screw_holes: [
      "Countersunk holes through the back, screwed from inside the box. Take the drawers out first on a cabinet.",
      "Furos escareados no fundo, parafusados por dentro da caixa. Num gaveteiro, retire antes as gavetas.",
    ],
    wallFace: ["Mounted side", "Lado fixado"],
    side_front: ["Front", "Frente"],
    side_back: ["Back", "Fundo"],
    side_left: ["Left", "Esquerda"],
    side_right: ["Right", "Direita"],
    slots: ["Slots (0 = as many as fit)", "Ranhuras (0 = quantas couberem)"],
    slot_clearance: ["Slot clearance", "Folga da ranhura"],
    cleat_thickness: ["Cleat thickness", "Espessura do sarrafo"],
    screw_count: ["Screws", "Parafusos"],
    screw_diameter: ["Screw hole diameter", "Diâmetro do furo"],
    screw_head_diameter: ["Screw head diameter", "Diâmetro da cabeça"],
    labelHead: ["Labels", "Etiquetas"],
    labelType: ["Label holder", "Porta-etiquetas"],
    label_none: ["No label holder", "Sem porta-etiquetas"],
    label_slide_in: ["Slide-in frame", "Moldura de encaixe"],
    label_clip_on: ["Clip-on holder (open bins)", "Clipe removível (caixas abertas)"],
    help_slide_in: [
      "A frame on the front, open at the top. Slide in a printed or paper label. On a cabinet every drawer that has room gets one, clear of its handle.",
      "Uma moldura na frente, aberta em cima. Deslize uma etiqueta impressa ou de papel. Num gaveteiro, cada gaveta com espaço recebe uma, longe do puxador.",
    ],
    help_clip_on: [
      "A separate holder that slides over the rim of an open bin, so you can move it to another bin with the same wall.",
      "Um suporte separado que desliza sobre a borda de uma caixa aberta; pode ser movido para outra caixa com a mesma parede.",
    ],
    labelFace: ["Label side", "Lado da etiqueta"],
    width: ["Label width (0 = automatic)", "Largura da etiqueta (0 = automática)"],
    height: ["Label height", "Altura da etiqueta"],
    card_thickness: ["Label thickness", "Espessura da etiqueta"],
    cards: ["Also print the labels", "Imprimir também as etiquetas"],
    text_depth: ["Raised text height", "Altura do texto"],
    labelText: ["Label text", "Texto da etiqueta"],
    drawerText: ["Drawer {n}", "Gaveta {n}"],
    textHint: ["blank label", "etiqueta em branco"],
    reportSlots: ["{count} slots, {pitch} mm apart", "{count} ranhuras a cada {pitch} mm"],
    reportScrews: ["{count} screw holes through a {wall} mm wall", "{count} furos numa parede de {wall} mm"],
    reportLabels: ["Labels: {sizes} mm", "Etiquetas: {sizes} mm"],
    reportSkipped: [
      "No room for a label on drawer {list}. Try a lower label or a smaller handle.",
      "Sem espaço para etiqueta na gaveta {list}. Use uma etiqueta mais baixa ou um puxador menor.",
    ],
  };
  const mountText = (key) => localeText(MOUNT_TEXT[key][0], MOUNT_TEXT[key][1], lang, "ui:mounting");
  const mountFormat = (key, values) => localeFormat(MOUNT_TEXT[key][0], MOUNT_TEXT[key][1], values, "ui:mounting");
  function mounting() {
    const own = p.mounting || {};
    return {
      wall: Object.assign({}, MOUNT_DEFAULTS.wall, own.wall),
      labels: Object.assign({}, MOUNT_DEFAULTS.labels, own.labels),
    };
  }
  function mountingTexts() {
    document
      .querySelectorAll("[data-mount-text]")
      .forEach((e) => (e.textContent = mountText(e.dataset.mountText)));
    renderMounting();
  }
  function mountLabelCount() {
    if (p.drawer_system?.enabled !== true) return 1;
    const rows = p.drawer_system.layout || [];
    return Math.max(1, Math.min(MOUNT_MAX_LABELS, rows.reduce((n, r) => n + r.columns.length, 0)));
  }
  function renderMounting() {
    const m = mounting();
    const cabinet = p.drawer_system?.enabled === true;
    const read = (key) => key.split(".").reduce((o, k) => o[k], m);
    document.querySelectorAll("[data-mount]").forEach((e) => {
      if (e.type === "checkbox") e.checked = read(e.dataset.mount) === true;
      else e.value = read(e.dataset.mount);
    });
    document.querySelectorAll("[data-mount-range]").forEach((e) => (e.value = read(e.dataset.mountRange)));
    const wall = m.wall.type;
    const slotted = !["none", "screw_holes"].includes(wall);
    const screws = ["french_cleat", "screw_plate", "screw_holes"].includes(wall);
    const labels = m.labels.type;
    const cards = labels !== "none" && m.labels.cards;
    const shown = {
      "wall.face": wall !== "none" && !cabinet,
      "wall.slots": slotted,
      "wall.slot_clearance": slotted,
      "wall.cleat_thickness": wall === "french_cleat",
      "wall.screw_count": wall === "screw_holes",
      "wall.screw_diameter": screws,
      "wall.screw_head_diameter": screws,
      "labels.face": labels === "slide_in" && !cabinet,
      "labels.width": labels !== "none",
      "labels.height": labels !== "none",
      "labels.card_thickness": labels !== "none",
      "labels.cards": labels !== "none",
      "labels.text_depth": cards,
      "labels.texts": cards,
    };
    document.querySelectorAll("[data-mount-row]").forEach((e) => (e.hidden = shown[e.dataset.mountRow] === false));
    const clip = document.querySelector('[data-mount="labels.type"] option[value="clip_on"]');
    if (clip) clip.disabled = labels !== "clip_on" && (cabinet || p.style !== "open_bin");
    $("mount-wall-help").textContent = wall === "none" ? "" : mountText("help_" + wall);
    $("mount-label-help").textContent = labels === "none" ? "" : mountText("help_" + labels);
    const box = $("mount-label-texts");
    // Keep the fields while the user is typing in one of them.
    const count = mountLabelCount();
    if (box.childElementCount !== count) {
      box.replaceChildren();
      for (let k = 0; k < count; k++) {
        const label = document.createElement("label");
        const input = document.createElement("input");
        input.type = "text";
        input.maxLength = 40;
        input.className = "text-field";
        input.dataset.mountLabel = String(k);
        input.addEventListener("change", () => {
          const texts = Array.from({ length: mountLabelCount() }, (_, i) => mounting().labels.texts[i] || "");
          texts[k] = input.value.trim();
          changeMounting("labels.texts", texts);
        });
        label.append(document.createElement("span"), input);
        box.append(label);
      }
    }
    [...box.children].forEach((label, k) => {
      const input = label.lastElementChild;
      label.firstElementChild.textContent = cabinet
        ? mountFormat("drawerText", { n: String(k + 1).padStart(2, "0") })
        : mountText("labelText");
      input.placeholder = mountText("textHint");
      if (document.activeElement !== input) input.value = m.labels.texts[k] || "";
    });
    renderMountReport();
  }
  function renderMountReport() {
    const target = $("mount-report");
    const report = INITIAL.mounting_report;
    if (!target) return;
    const lines = [];
    if (report?.wall?.type === "screw_holes")
      lines.push(mountFormat("reportScrews", { count: report.wall.count, wall: report.wall.wall_mm }));
    else if (report?.wall) lines.push(mountFormat("reportSlots", { count: report.wall.count, pitch: report.wall.pitch }));
    if (report?.labels?.length)
      lines.push(mountFormat("reportLabels", { sizes: [...new Set(report.labels.map((s) => s.join(" × ")))].join(", ") }));
    if (report?.skipped?.length) lines.push(mountFormat("reportSkipped", { list: report.skipped.join(", ") }));
    target.textContent = lines.join("\n");
  }
  function changeMounting(key, value) {
    snapshot();
    const m = mounting();
    const [section, field] = key.split(".");
    m[section][field] = value;
    p.mounting = m;
    sync();
    requestPreview();
  }
  document.querySelectorAll("[data-mount]").forEach((e) =>
    e.addEventListener("change", () =>
      changeMounting(e.dataset.mount, e.type === "checkbox" ? e.checked : e.type === "number" ? Number(e.value) : e.value),
    ),
  );
  document.querySelectorAll("[data-mount-range]").forEach((range) => {
    const key = range.dataset.mountRange;
    range.addEventListener("input", () => {
      const number = document.querySelector('[data-mount="' + key + '"]');
      if (number) number.value = range.value;
      requestPreview(false);
    });
    range.addEventListener("change", () => changeMounting(key, Number(range.value)));
  });
"""


def get_mounting_script() -> str:
    return _MOUNTING_JS.replace("__MOUNT_DEFAULTS__", json.dumps(DEFAULT_MOUNTING)).replace(
        "__MOUNT_MAX_LABELS__", str(MAX_LABELS))
