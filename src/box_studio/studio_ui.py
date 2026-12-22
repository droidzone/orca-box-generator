"""Canonical offline Orca Studio interface; MIT reference styling and real Python meshes."""

from __future__ import annotations
import copy
import json
from html import escape as _box_locale_html_escape
from typing import Any
from .schema import normalize_params
from .locale_catalog import TRANSLATIONS, LANGUAGE_NAMES, SUPPORTED_LANGUAGES, LANGUAGE_METADATA, normalize_language
from .presets_catalog import BUILTIN_PRESETS
from .internal_trays import TRAY_DEFAULTS, DIVIDER_DEFAULTS
from .parts_ui import get_parts_button_html, get_parts_designer_html, get_parts_designer_script
from .shapes_ui import get_shapes_css, get_shapes_script
from .mounting_ui import MOUNTING_CSS, get_mounting_card_html, get_mounting_script
from .threaded_ui import get_threaded_button_html, get_threaded_designer_html, get_threaded_designer_script
from .stationery import HOLDER_DEFAULTS, HOLDER_PRESETS

_BOX_HTML = r"""<!doctype html>
<html lang="__INITIAL_LANG__" dir="__INITIAL_DIR__" data-theme="__INITIAL_THEME__">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>GeekSlicer</title>
    <style>
:root,
[data-theme="dark"] {
  --bg-app: #16181c;
  --bg-panel: #1e2026;
  --bg-card: #252830;
  --bg-card-hover: #2c303a;
  --bg-input: #17191e;
  --bg-viewport-top: #232730;
  --bg-viewport-bot: #121418;
  --bg-hud: rgba(24, 27, 33, 0.86);
  --border-subtle: #313640;
  --border-strong: #414856;
  --text-main: #eef2f6;
  --text-muted: #9aa3b2;
  --text-dim: #6e7787;
  --orca-accent: #00a896;
  --orca-accent-hover: #00bfa5;
  --orca-accent-soft: rgba(0, 191, 165, 0.15);
  --orca-accent-border: rgba(0, 191, 165, 0.48);
  --status-ok: #00c853;
  --status-warn: #ffb300;
  --status-crit: #ff5252;
  --shadow-soft: 0 8px 24px rgba(0, 0, 0, 0.35);
  --radius-sm: 6px;
  --radius-md: 9px;
  --radius-lg: 12px;
  --font-sans: var(--orca-font, "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, Ubuntu, sans-serif);
  --font-mono: "Cascadia Code", Consolas, "SFMono-Regular", monospace;
}

[data-theme="light"] {
  --bg-app: #eef2f6;
  --bg-panel: #ffffff;
  --bg-card: #f5f7fa;
  --bg-card-hover: #eaeff5;
  --bg-input: #ffffff;
  --bg-viewport-top: #dde4ec;
  --bg-viewport-bot: #c7d1dc;
  --bg-hud: rgba(255, 255, 255, 0.90);
  --border-subtle: #d5dce4;
  --border-strong: #b8c3cf;
  --text-main: #1c222b;
  --text-muted: #556070;
  --text-dim: #7b8696;
  --orca-accent: #00897b;
  --orca-accent-hover: #00796b;
  --orca-accent-soft: rgba(0, 137, 123, 0.12);
  --orca-accent-border: rgba(0, 137, 123, 0.45);
  --status-ok: #1b9e4b;
  --status-warn: #d98200;
  --status-crit: #d93025;
  --shadow-soft: 0 8px 24px rgba(15, 25, 40, 0.10);
}

* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

html, body {
  width: 100%;
  height: 100%;
  overflow: hidden;
  background: var(--bg-app);
  color: var(--text-main);
  font-family: var(--font-sans);
  font-size: 12.5px;
  line-height: 1.4;
  user-select: none;
  -webkit-font-smoothing: antialiased;
}
input[type="number"], .ctrl-num, canvas { direction: ltr; }

::-webkit-scrollbar {
  width: 6px;
  height: 6px;
}
::-webkit-scrollbar-track {
  background: transparent;
}
::-webkit-scrollbar-thumb {
  background: var(--border-strong);
  border-radius: 99px;
}
::-webkit-scrollbar-thumb:hover {
  background: var(--orca-accent);
}

button, input, select {
  font-family: inherit;
  font-size: inherit;
  color: inherit;
}

.studio-shell {
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
}

/* Header Bar */
.studio-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 7px 12px;
  background: var(--bg-panel);
  border-bottom: 1px solid var(--border-subtle);
  flex-shrink: 0;
  z-index: 20;
}

.brand-group {
  display: flex;
  align-items: center;
  gap: 9px;
  min-width: 0;
  flex: 1 1 auto;
}

.brand-logo {
  width: 26px;
  height: 26px;
  border-radius: 7px;
  background: linear-gradient(135deg, #00bfa5 0%, #00796b 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #ffffff;
  flex-shrink: 0;
  box-shadow: 0 2px 8px rgba(0, 191, 165, 0.30);
}

.brand-titles {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.brand-name-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.brand-title {
  font-weight: 700;
  font-size: 13.5px;
  letter-spacing: 0.2px;
  white-space: nowrap;
}

.design-name-input {
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 3px 8px;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-main);
  width: 165px;
  transition: border-color 0.15s;
}
.design-name-input:focus {
  outline: none;
  border-color: var(--orca-accent);
}

.printer-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 11px;
  border-radius: 99px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  color: var(--text-muted);
  font-size: 11px;
  white-space: nowrap;
  max-width: min(560px, 56vw);
  min-width: 0;
  flex: 0 1 auto;
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s, color 0.15s;
}
.printer-pill:hover {
  border-color: var(--orca-accent-border);
  background: var(--bg-card-hover);
  color: var(--text-main);
}
.printer-pill:active {
  transform: translateY(1px);
}

.printer-pill-text {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  overflow: hidden;
}

.printer-pill-name {
  min-width: 0;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 600;
  color: var(--text-main);
}

.printer-pill-specs {
  flex-shrink: 0;
  white-space: nowrap;
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10.6px;
}

.printer-pill-sync {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11.5px;
  line-height: 1;
  color: var(--orca-accent-hover);
  margin-left: 1px;
  transition: transform 0.38s ease;
}
[data-theme="light"] .printer-pill-sync {
  color: var(--orca-accent);
}
.printer-pill.syncing .printer-pill-sync {
  transform: rotate(360deg);
}

.printer-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--orca-accent-hover);
  flex-shrink: 0;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 5px;
  flex-shrink: 0;
}
/* Seven native language names must fit alongside the original dock actions. */
#lang-select { max-width: 112px; }
body[data-mode="dock"] #lang-select { max-width: 88px; }
body[data-mode="dock"] #btn-randomize { max-width: 92px; overflow: hidden; text-overflow: ellipsis; }

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 5px 10px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-card);
  color: var(--text-main);
  font-weight: 600;
  font-size: 11.5px;
  cursor: pointer;
  transition: background 0.14s, border-color 0.14s, transform 0.08s;
  white-space: nowrap;
}
.btn:hover:not(:disabled) {
  background: var(--bg-card-hover);
  border-color: var(--border-strong);
}
.btn:active:not(:disabled) {
  transform: translateY(1px);
}
.btn:disabled {
  opacity: 0.42;
  cursor: not-allowed;
}

.btn-icon {
  padding: 5px 7px;
}

.btn-accent {
  background: linear-gradient(135deg, var(--orca-accent) 0%, #00897b 100%);
  border-color: transparent;
  color: #ffffff;
}
.btn-accent:hover:not(:disabled) {
  background: linear-gradient(135deg, var(--orca-accent-hover) 0%, var(--orca-accent) 100%);
  border-color: transparent;
}

.btn-soft {
  background: var(--orca-accent-soft);
  border-color: var(--orca-accent-border);
  color: var(--orca-accent-hover);
}
[data-theme="light"] .btn-soft {
  color: var(--orca-accent);
}
.btn-soft:hover:not(:disabled) {
  background: var(--orca-accent);
  color: #ffffff;
}

/* Main Workspace Grid */
.studio-workspace {
  flex: 1;
  min-height: 0;
  display: grid;
  grid-template-columns: 332px minmax(340px, 1fr) 364px;
  overflow: hidden;
}

.col-panel {
  display: flex;
  flex-direction: column;
  min-height: 0;
  background: var(--bg-panel);
  overflow: hidden;
}
.col-left {
  border-right: 1px solid var(--border-subtle);
}
.col-right {
  border-left: 1px solid var(--border-subtle);
}

.col-scroll {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* Dock Mode Navigation Tabs (hidden in wide page mode) */
.dock-tabs {
  display: none;
  background: var(--bg-panel);
  border-bottom: 1px solid var(--border-subtle);
  padding: 4px 6px;
  gap: 4px;
  flex-shrink: 0;
}

.dock-tab-btn {
  flex: 1;
  padding: 6px 4px;
  border-radius: var(--radius-sm);
  border: 1px solid transparent;
  background: transparent;
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  text-align: center;
  transition: all 0.14s;
}
.dock-tab-btn:hover {
  color: var(--text-main);
  background: var(--bg-card);
}
.dock-tab-btn.active {
  background: var(--orca-accent-soft);
  border-color: var(--orca-accent-border);
  color: var(--orca-accent-hover);
}
[data-theme="light"] .dock-tab-btn.active {
  color: var(--orca-accent);
}

/* Cards & Sections */
.studio-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.card-title {
  font-size: 11.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.55px;
  color: var(--text-main);
  display: flex;
  align-items: center;
  gap: 6px;
}

.card-badge {
  font-size: 10px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 99px;
  background: var(--orca-accent-soft);
  color: var(--orca-accent-hover);
}
[data-theme="light"] .card-badge {
  color: var(--orca-accent);
}

/* Presets Grid */
.preset-filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.filter-chip {
  padding: 3px 7px;
  font-size: 10.5px;
  font-weight: 600;
  border-radius: 99px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-input);
  color: var(--text-muted);
  cursor: pointer;
}
.filter-chip.active {
  background: var(--orca-accent);
  border-color: var(--orca-accent);
  color: #ffffff;
}

.presets-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  max-height: 205px;
  overflow-y: auto;
  padding-right: 2px;
}

.preset-card {
  position: relative;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 7px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-panel);
  cursor: pointer;
  transition: border-color 0.14s, background 0.14s;
  text-align: left;
}
.preset-card:hover {
  background: var(--bg-card-hover);
  border-color: var(--border-strong);
}
.preset-card.active {
  border-color: var(--orca-accent-hover);
  background: var(--orca-accent-soft);
}

.preset-thumb {
  width: 30px;
  height: 36px;
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: center;
}

.preset-meta {
  min-width: 0;
  flex: 1;
}

.preset-name {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-main);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.preset-sub {
  font-size: 9.8px;
  color: var(--text-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.preset-del-btn {
  position: absolute;
  top: 3px;
  right: 3px;
  width: 17px;
  height: 17px;
  border-radius: 4px;
  border: none;
  background: rgba(255, 82, 82, 0.16);
  color: var(--status-crit);
  font-size: 11px;
  line-height: 1;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}
.preset-del-btn:hover {
  background: var(--status-crit);
  color: #ffffff;
}

.save-preset-bar {
  display: none;
  gap: 5px;
  align-items: center;
  padding-top: 4px;
  border-top: 1px dashed var(--border-subtle);
}
.save-preset-bar.open {
  display: flex;
}
.save-preset-input {
  flex: 1;
  min-width: 0;
  background: var(--bg-input);
  border: 1px solid var(--orca-accent-border);
  border-radius: var(--radius-sm);
  padding: 4px 7px;
  font-size: 11.5px;
}

/* Segmented Mode Switch */
.seg-group {
  display: flex;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 2px;
  gap: 2px;
}

.seg-btn {
  flex: 1;
  padding: 5px 6px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.14s;
}
.seg-btn.active {
  background: var(--orca-accent);
  color: #ffffff;
}

/* 2D Curve Canvas Box */
.curve-editor-wrap {
  position: relative;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-input);
  overflow: hidden;
}

#curve-canvas {
  display: block;
  width: 100%;
  height: 220px;
  cursor: crosshair;
  touch-action: none;
}

.curve-overlay-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 4px 8px;
  background: var(--bg-panel);
  border-top: 1px solid var(--border-subtle);
  font-size: 10.5px;
  color: var(--text-muted);
}

.curve-coord-readout {
  font-family: var(--font-mono);
  font-size: 10.5px;
  color: var(--orca-accent-hover);
}
[data-theme="light"] .curve-coord-readout {
  color: var(--orca-accent);
}

.curve-hint {
  font-size: 10.2px;
  color: var(--text-dim);
}

/* Slider Controls */
.ctrl-row {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.ctrl-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.ctrl-label {
  font-size: 11.3px;
  color: var(--text-muted);
  font-weight: 500;
}

.ctrl-val-wrap {
  display: flex;
  align-items: center;
  gap: 3px;
}

.ctrl-num {
  width: 58px;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: 4px;
  padding: 2px 5px;
  text-align: right;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-main);
}
.ctrl-num:focus {
  outline: none;
  border-color: var(--orca-accent);
}

.ctrl-unit {
  font-size: 10px;
  color: var(--text-dim);
  min-width: 18px;
}

input[type="range"].orca-slider {
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  height: 5px;
  border-radius: 99px;
  background: var(--border-strong);
  outline: none;
  cursor: pointer;
}
input[type="range"].orca-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 13px;
  height: 13px;
  border-radius: 50%;
  background: var(--orca-accent-hover);
  border: 2px solid #ffffff;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.4);
  cursor: grab;
  transition: transform 0.1s;
}
input[type="range"].orca-slider::-webkit-slider-thumb:hover {
  transform: scale(1.15);
}

/* Toggle Switch */
.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.toggle-switch {
  position: relative;
  display: inline-block;
  width: 34px;
  height: 18px;
  flex-shrink: 0;
}
.toggle-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}
.toggle-track {
  position: absolute;
  inset: 0;
  background: var(--border-strong);
  border-radius: 99px;
  cursor: pointer;
  transition: background 0.18s;
}
.toggle-track::before {
  content: "";
  position: absolute;
  width: 14px;
  height: 14px;
  left: 2px;
  top: 2px;
  border-radius: 50%;
  background: #ffffff;
  transition: transform 0.18s;
}
.toggle-switch input:checked + .toggle-track {
  background: var(--orca-accent);
}
.toggle-switch input:checked + .toggle-track::before {
  transform: translateX(16px);
}

/* Texture Accordion Layer Cards */
.drawer-subhead {
  margin: 8px 0 2px;
  font-size: 11px;
  font-weight: 600;
  opacity: 0.75;
  text-transform: uppercase;
}
#drawer-report {
  white-space: pre-line;
}
.drawer-front-view {
  width: 100%;
  height: auto;
  margin: 6px 0;
}
.drawer-front-view rect.bay {
  fill: var(--accent, #14b8a6);
  fill-opacity: 0.18;
  stroke: var(--accent, #14b8a6);
  stroke-width: 0.6;
  cursor: pointer;
}
.drawer-front-view rect.bay.selected {
  fill-opacity: 0.55;
}
.drawer-front-view text {
  font-size: 4px;
  fill: currentColor;
  pointer-events: none;
}
.drawer-row-card {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 4px 8px;
  align-items: center;
  padding: 6px;
  margin: 4px 0;
  border: 1px solid rgba(127, 127, 127, 0.3);
  border-radius: 6px;
}
.drawer-row-card .drawer-row-actions {
  grid-column: 1 / -1;
  display: flex;
  gap: 4px;
  justify-content: flex-end;
}
.drawer-row-card input {
  width: 100%;
}
/* Drawer cabinet: a model of its own; box-only controls step aside. */
#card-drawers[hidden],
body.drawer-cabinet-mode #card-envelope,
body.drawer-cabinet-mode #card-textures,
body.drawer-cabinet-mode #card-organization,
body.drawer-cabinet-mode #card-silhouette .curve-editor-wrap,
body.drawer-cabinet-mode #card-silhouette .curve-hint,
body.drawer-cabinet-mode [data-slider="lid_height"] {
  display: none !important;
}
body:not(.drawer-cabinet-mode) .drawer-cabinet-only {
  display: none !important;
}
.drawer-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
#card-drawers > .helper-note {
  margin: 0 0 6px;
}
.preset-thumb .drawer-thumb-front {
  fill: #00796b;
  fill-opacity: 0.6;
  stroke: #55cfbb;
}
.tex-card {
  background: var(--bg-panel);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  overflow: hidden;
  transition: border-color 0.15s;
}
.tex-card.enabled {
  border-color: var(--orca-accent-border);
}

.tex-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 7px 9px;
  background: var(--bg-card);
  cursor: pointer;
}
.tex-card.enabled .tex-head {
  background: var(--orca-accent-soft);
}

.tex-title-wrap {
  display: flex;
  align-items: center;
  gap: 7px;
  font-weight: 600;
  font-size: 12px;
}

.tex-chevron {
  font-size: 10px;
  color: var(--text-muted);
  transition: transform 0.15s;
}
.tex-card.expanded .tex-chevron {
  transform: rotate(90deg);
}

.tex-body {
  display: none;
  padding: 8px 9px 10px;
  border-top: 1px solid var(--border-subtle);
  flex-direction: column;
  gap: 7px;
}
.tex-card.expanded .tex-body {
  display: flex;
}

/* Center 3D Viewport */
.viewport-col {
  position: relative;
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  background: radial-gradient(circle at 50% 32%, var(--bg-viewport-top) 0%, var(--bg-viewport-bot) 100%);
  overflow: hidden;
}

#gl-canvas {
  width: 100%;
  height: 100%;
  display: block;
  touch-action: none;
  cursor: grab;
}
#gl-canvas:active {
  cursor: grabbing;
}

#vp-caliper-canvas {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
  pointer-events: none;
  z-index: 5;
}

/* Wall Thickness Quick Presets & Perimeter Hint */
.wall-preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 1px;
}

.wall-chip {
  flex: 1;
  min-width: 48px;
  padding: 3px 5px;
  border-radius: 5px;
  border: 1px solid var(--border-subtle);
  background: var(--bg-input);
  color: var(--text-muted);
  font-family: var(--font-mono);
  font-size: 10.2px;
  font-weight: 600;
  cursor: pointer;
  text-align: center;
  transition: all 0.14s;
}
.wall-chip:hover {
  color: var(--text-main);
  border-color: var(--border-strong);
  background: var(--bg-card-hover);
}
.wall-chip.active {
  background: var(--orca-accent-soft);
  border-color: var(--orca-accent-hover);
  color: var(--orca-accent-hover);
}
[data-theme="light"] .wall-chip.active {
  color: var(--orca-accent);
  border-color: var(--orca-accent);
}

.wall-perim-hint {
  font-size: 10.4px;
  color: var(--orca-accent-hover);
  font-family: var(--font-mono);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 3px 7px;
  border-radius: 5px;
  background: var(--orca-accent-soft);
  border: 1px solid var(--orca-accent-border);
}
[data-theme="light"] .wall-perim-hint {
  color: var(--orca-accent);
}

/* Floating Viewport Overlays */
.vp-toolbar-left {
  position: absolute;
  top: 10px;
  left: 10px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 5px;
  max-width: calc(100% - 252px);
  z-index: 10;
}

.vp-glass {
  background: var(--bg-hud);
  backdrop-filter: blur(8px);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-soft);
}

.vp-select {
  background: var(--bg-hud);
  color: var(--text-main);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 5px 8px;
  font-size: 11.5px;
  font-weight: 600;
  cursor: pointer;
}

.vp-chip {
  padding: 5px 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-hud);
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.vp-chip:hover {
  color: var(--text-main);
  border-color: var(--border-strong);
}
/* Divider pencil and compartment controls */
.divider-pencil.active,
.divider-pencil[aria-pressed="true"] {
  background: var(--orca-accent);
  border-color: var(--orca-accent);
  color: #ffffff;
}
#gl-canvas.pencil-mode,
#curve-canvas.pencil-mode {
  cursor: crosshair;
}
.divider-count-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin: 2px 0 4px;
}
.divider-stepper {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.divider-stepper output {
  min-width: 22px;
  text-align: center;
  font-weight: 700;
  color: var(--text-main);
}
.divider-stepper .btn {
  padding: 0 8px;
  min-width: 26px;
}
.divider-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin: 0 0 6px;
}
.divider-chip {
  padding: 2px 6px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--orca-accent-border, var(--border-subtle));
  background: var(--bg-hud);
  color: var(--text-main);
  font-size: 11px;
  cursor: pointer;
}
.divider-chip:hover {
  border-color: #ff5d5d;
}
.divider-actions {
  display: flex;
  gap: 6px;
  margin: 2px 0 6px;
}
.divider-chip.active {
  background: var(--orca-accent);
  border-color: var(--orca-accent);
  color: #ffffff;
}
/* Internal Organization (suspended trays) */
.org-head-toggle { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--text-muted); }
.org-row { display: grid; grid-template-columns: 1fr auto; align-items: center; gap: 6px; margin: 2px 0; }
.org-row .ctrl-num { width: 68px; }
.org-row .org-select { max-width: 150px; }
.org-check { display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--text-main); margin: 3px 0; }
.org-subhead { margin: 10px 0 4px; font-size: 11px; font-weight: 600; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.04em; }
.org-divider { border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 4px 6px; margin: 4px 0; }
.org-divider-head { display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: var(--text-muted); }
.org-view { display: grid; grid-template-columns: 1fr 1fr; gap: 0 8px; }
.vp-chip.active {
  background: var(--orca-accent);
  border-color: var(--orca-accent);
  color: #ffffff;
}
.vp-chip-xray {
  border-color: var(--orca-accent-border);
  color: var(--text-main);
}
.vp-chip-xray.active {
  background: linear-gradient(135deg, #00bfa5 0%, #ff8f00 130%);
  border-color: transparent;
  color: #ffffff;
  box-shadow: 0 2px 10px rgba(0, 191, 165, 0.35);
}

.spiral-mode-banner {
  display: none;
  position: absolute;
  top: 48px;
  left: 10px;
  max-width: calc(100% - 256px);
  padding: 5px 10px;
  font-size: 10.6px;
  font-weight: 600;
  line-height: 1.3;
  z-index: 12;
  border-left: 3px solid var(--orca-accent-hover);
  color: var(--text-main);
  pointer-events: none;
}
.spiral-mode-banner.visible {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.spiral-mode-banner.warn {
  border-left-color: var(--status-warn);
  background: rgba(45, 34, 14, 0.90);
}
[data-theme="light"] .spiral-mode-banner.warn {
  background: rgba(255, 245, 224, 0.94);
}

.vp-cam-bar {
  position: absolute;
  bottom: 56px;
  left: 10px;
  display: flex;
  gap: 4px;
  z-index: 10;
}

.vp-cut-bar {
  position: absolute;
  bottom: 10px;
  left: 10px;
  right: 10px;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 6px 10px;
  z-index: 10;
}

.vp-cut-modes {
  display: inline-flex;
  background: var(--bg-input);
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 2px;
  gap: 2px;
  flex-shrink: 0;
}

.vp-cut-mode-btn {
  padding: 3px 7px;
  border: none;
  border-radius: 4px;
  background: transparent;
  color: var(--text-muted);
  font-size: 10.5px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: all 0.14s;
}
.vp-cut-mode-btn:hover {
  color: var(--text-main);
}
.vp-cut-mode-btn.active {
  background: var(--orca-accent);
  color: #ffffff;
}

.vp-cut-label {
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  color: var(--text-muted);
}

/* Printability HUD */
.vp-hud-right {
  position: absolute;
  top: 10px;
  right: 10px;
  width: 236px;
  padding: 9px 11px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  z-index: 10;
}

.hud-title-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 10.5px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: var(--text-muted);
}

.hud-status-pill {
  padding: 1px 7px;
  border-radius: 99px;
  font-size: 10px;
  font-weight: 700;
}
.hud-status-pill.ok {
  background: rgba(0, 200, 83, 0.18);
  color: var(--status-ok);
}
.hud-status-pill.warn {
  background: rgba(255, 179, 0, 0.20);
  color: var(--status-warn);
}
.hud-status-pill.crit {
  background: rgba(255, 82, 82, 0.22);
  color: var(--status-crit);
}

.hud-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 5px 8px;
}

.hud-metric {
  display: flex;
  flex-direction: column;
}
.hud-metric-k {
  font-size: 9.8px;
  color: var(--text-dim);
}
.hud-metric-v {
  font-family: var(--font-mono);
  font-size: 11.2px;
  font-weight: 600;
  color: var(--text-main);
}

.hud-warnings {
  display: flex;
  flex-direction: column;
  gap: 3px;
  max-height: 92px;
  overflow-y: auto;
}

.hud-warn-item {
  font-size: 10.2px;
  padding: 3px 6px;
  border-radius: 4px;
  background: rgba(255, 179, 0, 0.13);
  border-left: 2px solid var(--status-warn);
  color: var(--text-main);
}
.hud-warn-item.crit {
  background: rgba(255, 82, 82, 0.15);
  border-left-color: var(--status-crit);
}

.heatmap-legend {
  display: none;
  align-items: center;
  gap: 6px;
  font-size: 10px;
  padding-top: 4px;
  border-top: 1px solid var(--border-subtle);
  color: var(--text-muted);
}
.heatmap-legend.visible {
  display: flex;
}
.legend-swatch {
  width: 9px;
  height: 9px;
  border-radius: 2px;
  display: inline-block;
}

.bed-alert-banner {
  display: none;
  position: absolute;
  top: 52px;
  left: 50%;
  transform: translateX(-50%);
  padding: 6px 12px 6px 14px;
  border-radius: 99px;
  background: rgba(213, 0, 0, 0.90);
  color: #ffffff;
  font-weight: 700;
  font-size: 11.5px;
  box-shadow: 0 4px 16px rgba(213, 0, 0, 0.45);
  z-index: 15;
  pointer-events: auto;
  white-space: nowrap;
}
.bed-alert-banner.visible {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
.bed-fit-btn {
  padding: 2px 9px;
  border-radius: 99px;
  border: 1px solid rgba(255, 255, 255, 0.65);
  background: rgba(255, 255, 255, 0.18);
  color: #ffffff;
  font-size: 10.5px;
  font-weight: 700;
  cursor: pointer;
  transition: background 0.14s;
}
.bed-fit-btn:hover {
  background: rgba(255, 255, 255, 0.32);
}

/* Right Action Footer */
.action-footer {
  padding: 10px;
  background: var(--bg-panel);
  border-top: 1px solid var(--border-subtle);
  display: flex;
  flex-direction: column;
  gap: 7px;
  flex-shrink: 0;
}

.btn-hero {
  width: 100%;
  padding: 10px 14px;
  font-size: 13px;
  font-weight: 700;
  border-radius: var(--radius-md);
  background: linear-gradient(135deg, #00bfa5 0%, #00897b 100%);
  color: #ffffff;
  border: none;
  box-shadow: 0 4px 14px rgba(0, 191, 165, 0.32);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  transition: filter 0.15s, transform 0.08s;
}
.btn-hero:hover:not(:disabled) {
  filter: brightness(1.07);
}
.btn-hero:active:not(:disabled) {
  transform: translateY(1px);
}
.btn-hero:disabled {
  opacity: 0.55;
  cursor: wait;
}

.export-btn-row {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 6px;
}

.helper-note {
  font-size: 10.5px;
  color: var(--text-muted);
  background: var(--bg-input);
  border-left: 2px solid var(--orca-accent);
  padding: 5px 7px;
  border-radius: 0 4px 4px 0;
}

.helper-note.warn {
  border-left-color: var(--status-warn);
  background: rgba(255, 179, 0, 0.10);
}

/* Toast Notification */
.toast-banner {
  white-space: pre-line;
  position: fixed;
  bottom: 16px;
  left: 50%;
  transform: translateX(-50%) translateY(20px);
  opacity: 0;
  pointer-events: none;
  padding: 8px 16px;
  border-radius: var(--radius-md);
  background: var(--bg-card);
  border: 1px solid var(--orca-accent);
  color: var(--text-main);
  font-size: 12px;
  font-weight: 600;
  box-shadow: var(--shadow-soft);
  transition: opacity 0.2s, transform 0.2s;
  z-index: 999;
  max-width: 90vw;
}
.toast-banner.visible {
  opacity: 1;
  transform: translateX(-50%) translateY(0);
}
.toast-banner.error {
  border-color: var(--status-crit);
}

/* ============================================================================
   COMPACT SIDE-DOCK MODE (`data-mode="dock"` or narrow viewports <= 960px)
   ============================================================================ */
body[data-mode="dock"] .printer-pill,
body[data-mode="dock"] .brand-title {
  display: none;
}

body[data-mode="dock"] .design-name-input {
  width: 118px;
}

body[data-mode="dock"] .studio-workspace {
  display: flex;
  flex-direction: column;
}

body[data-mode="dock"] .viewport-col {
  order: -1;
  height: 245px;
  flex-shrink: 0;
  border-bottom: 1px solid var(--border-subtle);
}

body[data-mode="dock"] .vp-hud-right {
  width: 172px;
  padding: 5px 7px;
  gap: 3px;
}
body[data-mode="dock"] .hud-warnings,
body[data-mode="dock"] .spiral-mode-banner {
  display: none;
}
body[data-mode="dock"] .vp-cam-bar {
  display: none;
}
body[data-mode="dock"] .vp-cut-bar {
  padding: 4px 6px;
  bottom: 6px;
  gap: 4px;
}
body[data-mode="dock"] .vp-cut-mode-btn {
  padding: 2px 5px;
  font-size: 9.8px;
}

body[data-mode="dock"] .dock-tabs {
  display: flex;
  order: 0;
}

body[data-mode="dock"] .col-left,
body[data-mode="dock"] .col-right {
  border: none;
  flex: 1;
  min-height: 0;
}

body[data-mode="dock"] .col-right .action-footer {
  display: none;
}

.dock-global-footer {
  display: none;
}
body[data-mode="dock"] .dock-global-footer {
  display: flex;
}

body[data-mode="dock"][data-dock-tab="shape"] .col-right {
  display: none;
}
body[data-mode="dock"][data-dock-tab="shape"] #card-presets {
  display: none;
}

body[data-mode="dock"][data-dock-tab="presets"] .col-right {
  display: none;
}
body[data-mode="dock"][data-dock-tab="presets"] #card-silhouette,
body[data-mode="dock"][data-dock-tab="presets"] #card-resolution {
  display: none;
}
body[data-mode="dock"][data-dock-tab="presets"] .presets-grid {
  max-height: none;
}

body[data-mode="dock"][data-dock-tab="textures"] .col-left {
  display: none;
}
body[data-mode="dock"][data-dock-tab="textures"] #card-print-mode,
body[data-mode="dock"][data-dock-tab="textures"] #card-gardening {
  display: none;
}

body[data-mode="dock"][data-dock-tab="print"] .col-left {
  display: none;
}
body[data-mode="dock"][data-dock-tab="print"] #card-envelope,
body[data-mode="dock"][data-dock-tab="print"] #card-organization,
body[data-mode="dock"][data-dock-tab="print"] #card-textures,
body[data-mode="dock"][data-dock-tab="print"] #card-typography {
  display: none;
}

__MOUNT_CSS__
/* Typography & Graphics Studio */
.typo-count { margin-left: 6px; padding: 1px 7px; border-radius: 10px; background: var(--orca-accent-soft); color: var(--orca-accent); font-size: 11px; font-weight: 700; }
#typo-add-shape.active, #typo-add.active, .vp-chip[data-typo-add].active { background: var(--orca-accent); color: #fff; border-color: var(--orca-accent); }
#typo-list { display: flex; flex-direction: column; gap: 4px; margin: 6px 0; }
.typo-row { display: flex; align-items: center; gap: 6px; padding: 5px 6px; border-radius: var(--radius-sm); border: 1px solid var(--border-subtle); background: var(--bg-input); cursor: pointer; }
.typo-row:hover { background: var(--bg-card-hover); }
.typo-row.selected { border-color: var(--orca-accent-border); background: var(--orca-accent-soft); }
.typo-row.hidden-obj .typo-row-text { opacity: 0.45; }
.typo-row-text { flex: 1; min-width: 0; display: flex; flex-direction: column; font-size: 12px; }
.typo-row-text b { font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.typo-row-text span { color: var(--text-dim); font-size: 11px; }
.typo-icon { border: 0; background: transparent; color: var(--text-muted); cursor: pointer; font-size: 13px; padding: 2px 4px; border-radius: 4px; }
.typo-icon:hover { color: var(--text-main); background: var(--bg-card-hover); }
.typo-state { color: var(--status-warn); font-size: 13px; }
#typo-props { display: flex; flex-direction: column; gap: 7px; }
#typo-props textarea { width: 100%; min-height: 48px; resize: vertical; box-sizing: border-box; background: var(--bg-input); color: var(--text-main); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 6px; font: 13px var(--font-sans); }
#typo-props input[type="number"], #typo-props input[type="text"], #typo-props select { background: var(--bg-input); color: var(--text-main); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 3px 5px; font-size: 12px; min-width: 0; }
#typo-props input[type="number"] { width: 70px; }
.typo-block { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-muted); }
.typo-inline { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12px; color: var(--text-muted); }
.typo-inline > label { flex: 1; min-width: 80px; }
.typo-seg { display: inline-flex; border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); overflow: hidden; flex-wrap: wrap; }
.typo-seg button { border: 0; background: var(--bg-input); color: var(--text-muted); padding: 4px 8px; font-size: 11px; font-weight: 600; cursor: pointer; }
.typo-seg button + button { border-left: 1px solid var(--border-subtle); }
.typo-seg button.active { background: var(--orca-accent); color: #fff; }
.typo-error { color: var(--status-crit); font-size: 12px; margin: 0; }
.typo-warning { color: var(--status-warn); font-size: 12px; margin: 0; }
.typo-details { border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 4px 8px; }
.typo-details > summary { cursor: pointer; font-size: 12px; font-weight: 600; color: var(--text-main); padding: 2px 0; }
.typo-details[open] > summary { margin-bottom: 6px; }
.typo-details > div, .typo-details > label { margin-bottom: 6px; }
.typo-align { display: grid; grid-template-columns: repeat(3, 1fr); gap: 3px; }
.typo-align button, .typo-mini { border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-muted); border-radius: 4px; padding: 3px 4px; font-size: 11px; cursor: pointer; }
.typo-align button:hover, .typo-mini:hover { color: var(--text-main); border-color: var(--orca-accent-border); }
.typo-mini.active { background: var(--orca-accent); color: #fff; border-color: var(--orca-accent); }
.typo-font-btn { flex: 1; text-align: left; border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-main); border-radius: var(--radius-sm); padding: 4px 8px; font-size: 12px; cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
#gl-canvas.typo-placing { cursor: crosshair; }
.typo-modal { position: fixed; inset: 0; z-index: 950; background: rgba(0, 0, 0, 0.45); display: flex; align-items: center; justify-content: center; }
.typo-modal[hidden] { display: none; }
.typo-modal-box { width: min(620px, 94vw); max-height: 86vh; display: flex; flex-direction: column; gap: 8px; background: var(--bg-panel); color: var(--text-main); border: 1px solid var(--border-strong); border-radius: var(--radius-lg); box-shadow: var(--shadow-soft); padding: 12px; }
.typo-modal-head { display: flex; align-items: center; gap: 8px; }
.typo-modal-head b { flex: 1; font-size: 14px; }
#typo-font-search { width: 100%; box-sizing: border-box; background: var(--bg-input); color: var(--text-main); border: 1px solid var(--border-subtle); border-radius: var(--radius-sm); padding: 6px 8px; font-size: 13px; }
.typo-cats { display: flex; gap: 4px; flex-wrap: wrap; }
#typo-font-list { overflow-y: auto; flex: 1; min-height: 200px; display: flex; flex-direction: column; gap: 4px; }
.typo-font-row { display: flex; flex-direction: column; gap: 2px; text-align: left; border: 1px solid var(--border-subtle); background: var(--bg-input); color: var(--text-main); border-radius: var(--radius-sm); padding: 6px 8px; cursor: pointer; }
.typo-font-row:hover { border-color: var(--orca-accent-border); }
.typo-font-row.selected { border-color: var(--orca-accent); background: var(--orca-accent-soft); }
.typo-font-head { display: flex; justify-content: space-between; gap: 8px; font-size: 12px; }
.typo-font-name { font-weight: 600; }
.typo-font-meta { color: var(--text-dim); font-size: 11px; }
.typo-font-svg { width: 100%; height: 34px; }
.typo-font-svg path { fill: var(--text-main); }
.typo-modal-foot { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
.typo-shape-picks { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
.typo-shape-pick { min-width: 30px; font-size: 15px; line-height: 1; padding: 4px 6px; }
__SHAPES_CSS__
.typo-font-note { margin: 6px 0 0; font-size: 11px; opacity: 0.75; line-height: 1.35; }

@media (max-width: 960px) {
  .printer-pill {
    display: none;
  }
  .studio-workspace {
    grid-template-columns: 280px minmax(260px, 1fr) 300px;
  }
}

/* Optional project support stays below the working controls. */
.project-support{flex-shrink:0;margin:0;padding:3px 0 0;text-align:center;line-height:1.5}
.project-support a{display:inline-block;padding:3px 6px;color:var(--text-muted,var(--muted,#b0bac5));font-size:11px;font-weight:400;text-decoration:none;background:none;border:0}
.project-support a:hover{text-decoration:underline}
.project-support a:focus-visible{outline:2px solid currentColor;outline-offset:2px;border-radius:2px}
</style>
    <style>
      /* Preserve the reference page height when fallback font metrics differ. */
      body[data-mode="page"] .studio-header {
        min-height: 43px;
      }
      .box-select {
        width: 100%;
        max-width: 100%;
      }
      .box-pair {
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 7px;
      }
      .box-feature {
        border: 1px solid var(--border-subtle);
        border-radius: var(--radius-sm);
        padding: 7px;
        display: flex;
        flex-direction: column;
        gap: 7px;
      }
      .box-feature-title {
        display: flex;
        align-items: center;
        justify-content: space-between;
      }
      .box-feature .ctrl-num {
        max-width: 100%;
      }
      .box-feature .ctrl-row {
        display: flex;
        flex-direction: column;
        gap: 4px;
      }
      .box-feature-title button {
        padding: 1px 6px;
      }
      .section-hidden {
        display: none;
      }
      .box-style-controls[hidden] { display: none; }
      .box-status-error {
        color: var(--status-crit);
      }
    </style>
    <style id="orca-box-host-adapter">
      /* Orca's late, bare element defaults must not replace the studio tokens.
         Keep this adapter separate from the unchanged canonical design sheet. */
      html[data-theme],
      html[data-theme] body {
        background: var(--bg-app);
        color: var(--text-main);
        font-family: var(--font-sans);
        font-size: 12.5px;
        line-height: 1.4;
      }
      html[data-theme="dark"] {
        --orca-accent: #00a896;
        color-scheme: dark;
      }
      html[data-theme="light"] {
        --orca-accent: #00897b;
        color-scheme: light;
      }
      html[data-theme] :is(h1, h2, h3, h4, h5, h6),
      html[data-theme] .brand-title,
      html[data-theme] .tex-title-wrap {
        color: var(--text-main);
      }
      html[data-theme] :is(input, select, textarea) {
        color: var(--text-main);
      }
      html[data-theme] input[type="range"].orca-slider {
        border: 0;
        padding: 0;
        min-height: 0;
        box-shadow: none;
      }
      html[data-theme] .toggle-switch input {
        border: 0;
        padding: 0;
        min-width: 0;
        min-height: 0;
      }
    </style>
  </head>
  <body data-mode="__INITIAL_MODE__" data-dock-tab="shape">
    <div id="typo-font-browser" class="typo-modal" hidden role="dialog" aria-modal="true">
      <div class="typo-modal-box">
        <div class="typo-modal-head">
          <b data-typo-text="Fonts">Fonts</b>
          <button id="typo-font-close" class="typo-icon" type="button" aria-label="Close">✕</button>
        </div>
        <input id="typo-font-search" type="search" data-typo-placeholder="Search fonts" placeholder="Search fonts" />
        <div class="typo-cats">
          <button class="typo-mini" type="button" data-typo-cat="all" data-typo-text="All">All</button>
          <button class="typo-mini" type="button" data-typo-cat="sans" data-typo-text="Sans">Sans</button>
          <button class="typo-mini" type="button" data-typo-cat="serif" data-typo-text="Serif">Serif</button>
          <button class="typo-mini" type="button" data-typo-cat="monospace" data-typo-text="Mono">Mono</button>
          <button class="typo-mini" type="button" data-typo-cat="display" data-typo-text="Display">Display</button>
          <button class="typo-mini" type="button" data-typo-cat="script" data-typo-text="Decorative">Decorative</button>
          <button class="typo-mini" type="button" data-typo-cat="imported" data-typo-text="Imported">Imported</button>
        </div>
        <div id="typo-font-list"></div>
        <p class="typo-font-note" data-typo-text="To use fonts installed on this computer, add them here (for example your Fonts folder). OrcaSlicer does not let plugins read them directly.">To use fonts installed on this computer, add them here (for example your Fonts folder). OrcaSlicer does not let plugins read them directly.</p>
        <div class="typo-modal-foot">
          <button id="typo-font-import" class="btn btn-soft" type="button" data-typo-text="Import font…">Import font…</button>
          <input id="typo-font-file" type="file" accept=".ttf,.otf,.ttc,.otc" multiple hidden />
          <button id="typo-font-add-folder" class="btn btn-soft" type="button" data-typo-text="Add a font folder…">Add a font folder…</button>
          <input id="typo-font-dir" type="file" webkitdirectory multiple hidden />
          <button id="typo-font-folder" class="btn btn-soft" type="button" data-typo-text="Open fonts folder">Open fonts folder</button>
          <button id="typo-font-rescan" class="btn btn-soft" type="button" data-typo-text="Rescan">Rescan</button>
        </div>
      </div>
    </div>
    <div class="studio-shell">
      <header class="studio-header">
        <div class="brand-group">
          <div class="brand-logo" title="GeekSlicer">
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2.2"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="m3 8 9-5 9 5-9 5Zm0 0v10l9 5 9-5V8M12 13v10" />
            </svg>
          </div>
          <div class="brand-titles">
            <div class="brand-name-row">
              <span class="brand-title">GeekSlicer</span>
              <input
                id="name"
                class="design-name-input"
                type="text"
                maxlength="80"
                value="Caixa de projeto"
                aria-label="Design Name" data-locale-aria="Name" data-locale-aria-pt="Nome"
              />
            </div>
          </div>
          <button
            id="sync"
            type="button"
            class="printer-pill"
            title="Clique para sincronizar impressora ativa do OrcaSlicer" data-locale-title="Sync active printer" data-locale-title-pt="Sincronizar impressora ativa"
          >
            <span class="printer-dot"></span>
            <span id="printer-pill-text" class="printer-pill-text">
              <span id="printer-pill-name" class="printer-pill-name"
                >Generic 3D Printer</span
              >
              <span id="printer-pill-specs" class="printer-pill-specs"
                >· 220×220×250 mm · 0.4mm</span
              >
            </span>
            <span
              id="printer-pill-sync"
              class="printer-pill-sync"
              aria-hidden="true"
              >↻</span
            >
          </button>
        </div>

        <div class="header-actions">
          <button id="undo" class="btn btn-icon" title="Undo (Ctrl+Z)" data-locale-title="Undo" data-locale-title-pt="Desfazer" disabled>
            ↶
          </button>
          <button id="redo" class="btn btn-icon" title="Redo (Ctrl+Y)" data-locale-title="Redo" data-locale-title-pt="Refazer" disabled>
            ↷
          </button>
          __TC_BUTTON__
          __FP_BUTTON__
          <button id="btn-randomize" class="btn btn-soft">
            <span>🎲</span>
            <span data-i18n="btn_surprise">Surpreenda-me</span>
          </button>
          <button id="reset" class="btn btn-icon" title="Reset" data-locale-title="Reset" data-locale-title-pt="Restaurar">↺</button>
          <button id="lang" class="btn btn-icon" title="Português / English" hidden style="display:none">PT</button>
          <select id="lang-select" class="btn" aria-label="Language" data-locale-title="Language" data-locale-title-pt="Idioma" style="width:auto;padding:4px 5px">__BOX_LANGUAGE_OPTIONS__</select>
          <button id="theme" class="btn btn-icon" title="Dark / Light" data-locale-title="Theme" data-locale-title-pt="Tema">
            ☾
          </button>
        </div>
      </header>

      <nav class="dock-tabs" aria-label="Studio Sections" data-locale-aria="Studio sections" data-locale-aria-pt="Seções do estúdio">
        <button class="dock-tab-btn active" data-tab="shape" data-i18n="shape">
          Forma</button
        ><button class="dock-tab-btn" data-tab="textures" data-i18n="features">
          Recursos</button
        ><button class="dock-tab-btn" data-tab="print" data-i18n="manufacture">
          Impressão</button
        ><button class="dock-tab-btn" data-tab="presets" data-i18n="presets">
          Presets
        </button>
      </nav>
      <main class="studio-workspace">
        <section class="col-panel col-left">
          <div class="col-scroll">
            <div id="card-presets" class="studio-card">
              <div class="card-head">
                <span class="card-title" data-i18n="sec_presets"
                  >sec_presets</span
                ><button
                  id="btn-toggle-save-preset"
                  class="btn btn-soft"
                  style="padding: 2px 8px; font-size: 10.5px"
                  data-i18n="btn_save_preset"
                >
                  + Salvar
                </button>
              </div>
              <div id="save-preset-bar" class="save-preset-bar">
                <input
                  id="inp-save-preset-name"
                  class="save-preset-input"
                  type="text"
                  maxlength="64"
                /><button
                  id="savePreset"
                  class="btn btn-accent"
                  data-i18n="save"
                >
                  Salvar
                </button>
              </div>
              <div id="preset-filters" class="preset-filter-row">
                <button
                  class="filter-chip active"
                  data-cat="all"
                  data-i18n="cat_all"
                >
                  Todos</button
                ><button class="filter-chip" data-cat="lip_snap" data-i18n="filterSnap">Snap</button
                ><button class="filter-chip" data-cat="rugged_box" data-i18n="filterRugged">
                  Rugged</button
                ><button class="filter-chip" data-cat="sliding_lid" data-i18n="filterSliding">
                  Sliding</button
                ><button class="filter-chip" data-cat="screw_corner" data-i18n="filterScrew">
                  Screw</button
                ><button class="filter-chip" data-cat="open_bin" data-i18n="openBin">Caixa aberta</button
                ><button class="filter-chip" data-cat="snap_latch" data-i18n="snapLatch">Travas</button
                ><button class="filter-chip" data-cat="stackable_bin" data-i18n="stackableBin">Empilhável</button
                ><button class="filter-chip" data-cat="clamshell_pip" data-i18n="clamshellPip">Articulado PIP</button
                ><button class="filter-chip" data-cat="drawers" data-drawer-text="galleryChip">Drawers</button
                ><button class="filter-chip" data-cat="parts" data-fp-text="Parts">Parts</button
                ><button
                  class="filter-chip"
                  data-cat="user"
                  data-i18n="cat_user"
                >
                  Meus
                </button>
              </div>
              <div id="presets-grid" class="presets-grid"></div>
            </div>
            <div id="card-silhouette" class="studio-card">
              <div class="card-head">
                <span class="card-title" data-i18n="construction"
                  >construction</span
                ><span id="poly-badge" class="card-badge">BOX</span>
              </div>
              <label class="ctrl-row"
                ><span class="ctrl-label" data-i18n="style">style</span
                ><select id="style" class="vp-select box-select">
                  <option value="lip_snap">Lip Snap</option>
                  <option value="rugged_box">Rugged Box</option>
                  <option value="sliding_lid">Sliding Lid</option>
                  <option value="screw_corner">Screw Corner</option>
                  <option value="open_bin" data-i18n="openBin">Caixa aberta</option>
                  <option value="snap_latch" data-i18n="snapLatch">Tampa com travas</option>
                  <option value="stackable_bin" data-i18n="stackableBin">Caixa empilhável</option>
                  <option value="clamshell_pip" data-i18n="clamshellPip">Estojo articulado PIP</option>
                  <option value="drawer_cabinet" data-drawer-text="styleOption">Drawer cabinet</option>
                </select></label
              >
              <div data-slider="width_x" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Largura X"
                    data-en="Width X"
                    >Largura X</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="width_x"
                      type="number"
                      min="20"
                      max="350"
                      step="1"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="width_x"
                  type="range"
                  min="20"
                  max="350"
                  step="1"
                />
              </div>
              <div data-slider="depth_y" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Profundidade Y"
                    data-en="Depth Y"
                    >Profundidade Y</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="depth_y"
                      type="number"
                      min="20"
                      max="350"
                      step="1"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="depth_y"
                  type="range"
                  min="20"
                  max="350"
                  step="1"
                />
              </div>
              <div data-slider="height_z" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Altura Z"
                    data-en="Height Z"
                    >Altura Z</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="height_z"
                      type="number"
                      min="10"
                      max="250"
                      step="1"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="height_z"
                  type="range"
                  min="10"
                  max="250"
                  step="1"
                />
              </div>
              <div data-slider="corner_radius" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Raio de canto"
                    data-en="Corner radius"
                    >Raio de canto</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="corner_radius"
                      type="number"
                      min="0.8"
                      max="30"
                      step="0.2"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="corner_radius"
                  type="range"
                  min="0.8"
                  max="30"
                  step="0.2"
                />
              </div>
              <div class="ctrl-row drawer-cabinet-only drawer-toggle-row">
                <span class="ctrl-label" data-drawer-text="stackable">Stackable</span
                ><label class="toggle-switch"
                  ><input id="drawer_stackable" type="checkbox" data-drawer="stackable" /><span class="toggle-track"></span
                ></label>
              </div>
              <div class="ctrl-row">
                <div class="ctrl-top">
                  <span class="ctrl-label" data-i18n="open">Abrir</span
                  ><span class="ctrl-val-wrap"
                    ><span id="openValue" class="ctrl-num">25%</span></span
                  >
                </div>
                <input
                  id="open"
                  class="orca-slider"
                  type="range"
                  min="0"
                  max="100"
                  value="25"
                />
              </div>
              <div class="curve-editor-wrap">
                <canvas id="curve-canvas" width="500" height="330"></canvas>
                <div class="curve-overlay-bar">
                  <span id="curve-coord-readout" class="curve-coord-readout"
                    >X/Y · mm</span
                  ><button
                    id="addPost"
                    class="btn"
                    style="padding: 2px 6px; font-size: 10px"
                  >
                    + PCB
                  </button>
                </div>
              </div>
              <div class="curve-hint" data-i18n="planHelp"></div>
            </div>
            <div id="card-resolution" class="studio-card">
              <div class="card-head">
                <span class="card-title" data-i18n="quality">quality</span>
              </div>
              <label class="ctrl-row"
                ><span class="ctrl-label" data-i18n="quality">quality</span
                ><select id="quality" class="vp-select box-select">
                  <option value="standard" data-i18n="qualityStandard">Standard</option>
                  <option value="fine" data-i18n="qualityFine">Fine</option>
                </select></label
              >
              <p id="surface" class="helper-note"></p>
            </div>
          </div>
        </section>
        <section class="viewport-col">
          <canvas id="gl-canvas"></canvas>
          <canvas id="vp-caliper-canvas"></canvas>

          <!-- Top-Left Material & View Controls -->
          <div class="vp-toolbar-left">
            <select id="sel-material" class="vp-select" aria-label="Material" data-locale-aria="Material">
              <option value="emerald_silk" data-i18n="mat_emerald">
                Seda Esmeralda Orca
              </option>
              <option value="terracotta" data-i18n="mat_terracotta">
                Cerâmica Terracota
              </option>
              <option value="matte_ceramic" data-i18n="mat_white">
                Porcelana Branca Mate
              </option>
              <option value="copper_bronze" data-i18n="mat_copper">
                Bronze Cobre Escovado
              </option>
              <option value="xray" data-i18n="mat_xray">
                🔬 Raio-X / Parede (Translúcido)
              </option>
              <option value="heatmap" data-i18n="mat_heatmap">
                Mapa de Overhang (°)
              </option>
            </select>
            <button class="vp-chip" data-typo-add data-locale-title="Add text" data-locale-title-pt="Adicionar texto" aria-label="Add text" data-locale-aria="Add text" data-locale-aria-pt="Adicionar texto">Aa</button>
            <button id="xray" class="vp-chip vp-chip-xray" data-i18n="vp_xray">
              🔬 Raio-X / Parede
            </button>
            <button
              id="btn-vp-calipers"
              class="vp-chip"
              data-i18n="vp_calipers"
            >
              📏 Cotas mm
            </button>
            <button id="btn-vp-heatmap" class="vp-chip" data-i18n="vp_heatmap">
              🔥 Overhang
            </button>
            <button id="btn-vp-wire" class="vp-chip" data-i18n="vp_wire">
              ⌗ Malha
            </button>
            <button id="play" class="vp-chip" title="Animate lid" data-locale-title="Animate lid" data-locale-title-pt="Animar tampa">▶</button>
            <button id="btn-vp-spin" class="vp-chip" title="Auto-Rotate" data-locale-title="Auto-Rotate" data-locale-title-pt="Rotação automática">
              ⟳
            </button>
          </div>

          <!-- Out-of-bed live warning -->
          <div id="bed-alert-banner" class="bed-alert-banner">
            <span>⚠</span>
            <span id="bed-alert-text"
              >Dimensões excedem o volume da impressora!</span
            >
            <button
              id="btn-fit-to-printer"
              style="display: none"
              type="button"
              class="bed-fit-btn"
              data-i18n="btn_fit_printer"
            >
              Ajustar à Mesa
            </button>
          </div>

          <!-- Top-Right Live Printability & Dimensions HUD -->
          <aside id="vp-hud-right" class="vp-hud-right vp-glass">
            <div class="hud-title-row">
              <span data-i18n="hud_title">Printabilidade</span>
              <span id="hud-status-pill" class="hud-status-pill ok">OK</span>
            </div>
            <div class="hud-grid">
              <div class="hud-metric">
                <span class="hud-metric-k" data-i18n="hud_wall_floor"
                  >Parede / Fundo</span
                >
                <span id="hud-wall-floor" class="hud-metric-v">—</span>
              </div>
              <div class="hud-metric">
                <span class="hud-metric-k" data-i18n="hud_mouth_hole"
                  >Folga por lado</span
                >
                <span id="hud-clearance" class="hud-metric-v">—</span>
              </div>
              <div class="hud-metric">
                <span class="hud-metric-k" data-i18n="hud_dims"
                  >Dimensões (mm)</span
                >
                <span id="hud-dims" class="hud-metric-v">—</span>
              </div>
              <div class="hud-metric">
                <span class="hud-metric-k" data-i18n="hud_overhang"
                  >Overhang Máx</span
                >
                <span id="hud-overhang" class="hud-metric-v">—</span>
              </div>
              <div class="hud-metric">
                <span class="hud-metric-k" data-i18n="hud_weight"
                  >Volume sólido</span
                >
                <span id="volume" class="hud-metric-v">—</span>
              </div>
              <div class="hud-metric">
                <span class="hud-metric-k" data-i18n="hud_Tris"
                  >Triângulos</span
                >
                <span id="triangles" class="hud-metric-v">—</span>
              </div>
            </div>
            <div id="xray-legend" class="heatmap-legend">
              <span
                ><i class="legend-swatch" style="background: #0fd6c2"></i
                ><span data-i18n="leg_outer">Externa</span></span
              >
              <span
                ><i class="legend-swatch" style="background: #ff8c38"></i
                ><span data-i18n="leg_inner">Cavidade &amp; Fundo</span></span
              >
            </div>
            <div id="heatmap-legend" class="heatmap-legend">
              <span
                ><i class="legend-swatch" style="background: #00c853"></i
                >≤45°</span
              >
              <span
                ><i class="legend-swatch" style="background: #ffb300"></i
                >45–55°</span
              >
              <span
                ><i class="legend-swatch" style="background: #ff3d00"></i
                >&gt;55°</span
              >
            </div>
            <div
              id="status"
              class="helper-note"
              role="status"
              aria-live="polite"
            ></div>
            <div id="hud-warnings" class="hud-warnings"></div>
          </aside>

          <!-- Camera Preset Pills -->
          <div class="vp-cam-bar">
            <button class="vp-chip" data-cam="iso">Iso</button>
            <button class="vp-chip" data-cam="front" data-i18n="cam_front">
              Frente
            </button>
            <button class="vp-chip" data-cam="top" data-i18n="cam_top">
              Topo
            </button>
            <button class="vp-chip" data-cam="bottom" data-i18n="cam_bottom">
              Base
            </button>
            <button
              class="vp-chip"
              id="home"
              data-cam="fit"
              data-i18n="cam_fit"
            >
              Enquadrar
            </button>
            <button
              class="vp-chip divider-pencil"
              id="vp-divider-pencil"
              type="button"
              aria-pressed="false"
            >
              ✎ <span data-divider-text="draw">Draw</span>
            </button>
          </div>

          <!-- Bottom Dual Section Inspector Slider (Vertical Profile Y + Horizontal Plan Slice Z) -->
          <div class="vp-cut-bar vp-glass">
            <div
              class="vp-cut-modes"
              role="group"
              aria-label="Section Cut Mode"
            >
              <button
                id="btn-cut-mode-y"
                class="vp-cut-mode-btn active"
                data-i18n="vp_cut_y"
              >
                ✂ Corte Vertical (Perfil Y)
              </button>
              <button
                id="btn-cut-mode-z"
                class="vp-cut-mode-btn"
                data-i18n="vp_cut_z"
              >
                💿 Fatia Horizontal Z (Planta 5%–100%)
              </button>
            </div>
            <input
              id="cut"
              class="orca-slider"
              type="range"
              min="0"
              max="100"
              step="1"
              value="0"
            />
            <span
              id="lbl-cross-cut"
              class="ctrl-num"
              style="width: 62px; text-align: center"
              >Off</span
            >
            <button
              id="btn-cut-half"
              class="btn"
              style="padding: 3px 7px; font-size: 10.5px"
            >
              50%
            </button>
            <button
              id="btn-cut-off" data-i18n="off"
              class="btn"
              style="padding: 3px 7px; font-size: 10.5px"
            >
              Off
            </button>
          </div>
        </section>

        <section class="col-panel col-right">
          <div class="col-scroll">
            <div id="card-print-mode" class="studio-card">
              <div class="card-head">
                <span class="card-title" data-i18n="wall">wall</span
                ><span id="wall-mode-badge" class="card-badge">mm</span>
              </div>
              <div data-slider="wall_thickness" class="ctrl-row">
                <label class="ctrl-top"
                  ><span class="ctrl-label" data-pt="Parede" data-en="Wall"
                    >Parede</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="wall_thickness"
                      type="number"
                      min="1.2"
                      max="12"
                      step="0.2"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="wall_thickness"
                  type="range"
                  min="1.2"
                  max="12"
                  step="0.2"
                />
              </div>
              <div data-slider="floor_thickness" class="ctrl-row">
                <label class="ctrl-top"
                  ><span class="ctrl-label" data-pt="Fundo" data-en="Floor"
                    >Fundo</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="floor_thickness"
                      type="number"
                      min="1.2"
                      max="12"
                      step="0.2"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="floor_thickness"
                  type="range"
                  min="1.2"
                  max="12"
                  step="0.2"
                />
              </div>
              <div data-slider="lid_height" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Espessura da tampa"
                    data-en="Lid thickness"
                    >Espessura da tampa</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="lid_height"
                      type="number"
                      min="1.2"
                      max="12"
                      step="0.2"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="lid_height"
                  type="range"
                  min="1.2"
                  max="12"
                  step="0.2"
                />
              </div>
              <div data-slider="rugged_lid_height" class="ctrl-row">
                <label class="ctrl-top"><span class="ctrl-label" data-pt="Altura da tampa" data-en="Lid height">Altura da tampa</span><span class="ctrl-val-wrap"><input class="ctrl-num" data-p="rugged_lid_height" type="number" min="18" max="120" step="1" /><span class="ctrl-unit">mm</span></span></label>
                <input class="orca-slider" data-param-range="rugged_lid_height" type="range" min="18" max="120" step="1" />
              </div>
              <div data-slider="fit_clearance" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Folga por lado"
                    data-en="Clearance per side"
                    >Folga por lado</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="fit_clearance"
                      type="number"
                      min="0.1"
                      max="0.4"
                      step="0.01"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="fit_clearance"
                  type="range"
                  min="0.1"
                  max="0.4"
                  step="0.01"
                />
              </div>
              <div id="wall-preset-chips" class="wall-preset-row">
                <button class="wall-chip" data-wall-preset="1.2">1.2 mm</button
                ><button class="wall-chip" data-wall-preset="2.4">2.4 mm</button
                ><button class="wall-chip" data-wall-preset="4">4 mm</button
                ><button class="wall-chip" data-wall-preset="8">8 mm</button>
              </div>
              <div id="wall-perim-hint" class="wall-perim-hint"></div>
            </div>
            <div id="card-textures" class="studio-card">
              <div class="card-head">
                <span class="card-title" data-i18n="features">features</span>
              </div>
              <div class="tex-card expanded">
                <div class="tex-head">
                  <span class="tex-title-wrap" data-i18n="pcb">PCB</span>
                </div>
                <div class="tex-body" id="posts"></div>
              </div>
              <div class="tex-card expanded">
                <div class="tex-head">
                  <span class="tex-title-wrap" data-i18n="ports">Recortes</span
                  ><button
                    id="addPort"
                    class="btn btn-soft"
                    style="padding: 2px 6px"
                  >
                    + USB-C
                  </button>
                </div>
                <div class="tex-body" id="ports"></div>
              </div>
              <div class="tex-card expanded" id="dividers-card">
                <div class="tex-head">
                  <span class="tex-title-wrap" data-i18n="dividers"
                    >Divisórias</span
                  ><button
                    id="divider-pencil"
                    class="btn btn-soft divider-pencil"
                    type="button"
                    aria-pressed="false"
                    style="padding: 2px 6px"
                  >
                    ✎ <span data-divider-text="draw">Draw</span>
                  </button>
                </div>
                <div class="tex-body">
                  <div class="divider-count-row">
                    <span class="ctrl-label" data-divider-text="countX">Compartments along X</span
                    ><span class="divider-stepper"
                      ><button class="btn btn-soft" type="button" data-divider-step="dividers_x" data-delta="-1">−</button
                      ><output id="divider-count-x">1</output
                      ><button class="btn btn-soft" type="button" data-divider-step="dividers_x" data-delta="1">+</button></span
                    >
                  </div>
                  <div class="divider-chips" id="divider-chips-x"></div>
                  <div class="divider-count-row">
                    <span class="ctrl-label" data-divider-text="countY">Compartments along Y</span
                    ><span class="divider-stepper"
                      ><button class="btn btn-soft" type="button" data-divider-step="dividers_y" data-delta="-1">−</button
                      ><output id="divider-count-y">1</output
                      ><button class="btn btn-soft" type="button" data-divider-step="dividers_y" data-delta="1">+</button></span
                    >
                  </div>
                  <div class="divider-chips" id="divider-chips-y"></div>
                  <div class="divider-actions">
                    <button id="divider-clear" class="btn btn-soft" type="button" style="padding: 2px 8px" data-divider-text="clear">Clear</button>
                  </div>
                  <p class="helper-note" data-divider-text="help"></p>
                  <label class="ctrl-row"
                    ><span class="ctrl-label" data-i18n="dividerX"></span
                    ><input
                      id="dividers_x"
                      class="save-preset-input"
                      placeholder="-20, 20" /></label
                  ><label class="ctrl-row"
                    ><span class="ctrl-label" data-i18n="dividerY"></span
                    ><input
                      id="dividers_y"
                      class="save-preset-input"
                      placeholder="0"
                  /></label>
                </div>
              </div>
            </div>
            <div id="card-typography" class="studio-card">
              <div class="card-head">
                <span class="card-title"><span data-typo-text="Typography &amp; Graphics">Typography &amp; Graphics</span><span id="typo-count" class="typo-count">0</span></span>
                <span class="typo-inline"><button id="typo-add" class="btn btn-soft" style="padding: 2px 8px" >+ <span data-typo-text="Add text">Add text</span></button><button id="typo-add-shape" class="btn btn-soft" style="padding: 2px 8px" >+ <span data-typo-text="Add shape">Add shape</span></button></span>
              </div>
              <div id="typo-list"></div>
              <div id="typo-props"></div>
            </div>
            <div id="card-organization" class="studio-card">
              <div class="card-head">
                <span class="card-title" data-tray-title data-locale-ui="Internal Organization">Internal Organization</span
                ><label class="org-head-toggle"
                  ><input id="org-enabled" type="checkbox" /><span data-tray-text="enable">Suspended removable trays</span></label
                >
              </div>
              <div id="org-body" hidden></div>
            </div>
            <div id="card-drawers" class="studio-card" hidden>
              <div class="card-head">
                <span class="card-title" data-drawer-text="cardTitle">Drawers</span>
              </div>
              <p class="helper-note" data-drawer-text="intro"></p>
              <div id="drawer-controls">
                    <div class="drawer-subhead" data-drawer-text="layoutHead"></div>
                    <div class="divider-count-row"><span class="ctrl-label" data-drawer-text="rowsLabel"></span><span class="divider-stepper"><button class="btn btn-soft" type="button" data-drawer-grid="rows" data-delta="-1">−</button><output id="drawer-rows">1</output><button class="btn btn-soft" type="button" data-drawer-grid="rows" data-delta="1">+</button></span></div>
                    <div class="divider-count-row"><span class="ctrl-label" data-drawer-text="columnsLabel"></span><span class="divider-stepper"><button class="btn btn-soft" type="button" data-drawer-grid="columns" data-delta="-1">−</button><output id="drawer-columns">1</output><button class="btn btn-soft" type="button" data-drawer-grid="columns" data-delta="1">+</button></span></div>
                    <svg id="drawer-front-view" class="drawer-front-view" viewBox="0 0 100 60" role="group"></svg>
                    <div id="drawer-rows-editor"></div>
                    <div class="divider-actions"><button id="drawer-add-row" class="btn btn-soft" type="button" data-drawer-text="addRow"></button><button id="drawer-even" class="btn btn-soft" type="button" data-drawer-text="evenly"></button></div>
                    <p class="helper-note" data-drawer-text="layoutHelp"></p>
                    <label class="ctrl-row"><span class="ctrl-label" data-drawer-text="previewDrawer"></span><select id="drawer-preview-select" class="vp-select box-select"></select></label>
                    <div class="drawer-subhead" data-drawer-text="mechanismHead"></div>
                    <label class="ctrl-row"><span class="ctrl-label" data-drawer-text="mechanism"></span><select class="vp-select box-select" data-drawer="mechanism"><option value="side_rails" data-drawer-text="opt_side_rails"></option></select></label>
                    <label class="ctrl-row"><span class="ctrl-label" data-drawer-text="clearance_profile"></span><select class="vp-select box-select" data-drawer="clearance_profile"><option value="pla" data-drawer-text="opt_pla"></option><option value="petg" data-drawer-text="opt_petg"></option><option value="abs" data-drawer-text="opt_abs"></option><option value="custom" data-drawer-text="opt_custom"></option></select></label>
                    <div class="ctrl-row" data-drawer-slider="running_clearance"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="running_clearance"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="running_clearance" type="number" min="0.1" max="1" step="0.05" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="running_clearance" type="range" min="0.1" max="1" step="0.05" /></div>
                    <div class="ctrl-row" data-drawer-slider="rail_engagement"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="rail_engagement"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="rail_engagement" type="number" min="0.8" max="4" step="0.1" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="rail_engagement" type="range" min="0.8" max="4" step="0.1" /></div>
                    <div class="ctrl-row" data-drawer-slider="rail_height"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="rail_height"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="rail_height" type="number" min="3" max="16" step="0.5" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="rail_height" type="range" min="3" max="16" step="0.5" /></div>
                    <div class="drawer-subhead" data-drawer-text="geometryHead"></div>
                    <div class="ctrl-row" data-drawer-slider="wall_thickness"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="wall_thickness"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="wall_thickness" type="number" min="0.8" max="6" step="0.1" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="wall_thickness" type="range" min="0.8" max="6" step="0.1" /></div>
                    <div class="ctrl-row" data-drawer-slider="floor_thickness"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="floor_thickness"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="floor_thickness" type="number" min="0.6" max="6" step="0.1" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="floor_thickness" type="range" min="0.6" max="6" step="0.1" /></div>
                    <div class="ctrl-row" data-drawer-slider="corner_radius"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="corner_radius"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="corner_radius" type="number" min="0" max="15" step="0.5" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="corner_radius" type="range" min="0" max="15" step="0.5" /></div>
                    <div class="ctrl-row" data-drawer-slider="front_thickness"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="front_thickness"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="front_thickness" type="number" min="2" max="12" step="0.5" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="front_thickness" type="range" min="2" max="12" step="0.5" /></div>
                    <div class="drawer-subhead" data-drawer-text="stopsHead"></div>
                    <label class="ctrl-row"><span class="ctrl-label" data-drawer-text="front_stop"></span><select class="vp-select box-select" data-drawer="front_stop"><option value="removable" data-drawer-text="opt_removable"></option><option value="none" data-drawer-text="opt_none"></option></select></label>
                    <div class="ctrl-row" data-drawer-slider="max_travel"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="max_travel"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="max_travel" type="number" min="0" max="400" step="1" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="max_travel" type="range" min="0" max="300" step="1" /></div>
                    <div class="drawer-subhead" data-drawer-text="compartmentsHead"></div>
                    <div class="ctrl-row" data-drawer-slider="compartments_x"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="compartments_x"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="compartments_x" type="number" min="1" max="6" step="1" /></span></label><input class="orca-slider" data-drawer-range="compartments_x" type="range" min="1" max="6" step="1" /></div>
                    <div class="ctrl-row" data-drawer-slider="compartments_y"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="compartments_y"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="compartments_y" type="number" min="1" max="6" step="1" /></span></label><input class="orca-slider" data-drawer-range="compartments_y" type="range" min="1" max="6" step="1" /></div>
                    <div class="drawer-subhead" data-drawer-text="handleHead"></div>
                    <label class="ctrl-row"><span class="ctrl-label" data-drawer-text="handle"></span><select class="vp-select box-select" data-drawer="handle"><option value="pull" data-drawer-text="opt_pull"></option><option value="recessed" data-drawer-text="opt_recessed"></option><option value="notch" data-drawer-text="opt_notch"></option><option value="none" data-drawer-text="opt_none"></option></select></label>
                    <div class="ctrl-row" data-drawer-slider="handle_width"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="handle_width"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="handle_width" type="number" min="8" max="200" step="1" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="handle_width" type="range" min="8" max="150" step="1" /></div>
                    <div class="ctrl-row" data-drawer-slider="handle_height"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="handle_height"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="handle_height" type="number" min="4" max="60" step="1" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="handle_height" type="range" min="4" max="60" step="1" /></div>
                    <div class="ctrl-row" data-drawer-slider="handle_depth"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="handle_depth"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="handle_depth" type="number" min="1" max="8" step="0.5" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="handle_depth" type="range" min="1" max="8" step="0.5" /></div>
                    <div class="ctrl-row" data-drawer-slider="pull_projection"><label class="ctrl-top"><span class="ctrl-label" data-drawer-text="pull_projection"></span><span class="ctrl-val-wrap"><input class="ctrl-num" data-drawer="pull_projection" type="number" min="3" max="20" step="0.5" /><span class="ctrl-unit">mm</span></span></label><input class="orca-slider" data-drawer-range="pull_projection" type="range" min="3" max="20" step="0.5" /></div>
                    <p id="drawer-report" class="helper-note" aria-live="polite"></p>
              </div>
            </div>
            __MOUNT_CARD__
            <div id="card-envelope" class="studio-card">
              <div class="card-head">
                <span class="card-title" data-i18n="connections">Encaixes & alças</span>
              </div>
              <div data-slider="lip_depth" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Profundidade de encaixe"
                    data-en="Locating skirt depth"
                    >Profundidade de encaixe</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="lip_depth"
                      type="number"
                      min="3"
                      max="10"
                      step="0.5"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="lip_depth"
                  type="range"
                  min="3"
                  max="10"
                  step="0.5"
                />
              </div>
              <div class="rugged">
                <p class="helper-note" data-pt="SnapLock: dobradiça traseira de encaixe e duas travas articuladas na tampa. Sem pinos soltos." data-en="SnapLock: snap-assembled rear hinge and two latches pivoting on the lid. No loose pins."></p>
                <p class="helper-note" data-pt="A folga amplia os bolsões das orelhas, preservando a parede de apoio. O aro em V mantém contato nominal." data-en="Clearance enlarges the ear recesses while retaining the backing wall. The V rim keeps nominal contact."></p>
                <p id="rugged-motion-phase" class="helper-note" aria-live="polite" hidden></p>
              </div>
                <div data-slider="hinge_pin_diameter" class="ctrl-row">
                  <label class="ctrl-top"
                    ><span
                      class="ctrl-label"
                      data-pt="Diâmetro do pino"
                      data-en="Pin diameter"
                      >Diâmetro do pino</span
                    ><span class="ctrl-val-wrap"
                      ><input
                        class="ctrl-num"
                        data-p="hinge_pin_diameter"
                        type="number"
                        min="2"
                        max="6"
                        step="0.2"
                      /><span class="ctrl-unit">mm</span></span
                    ></label
                  ><input
                    class="orca-slider"
                    data-param-range="hinge_pin_diameter"
                    type="range"
                    min="2"
                    max="6"
                    step="0.2"
                  />
                </div>

              <div class="screw">
                <label class="ctrl-row"
                  ><span class="ctrl-label" data-i18n="screw">screw</span
                  ><select id="screw_size" class="vp-select box-select">
                    <option value="M2">M2</option>
                    <option value="M2.5">M2.5</option>
                    <option value="M3">M3</option>
                  </select></label
                >
              </div>
<div id="open-bin-handles" class="ctrl-row box-style-controls" hidden>
  <div class="switch-row">
    <span class="ctrl-label" data-i18n="handles">Alças de mão</span
    ><label class="toggle-switch"
      ><input id="handles_enabled" type="checkbox" /><span
        class="toggle-track"
      ></span
    ></label>
  </div>
  <label class="ctrl-row"
    ><span class="ctrl-label" data-i18n="handleFaces">Par de faces</span
    ><select id="handle_faces" class="vp-select box-select">
      <option value="left_right" data-i18n="leftRight">
        Esquerda / direita
      </option>
      <option value="front_back" data-i18n="frontBack">Frente / trás</option>
    </select></label
  >
  <div data-slider="handle_width" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Largura útil da alça"
        data-en="Grip clear width"
        >Largura útil da alça</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="handle_width"
          type="number"
          min="12"
          max="160"
          step="1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="handle_width"
      type="range"
      min="12"
      max="160"
      step="1"
    />
  </div>
  <div data-slider="handle_height" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Altura útil da alça"
        data-en="Grip clear height"
        >Altura útil da alça</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="handle_height"
          type="number"
          min="6"
          max="40"
          step="1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="handle_height"
      type="range"
      min="6"
      max="40"
      step="1"
    />
  </div>
  <div data-slider="handle_top_margin" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Distância ao topo"
        data-en="Distance from top"
        >Distância ao topo</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="handle_top_margin"
          type="number"
          min="3"
          max="40"
          step="1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="handle_top_margin"
      type="range"
      min="3"
      max="40"
      step="1"
    />
  </div>
</div>
<div id="snap-latch-options" class="ctrl-row box-style-controls" hidden>
  <div data-slider="lid_wall_height" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Profundidade de encaixe da tampa"
        data-en="Lid skirt depth"
        >Profundidade de encaixe da tampa</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="lid_wall_height"
          type="number"
          min="3"
          max="25"
          step="1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="lid_wall_height"
      type="range"
      min="3"
      max="25"
      step="1"
    />
  </div>
  <div data-slider="latch_width" class="ctrl-row">
    <label class="ctrl-top"
      ><span class="ctrl-label" data-pt="Largura da trava" data-en="Latch width"
        >Largura da trava</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="latch_width"
          type="number"
          min="8"
          max="30"
          step="1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="latch_width"
      type="range"
      min="8"
      max="30"
      step="1"
    />
  </div>
  <div data-slider="latch_thickness" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Espessura do fecho"
        data-en="Latch body thickness"
        >Espessura do fecho</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="latch_thickness"
          type="number"
          min="1.2"
          max="4"
          step="0.1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="latch_thickness"
      type="range"
      min="1.2"
      max="4"
      step="0.1"
    />
  </div>
  <div data-slider="latch_retention" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Engate do gancho"
        data-en="Hook engagement"
        >Engate do gancho</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="latch_retention"
          type="number"
          min="0.2"
          max="1.2"
          step="0.05"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="latch_retention"
      type="range"
      min="0.2"
      max="1.2"
      step="0.05"
    />
  </div>
  <div data-slider="latch_pivot_diameter" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Diâmetro do pivô do fecho"
        data-en="Latch pivot diameter"
        >Diâmetro do pivô do fecho</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="latch_pivot_diameter"
          type="number"
          min="2.4"
          max="4"
          step="0.1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="latch_pivot_diameter"
      type="range"
      min="2.4"
      max="4"
      step="0.1"
    />
  </div>
  <p class="helper-note" data-i18n="twoLatches">
    Duas travas articuladas na base, com pega e gancho. Solte as travas antes de
    retirar a tampa.
  </p>
  <p id="latch-motion-phase" class="helper-note" aria-live="polite" hidden></p>
</div>
<div data-slider="snap_retention" class="ctrl-row">
  <label class="ctrl-top"
    ><span
      class="ctrl-label"
      data-pt="Retenção do encaixe"
      data-en="Snap interference"
      >Retenção do encaixe</span
    ><span class="ctrl-val-wrap"
      ><input
        class="ctrl-num"
        data-p="snap_retention"
        type="number"
        min="0.03"
        max="0.30"
        step="0.01"
      /><span class="ctrl-unit">mm</span></span
    ></label
  ><input
    class="orca-slider"
    data-param-range="snap_retention"
    type="range"
    min="0.03"
    max="0.30"
    step="0.01"
  />
</div>
<div id="stackable-bin-options" class="ctrl-row box-style-controls" hidden>
  <div data-slider="front_access_width" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Largura da abertura frontal"
        data-en="Front access width"
        >Largura da abertura frontal</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="front_access_width"
          type="number"
          min="12"
          max="300"
          step="1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="front_access_width"
      type="range"
      min="12"
      max="300"
      step="1"
    />
  </div>
  <div data-slider="front_access_drop" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Rebaixo frontal a partir do topo"
        data-en="Front opening drop from top"
        >Rebaixo frontal a partir do topo</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="front_access_drop"
          type="number"
          min="4"
          max="150"
          step="1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="front_access_drop"
      type="range"
      min="4"
      max="150"
      step="1"
    />
  </div>
  <div data-slider="stack_foot_height" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Altura do pé de empilhamento"
        data-en="Stacking foot height"
        >Altura do pé de empilhamento</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="stack_foot_height"
          type="number"
          min="1"
          max="5"
          step="0.1"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="stack_foot_height"
      type="range"
      min="1"
      max="5"
      step="0.1"
    />
  </div>
  <div data-slider="stack_clearance" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Folga por lado para empilhar"
        data-en="Stacking clearance per side"
        >Folga por lado para empilhar</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="stack_clearance"
          type="number"
          min="0.1"
          max="0.8"
          step="0.05"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="stack_clearance"
      type="range"
      min="0.1"
      max="0.8"
      step="0.05"
    />
  </div>
  <p class="helper-note" data-i18n="stackingFamily">
    A altura total inclui o pé. Para empilhar alturas diferentes, mantenha as
    dimensões X/Y, cantos, paredes e encaixes iguais.
  </p>
</div>
<div id="clamshell-pip-options" class="ctrl-row box-style-controls" hidden>
  <div data-slider="pip_clearance" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Folga da dobradiça PIP"
        data-en="PIP hinge clearance"
        >Folga da dobradiça PIP</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="pip_clearance"
          type="number"
          min="0.2"
          max="0.6"
          step="0.05"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="pip_clearance"
      type="range"
      min="0.2"
      max="0.6"
      step="0.05"
    />
  </div>
  <div data-slider="hinge_separation" class="ctrl-row">
    <label class="ctrl-top"
      ><span
        class="ctrl-label"
        data-pt="Afastamento da articulação"
        data-en="Hinge separation"
        >Afastamento da articulação</span
      ><span class="ctrl-val-wrap"
        ><input
          class="ctrl-num"
          data-p="hinge_separation"
          type="number"
          min="4"
          max="12"
          step="0.5"
        /><span class="ctrl-unit">mm</span></span
      ></label
    ><input
      class="orca-slider"
      data-param-range="hinge_separation"
      type="range"
      min="4"
      max="12"
      step="0.5"
    />
  </div>
  <p id="clamshell-closed-height" class="helper-note"></p>
  <p
    id="clamshell-feature-warning"
    class="helper-note warn"
    data-i18n="clamshellFeatures"
    hidden
  >
    Remova acessórios incompatíveis.
  </p>
</div>
<p id="pipNote" class="helper-note warn"></p>
            </div>
            <div id="card-gardening" class="studio-card">
              <div class="card-head">
                <span class="card-title" data-i18n="manufacture"
                  >manufacture</span
                >
              </div>
              <div class="switch-row">
                <span class="ctrl-label" data-i18n="enableGasket"
                  >enableGasket</span
                ><label class="toggle-switch"
                  ><input id="gasket_enabled" type="checkbox" /><span
                    class="toggle-track"
                  ></span
                ></label>
              </div>
              <div data-slider="gasket_width" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Largura do canal TPU"
                    data-en="TPU channel width"
                    >Largura do canal TPU</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="gasket_width"
                      type="number"
                      min="0.6"
                      max="2"
                      step="0.1"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="gasket_width"
                  type="range"
                  min="0.6"
                  max="2"
                  step="0.1"
                />
              </div>
              <div data-slider="gasket_depth" class="ctrl-row">
                <label class="ctrl-top"
                  ><span
                    class="ctrl-label"
                    data-pt="Profundidade do canal"
                    data-en="Channel depth"
                    >Profundidade do canal</span
                  ><span class="ctrl-val-wrap"
                    ><input
                      class="ctrl-num"
                      data-p="gasket_depth"
                      type="number"
                      min="0.5"
                      max="2"
                      step="0.1"
                    /><span class="ctrl-unit">mm</span></span
                  ></label
                ><input
                  class="orca-slider"
                  data-param-range="gasket_depth"
                  type="range"
                  min="0.5"
                  max="2"
                  step="0.1"
                />
              </div>
              <div class="switch-row">
                <span class="ctrl-label" data-i18n="auto">auto</span
                ><label class="toggle-switch"
                  ><input id="auto_configure_slicer" type="checkbox" /><span
                    class="toggle-track"
                  ></span
                ></label>
              </div>
              <label class="ctrl-row"
                ><span class="ctrl-label" data-i18n="manufacture"
                  >manufacture</span
                ><select id="target" class="vp-select box-select">
                  <option value="base_and_lid">base_and_lid</option>
                  <option value="base_only">base_only</option>
                  <option value="lid_only">lid_only</option>
                  <option value="gasket">gasket</option>
                  <option value="fit_test_kit">fit_test_kit</option>
                  <option value="full_suite">full_suite</option>
                </select></label
              >
              <p class="helper-note" data-i18n="printHelp"></p>
            </div>
          </div>
          <!-- Wide Mode Sticky Action Footer -->
          <footer class="action-footer">
            <button class="btn-hero" id="send" data-action="send_to_plater">
              <span>🚀</span>
              <span data-i18n="btn_send_plater"
                >Enviar para a Mesa do OrcaSlicer</span
              >
            </button>
            <div class="export-btn-row">
              <button class="btn" id="mf" data-action="export_3mf">
                💾 <span data-i18n="btn_exp_3mf">Exportar .3MF</span>
              </button>
              <button class="btn" id="stl" data-action="export_stl">
                📐 <span data-i18n="btn_exp_stl">Exportar .STL</span>
              </button>
              <button class="btn" id="solidcraft" data-action="export_solidcraft">
                📝 <span data-i18n="btn_exp_solidcraft">SolidCraft (editável)</span>
              </button>
              <button class="btn" id="fusion" data-action="export_fusion">
                📝 <span data-i18n="btn_exp_fusion">Fusion (editável)</span>
              </button>
              <button
                class="btn btn-icon"
                id="folder"
                data-action="open_folder"
                title="Open Exports Folder"
              >
                📂
              </button>
            </div>
          <div class="project-support"><a href="https://buymeacoffee.com/victorfernande" target="_blank" rel="noopener noreferrer" data-i18n="Support this project" onclick="if(window.orca?.postMessage){event.preventDefault();window.orca.postMessage({type:'open_support',action:'open_support'});}else if(window.chrome?.webview?.postMessage){event.preventDefault();window.chrome.webview.postMessage({type:'open_support',action:'open_support'});}else if(window.wx?.postMessage){event.preventDefault();window.wx.postMessage(JSON.stringify({type:'open_support',action:'open_support'}));}">Apoiar este projeto</a></div>
          <div class="project-support project-credit"><a href="https://github.com/victorFernande/orca-box-generator" target="_blank" rel="noopener noreferrer" data-i18n="forkCredit" onclick="if(window.orca?.postMessage){event.preventDefault();window.orca.postMessage({type:'open_original',action:'open_original'});}else if(window.chrome?.webview?.postMessage){event.preventDefault();window.chrome.webview.postMessage({type:'open_original',action:'open_original'});}else if(window.wx?.postMessage){event.preventDefault();window.wx.postMessage(JSON.stringify({type:'open_original',action:'open_original'}));}">Originalmente um fork do Orca Box Studio</a></div>
</footer>
        </section>
      </main>
      <!-- Compact Dock Mode Sticky Footer -->
      <footer class="action-footer dock-global-footer">
        <button
          class="btn-hero job"
          data-action="send_to_plater"
          style="padding: 8px 10px; font-size: 12px"
        >
          <span>🚀</span>
          <span data-i18n="btn_send_plater"
            >Enviar para a Mesa do OrcaSlicer</span
          >
        </button>
        <div class="export-btn-row">
          <button class="btn job" data-action="export_3mf">💾 .3MF</button>
          <button class="btn job" data-action="export_stl">📐 .STL</button>
          <button class="btn job" data-action="export_solidcraft">📝 SolidCraft</button>
          <button class="btn job" data-action="export_fusion">📝 Fusion</button>
          <button
            class="btn btn-icon"
            data-action="open_folder"
            title="Open Exports Folder"
          >
            📂
          </button>
        </div>
      <div class="project-support"><a href="https://buymeacoffee.com/victorfernande" target="_blank" rel="noopener noreferrer" data-i18n="Support this project" onclick="if(window.orca?.postMessage){event.preventDefault();window.orca.postMessage({type:'open_support',action:'open_support'});}else if(window.chrome?.webview?.postMessage){event.preventDefault();window.chrome.webview.postMessage({type:'open_support',action:'open_support'});}else if(window.wx?.postMessage){event.preventDefault();window.wx.postMessage(JSON.stringify({type:'open_support',action:'open_support'}));}">Apoiar este projeto</a></div>
      <div class="project-support project-credit"><a href="https://github.com/victorFernande/orca-box-generator" target="_blank" rel="noopener noreferrer" data-i18n="forkCredit" onclick="if(window.orca?.postMessage){event.preventDefault();window.orca.postMessage({type:'open_original',action:'open_original'});}else if(window.chrome?.webview?.postMessage){event.preventDefault();window.chrome.webview.postMessage({type:'open_original',action:'open_original'});}else if(window.wx?.postMessage){event.preventDefault();window.wx.postMessage(JSON.stringify({type:'open_original',action:'open_original'}));}">Originalmente um fork do Orca Box Studio</a></div>
</footer>
    </div>
    <div
      id="toast-banner"
      class="toast-banner"
      role="status"
      aria-live="polite"
    ></div>
__TC_DESIGNER__
__FP_DESIGNER__
    <script>
const INITIAL = __BOX_CONTEXT__;
const OFFLINE_LANGUAGES = __BOX_LANGUAGES__;
const OFFLINE_TRANSLATIONS = __BOX_TRANSLATIONS__;
function normalizeLanguage(value, fallback = "pt") {
  const raw = String(value || "").trim().toLowerCase().replace(/_/g, "-").split(".")[0];
  if (!raw) return OFFLINE_LANGUAGES.some(item => item[0] === fallback) ? fallback : "en";
  let code = raw.split("@")[0];
  while (code) {
    if (OFFLINE_LANGUAGES.some(item => item[0] === code)) return code;
    code = code.includes("-") ? code.slice(0, code.lastIndexOf("-")) : "";
  }
  return "en";
}
function localeText(english, portuguese = english, code = null, context = null) {
  const chosen = code || document.documentElement.lang || "pt";
  const contextual = context && OFFLINE_TRANSLATIONS[chosen]?.[context + "::" + english];
  if (contextual) return contextual;
  return OFFLINE_TRANSLATIONS[chosen]?.[english] || (chosen === "pt" ? portuguese : english);
}
// Notifications and errors from Python are English source text, one message per
// line. Packs translate them under "msg::" keys; {name} placeholders match the
// dynamic parts (part numbers, limits) of a line.
function localeMessage(message, code = null) {
  const chosen = code || document.documentElement.lang || "pt";
  const catalog = OFFLINE_TRANSLATIONS[chosen] || {};
  return String(message ?? "")
    .split("\n")
    .map((line) => localeMessageLine(line.trim(), catalog))
    .join("\n");
}
function localeMessageLine(line, catalog) {
  if (!line) return line;
  const exact = catalog["msg::" + line];
  if (exact) return exact;
  for (const [key, text] of Object.entries(catalog)) {
    if (!key.startsWith("msg::") || !key.includes("{")) continue;
    const names = [];
    const pattern = key
      .slice(5)
      .split(/\{(\w+)\}/)
      .map((part, index) =>
        index % 2
          ? (names.push(part), "(.+?)")
          : part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"),
      )
      .join("");
    const match = new RegExp("^" + pattern + "$").exec(line);
    if (match)
      return text.replace(/\{(\w+)\}/g, (whole, name) =>
        names.includes(name) ? match[names.indexOf(name) + 1] : whole,
      );
  }
  return line;
}
function localeFormat(english, portuguese, values, context = null) {
  return localeText(english, portuguese, null, context).replace(/\{(\w+)\}/g, (_, key) => String(values[key] ?? "{" + key + "}"));
}
(() => {
  "use strict";
  const $ = (id) =>
      document.getElementById(
        {
          gl: "gl-canvas",
          presets: "presets-grid",
          printer: "printer-pill-name",
          plan: "curve-canvas",
        }[id] || id,
      ),
    clone = (o) => JSON.parse(JSON.stringify(o));
  // Set once the Internal Organization block has run (see below).
  var organizationReady = false;
  // Divider pencil state (see "Dividers" below).
  let pencil = false,
    penStroke = null,
    penHover = null,
    pencilOpening = null;
  let p = clone(INITIAL.params),
    lang = normalizeLanguage(INITIAL.lang || p.lang || "pt"),
    theme = INITIAL.theme || "dark",
    tab = "shape",
    history = [],
    future = [],
    meshes = [],
    serial = 0,
    latest = 0,
    localDirty = false,
    meshParams = clone(INITIAL.params),
    meshRevisionKey = null,
    openingStyle = null,
    lastInterfaceError = null,
    statusTranslationKey = null,
    timer = null,
    playing = false,
    angle = 25,
    drag = null;
  let pendingLanguageRequest = 0, languageRequestSerial = 0, lastLanguageRevision = 0;
  const languageClientId = window.crypto?.randomUUID?.() || String(Date.now()) + Math.random().toString(36);
  let userOverrodeTheme = false;
  let hostThemeExplicit =
    INITIAL.theme_explicit ?? INITIAL.host?.theme_explicit ?? true;
  function detectInjectedOrcaTheme() {
    if (
      typeof window === "undefined" ||
      typeof window.getComputedStyle !== "function"
    )
      return null;
    if (typeof document === "undefined" || !document.documentElement)
      return null;
    try {
      const style = window.getComputedStyle(document.documentElement);
      if (!style || typeof style.getPropertyValue !== "function") return null;
      const raw = String(style.getPropertyValue("--orca-bg") || "").trim();
      if (!raw) return null;
      let r = NaN,
        g = NaN,
        b = NaN;
      if (raw[0] === "#") {
        const hex = raw.slice(1).trim();
        if (hex.length === 3) {
          r = parseInt(hex[0] + hex[0], 16);
          g = parseInt(hex[1] + hex[1], 16);
          b = parseInt(hex[2] + hex[2], 16);
        } else if (hex.length >= 6) {
          r = parseInt(hex.slice(0, 2), 16);
          g = parseInt(hex.slice(2, 4), 16);
          b = parseInt(hex.slice(4, 6), 16);
        }
      } else {
        const m = raw.match(
          /rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)/i,
        );
        if (m) {
          r = parseFloat(m[1]);
          g = parseFloat(m[2]);
          b = parseFloat(m[3]);
        }
      }
      if (!Number.isFinite(r) || !Number.isFinite(g) || !Number.isFinite(b))
        return null;
      const lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0;
      return lum > 0.52 ? "light" : "dark";
    } catch (_) {
      return null;
    }
  }

  function resolveHostTheme(message = {}) {
    if (typeof message.theme_explicit === "boolean")
      hostThemeExplicit = message.theme_explicit;
    else if (typeof message.host?.theme_explicit === "boolean")
      hostThemeExplicit = message.host.theme_explicit;
    if (userOverrodeTheme) return;
    const injected =
      hostThemeExplicit === false ? detectInjectedOrcaTheme() : null;
    const resolved = injected || message.theme || message.host?.theme;
    if ((resolved === "light" || resolved === "dark") && resolved !== theme) {
      theme = resolved;
      translate();
    }
  }
  function watchHostTheme() {
    if (typeof MutationObserver !== "function") return;
    const apply = () => resolveHostTheme();
    const rootObserver = new MutationObserver(apply);
    rootObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-orca-theme"],
    });
    if (document.head) {
      const styleObserver = new MutationObserver(apply);
      styleObserver.observe(document.head, {
        childList: true,
        subtree: true,
        characterData: true,
      });
    }
  }

  const texts = {
    pt: {
      shape: "Caixa",
      features: "Acessórios",
      presets: "Presets",
      construction: "Construção",
      style: "Estilo de caixa",
      openBin: "Caixa aberta",
      snapLatch: "Tampa com travas",
      stackableBin: "Caixa empilhável",
      clamshellPip: "Estojo articulado PIP",
      hingedAssembly: "Conjunto articulado",
      equalHalfNote:
        "Metades iguais · altura fechada: {height} mm. O conjunto é impresso aberto a 180°.",
      clamshellPrintBounds: "Na mesa, aberto: {size} mm.",
      clamshellFeatures:
        "Remova torres, recortes, divisórias e TPU existentes para usar este estilo.",
      stackingFamily:
        "A altura total inclui o pé. Para empilhar alturas diferentes, mantenha as dimensões X/Y, cantos, paredes e encaixes iguais.",
      connections: "Encaixes & alças",
      handles: "Alças de mão",
      handleFaces: "Par de faces",
      leftRight: "Esquerda / direita",
      frontBack: "Frente / trás",
      twoLatches:
        "Duas travas articuladas na base, com pega e gancho. Solte as travas antes de retirar a tampa.",
      releaseAndOpen: "Soltar fechos e abrir",
      releaseClipsAndOpen: "Girar travas e abrir",
      ruggedClosed: "Travas engatadas · tampa fechada",
      ruggedReleasing: "Girando travas · tampa parada",
      ruggedOpening: "Travas abertas · abrindo a tampa",
      ruggedOpen: "Travas abertas · tampa aberta",
      latchesEngaged: "Fechos presos · tampa fechada",
      releasingLatches: "Soltando os fechos · tampa parada",
      liftingLid: "Fechos abertos · afastando a tampa",
      lidRemoved: "Fechos abertos · tampa afastada",
      latchMotionUnavailable:
        "Movimento dos fechos indisponível. Gere a prévia novamente.",
      width: "Largura X",
      depth: "Profundidade Y",
      height: "Altura da base Z",
      radius: "Raio de canto",
      wall: "Parede",
      floor: "Fundo",
      lid: "Espessura tampa",
      clearance: "Folga por lado",
      hingeClearance: "Folga da dobradiça",
      latchClearance: "Folga dos pivôs",
      lip: "Profundidade de encaixe",
      hinge: "Dobradiça",
      pin: "Diâmetro do pino",
      screw: "Parafuso de canto",
      quality: "Resolução da superfície",
      qualityStandard: "Padrão",
      qualityFine: "Fina",
      sealing: "Vedação TPU",
      enableGasket: "Canal perimetral e junta",
      gasketWidth: "Largura do canal",
      gasketDepth: "Profundidade do canal",
      gasketHelp:
        "Exporte a junta separadamente e selecione TPU no fatiador. Vedação física requer teste.",
      pcb: "Placa & posicionamento",
      planHelp:
        "Arraste as torres. Origem no centro; X para a direita, Y para trás. Cotas editáveis abaixo.",
      ports: "Recortes de painel",
      portHelp:
        "Atravessamentos reais. Preserve cantos, fundo e encaixe. Dimensões de conectores são pontos de partida editáveis.",
      dividers: "Divisórias",
      dividerX: "Posições X, separadas por vírgula",
      dividerY: "Posições Y, separadas por vírgula",
      library: "Biblioteca de projetos",
      mine: "Meus presets",
      save: "Salvar",
      presetHelp:
        "Envelopes de placas são referências. Confira o modelo e a revisão da sua PCB.",
      open: "Abrir",
      inspection: "Inspeção",
      volume: "Volume · cm³",
      triangles: "Triângulos",
      xray: "Raio-X · componentes internos",
      cut: "Corte axial de inspeção",
      sameMesh:
        "Visualização e exportação usam a mesma geometria Python. Curvas são tesselações; atualização em segundo plano.",
      manufacture: "Fabricação",
      both: "Base + tampa",
      baseOnly: "Apenas base",
      lidOnly: "Apenas tampa",
      gasketOnly: "Junta TPU",
      kit: "Kit de calibração",
      full: "Conjunto completo",
      send: "Enviar para a mesa",
      auto: "Aplicar fatiamento mecânico",
      folder: "Abrir pasta de exportação",
      printHelp:
        "Base com fundo na mesa; preserve a orientação exportada das peças. Imprima o kit de encaixe antes da peça final. Tempo depende da impressora e do perfil.",
      printHelpRugged: "Base e tampa têm alturas independentes. Exporte as quatro peças: cascos com a face externa na mesa, travas deitadas. Monte os encaixes esféricos após imprimir; teste a flexibilidade do filamento.",
      printHelpClamshell:
        "Base e tampa com a mesma altura. Exporte o conjunto articulado aberto a 180°, com as duas faces externas apoiadas na mesa. Preserve essa posição no fatiador e teste a articulação impressa.",
      printHelpOpen:
        "Base com fundo na mesa e abertura para cima. Confira as paredes e as pontes das alças, quando ativadas, na prévia do fatiador.",
      printHelpStack:
        "Imprima com o pé apoiado na mesa e a frente aberta. A altura total inclui o pé. Teste o encaixe entre peças da mesma família antes de empilhar.",
      printHelpLatch:
        "Conjunto: base, tampa e duas travas. Imprima base e tampa pelas faces externas, e as travas em pé. Monte as travas nos pivôs da base; solte os ganchos antes de retirar a tampa. Teste o encaixe das peças impressas.",
      gesture: "Arraste para orbitar · roda para zoom",
      generating: "Gerando malha… você pode continuar editando.",
      ready: "Malha atualizada · pronta para inspecionar.",
      noHost:
        "Pré-visualização de interface. Abra o plugin no OrcaSlicer para gerar malhas.",
      pip: "Print-in-place: conjunto montado. Avalie pontes/suportes removíveis sob a tampa, sem preencher as folgas da dobradiça. Retire as travas para abrir.",
      delete: "Remover",
      heightPost: "Altura torre",
      outer: "Ø externo",
      hole: "Ø furo",
      holeDepth: "Prof. furo",
      insert: "Inserto",
      pilot: "Piloto",
      face: "Face",
      kind: "Tipo",
      front: "Frente",
      back: "Trás",
      left: "Esquerda",
      right: "Direita",
    },
    en: {
      shape: "Enclosure",
      features: "Features",
      presets: "Presets",
      construction: "Construction",
      style: "Enclosure style",
      openBin: "Open bin",
      snapLatch: "Latch lid",
      stackableBin: "Stackable bin",
      clamshellPip: "PIP clamshell",
      hingedAssembly: "Hinged assembly",
      equalHalfNote:
        "Equal halves · closed height: {height} mm. The assembly prints open at 180°.",
      clamshellPrintBounds: "Open footprint on the bed: {size} mm.",
      clamshellFeatures:
        "Remove existing standoffs, cutouts, dividers and TPU features to use this style.",
      stackingFamily:
        "Total height includes the foot. To stack different heights, keep X/Y dimensions, corners, walls and mating features identical.",
      connections: "Connections & grips",
      handles: "Hand grips",
      handleFaces: "Pair of faces",
      leftRight: "Left / right",
      frontBack: "Front / back",
      twoLatches:
        "Two latches pivot on the base, each with a grip and hook. Release them before lifting off the lid.",
      releaseAndOpen: "Release latches & open",
      releaseClipsAndOpen: "Rotate latches & open",
      ruggedClosed: "Latches engaged · lid closed",
      ruggedReleasing: "Rotating latches · lid stationary",
      ruggedOpening: "Latches open · opening the lid",
      ruggedOpen: "Latches open · lid open",
      latchesEngaged: "Latches engaged · lid closed",
      releasingLatches: "Releasing latches · lid stationary",
      liftingLid: "Latches open · lifting the lid",
      lidRemoved: "Latches open · lid removed",
      latchMotionUnavailable:
        "Latch motion unavailable. Regenerate the preview.",
      width: "Width X",
      depth: "Depth Y",
      height: "Base height Z",
      radius: "Corner radius",
      wall: "Wall",
      floor: "Floor",
      lid: "Lid thickness",
      clearance: "Clearance per side",
      hingeClearance: "Hinge clearance",
      latchClearance: "Pivot clearance",
      lip: "Locating skirt depth",
      hinge: "Hinge",
      pin: "Pin diameter",
      screw: "Corner screw",
      quality: "Surface resolution",
      qualityStandard: "Standard",
      qualityFine: "Fine",
      sealing: "TPU gasket",
      enableGasket: "Perimeter channel and gasket",
      gasketWidth: "Channel width",
      gasketDepth: "Channel depth",
      gasketHelp:
        "Export the gasket separately and select TPU in the slicer. Physical sealing requires testing.",
      pcb: "PCB & placement",
      planHelp:
        "Drag standoffs. Centered origin; X right, Y back. Exact coordinates remain editable below.",
      ports: "Panel cutouts",
      portHelp:
        "Real through-openings. Preserve corners, floor and lid interface. Connector dimensions are editable starting points.",
      dividers: "Dividers",
      dividerX: "X positions, comma separated",
      dividerY: "Y positions, comma separated",
      library: "Design library",
      mine: "My presets",
      save: "Save",
      presetHelp:
        "PCB envelopes are references. Check your actual board model and revision.",
      open: "Open",
      inspection: "Inspection",
      volume: "Volume · cm³",
      triangles: "Triangles",
      xray: "X-ray · internal components",
      cut: "Axial inspection cut",
      sameMesh:
        "Preview and export share the Python geometry. Curves are tessellated; model updates run in the background.",
      manufacture: "Manufacture",
      both: "Base + lid",
      baseOnly: "Base only",
      lidOnly: "Lid only",
      gasketOnly: "TPU gasket",
      kit: "Fit calibration kit",
      full: "Complete set",
      send: "Send to Plater",
      auto: "Apply mechanical slicing",
      folder: "Open export folder",
      printHelp:
        "Base on its floor; preserve the exported orientation of each part. Print the fit kit first. Print time depends on printer and profile.",
      printHelpRugged: "Base and lid have independent heights. Export all four parts: shells with their outer faces on the bed, latches flat. Snap the spherical joints together after printing; check your filament's flexibility.",
      printHelpClamshell:
        "Base and lid have equal height. Export the hinged assembly open at 180°, both outer faces on the bed. Keep that pose in the slicer and check the printed hinge.",
      printHelpOpen:
        "Base floor down, opening upwards. Check the walls and the bridges above hand grips, when enabled, in the slicer preview.",
      printHelpStack:
        "Print with the foot on the bed and the front open. Total height includes the foot. Test the fit between bins of the same family before stacking.",
      printHelpLatch:
        "Set: base, lid and two latches. Print the shells on their outer faces and the latches upright. Fit the latches onto the base pivots; release the hooks before lifting the lid. Check the fit of the printed parts.",
      gesture: "Drag to orbit · wheel to zoom",
      generating: "Generating mesh… you can keep editing.",
      ready: "Mesh updated · ready to inspect.",
      noHost:
        "Interface preview. Open this plugin in OrcaSlicer to generate meshes.",
      pip: "Print-in-place: assembled set. Assess bridging/removable support below the lid without filling hinge gaps. Remove clips before opening.",
      delete: "Remove",
      heightPost: "Post height",
      outer: "Outer Ø",
      hole: "Hole Ø",
      holeDepth: "Hole depth",
      insert: "Insert",
      pilot: "Pilot",
      face: "Face",
      kind: "Type",
      front: "Front",
      back: "Back",
      left: "Left",
      right: "Right",
    },
  };
  const tr = (k) => localeText(texts.en[k] || k, texts.pt[k] || texts.en[k] || k, lang, "ui:" + k);
  function send(m) {
    if (window.orca && typeof window.orca.postMessage === "function") {
      window.orca.postMessage(m);
      return true;
    }
    if (window.chrome?.webview) {
      window.chrome.webview.postMessage(m);
      return true;
    }
    return false;
  }
  function status(s, error = false, translationKey = null) {
    statusTranslationKey = translationKey;
    $("status").textContent = s;
    $("status").classList.toggle("warn", error);
    const banner = $("toast-banner");
    banner.textContent = s;
    banner.classList.add("visible");
    banner.classList.toggle("error", error);
    clearTimeout(status.timer);
    status.timer = setTimeout(
      () => banner.classList.remove("visible"),
      error ? 6000 : 2500,
    );
  }
  texts.pt.parameters = "Parâmetros";
  texts.en.parameters = "Parameters";
  texts.pt.export = "Exportar";
  texts.en.export = "Export";
  document.querySelectorAll("[data-dock-view-button]").forEach(
    (button) =>
      (button.onclick = () => {
        document.body.dataset.dockView = button.dataset.dockViewButton;
        document
          .querySelectorAll("[data-dock-view-button]")
          .forEach((other) =>
            other.classList.toggle("active", other === button),
          );
        render();
        drawPlan();
      }),
  );
  function updatePrintHelp() {
    const key =
      {
        open_bin: "printHelpOpen",
        stackable_bin: "printHelpStack",
        snap_latch: "printHelpLatch",
        rugged_box: "printHelpRugged",
        clamshell_pip: "printHelpClamshell",
      }[p.style] || "printHelp";
    document.querySelector('[data-i18n="printHelp"]').textContent = tr(key);
  }
  function updateClamshellNote() {
    let note = tr("equalHalfNote").replace(
      "{height}",
      (2 * Number(p.height_z) + Number(p.fit_clearance)).toFixed(2),
    );
    if (
      !localDirty &&
      meshParams.style === "clamshell_pip" &&
      INITIAL.print_bounds?.size
    ) {
      note +=
        " " +
        tr("clamshellPrintBounds").replace(
          "{size}",
          INITIAL.print_bounds.size
            .map((value) => Number(value).toFixed(1))
            .join("×"),
        );
    }
    $("clamshell-closed-height").textContent = note;
  }
  function updateClearanceLabels() {
    const clamshell = p.style === "clamshell_pip";
    const rugged = p.style === "rugged_box";
    const label = document.querySelector(
      '[data-slider="fit_clearance"] .ctrl-label',
    );
    label.dataset.pt = clamshell ? "Folga entre metades Z" : rugged ? "Folga nos encaixes" : "Folga por lado";
    label.dataset.en = clamshell
      ? "Gap between halves Z"
      : rugged ? "Joint clearance" : "Clearance per side";
    label.textContent = localeText(label.dataset.en, label.dataset.pt);
    document.querySelector('[data-i18n="hud_mouth_hole"]').textContent = tr(
      clamshell ? "hingeClearance" : rugged ? "latchClearance" : "clearance",
    );
    $("hud-clearance").textContent =
      Number(clamshell ? p.pip_clearance : p.fit_clearance).toFixed(2) + " mm";
  }
  function updateOpeningCaption() {
    document.querySelector('[data-i18n="open"]').textContent = tr(
      p.style === "snap_latch" ? "releaseAndOpen" : p.style === "rugged_box" ? "releaseClipsAndOpen" : "open",
    );
  }
  function updatePreviewText() {
    if (Number.isFinite(lastInterfaceError)) {
      $("surface").textContent = localeFormat(
        "Curved interface chord-error target ≤ {error} mm",
        "Alvo de erro nas interfaces curvas ≤ {error} mm",
        {error: lastInterfaceError.toFixed(3)});
    }
    if (statusTranslationKey === "ready") {
      $("status").textContent = tr("ready");
      $("toast-banner").textContent = tr("ready");
    }
  }
  function translate() {
    p.theme = theme;
    p.lang = lang === "pt" ? "pt" : "en";
    document.documentElement.lang = lang;
    document.documentElement.dir = OFFLINE_LANGUAGES.find(item => item[0] === lang)?.[2] || "ltr";
    document.documentElement.dataset.theme = theme;
    $("lang").textContent = lang.toUpperCase();
    if ($("lang-select")) $("lang-select").value = lang;
    document.querySelectorAll("[data-locale-title]").forEach(e => {
      e.title = localeText(e.dataset.localeTitle, e.dataset.localeTitlePt || e.dataset.localeTitle);
    });
    document.querySelectorAll("[data-locale-aria]").forEach(e => {
      e.setAttribute("aria-label", localeText(e.dataset.localeAria, e.dataset.localeAriaPt || e.dataset.localeAria));
    });
    if ($("lang-select")) $("lang-select").setAttribute("aria-label", localeText("Language", "Idioma"));
    if ($("lbl-cross-cut") && $("cut")?.value === "0") $("lbl-cross-cut").textContent = tr("off");
    const presetName = $("inp-save-preset-name");
    if (presetName) presetName.placeholder = localeText("Preset name", "Nome do preset");
    $("theme").textContent = theme === "dark" ? "☾" : "☀";
    document
      .querySelectorAll("[data-i18n]")
      .forEach((e) => (e.textContent = tr(e.dataset.i18n)));
    document
      .querySelectorAll("[data-pt]")
      .forEach((e) => (e.textContent = localeText(e.dataset.en, e.dataset.pt)));
    if (typeof dividerTexts === "function") dividerTexts();
    if (typeof typoTexts === "function") typoTexts();
    if (typeof drawerTexts === "function") drawerTexts();
    if (typeof mountingTexts === "function") mountingTexts();
    updatePreviewText();
    updateClearanceLabels();
    updateOpeningCaption();
    updatePrintHelp();
    updateClamshellNote();
    if (p.style === "rugged_box") updateRuggedMotionStatus();
    const names = {
      base_and_lid: tr("both"),
      base_only: tr("baseOnly"),
      lid_only: tr("lidOnly"),
      gasket: tr("gasketOnly"),
      fit_test_kit: tr("kit"),
      full_suite: tr("full"),
    };
    for (const option of $("target").options)
      option.textContent = names[option.value] || option.value;
    presets();
    syncPresetSelection();
    features();
    drawPlan();
    render();
  }
  function snapshot() {
    history.push(clone(p));
    if (history.length > 40) history.shift();
    future = [];
    buttons();
  }
  function buttons() {
    $("undo").disabled = !history.length;
    $("redo").disabled = !future.length;
  }
  function setDesign(next, remember = true) {
    if (remember) snapshot();
    p = clone(next);
    sync();
    requestPreview(true, 0);
  }
  function sync() {
    updateClearanceLabels();
    updateOpeningCaption();
    updatePrintHelp();
    const openBin = p.style === "open_bin";
    const lidless = openBin || p.style === "stackable_bin";
    const heightLabel = document.querySelector(
      '[data-slider="height_z"] .ctrl-label',
    );
    heightLabel.dataset.pt =
      p.style === "rugged_box"
        ? "Altura da base Z"
        : p.style === "clamshell_pip"
        ? "Altura de cada metade Z"
        : p.style === "stackable_bin"
          ? "Altura total Z"
          : "Altura Z";
    heightLabel.dataset.en =
      p.style === "rugged_box"
        ? "Base height Z"
        : p.style === "clamshell_pip"
        ? "Height of each half Z"
        : p.style === "stackable_bin"
          ? "Total height Z"
          : "Height Z";
    heightLabel.textContent = localeText(heightLabel.dataset.en, heightLabel.dataset.pt);
    document.querySelector('[data-slider="snap_retention"]').style.display =
      p.style === "lip_snap" ? "grid" : "none";
    $("open-bin-handles").hidden = !openBin;
    $("snap-latch-options").hidden = p.style !== "snap_latch";
    $("stackable-bin-options").hidden = p.style !== "stackable_bin";
    const clamshell = p.style === "clamshell_pip";
    $("clamshell-pip-options").hidden = !clamshell;
    updateClamshellNote();
    $("clamshell-feature-warning").hidden =
      !clamshell ||
      !(
        ["standoffs", "cutouts", "dividers_x", "dividers_y"].some(
          (key) => p[key]?.length,
        ) || p.gasket_enabled
      );
    const rugged = p.style === "rugged_box";
    $("addPost").disabled = clamshell || rugged;
    $("addPort").disabled = clamshell || rugged;
    const diameterRow = document.querySelector(
      '[data-slider="hinge_pin_diameter"]',
    );
    diameterRow.style.display = clamshell ? "grid" : "none";
    document.querySelector('[data-slider="rugged_lid_height"]').style.display = rugged ? "grid" : "none";
    const diameterLabel = diameterRow.querySelector(".ctrl-label");
    diameterLabel.dataset.pt = clamshell
      ? "Diâmetro do eixo integral"
      : "Diâmetro do pino";
    diameterLabel.dataset.en = clamshell
      ? "Integral axle diameter"
      : "Pin diameter";
    diameterLabel.textContent = localeText(diameterLabel.dataset.en, diameterLabel.dataset.pt);
    // A drawer cabinet has no lid, but the opening slider slides its drawers.
    const slides = lidless && p.drawer_system?.enabled !== true;
    $("open").disabled = slides || INITIAL.preview_mode === "calibration";
    $("play").disabled = slides || INITIAL.preview_mode === "calibration";
    for (const key of ["lid_height", "lip_depth", "fit_clearance"]) {
      const row = document.querySelector('[data-slider="' + key + '"]');
      row.style.display =
        lidless ||
        (p.style === "sliding_lid" && key !== "fit_clearance") ||
        (p.style === "snap_latch" && key === "lip_depth") ||
        (rugged && key !== "fit_clearance") ||
        (p.style === "clamshell_pip" && key !== "fit_clearance")
          ? "none"
          : "grid";
    }
    $("gasket_enabled").closest(".switch-row").style.display =
      (lidless || clamshell || rugged || p.style === "sliding_lid") && !p.gasket_enabled ? "none" : "flex";
    for (const key of ["gasket_width", "gasket_depth"])
      document.querySelector('[data-slider="' + key + '"]').style.display =
        lidless || ["clamshell_pip", "sliding_lid", "rugged_box"].includes(p.style) ? "none" : "grid";
    for (const option of $("target").options) {
      option.disabled =
        (lidless &&
          ["lid_only", "gasket", "fit_test_kit"].includes(option.value)) ||
        (p.style === "snap_latch" && option.value === "fit_test_kit") ||
        (p.style === "clamshell_pip" &&
          !["base_and_lid", "full_suite"].includes(option.value)) ||
        (rugged && ["fit_test_kit", "gasket"].includes(option.value)) ||
        (option.value === "gasket" && (!p.gasket_enabled || p.style === "sliding_lid"));
      if (option.value === "base_and_lid")
        option.textContent =
          p.style === "clamshell_pip"
            ? tr("hingedAssembly")
            : lidless
              ? tr("baseOnly")
              : tr("both");
    }
    if ([...$("target").options].some(option => option.value === p.export_target && option.disabled))
      p.export_target = "base_and_lid";
    $("name").value = p.name;
    document
      .querySelectorAll("[data-p]")
      .forEach((e) => (e.value = p[e.dataset.p]));
    for (const key of [
      "style",
      "screw_size",
      "quality",
      "handle_faces",
    ])
      $(key).value = p[key];
    for (const key of [
      "gasket_enabled",
      "auto_configure_slicer",
      "handles_enabled",
    ])
      $(key).checked = p[key];
    $("dividers_x").value = p.dividers_x.join(", ");
    $("dividers_y").value = p.dividers_y.join(", ");
    if (typeof renderDividerControls === "function") renderDividerControls();
    if (typeof renderDrawerControls === "function") renderDrawerControls();
    if (typeof renderMounting === "function") renderMounting();
    $("target").value = p.export_target;
    document
      .querySelectorAll(".rugged")
      .forEach(
        (e) => (e.style.display = p.style === "rugged_box" ? "grid" : "none"),
      );
    document
      .querySelectorAll(".screw")
      .forEach(
        (e) => (e.style.display = p.style === "screw_corner" ? "grid" : "none"),
      );
    $("pipNote").textContent = rugged
      ? localeFormat("Closed: {height} mm · base {base} + lid {lid} mm", "Fechada: {height} mm · base {base} + tampa {lid} mm", {height: p.height_z + p.rugged_lid_height, base: p.height_z, lid: p.rugged_lid_height})
      : "";
    document
      .querySelectorAll("[data-param-range]")
      .forEach((e) => (e.value = p[e.dataset.paramRange]));
    syncPresetSelection();
    features();
    if ((typeof organizationReady !== "undefined" && organizationReady)) renderOrganization();
    drawPlan();
    buttons();
    render();
  }
  function requestPreview(commit = true, delay = 350) {
    clearTimeout(timer);
    localDirty = true;
    const request_id = ++serial;
    latest = request_id;
    if (!commit) return;
    timer = setTimeout(() => {
      status(tr("generating"));
      p.lang = lang === "pt" ? "pt" : "en";
      p.theme = theme;
      if (!send({ type: "preview", params: p, request_id }))
        status(tr("noHost"));
    }, delay);
  }
  function change(key, value) {
    snapshot();
    p[key] = value;
    if (key === "style" && value === "rugged_box") {
      const reference = INITIAL.presets?.find(item => item.id === "tool_rugged")?.params;
      if (reference) for (const k of ["schema_version", "rugged_model", "width_x", "depth_y", "height_z", "rugged_lid_height", "wall_thickness", "floor_thickness", "corner_radius", "fit_clearance"]) p[k] = reference[k];
    }
    if (
      key === "style" &&
      ((["open_bin", "stackable_bin"].includes(value) &&
        ["lid_only", "gasket", "fit_test_kit"].includes(p.export_target)) ||
        (value === "snap_latch" && p.export_target === "fit_test_kit") ||
        (value === "clamshell_pip" &&
          !["base_and_lid", "full_suite"].includes(p.export_target)))
    )
      p.export_target = "base_and_lid";
    sync();
    requestPreview();
  }
  document
    .querySelectorAll("[data-p]")
    .forEach((e) =>
      e.addEventListener("change", () => change(e.dataset.p, Number(e.value))),
    );
  document
    .querySelectorAll("[data-p],#name,#dividers_x,#dividers_y")
    .forEach((element) =>
      element.addEventListener("input", () => requestPreview(false)),
    );
  for (const key of [
    "style",
    "screw_size",
    "quality",
    "handle_faces",
  ])
    $(key).onchange = () => change(key, $(key).value);
  for (const key of [
    "gasket_enabled",
    "auto_configure_slicer",
    "handles_enabled",
  ])
    $(key).onchange = () => change(key, $(key).checked);
  for (const key of ["dividers_x", "dividers_y"])
    $(key).onchange = () =>
      change(
        key,
        $(key)
          .value.split(",")
          .map((s) => s.trim())
          .filter(Boolean)
          .map(Number)
          .filter(Number.isFinite),
      );
  $("name").onchange = () => change("name", $("name").value);
  $("target").onchange = () => change("export_target", $("target").value);
  $("undo").onclick = () => {
    if (!history.length) return;
    future.push(clone(p));
    p = history.pop();
    sync();
    requestPreview();
  };
  $("redo").onclick = () => {
    if (!future.length) return;
    history.push(clone(p));
    p = future.pop();
    sync();
    requestPreview();
  };
  $("reset").onclick = () => setDesign(INITIAL.params);
  function selectLanguage(value, persist = true) {
    lang = normalizeLanguage(value);
    if (persist) pendingLanguageRequest = ++languageRequestSerial;
    translate();
    sync();
    if (persist) send({type: "set_language", lang, language_request_id: pendingLanguageRequest, language_client_id: languageClientId});
  }
  $("lang-select").onchange = () => selectLanguage($("lang-select").value);
  $("lang").onclick = () => selectLanguage(lang === "pt" ? "en" : "pt");
  $("theme").onclick = () => {
    userOverrodeTheme = true;
    theme = theme === "dark" ? "light" : "dark";
    translate();
  };
  $("sync").onclick = () => send({ type: "sync_printer" });
  $("folder").onclick = () => send({ type: "open_exports_folder" });
  document.addEventListener("keydown", (e) => {
    const tag =
      e.target && e.target.tagName
        ? String(e.target.tagName).toUpperCase()
        : "";
    if (tag === "INPUT" || tag === "TEXTAREA" || e.target?.isContentEditable)
      return;
    if (e.key === "Escape" && pencil) {
      setPencil(false);
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      (e.shiftKey ? $("redo") : $("undo")).click();
    } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
      e.preventDefault();
      $("redo").click();
    }
  });
  document.querySelectorAll("[data-tab]").forEach(
    (b) =>
      (b.onclick = () => {
        tab = b.dataset.tab;
        document
          .querySelectorAll("[data-tab]")
          .forEach((x) => x.classList.toggle("active", x === b));
        document
          .querySelectorAll("[data-section]")
          .forEach((x) =>
            x.classList.toggle("section-hidden", x.dataset.section !== tab),
          );
        drawPlan();
      }),
  );
  $("savePreset").onclick = () =>
    send({ type: "save_preset", params: p, name: p.name });
  function fieldInput(label, value, onchange, step = ".1") {
    const lab = document.createElement("label");
    lab.className = "ctrl-row";
    const span = document.createElement("span");
    span.textContent = label;
    const inp = document.createElement("input");
    inp.className = "ctrl-num";
    span.className = "ctrl-label";
    inp.type = "number";
    inp.step = step;
    inp.value = value;
    inp.onchange = () => onchange(Number(inp.value));
    lab.append(span, inp);
    return lab;
  }
  function selectInput(label, value, values, onchange) {
    const lab = document.createElement("label");
    lab.className = "ctrl-row";
    const span = document.createElement("span");
    span.textContent = label;
    const sel = document.createElement("select");
    sel.className = "vp-select box-select";
    span.className = "ctrl-label";
    values.forEach(([v, text]) => {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = text;
      sel.append(opt);
    });
    sel.value = value;
    sel.onchange = () => onchange(sel.value);
    lab.append(span, sel);
    return lab;
  }
  function featureChange(list, index, key, value) {
    snapshot();
    p[list][index][key] = value;
    drawPlan();
    requestPreview();
  }
  function features() {
    const posts = $("posts");
    posts.replaceChildren();
    p.standoffs.forEach((s, i) => {
      const card = document.createElement("div");
      card.className = "box-feature";
      const head = document.createElement("div");
      head.className = "box-feature-title";
      head.textContent = `PCB ${i + 1}`;
      const del = document.createElement("button");
      del.textContent = "×";
      del.onclick = () => {
        snapshot();
        p.standoffs.splice(i, 1);
        sync();
        requestPreview();
      };
      head.append(del);
      card.append(head);
      const pairs = [
        ["X", "x", "Y", "y"],
        [tr("heightPost"), "height", tr("outer"), "outer_diameter"],
        [tr("hole"), "hole_diameter", tr("holeDepth"), "hole_depth"],
      ];
      pairs.forEach(([a, ka, b, kb]) => {
        const row = document.createElement("div");
        row.className = "box-pair";
        row.append(
          fieldInput(a, s[ka], (v) => featureChange("standoffs", i, ka, v)),
          fieldInput(b, s[kb], (v) => featureChange("standoffs", i, kb, v)),
        );
        card.append(row);
      });
      const row = document.createElement("div");
      row.className = "box-pair";
      row.append(
        selectInput(
          tr("insert"),
          s.insert,
          [
            ["M2", "M2"],
            ["M2.5", "M2.5"],
            ["M3", "M3"],
          ],
          (v) => {
            featureChange("standoffs", i, "insert", v);
          },
        ),
        selectInput(
          localeText("Mode", "Modo"),
          s.mode,
          [
            ["insert", tr("insert")],
            ["pilot", tr("pilot")],
          ],
          (v) => {
            featureChange("standoffs", i, "mode", v);
            p.standoffs[i].hole_diameter =
              v === "pilot"
                ? { M2: 1.6, "M2.5": 2.1, M3: 2.5 }[s.insert] || 2.5
                : { M2: 3.2, "M2.5": 3.8, M3: 4.2 }[s.insert] || 4.2;
            features();
          },
        ),
      );
      card.append(row);
      posts.append(card);
    });
    const ports = $("ports");
    ports.replaceChildren();
    p.cutouts.forEach((s, i) => {
      const card = document.createElement("div");
      card.className = "box-feature";
      const head = document.createElement("div");
      head.className = "box-feature-title";
      head.textContent = `${tr("ports")} ${i + 1}`;
      const del = document.createElement("button");
      del.textContent = "×";
      del.onclick = () => {
        snapshot();
        p.cutouts.splice(i, 1);
        sync();
        requestPreview();
      };
      head.append(del);
      card.append(head);
      const row = document.createElement("div");
      row.className = "box-pair";
      row.append(
        selectInput(
          tr("face"),
          s.face,
          ["front", "back", "left", "right"].map((x) => [x, tr(x)]),
          (v) => featureChange("cutouts", i, "face", v),
        ),
        selectInput(
          tr("kind"),
          s.kind,
          [
            ["usb_c", "USB-C"],
            ["hdmi", "HDMI"],
            ["dc", "DC Ø8"],
            ["slot", "Slot"],
            ["hex", "Hex"],
          ],
          (v) => {
            snapshot();
            const spec = {
              usb_c: [10, 4, "rounded"],
              hdmi: [16, 7, "rounded"],
              dc: [8, 8, "circle"],
              slot: [20, 3, "rounded"],
              hex: [6, 6, "hex"],
            }[v];
            Object.assign(s, {
              kind: v,
              width: spec[0],
              height: spec[1],
              shape: spec[2],
            });
            features();
            requestPreview();
          },
        ),
      );
      card.append(row);
      for (const pair of [
        [
          ["U", "u"],
          ["Z", "z"],
        ],
        [
          [tr("width"), "width"],
          [tr("height"), "height"],
        ],
      ]) {
        const r = document.createElement("div");
        r.className = "box-pair";
        pair.forEach(([label, key]) =>
          r.append(
            fieldInput(label, s[key], (v) =>
              featureChange("cutouts", i, key, v),
            ),
          ),
        );
        card.append(r);
      }
      ports.append(card);
    });
  }
  $("addPost").onclick = () => {
    snapshot();
    p.standoffs.push({
      x: 0,
      y: 0,
      height: 8,
      outer_diameter: 7,
      hole_diameter: 4.2,
      hole_depth: 5,
      insert: "M3",
      mode: "insert",
    });
    sync();
    requestPreview();
  };
  $("addPort").onclick = () => {
    snapshot();
    p.cutouts.push({
      face: "front",
      kind: "usb_c",
      shape: "rounded",
      u: 0,
      z: Math.max(8, p.height_z / 2),
      width: 10,
      height: 4,
    });
    sync();
    requestPreview();
  };
  // ---- Internal Organization: suspended removable trays ----
  // The tray's perimeter flange rests on supports welded to the enclosure walls.
  // Geometry, layout and validation come from Python; this only edits params.
  const TRAY_TEXT = {
    title: ["Internal Organization", "Organização interna"],
    enable: ["Suspended removable trays", "Bandejas removíveis suspensas"],
    tray: ["Tray", "Bandeja"],
    add: ["+ Tray", "+ Bandeja"],
    duplicate: ["Duplicate", "Duplicar"],
    remove: ["Delete", "Excluir"],
    support: ["Support", "Suporte"],
    ledges: ["Continuous ledges", "Ressaltos contínuos"],
    rails: ["Sliding rails", "Trilhos deslizantes"],
    snap: ["Snap-in supports", "Suportes de encaixe"],
    walls: ["Support walls", "Paredes de apoio"],
    all: ["All four walls", "As quatro paredes"],
    left_right: ["Left and right", "Esquerda e direita"],
    front_back: ["Front and back", "Frente e fundo"],
    auto: ["auto", "auto"],
    elevation: ["Elevation above floor", "Altura acima do fundo"],
    width: ["Width X", "Largura X"],
    length: ["Length Y", "Comprimento Y"],
    depth: ["Tray depth", "Profundidade da bandeja"],
    wall: ["Wall thickness", "Espessura da parede"],
    floor: ["Floor thickness", "Espessura do fundo"],
    corner_radius: ["Corner radius", "Raio do canto"],
    flange_width: ["Flange width", "Largura da aba"],
    flange_thickness: ["Flange thickness", "Espessura da aba"],
    clearance: ["Insertion clearance", "Folga de inserção"],
    removal_clearance: ["Removal clearance", "Folga de remoção"],
    ledge_width: ["Ledge width", "Largura do ressalto"],
    ledge_thickness: ["Ledge thickness", "Espessura do ressalto"],
    ledge_height: ["Support height", "Altura do suporte"],
    ledge_chamfer: ["45° underside, prints without supports", "Chanfro inferior de 45°, imprime sem suportes"],
    rail_travel: ["Sliding travel", "Curso de deslizamento"],
    end_stops: ["End stops", "Batentes"],
    snap_tabs: ["Tabs per wall", "Abas por parede"],
    snap_tab_length: ["Tab length", "Comprimento da aba"],
    snap_retention: ["Snap retention", "Retenção do encaixe"],
    compartments: ["Compartments", "Compartimentos"],
    addX: ["+ X divider", "+ Divisória X"],
    addY: ["+ Y divider", "+ Divisória Y"],
    divider: ["Divider", "Divisória"],
    position: ["Position", "Posição"],
    height: ["Height", "Altura"],
    thickness: ["Thickness", "Espessura"],
    start: ["From", "De"],
    end: ["To", "Até"],
    removable: ["Removable, in slots", "Removível, em ranhuras"],
    notch: ["Finger notch", "Recorte para o dedo"],
    removeDivider: ["Remove divider", "Remover divisória"],
    view: ["Show", "Mostrar"],
    showBox: ["Outer box", "Caixa externa"],
    showTrays: ["Trays", "Bandejas"],
    showSupports: ["Supports", "Suportes"],
    showDividers: ["Dividers", "Divisórias"],
    exploded: ["Exploded view", "Vista explodida"],
    lift: ["Lift trays", "Erguer bandejas"],
    liftOut: ["Lift out", "Retirar"],
    holders: ["Pen & stationery holders", "Porta-canetas e papelaria"],
    parentTray: ["In the selected tray", "Na bandeja selecionada"],
    parentBox: ["On the box floor", "No fundo da caixa"],
    group: ["Group", "Grupo"],
    addGroup: ["+ Holder group", "+ Grupo de suportes"],
    type: ["Holder type", "Tipo de suporte"],
    round: ["Round sockets", "Furos redondos"],
    channel: ["Lying channels", "Canais deitados"],
    slot: ["Slots", "Ranhuras"],
    clip: ["Snap clips", "Presilhas de encaixe"],
    preset: ["Preset", "Predefinição"],
    pencil: ["Pencils", "Lápis"],
    ballpoint: ["Ballpoint pens", "Canetas esferográficas"],
    gel: ["Gel pens", "Canetas de gel"],
    highlighter: ["Highlighters", "Marca-textos"],
    marker: ["Markers", "Marcadores"],
    paintbrush: ["Paintbrushes", "Pincéis"],
    custom: ["Custom", "Personalizado"],
    count: ["Count", "Quantidade"],
    diameter: ["Item diameter", "Diâmetro do item"],
    diameters: ["Diameters per holder", "Diâmetros por suporte"],
    slotWidth: ["Slot width", "Largura da ranhura"],
    holeDepth: ["Hole depth", "Profundidade do furo"],
    channelLength: ["Channel length", "Comprimento do canal"],
    itemLength: ["Item length", "Comprimento do item"],
    spacing: ["Spacing", "Espaçamento"],
    chamfer: ["Entry chamfer", "Chanfro de entrada"],
    taper: ["Tapered opening", "Abertura cônica"],
    bottom: ["Bottom thickness", "Espessura do fundo do suporte"],
    bottomShape: ["Hole bottom", "Fundo do furo"],
    bottom_flat: ["Flat", "Plano"],
    bottom_round: ["Rounded", "Arredondado"],
    bottom_cone: ["Pointed", "Pontiagudo"],
    retention: ["Retention clearance", "Folga de retenção"],
    layout: ["Layout", "Disposição"],
    row: ["Linear array", "Fileira"],
    grid: ["Grid", "Grade"],
    rows: ["Rows", "Fileiras"],
    items: ["Custom positions (u, v, diameter; …)", "Posições personalizadas (u, v, diâmetro; …)"],
    rotation: ["Rotation", "Rotação"],
    posX: ["Position X", "Posição X"],
    posY: ["Position Y", "Posição Y"],
    holderHeight: ["Holder height", "Altura do suporte"],
    insert: ["Removable insert (separate part)", "Inserto removível (peça separada)"],
    align: ["Align", "Alinhar"],
    alignLeft: ["Left", "Esquerda"],
    alignCenterX: ["Center X", "Centro X"],
    alignRight: ["Right", "Direita"],
    alignFront: ["Front", "Frente"],
    alignCenterY: ["Center Y", "Centro Y"],
    alignBack: ["Back", "Fundo"],
    distribute: ["Distribute", "Distribuir"],
    showHolders: ["Holders", "Suportes de canetas"],
    holderHelp: [
      "A holder group is one parametric block of holders that follows its tray. Pick a preset, then edit any value; list several diameters to mix pen sizes in one row. With ✎ Draw on, drag a group across the floor to move it and tap it to select it.",
      "Um grupo de suportes é um bloco paramétrico que acompanha a sua bandeja. Escolha uma predefinição e ajuste qualquer valor; informe vários diâmetros para misturar canetas numa fileira. Com ✎ Desenhar ativo, arraste um grupo sobre o fundo para movê-lo e toque nele para selecioná-lo.",
    ],
    help: [
      "Each tray's perimeter flange rests on supports welded to the box's inner walls, so the tray hangs above the floor and lifts straight out. Leave a field empty for automatic sizing. While trays are on, ✎ Draw adds dividers to the selected tray: drag across its floor, tap a divider to remove it.",
      "A aba perimetral de cada bandeja apoia-se em suportes soldados às paredes internas, então a bandeja fica suspensa acima do fundo e sai na vertical. Deixe um campo vazio para dimensionamento automático. Com bandejas ativas, ✎ Desenhar adiciona divisórias à bandeja selecionada: arraste sobre o fundo dela e toque numa divisória para removê-la.",
    ],
  };
  const trayText = (key) =>
    localeText(TRAY_TEXT[key][0], TRAY_TEXT[key][1], lang, "ui:trays");
  const TRAY_DEFAULTS = INITIAL.tray_defaults || {};
  const DIVIDER_DEFAULTS = INITIAL.tray_divider_defaults || {};
  const trayView = { box: true, trays: true, supports: true, dividers: true, holders: true, exploded: false, lift: 0 };
  let traySelected = 0,
    trayLiftAnimation = null;
  function organization() {
    if (!p.internal_organization || typeof p.internal_organization !== "object")
      p.internal_organization = { enabled: false, trays: [] };
    if (!Array.isArray(p.internal_organization.trays)) p.internal_organization.trays = [];
    if (!Array.isArray(p.internal_organization.floor_holders)) p.internal_organization.floor_holders = [];
    return p.internal_organization;
  }
  function traysActive(shape = p) {
    const org = shape.internal_organization;
    return !!(org && org.enabled && org.trays && org.trays.length);
  }
  function changeOrganization(mutate) {
    snapshot();
    mutate(organization());
    const count = organization().trays.length;
    traySelected = Math.max(0, Math.min(traySelected, count - 1));
    sync();
    requestPreview();
  }
  function selectedTray() {
    return organization().trays[traySelected] || null;
  }
  function trayValue(tray, key) {
    return tray[key] === undefined ? TRAY_DEFAULTS[key] : tray[key];
  }
  const HOLDER_DEFAULTS = INITIAL.holder_defaults || {};
  const HOLDER_PRESETS = INITIAL.holder_presets || {};
  let holderParent = "tray",
    holderSelected = 0;
  function holderList(create = true) {
    const org = organization();
    if (holderParent === "box") {
      if (!Array.isArray(org.floor_holders)) {
        if (!create) return [];
        org.floor_holders = [];
      }
      return org.floor_holders;
    }
    const tray = selectedTray();
    if (!tray) return [];
    if (!Array.isArray(tray.holders)) {
      if (!create) return [];
      tray.holders = [];
    }
    return tray.holders;
  }
  function holderOwner() {
    return holderParent === "box" ? "box" : "tray_" + (traySelected + 1);
  }
  // Groups are numbered across the design (trays first, then the box floor),
  // exactly like the validation messages.
  function holderNumberOffset() {
    const trays = organization().trays;
    const upto = holderParent === "box" ? trays.length : traySelected;
    let n = 0;
    for (let i = 0; i < upto; i++) n += Array.isArray(trays[i].holders) ? trays[i].holders.length : 0;
    return n;
  }
  function holderInfo(owner, index) {
    return (INITIAL.holders || []).find((h) => h.parent === owner && h.index === index) || null;
  }
  function holderValue(group, key) {
    return group[key] === undefined ? HOLDER_DEFAULTS[key] : group[key];
  }
  function changeHolder(mutate) {
    changeOrganization(() => {
      const list = holderList();
      const group = list[holderSelected];
      if (group) mutate(group, list);
    });
  }
  function alignHolder(edge) {
    const info = holderInfo(holderOwner(), holderSelected);
    if (!info) return;
    const margin = info.insert ? 0.6 : 0;
    changeHolder((g) => {
      const x = holderValue(g, "x"), y = holderValue(g, "y");
      const shift = {
        left: [-info.hx + margin - info.x0, 0],
        centerX: [-(info.x0 + info.x1) / 2, 0],
        right: [info.hx - margin - info.x1, 0],
        front: [0, -info.hy + margin - info.y0],
        centerY: [0, -(info.y0 + info.y1) / 2],
        back: [0, info.hy - margin - info.y1],
      }[edge];
      g.x = Math.round((x + shift[0]) * 10) / 10;
      g.y = Math.round((y + shift[1]) * 10) / 10;
    });
  }
  function distributeHolders() {
    const owner = holderOwner();
    const infos = (INITIAL.holders || []).filter((h) => h.parent === owner).sort((a, b) => a.x0 - b.x0);
    if (infos.length < 2) return;
    const hx = infos[0].hx;
    const margin = infos.some((h) => h.insert) ? 0.6 : 0;
    const widths = infos.reduce((sum, h) => sum + (h.x1 - h.x0), 0);
    const gap = (2 * hx - 2 * margin - widths) / (infos.length + 1);
    if (gap <= 0) return;
    changeOrganization(() => {
      const list = holderList();
      let cursor = -hx + margin + gap;
      for (const h of infos) {
        const g = list[h.index];
        if (!g) continue;
        const shift = cursor - h.x0;
        g.x = Math.round((holderValue(g, "x") + shift) * 10) / 10;
        cursor += h.x1 - h.x0 + gap;
      }
    });
  }
  function holderHit(owner, point) {
    return (INITIAL.holders || []).find(
      (h) => h.parent === owner && point.x >= h.x0 && point.x <= h.x1 && point.y >= h.y0 && point.y <= h.y1,
    ) || null;
  }
  // ✎ Draw on a holder group: a tap selects it, a drag moves it (0.5 mm steps).
  function holderStroke(stroke, owner) {
    const hit = holderHit(owner, stroke.start);
    if (!hit) return false;
    const dx = stroke.cur.x - stroke.start.x,
      dy = stroke.cur.y - stroke.start.y;
    holderParent = owner === "box" ? "box" : "tray";
    holderSelected = hit.index;
    if (Math.hypot(dx, dy) < 4) {
      renderOrganization();
      return true;
    }
    changeHolder((g) => {
      g.x = Math.round((holderValue(g, "x") + dx) * 2) / 2;
      g.y = Math.round((holderValue(g, "y") + dy) * 2) / 2;
    });
    return true;
  }
  function orgElement(tag, props = {}, children = []) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(props)) {
      if (k === "dataset") Object.assign(e.dataset, v);
      else if (k in e) e[k] = v;
      else e.setAttribute(k, v);
    }
    for (const child of children) e.append(child);
    return e;
  }
  function orgNumber(label, value, onSet, { auto = false, step = 0.1, min = null, max = null, unit = "mm" } = {}) {
    const input = orgElement("input", {
      className: "ctrl-num org-num",
      type: "number",
      step: String(step),
      value: value === null || value === undefined ? "" : String(value),
      placeholder: auto ? trayText("auto") : "",
    });
    if (min !== null) input.min = String(min);
    if (max !== null) input.max = String(max);
    input.addEventListener("change", () => {
      const raw = input.value.trim();
      if (raw === "" && !auto) return;
      const next = raw === "" ? null : Number(raw);
      if (next !== null && !Number.isFinite(next)) return;
      onSet(next);
    });
    return orgElement("label", { className: "ctrl-row org-row" }, [
      orgElement("span", { className: "ctrl-label", textContent: label }),
      orgElement("span", { className: "ctrl-val-wrap" }, [
        input,
        orgElement("span", { className: "ctrl-unit", textContent: unit }),
      ]),
    ]);
  }
  function orgCheck(label, checked, onSet) {
    const input = orgElement("input", { type: "checkbox", checked: !!checked });
    input.addEventListener("change", () => onSet(input.checked));
    return orgElement("label", { className: "org-check" }, [input, orgElement("span", { textContent: label })]);
  }
  function orgSelect(label, value, options, onSet, labelOf = (option) => trayText(option)) {
    const select = orgElement("select", { className: "vp-select box-select org-select" });
    for (const option of options)
      select.append(orgElement("option", { value: String(option), textContent: labelOf(option) }));
    select.value = String(value);
    select.addEventListener("change", () => onSet(select.value));
    return orgElement("label", { className: "ctrl-row org-row" }, [
      orgElement("span", { className: "ctrl-label", textContent: label }),
      select,
    ]);
  }
  function setTrayKey(key, value) {
    changeOrganization(() => {
      const tray = selectedTray();
      if (tray) tray[key] = value;
    });
  }
  function renderOrganization() {
    const body = $("org-body");
    if (!body) return;
    const org = organization();
    $("org-enabled").checked = !!org.enabled;
    document.querySelectorAll("[data-tray-text]").forEach((e) => (e.textContent = trayText(e.dataset.trayText)));
    document.querySelectorAll("[data-tray-title]").forEach((e) => (e.textContent = trayText("title")));
    body.replaceChildren();
    body.hidden = !org.enabled;
    if (!org.enabled) return;
    const chips = orgElement("div", { className: "divider-chips org-trays" });
    org.trays.forEach((_, index) => {
      const chip = orgElement("button", {
        type: "button",
        className: "divider-chip" + (index === traySelected ? " active" : ""),
        textContent: trayText("tray") + " " + (index + 1),
      });
      chip.setAttribute("aria-pressed", String(index === traySelected));
      chip.onclick = () => {
        traySelected = index;
        renderOrganization();
        render();
      };
      chips.append(chip);
    });
    const actions = orgElement("div", { className: "divider-actions" }, [
      orgElement("button", {
        type: "button", className: "btn btn-soft", id: "org-add", textContent: trayText("add"),
        disabled: org.trays.length >= 4,
        onclick: () => changeOrganization((o) => { o.trays.push({}); traySelected = o.trays.length - 1; }),
      }),
      orgElement("button", {
        type: "button", className: "btn btn-soft", id: "org-duplicate", textContent: trayText("duplicate"),
        disabled: !org.trays.length || org.trays.length >= 4,
        onclick: () => changeOrganization((o) => {
          const copy = clone(o.trays[traySelected]);
          copy.elevation = null;
          o.trays.splice(traySelected + 1, 0, copy);
          traySelected += 1;
        }),
      }),
      orgElement("button", {
        type: "button", className: "btn btn-soft", id: "org-delete", textContent: trayText("remove"),
        disabled: !org.trays.length,
        onclick: () => changeOrganization((o) => o.trays.splice(traySelected, 1)),
      }),
    ]);
    body.append(chips, actions);
    const tray = selectedTray();
    if (tray) {
      const v = (key) => trayValue(tray, key);
      const support = v("support");
      body.append(
        orgSelect(trayText("support"), support, ["ledges", "rails", "snap"], (x) => setTrayKey("support", x)),
        orgSelect(trayText("walls"), v("support_walls"), ["all", "left_right", "front_back"], (x) => setTrayKey("support_walls", x)),
      );
      const numbers = [
        ["elevation", true], ["width", true], ["length", true], ["depth", false],
        ["wall", false], ["floor", false], ["corner_radius", false],
        ["flange_width", false], ["flange_thickness", false],
        ["clearance", true], ["removal_clearance", false],
        ["ledge_width", true], ["ledge_thickness", false], ["ledge_height", true],
      ];
      if (support === "rails") numbers.push(["rail_travel", false]);
      if (support === "snap") numbers.push(["snap_tabs", false], ["snap_tab_length", false], ["snap_retention", false]);
      for (const [key, auto] of numbers)
        body.append(orgNumber(trayText(key), v(key), (x) => setTrayKey(key, x), { auto, step: key === "snap_tabs" ? 1 : 0.1 }));
      body.append(orgCheck(trayText("ledge_chamfer"), v("ledge_chamfer"), (x) => setTrayKey("ledge_chamfer", x)));
      if (support === "rails")
        body.append(orgCheck(trayText("end_stops"), v("end_stops"), (x) => setTrayKey("end_stops", x)));
      body.append(orgElement("div", { className: "org-subhead", textContent: trayText("compartments") }));
      const addDivider = (axis) =>
        changeOrganization(() => {
          const t = selectedTray();
          if (!t) return;
          t.dividers = Array.isArray(t.dividers) ? t.dividers : [];
          const used = t.dividers.filter((d) => (d.axis || "x") === axis).map((d) => d.position || 0);
          let position = 0;
          while (used.some((u) => Math.abs(u - position) < 4)) position += 10;
          t.dividers.push({ ...DIVIDER_DEFAULTS, axis, position });
        });
      body.append(orgElement("div", { className: "divider-actions" }, [
        orgElement("button", { type: "button", className: "btn btn-soft", id: "org-add-x", textContent: trayText("addX"), onclick: () => addDivider("x") }),
        orgElement("button", { type: "button", className: "btn btn-soft", id: "org-add-y", textContent: trayText("addY"), onclick: () => addDivider("y") }),
      ]));
      (tray.dividers || []).forEach((d, index) => {
        const setDivider = (key, value) =>
          changeOrganization(() => {
            const t = selectedTray();
            if (t && t.dividers[index]) t.dividers[index][key] = value;
          });
        const head = orgElement("div", { className: "org-divider-head" }, [
          orgElement("span", { textContent: trayText("divider") + " " + (index + 1) + " · " + (d.axis || "x").toUpperCase() }),
          orgElement("button", {
            type: "button", className: "divider-chip", textContent: "×", title: trayText("removeDivider"),
            onclick: () => changeOrganization(() => selectedTray().dividers.splice(index, 1)),
          }),
        ]);
        const box = orgElement("div", { className: "org-divider" }, [
          head,
          orgNumber(trayText("position"), d.position ?? 0, (x) => setDivider("position", x)),
          orgNumber(trayText("height"), d.height ?? null, (x) => setDivider("height", x), { auto: true }),
          orgNumber(trayText("thickness"), d.thickness ?? DIVIDER_DEFAULTS.thickness, (x) => setDivider("thickness", x)),
          orgNumber(trayText("start"), d.start ?? null, (x) => setDivider("start", x), { auto: true }),
          orgNumber(trayText("end"), d.end ?? null, (x) => setDivider("end", x), { auto: true }),
          orgCheck(trayText("removable"), d.removable, (x) => setDivider("removable", x)),
          orgCheck(trayText("notch"), d.finger_notch, (x) => setDivider("finger_notch", x)),
        ]);
        body.append(box);
      });
    }
    renderHolders(body);
    body.append(orgElement("div", { className: "org-subhead", textContent: trayText("view") }));
    const viewRow = orgElement("div", { className: "org-view" });
    for (const [key, text] of [["box", "showBox"], ["trays", "showTrays"], ["supports", "showSupports"], ["dividers", "showDividers"], ["holders", "showHolders"], ["exploded", "exploded"]])
      viewRow.append(orgCheck(trayText(text), trayView[key], (x) => { trayView[key] = x; render(); }));
    body.append(viewRow);
    const lift = orgElement("input", { className: "orca-slider", type: "range", min: "0", max: "100", value: String(trayView.lift), id: "org-lift" });
    lift.addEventListener("input", () => { trayView.lift = Number(lift.value); prepareTrayLift(); render(); });
    body.append(orgElement("div", { className: "ctrl-row" }, [
      orgElement("div", { className: "ctrl-top" }, [
        orgElement("span", { className: "ctrl-label", textContent: trayText("lift") }),
        orgElement("button", { type: "button", className: "btn btn-soft", id: "org-lift-out", textContent: "▶ " + trayText("liftOut"), onclick: () => animateTrayLift() }),
      ]),
      lift,
    ]));
    body.append(orgElement("p", { className: "helper-note", textContent: trayText("help") }));
  }
  function renderHolders(body) {
    const org = organization();
    if (holderParent === "tray" && !org.trays.length) holderParent = "box";
    body.append(orgElement("div", { className: "org-subhead", textContent: trayText("holders") }));
    const parents = orgElement("div", { className: "divider-chips org-holder-parents" });
    for (const [key, text] of [["tray", "parentTray"], ["box", "parentBox"]]) {
      const chip = orgElement("button", {
        type: "button",
        className: "divider-chip" + (holderParent === key ? " active" : ""),
        textContent: key === "tray" ? trayText(text) + " (" + trayText("tray") + " " + (traySelected + 1) + ")" : trayText(text),
        disabled: key === "tray" && !org.trays.length,
      });
      chip.dataset.holderParent = key;
      chip.onclick = () => { holderParent = key; holderSelected = 0; renderOrganization(); };
      parents.append(chip);
    }
    body.append(parents);
    const list = holderList(false);
    holderSelected = Math.max(0, Math.min(holderSelected, list.length - 1));
    const offset = holderNumberOffset();
    const chips = orgElement("div", { className: "divider-chips org-holders" });
    list.forEach((_, index) => {
      const chip = orgElement("button", {
        type: "button",
        className: "divider-chip" + (index === holderSelected ? " active" : ""),
        textContent: trayText("group") + " " + (offset + index + 1),
      });
      chip.onclick = () => { holderSelected = index; renderOrganization(); };
      chips.append(chip);
    });
    body.append(chips);
    body.append(orgElement("div", { className: "divider-actions" }, [
      orgElement("button", {
        type: "button", className: "btn btn-soft", id: "org-add-holder", textContent: trayText("addGroup"),
        disabled: list.length >= 8,
        onclick: () => changeOrganization(() => {
          const l = holderList();
          const group = { ...clone(HOLDER_DEFAULTS), diameters: [], items: [], insert: holderParent === "box" };
          // Start beside the existing groups rather than on top of them.
          const others = (INITIAL.holders || []).filter((h) => h.parent === holderOwner());
          if (others.length) {
            const d = group.diameter + 2 * group.retention;
            const half = (group.count * d + (group.count - 1) * group.spacing + 2 * group.wall) / 2 + 1;
            const right = Math.max(...others.map((h) => h.x1)) + half;
            const left = Math.min(...others.map((h) => h.x0)) - half;
            if (right + half - 1 <= others[0].hx) group.x = Math.round(right * 2) / 2;
            else if (left - half + 1 >= -others[0].hx) group.x = Math.round(left * 2) / 2;
          }
          l.push(group);
          holderSelected = l.length - 1;
        }),
      }),
      orgElement("button", {
        type: "button", className: "btn btn-soft", id: "org-duplicate-holder", textContent: trayText("duplicate"),
        disabled: !list.length || list.length >= 8,
        onclick: () => changeOrganization(() => {
          const l = holderList();
          const copy = clone(l[holderSelected]);
          copy.y = (Number(copy.y) || 0) + 15;
          l.splice(holderSelected + 1, 0, copy);
          holderSelected += 1;
        }),
      }),
      orgElement("button", {
        type: "button", className: "btn btn-soft", id: "org-delete-holder", textContent: trayText("remove"),
        disabled: !list.length,
        onclick: () => changeOrganization(() => holderList().splice(holderSelected, 1)),
      }),
    ]));
    const group = list[holderSelected];
    if (group) {
      const v = (key) => holderValue(group, key);
      const set = (key, value) => changeHolder((g) => { g[key] = value; });
      const type = v("type");
      body.append(
        orgSelect(trayText("type"), type, ["round", "channel", "slot", "clip"], (x) => set("type", x)),
        orgSelect(trayText("preset"), v("preset") || "custom", [...Object.keys(HOLDER_PRESETS), "custom"], (x) =>
          changeHolder((g) => {
            g.preset = x;
            Object.assign(g, HOLDER_PRESETS[x] || {});
            if (HOLDER_PRESETS[x]) g.diameters = [];
          })),
        orgSelect(trayText("layout"), v("layout"), ["row", "grid", "custom"], (x) => set("layout", x)),
      );
      const diameters = orgElement("input", {
        className: "ctrl-num org-num org-diameters", type: "text",
        value: (v("diameters") || []).join(", "), placeholder: String(v("diameter")),
      });
      diameters.addEventListener("change", () => {
        const values = diameters.value.split(/[,;\s]+/).map(Number).filter((x) => Number.isFinite(x) && x > 0);
        changeHolder((g) => { g.diameters = values; g.preset = "custom"; });
      });
      const numbers = [];
      if (!(v("diameters") || []).length) numbers.push(["count", "count", 1, "", false]);
      numbers.push(["diameter", "diameter", 0.1, "mm", false]);
      if (type === "slot") numbers.push(["width", "slotWidth", 0.1, "mm", false]);
      if (type === "round" || type === "slot") numbers.push(["depth", "holeDepth", 0.1, "mm", false]);
      if (type === "channel" || type === "clip") numbers.push(["length", "channelLength", 0.1, "mm", true]);
      numbers.push(["item_length", "itemLength", 1, "mm", true], ["wall", "wall", 0.1, "mm", false], ["spacing", "spacing", 0.1, "mm", false],
        ["corner_radius", "corner_radius", 0.1, "mm", false]);
      if (type === "round" || type === "slot") numbers.push(["chamfer", "chamfer", 0.1, "mm", false]);
      if (type === "round") numbers.push(["taper", "taper", 0.1, "mm", false]);
      numbers.push(["bottom", "bottom", 0.1, "mm", false], ["retention", "retention", 0.05, "mm", false]);
      if (v("layout") === "grid") numbers.push(["rows", "rows", 1, "", false]);
      numbers.push(["x", "posX", 0.5, "mm", false], ["y", "posY", 0.5, "mm", false], ["height", "holderHeight", 0.1, "mm", true]);
      for (const [key, text, step, unit, auto] of numbers) {
        body.append(orgNumber(trayText(text), v(key), (x) => changeHolder((g) => {
          g[key] = x;
          if (["diameter", "item_length"].includes(key)) g.preset = "custom";
        }), { auto, step, unit }));
        if (key === "diameter")
          body.append(orgElement("label", { className: "ctrl-row org-row" }, [
            orgElement("span", { className: "ctrl-label", textContent: trayText("diameters") }),
            diameters,
          ]));
      }
      if (v("layout") === "custom") {
        const items = orgElement("input", {
          className: "ctrl-num org-num org-items", type: "text",
          value: (v("items") || []).map((it) => [it.u, it.v, it.diameter].join(" ")).join("; "),
        });
        items.addEventListener("change", () => {
          const parsed = items.value.split(";").map((chunk) => chunk.trim().split(/[,\s]+/).map(Number))
            .filter((t) => t.length >= 2 && t.every(Number.isFinite))
            .map(([u, w, d]) => ({ u, v: w, diameter: d || v("diameter") }));
          changeHolder((g) => { g.items = parsed; });
        });
        body.append(orgElement("label", { className: "ctrl-row org-row" }, [
          orgElement("span", { className: "ctrl-label", textContent: trayText("items") }), items,
        ]));
      }
      if (type === "round")
        body.append(orgSelect(trayText("bottomShape"), v("bottom_shape"), ["flat", "round", "cone"], (x) => set("bottom_shape", x),
          (x) => trayText("bottom_" + x)));
      body.append(orgSelect(trayText("rotation"), v("rotation"), [0, 90, 180, 270], (x) => set("rotation", Number(x)), (x) => x + "°"));
      const insert = orgCheck(trayText("insert"), holderParent === "box" || v("insert"), (x) => set("insert", x));
      if (holderParent === "box") insert.querySelector("input").disabled = true;
      body.append(insert);
      const align = orgElement("div", { className: "divider-actions org-align" });
      for (const [edge, text] of [["left", "alignLeft"], ["centerX", "alignCenterX"], ["right", "alignRight"],
        ["front", "alignFront"], ["centerY", "alignCenterY"], ["back", "alignBack"]])
        align.append(orgElement("button", { type: "button", className: "btn btn-soft", textContent: trayText(text),
          onclick: () => alignHolder(edge) }));
      align.append(orgElement("button", { type: "button", className: "btn btn-soft", id: "org-distribute", textContent: trayText("distribute"),
        disabled: list.length < 2, onclick: () => distributeHolders() }));
      body.append(orgElement("div", { className: "ctrl-label", textContent: trayText("align") }), align);
    }
    body.append(orgElement("p", { className: "helper-note", textContent: trayText("holderHelp") }));
  }
  function prepareTrayLift() {
    // A tray can only leave once the lid is out of the way.
    const open = $("open");
    if (trayView.lift > 0 && !open.disabled && Number(open.value) < Number(open.max)) {
      open.value = open.max;
      openingLabel();
    }
  }
  function animateTrayLift() {
    const start = performance.now(),
      from = trayView.lift,
      to = from >= 100 ? 0 : 100;
    trayLiftAnimation = { start, from, to };
    const step = (now) => {
      if (!trayLiftAnimation) return;
      const k = Math.min(1, (now - start) / 1400);
      trayView.lift = from + (to - from) * (k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2);
      prepareTrayLift();
      if ($("org-lift")) $("org-lift").value = String(trayView.lift);
      render();
      if (k < 1) requestAnimationFrame(step);
      else trayLiftAnimation = null;
    };
    requestAnimationFrame(step);
  }
  function trayCategory(part) {
    if (part === "supports") return "supports";
    if (part.startsWith("box_insert_") || part.includes("_insert_")) return "holders";
    if (part.startsWith("tray_")) return part.includes("_divider_") ? "dividers" : "trays";
    return "box";
  }
  function trayHidden(mesh) {
    if (!mesh) return false;
    return !trayView[trayCategory(mesh.part)];
  }
  function trayOffsetZ(part) {
    if (!part.startsWith("tray_")) return 0;
    const shape = typeof meshParams === "undefined" ? p : meshParams;
    const index = Number(part.split("_")[1]) - 1;
    const info = (INITIAL.trays || [])[index];
    const lift = info ? info.lift : shape.height_z;
    let z = (trayView.lift / 100) * lift;
    if (trayView.exploded) {
      const count = (INITIAL.trays || []).length || 1;
      z += (count - index) * (shape.height_z * 0.55 + 10);
      if (part.includes("_divider_") || part.includes("_insert_")) z += shape.height_z * 0.3 + 6;
    }
    return z;
  }
  function lidExplodeZ(part) {
    if (!trayView.exploded || !traysActive(typeof meshParams === "undefined" ? p : meshParams)) return 0;
    if (part.startsWith("tray_") || part.startsWith("box_insert_") || part === "base" || part === "supports") return 0;
    const shape = typeof meshParams === "undefined" ? p : meshParams;
    const count = (INITIAL.trays || []).length || 1;
    return (count + 1) * (shape.height_z * 0.55 + 10) + shape.height_z * 0.4;
  }
  $("org-enabled").addEventListener("change", () =>
    changeOrganization((o) => {
      o.enabled = $("org-enabled").checked;
      if (o.enabled && !o.trays.length) o.trays.push({});
    }),
  );
  function trayPencilInfo() {
    if (!traysActive(shapeParams()) || holderParent === "box") return null;
    const info = (INITIAL.trays || [])[traySelected];
    return info ? { ...info, part: "tray_" + (traySelected + 1) } : null;
  }
  function pencilHides(mesh) {
    const tray = trayPencilInfo();
    if (tray) return !(mesh.part === tray.part || mesh.part.startsWith(tray.part + "_"));
    return mesh.part !== "base" && meshes.some((m) => m.part === "base");
  }
  // On a tray, a drag adds a divider spanning the stroke (to a wall when the
  // stroke ends near it); a tap removes the nearest tray divider.
  function trayStroke(stroke, info) {
    const tray = selectedTray();
    if (!tray) return;
    if (holderStroke(stroke, info.part)) return;
    const dx = stroke.cur.x - stroke.start.x,
      dy = stroke.cur.y - stroke.start.y;
    const list = Array.isArray(tray.dividers) ? tray.dividers : [];
    if (Math.hypot(dx, dy) < 4) {
      let best = -1, distance = Infinity;
      list.forEach((d, i) => {
        const coord = d.axis === "y" ? stroke.start.y : stroke.start.x;
        const along = d.axis === "y" ? stroke.start.x : stroke.start.y;
        const lo = d.start ?? -Infinity, hi = d.end ?? Infinity;
        const gap = Math.abs(coord - (d.position || 0));
        if (along >= lo - 3 && along <= hi + 3 && gap < 4 && gap < distance) {
          best = i;
          distance = gap;
        }
      });
      if (best >= 0) changeOrganization(() => selectedTray().dividers.splice(best, 1));
      return;
    }
    const axis = Math.abs(dx) >= Math.abs(dy) ? "y" : "x",
      position = Math.round(axis === "x" ? stroke.start.x : stroke.start.y),
      span = axis === "x" ? info.iy : info.ix,
      a = axis === "x" ? stroke.start.y : stroke.start.x,
      b = axis === "x" ? stroke.cur.y : stroke.cur.x,
      lo = Math.min(a, b), hi = Math.max(a, b);
    const start = lo < -span + 6 ? null : Math.round(lo),
      end = hi > span - 6 ? null : Math.round(hi);
    changeOrganization(() => {
      const t = selectedTray();
      t.dividers = Array.isArray(t.dividers) ? t.dividers : [];
      t.dividers.push({ ...DIVIDER_DEFAULTS, axis, position, start, end });
    });
  }
  organizationReady = true;
  renderOrganization();
  // ---- Drawer System (Internal organization): parametric sliding drawers ----
  const DRAWER_DEFAULTS = {
    enabled: false, mount: "standalone", mechanism: "side_rails", rows: 1, columns: 1,
    wall_thickness: 1.6, floor_thickness: 1.2, corner_radius: 2, front_thickness: 5,
    clearance_profile: "pla", running_clearance: 0.3, rail_engagement: 1.6, rail_height: 5,
    max_travel: 0, front_stop: "removable", handle: "pull",
    handle_width: 32, handle_height: 12, handle_depth: 3, pull_projection: 8, stackable: true,
    layout: [], compartments_x: 1, compartments_y: 1,
  };
  const DRAWER_PROFILE_CLEARANCE = { pla: 0.3, petg: 0.4, abs: 0.35 };
  const DRAWER_TEXT = {
    cardTitle: ["Drawers", "Gavetas"],
    galleryChip: ["Drawers", "Gavetas"],
    styleOption: ["Drawer cabinet", "Gaveteiro"],
    intro: [
      "Drawers slide on captive 45° rails with a rear stop, removable stop keys and an integrated finger pull. The cabinet's outer size is under Construction; choose another style there to go back to a box.",
      "As gavetas deslizam em trilhos cativos a 45° com batente traseiro, chaves de batente removíveis e puxador embutido. O tamanho externo do gaveteiro fica em Construção; escolha outro estilo ali para voltar a uma caixa.",
    ],
    oneDrawer: ["1 drawer", "1 gaveta"],
    countN: ["{n} drawers", "{n} gavetas"],
    layoutHead: ["Drawer layout", "Disposição das gavetas"],
    mount: ["Arrangement", "Arranjo"],
    opt_standalone: ["Single drawer module", "Módulo de uma gaveta"],
    mechanismHead: ["Sliding mechanism", "Mecanismo deslizante"],
    mechanism: ["Rail type", "Tipo de trilho"],
    opt_side_rails: ["Captive side rails (45°)", "Trilhos laterais cativos (45°)"],
    clearance_profile: ["Clearance profile", "Perfil de folga"],
    opt_pla: ["PLA (0.30 mm)", "PLA (0,30 mm)"],
    opt_petg: ["PETG (0.40 mm)", "PETG (0,40 mm)"],
    opt_abs: ["ABS/ASA (0.35 mm)", "ABS/ASA (0,35 mm)"],
    opt_custom: ["Custom", "Personalizado"],
    running_clearance: ["Running clearance", "Folga de deslizamento"],
    rail_engagement: ["Rail engagement", "Engate do trilho"],
    rail_height: ["Rail height", "Altura do trilho"],
    geometryHead: ["Drawer geometry", "Geometria da gaveta"],
    wall_thickness: ["Drawer wall", "Parede da gaveta"],
    floor_thickness: ["Drawer floor", "Fundo da gaveta"],
    corner_radius: ["Corner radius", "Raio dos cantos"],
    front_thickness: ["Front panel thickness", "Espessura da frente"],
    stopsHead: ["Stops and retention", "Batentes e retenção"],
    front_stop: ["Front stop", "Batente frontal"],
    opt_removable: ["Removable stop keys", "Chaves de batente removíveis"],
    opt_none: ["None", "Nenhum"],
    max_travel: ["Maximum opening (0 = auto)", "Abertura máxima (0 = auto)"],
    handleHead: ["Handle", "Puxador"],
    handle: ["Handle type", "Tipo de puxador"],
    opt_pull: ["Pull tab", "Puxador saliente"],
    pull_projection: ["Pull projection", "Saliência do puxador"],
    stackable: ["Stackable (rails on top, grooves underneath)", "Empilhável (trilhos em cima, ranhuras embaixo)"],
    stackNote: [
      "Stackable: slide the next cabinet on from the front and push it back until it stops; each one adds {pitch} mm. Lift the stop keys out only when nothing is stacked on top.",
      "Empilhável: encaixe o próximo gaveteiro pela frente e empurre-o para trás até parar; cada um soma {pitch} mm. Retire as chaves de batente só sem nada empilhado em cima.",
    ],
    opt_recessed: ["Integrated recessed finger pull", "Puxador embutido rebaixado"],
    opt_notch: ["Finger notch", "Entalhe para o dedo"],
    handle_width: ["Handle width", "Largura do puxador"],
    handle_height: ["Handle height", "Altura do puxador"],
    handle_depth: ["Handle depth", "Profundidade do puxador"],
    report: [
      "Travel {travel} mm · {engaged} mm of rail still engaged when open\nPlay {play} mm · drawer inside {inner} mm",
      "Curso {travel} mm · {engaged} mm de trilho engatado quando aberta\nFolga {play} mm · interior da gaveta {inner} mm",
    ],
    limited: [
      "The maximum opening was limited to {limit} mm so the rails stay engaged.",
      "A abertura máxima foi limitada a {limit} mm para manter os trilhos engatados.",
    ],
    rowsLabel: ["Rows", "Linhas"],
    columnsLabel: ["Columns", "Colunas"],
    rowN: ["Row {n}", "Linha {n}"],
    rowHeight: ["Height", "Altura"],
    columnWidths: ["Column widths", "Larguras das colunas"],
    addRow: ["+ Add row", "+ Adicionar linha"],
    evenly: ["Distribute evenly", "Distribuir por igual"],
    duplicateRow: ["Duplicate row", "Duplicar linha"],
    deleteRow: ["Delete row", "Excluir linha"],
    moveUp: ["Move up", "Mover para cima"],
    moveDown: ["Move down", "Mover para baixo"],
    layoutHelp: [
      "Heights and widths are relative: widths 1, 1, 2 make the last drawer twice as wide. Click a drawer in the front view to slide only that one in the preview.",
      "Alturas e larguras são relativas: larguras 1, 1, 2 deixam a última gaveta com o dobro da largura. Clique numa gaveta na vista frontal para deslizar só ela na visualização.",
    ],
    previewDrawer: ["Open in preview", "Abrir na visualização"],
    allDrawers: ["All drawers", "Todas as gavetas"],
    drawerN: ["Drawer {n}", "Gaveta {n}"],
    compartmentsHead: ["Inside the drawers", "Dentro das gavetas"],
    compartments_x: ["Compartments across", "Compartimentos na largura"],
    compartments_y: ["Compartments front to back", "Compartimentos na profundidade"],
    keysNote: [
      "To take the drawer out: open it, push both stop keys up from underneath and lift them out.",
      "Para retirar a gaveta: abra-a, empurre as duas chaves de batente para cima por baixo e retire-as.",
    ],
  };
  const drawerText = (key) =>
    localeText(DRAWER_TEXT[key][0], DRAWER_TEXT[key][1], lang, "ui:drawers");
  function drawerSystem() {
    return Object.assign({}, DRAWER_DEFAULTS, p.drawer_system || {});
  }
  function drawerTexts() {
    document
      .querySelectorAll("[data-drawer-text]")
      .forEach((e) => (e.textContent = drawerText(e.dataset.drawerText)));
    renderDrawerControls();
  }
  function renderDrawerControls() {
    const ds = drawerSystem();
    document.querySelectorAll("[data-drawer]").forEach((e) => {
      const value = ds[e.dataset.drawer];
      if (e.type === "checkbox") e.checked = value === true;
      else e.value = value;
    });
    document.querySelectorAll("[data-drawer-range]").forEach((e) => {
      e.value = ds[e.dataset.drawerRange];
      e.disabled = e.dataset.drawerRange === "running_clearance" && ds.clearance_profile !== "custom";
    });
    // A drawer cabinet is a model of its own (chosen in the gallery or as a
    // Construction style); this card only holds its drawers.
    $("card-drawers").hidden = !ds.enabled;
    document.body.classList.toggle("drawer-cabinet-mode", ds.enabled === true);
    if (ds.enabled) $("style").value = "drawer_cabinet";
    const custom = document.querySelector('[data-drawer="running_clearance"]');
    if (custom) custom.disabled = ds.clearance_profile !== "custom";
    for (const key of ["handle_width", "handle_height", "handle_depth", "pull_projection"]) {
      const row = document.querySelector('[data-drawer="' + key + '"]')?.closest(".ctrl-row");
      if (row)
        row.hidden = ds.handle === "none" ||
          (key === "handle_depth" && ds.handle !== "recessed") ||
          (key === "pull_projection" && ds.handle !== "pull");
    }
    const travelRow = document.querySelector('[data-drawer="max_travel"]')?.closest(".ctrl-row");
    if (travelRow) travelRow.hidden = ds.front_stop !== "removable";
    renderDrawerLayout();
    renderDrawerReport();
  }
  function drawerRows(ds = drawerSystem()) {
    if (Array.isArray(ds.layout) && ds.layout.length)
      return ds.layout.map((r) => ({ height: Number(r.height) || 1, columns: (r.columns || [1]).map((w) => Number(w) || 1) }));
    const rows = Math.max(1, Number(ds.rows) || 1), cols = Math.max(1, Number(ds.columns) || 1);
    return Array.from({ length: rows }, () => ({ height: 1, columns: Array(cols).fill(1) }));
  }
  function drawerCount(rows) {
    return rows.reduce((n, r) => n + r.columns.length, 0);
  }
  function setDrawerRows(rows) {
    // At most 6 rows, 6 columns and 16 drawers (the backend clamps the same way).
    rows = rows.slice(0, 6).map((r) => ({ height: r.height, columns: r.columns.slice(0, 6) }));
    while (drawerCount(rows) > 16) rows[rows.length - 1].columns.pop() || rows.pop();
    rows = rows.filter((r) => r.columns.length);
    if (!rows.length) rows = [{ height: 1, columns: [1] }];
    const count = drawerCount(rows);
    if ((INITIAL.drawer_preview_index || 0) > count) INITIAL.drawer_preview_index = 0;
    snapshot();
    const ds = drawerSystem();
    ds.layout = rows;
    ds.rows = rows.length;
    ds.columns = Math.max(...rows.map((r) => r.columns.length));
    p.drawer_system = ds;
    sync();
    requestPreview();
  }
  function renderDrawerLayout() {
    const rows = drawerRows();
    if (!$("drawer-rows-editor")) return;
    $("drawer-rows").textContent = String(rows.length);
    $("drawer-columns").textContent = String(Math.max(...rows.map((r) => r.columns.length)));
    const svgNS = "http://www.w3.org/2000/svg";
    const svg = $("drawer-front-view");
    const W = Number(p.width_x) || 100, H = Number(p.height_z) || 60;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.replaceChildren();
    const outline = document.createElementNS(svgNS, "rect");
    outline.setAttribute("x", 0); outline.setAttribute("y", 0);
    outline.setAttribute("width", W); outline.setAttribute("height", H);
    outline.setAttribute("fill", "none"); outline.setAttribute("stroke", "currentColor");
    outline.setAttribute("stroke-opacity", "0.4"); outline.setAttribute("stroke-width", "0.6");
    svg.append(outline);
    // Front view (approximate: equal frames), rows top to bottom.
    const frame = Math.max(2, Math.min(W, H) * 0.04);
    const totalH = rows.reduce((a, r) => a + r.height, 0);
    let y = frame, index = 0;
    const select = $("drawer-preview-select");
    const chosen = INITIAL.drawer_preview_index || 0;
    for (const row of rows) {
      const h = (H - frame * (rows.length + 1)) * row.height / totalH;
      const totalW = row.columns.reduce((a, w) => a + w, 0);
      let x = frame;
      for (const wgt of row.columns) {
        index += 1;
        const w = (W - frame * (row.columns.length + 1)) * wgt / totalW;
        const r = document.createElementNS(svgNS, "rect");
        r.setAttribute("class", "bay" + (chosen === index ? " selected" : ""));
        r.setAttribute("x", x); r.setAttribute("y", y);
        r.setAttribute("width", Math.max(0.5, w)); r.setAttribute("height", Math.max(0.5, h));
        const n = index;
        r.addEventListener("click", () => selectPreviewDrawer(chosen === n ? 0 : n));
        const label = document.createElementNS(svgNS, "text");
        label.setAttribute("x", x + w / 2); label.setAttribute("y", y + h / 2);
        label.setAttribute("text-anchor", "middle"); label.setAttribute("dominant-baseline", "middle");
        label.setAttribute("font-size", Math.max(3, Math.min(h, w) * 0.35));
        label.textContent = String(n).padStart(2, "0");
        svg.append(r, label);
        x += w + frame;
      }
      y += h + frame;
    }
    select.replaceChildren();
    const all = document.createElement("option");
    all.value = "0"; all.textContent = drawerText("allDrawers");
    select.append(all);
    for (let n = 1; n <= index; n++) {
      const o = document.createElement("option");
      o.value = String(n);
      o.textContent = localeFormat(DRAWER_TEXT.drawerN[0], DRAWER_TEXT.drawerN[1], { n: String(n).padStart(2, "0") }, "ui:drawers");
      select.append(o);
    }
    select.value = String(chosen);
    const editor = $("drawer-rows-editor");
    editor.replaceChildren();
    rows.forEach((row, ri) => {
      const card = document.createElement("div");
      card.className = "drawer-row-card";
      const title = document.createElement("span");
      title.className = "ctrl-label";
      title.textContent = localeFormat(DRAWER_TEXT.rowN[0], DRAWER_TEXT.rowN[1], { n: ri + 1 }, "ui:drawers");
      const steps = document.createElement("span");
      steps.className = "divider-stepper";
      const minus = document.createElement("button"), plus = document.createElement("button"), out = document.createElement("output");
      for (const b of [minus, plus]) { b.type = "button"; b.className = "btn btn-soft"; }
      minus.textContent = "−"; plus.textContent = "+"; out.textContent = String(row.columns.length);
      minus.onclick = () => { if (row.columns.length > 1) { const next = drawerRows(); next[ri].columns.pop(); setDrawerRows(next); } };
      plus.onclick = () => { const next = drawerRows(); next[ri].columns.push(1); setDrawerRows(next); };
      steps.append(minus, out, plus);
      const hLabel = document.createElement("span");
      hLabel.className = "ctrl-label"; hLabel.textContent = drawerText("rowHeight");
      const hInput = document.createElement("input");
      hInput.type = "number"; hInput.min = "0.2"; hInput.max = "10"; hInput.step = "0.1";
      hInput.className = "ctrl-num"; hInput.value = String(row.height);
      hInput.onchange = () => { const next = drawerRows(); next[ri].height = Math.min(10, Math.max(0.2, Number(hInput.value) || 1)); setDrawerRows(next); };
      const wLabel = document.createElement("span");
      wLabel.className = "ctrl-label"; wLabel.textContent = drawerText("columnWidths");
      const wInput = document.createElement("input");
      wInput.className = "save-preset-input"; wInput.value = row.columns.join(", ");
      wInput.onchange = () => {
        const values = wInput.value.split(",").map((v) => Number(v.trim())).filter((v) => Number.isFinite(v) && v > 0).map((v) => Math.min(10, Math.max(0.2, v)));
        if (!values.length) return renderDrawerLayout();
        const next = drawerRows(); next[ri].columns = values; setDrawerRows(next);
      };
      const actions = document.createElement("div");
      actions.className = "drawer-row-actions";
      for (const [key, glyph, act] of [
        ["moveUp", "↑", () => { if (ri > 0) { const next = drawerRows(); [next[ri - 1], next[ri]] = [next[ri], next[ri - 1]]; setDrawerRows(next); } }],
        ["moveDown", "↓", () => { const next = drawerRows(); if (ri < next.length - 1) { [next[ri + 1], next[ri]] = [next[ri], next[ri + 1]]; setDrawerRows(next); } }],
        ["duplicateRow", "⧉", () => { const next = drawerRows(); next.splice(ri + 1, 0, JSON.parse(JSON.stringify(next[ri]))); setDrawerRows(next); }],
        ["deleteRow", "×", () => { const next = drawerRows(); if (next.length > 1) { next.splice(ri, 1); setDrawerRows(next); } }],
      ]) {
        const b = document.createElement("button");
        b.type = "button"; b.className = "btn btn-soft"; b.textContent = glyph;
        b.title = drawerText(key); b.setAttribute("aria-label", drawerText(key));
        b.onclick = act;
        actions.append(b);
      }
      card.append(title, steps, hLabel, hInput, wLabel, wInput, actions);
      editor.append(card);
    });
  }
  function selectPreviewDrawer(index) {
    INITIAL.drawer_preview_index = index;
    renderDrawerLayout();
    if (typeof render === "function") render();
  }
  document.querySelectorAll("[data-drawer-grid]").forEach((button) =>
    button.addEventListener("click", () => {
      const ds = drawerSystem();
      const rows = drawerRows(ds);
      const r = rows.length + (button.dataset.drawerGrid === "rows" ? Number(button.dataset.delta) : 0);
      const c = Math.max(...rows.map((x) => x.columns.length)) + (button.dataset.drawerGrid === "columns" ? Number(button.dataset.delta) : 0);
      if (r < 1 || r > 6 || c < 1 || c > 6) return;
      // Automatic layout: a regular grid of equal drawers.
      setDrawerRows(Array.from({ length: r }, () => ({ height: 1, columns: Array(c).fill(1) })));
    }),
  );
  $("drawer-add-row").addEventListener("click", () => {
    const rows = drawerRows();
    rows.push({ height: 1, columns: [1] });
    setDrawerRows(rows);
  });
  $("drawer-even").addEventListener("click", () => {
    setDrawerRows(drawerRows().map((r) => ({ height: 1, columns: r.columns.map(() => 1) })));
  });
  $("drawer-preview-select").addEventListener("change", (event) => selectPreviewDrawer(Number(event.target.value) || 0));
  function renderDrawerReport() {
    const report = INITIAL.drawer_report;
    const target = $("drawer-report");
    if (!target) return;
    if (!drawerSystem().enabled || !report) {
      target.textContent = "";
      return;
    }
    const lines = [
      localeFormat(DRAWER_TEXT.report[0], DRAWER_TEXT.report[1], {
        travel: report.travel,
        engaged: report.engaged_at_full_travel,
        play: report.lateral_play,
        inner: report.drawer_inner.map((v) => Math.round(v * 10) / 10).join(" × "),
      }, "ui:drawers"),
    ];
    if (report.travel_limited)
      lines.push(localeFormat(DRAWER_TEXT.limited[0], DRAWER_TEXT.limited[1], { limit: report.travel_limit }, "ui:drawers"));
    if (drawerSystem().front_stop === "removable") lines.push(drawerText("keysNote"));
    if (report.stack_pitch)
      lines.push(localeFormat(DRAWER_TEXT.stackNote[0], DRAWER_TEXT.stackNote[1], { pitch: report.stack_pitch }, "ui:drawers"));
    target.textContent = lines.join("\n");
  }
  function changeDrawer(key, value) {
    snapshot();
    const ds = drawerSystem();
    ds[key] = value;
    if (key === "clearance_profile" && DRAWER_PROFILE_CLEARANCE[value])
      ds.running_clearance = DRAWER_PROFILE_CLEARANCE[value];
    p.drawer_system = ds;
    sync();
    requestPreview();
  }
  document.querySelectorAll("[data-drawer]").forEach((e) =>
    e.addEventListener("change", () => {
      const key = e.dataset.drawer;
      if (e.type === "checkbox") changeDrawer(key, e.checked);
      else if (e.type === "number") changeDrawer(key, Number(e.value));
      else changeDrawer(key, e.value);
    }),
  );
  document.querySelectorAll("[data-drawer-range]").forEach((range) => {
    const key = range.dataset.drawerRange;
    range.addEventListener("input", () => {
      const number = document.querySelector('[data-drawer="' + key + '"]');
      if (number) number.value = range.value;
      requestPreview(false);
    });
    range.addEventListener("change", () => changeDrawer(key, Number(range.value)));
  });
  function enterDrawerCabinet() {
    snapshot();
    p.drawer_system = Object.assign(drawerSystem(), { enabled: true });
    p.style = "open_bin";
    if (["lid_only", "gasket", "fit_test_kit"].includes(p.export_target)) p.export_target = "base_and_lid";
    if (p.internal_organization && p.internal_organization.enabled)
      p.internal_organization = Object.assign({}, p.internal_organization, { enabled: false });
    INITIAL.drawer_preview_index = 0;
    sync();
    requestPreview();
  }
  {
    const styleSelect = $("style");
    const boxStyleChange = styleSelect.onchange;
    styleSelect.onchange = () => {
      if (styleSelect.value === "drawer_cabinet") return enterDrawerCabinet();
      const leaving = drawerSystem().enabled;
      if (typeof boxStyleChange === "function") boxStyleChange();
      if (leaving) {
        p.drawer_system = Object.assign(drawerSystem(), { enabled: false });
        sync();
        requestPreview();
      }
    };
  }
__MOUNT_SCRIPT__
  // ---- Dividers: compartment steppers, chips and the pencil tool ----
  const DIVIDER_TEXT = {
    draw: ["Draw", "Desenhar"],
    drawTitle: ["Draw dividers on the preview", "Desenhar divisórias na visualização"],
    countX: ["Compartments along X", "Compartimentos em X"],
    countY: ["Compartments along Y", "Compartimentos em Y"],
    clear: ["Clear", "Limpar"],
    remove: ["Remove", "Remover"],
    help: [
      "Use +/− for equal compartments, or ✎ Draw and drag across the box floor in the 3D preview or the top view. A stroke along X adds a Y divider; a stroke along Y adds an X divider. Tap a divider to remove it. Esc stops drawing.",
      "Use +/− para compartimentos iguais, ou ✎ Desenhar e arraste sobre o fundo da caixa na visualização 3D ou na vista superior. Um traço ao longo de X cria uma divisória Y; ao longo de Y, uma divisória X. Toque numa divisória para removê-la. Esc encerra o desenho.",
    ],
    drawing: [
      "Drawing dividers: drag across the floor. Esc or ✎ to stop.",
      "Desenhando divisórias: arraste sobre o fundo. Esc ou ✎ para parar.",
    ],
  };
  const dividerText = (key) =>
    localeText(DIVIDER_TEXT[key][0], DIVIDER_TEXT[key][1], lang, "ui:dividers");
  function dividerTexts() {
    document
      .querySelectorAll("[data-divider-text]")
      .forEach((e) => (e.textContent = dividerText(e.dataset.dividerText)));
    for (const id of ["divider-pencil", "vp-divider-pencil"]) {
      $(id).title = dividerText("drawTitle");
      $(id).setAttribute("aria-label", dividerText("drawTitle"));
    }
    renderDividerControls();
  }
  function shapeParams() {
    return typeof meshParams === "undefined" ? p : meshParams;
  }
  function innerSpan(key, shape = p) {
    return (
      (key === "dividers_x" ? shape.width_x : shape.depth_y) -
      2 * shape.wall_thickness
    );
  }
  function setDividers(key, values) {
    const list = [...new Set(values.map((v) => Math.round(v * 10) / 10))]
      .filter(Number.isFinite)
      .sort((a, b) => a - b);
    change(key, list);
  }
  function equalDividers(key, compartments) {
    const span = innerSpan(key),
      t = p.wall_thickness,
      n = Math.max(1, Math.min(13, compartments)),
      clear = (span - (n - 1) * t) / n;
    const values = [];
    for (let k = 1; k < n; k++)
      values.push(-span / 2 + k * (clear + t) - t / 2);
    return values;
  }
  function renderDividerControls() {
    for (const [key, axis] of [
      ["dividers_x", "x"],
      ["dividers_y", "y"],
    ]) {
      const values = p[key] || [];
      $("divider-count-" + axis).textContent = String(values.length + 1);
      const chips = $("divider-chips-" + axis);
      chips.replaceChildren();
      values.forEach((value) => {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "divider-chip";
        chip.textContent = axis.toUpperCase() + " " + value + " mm ×";
        chip.title = dividerText("remove");
        chip.onclick = () =>
          setDividers(
            key,
            values.filter((v) => v !== value),
          );
        chips.append(chip);
      });
    }
  }
  document.querySelectorAll("[data-divider-step]").forEach(
    (button) =>
      (button.onclick = () => {
        const key = button.dataset.dividerStep,
          count = (p[key] || []).length + 1 + Number(button.dataset.delta);
        if (count < 1 || count > 13) return;
        setDividers(key, equalDividers(key, count));
      }),
  );
  $("divider-clear").onclick = () => {
    if (!p.dividers_x.length && !p.dividers_y.length) return;
    snapshot();
    p.dividers_x = [];
    p.dividers_y = [];
    sync();
    requestPreview();
  };
  function setPencil(on) {
    pencil = on;
    penStroke = null;
    penHover = null;
    for (const id of ["divider-pencil", "vp-divider-pencil"]) {
      $(id).classList.toggle("active", on);
      $(id).setAttribute("aria-pressed", String(on));
    }
    $("gl").classList.toggle("pencil-mode", on);
    $("plan").classList.toggle("pencil-mode", on);
    if (on) {
      // Look straight down into the open box so the floor is reachable.
      const open = $("open");
      if (!open.disabled) {
        pencilOpening = open.value;
        open.value = open.max;
        openingLabel();
      }
      zoom = 1;
      yaw = -Math.PI / 2;
      pitch = Math.PI / 2 - 0.0001;
      status(dividerText("drawing"));
    } else if (pencilOpening !== null) {
      $("open").value = pencilOpening;
      pencilOpening = null;
      openingLabel();
    }
    render();
    drawPlan();
  }
  for (const id of ["divider-pencil", "vp-divider-pencil"])
    $(id).onclick = () => setPencil(!pencil);
  function floorHit(e) {
    const shape = shapeParams(),
      base = meshes.find((m) => m.part === "base");
    if (!lastFrame?.axes || !base) return null;
    const r = $("gl").getBoundingClientRect(),
      nx = ((e.clientX - r.left) / r.width) * 2 - 1,
      ny = 1 - ((e.clientY - r.top) / r.height) * 2,
      a = lastFrame.axes,
      dir = [0, 1, 2].map(
        (i) =>
          -a.z[i] + nx * a.tanHalf * a.aspect * a.x[i] + ny * a.tanHalf * a.y[i],
      );
    const tray = (typeof organizationReady !== "undefined" && organizationReady) ? trayPencilInfo() : null;
    const floorZ = tray
      ? tray.z_floor
      : (shape.style === "stackable_bin" ? shape.stack_foot_height || 0 : 0) +
        shape.floor_thickness;
    const origin = transformPoint(
      partTransform(tray ? tray.part : "base", openingFraction(), base.preview_offset),
      0,
      0,
      floorZ,
    );
    if (dir[2] > -1e-6) return null;
    const t = (origin[2] - lastFrame.eye[2]) / dir[2];
    if (t <= 0) return null;
    const x = lastFrame.eye[0] + t * dir[0] - origin[0],
      y = lastFrame.eye[1] + t * dir[1] - origin[1];
    if (
      Math.abs(x) > (tray ? tray.ix : shape.width_x / 2 - shape.wall_thickness) ||
      Math.abs(y) > (tray ? tray.iy : shape.depth_y / 2 - shape.wall_thickness)
    )
      return null;
    return { x, y, origin };
  }
  function planHit(e, clamp = false) {
    const r = $("plan").getBoundingClientRect(),
      w = $("plan").width,
      h = $("plan").height,
      s = Math.min((w - 45) / p.width_x, (h - 45) / p.depth_y);
    let x = (((e.clientX - r.left) * w) / r.width - w / 2) / s,
      y = (h / 2 - ((e.clientY - r.top) * h) / r.height) / s;
    const hx = p.width_x / 2 - p.wall_thickness,
      hy = p.depth_y / 2 - p.wall_thickness;
    if (!clamp && (Math.abs(x) > hx || Math.abs(y) > hy)) return null;
    x = Math.max(-hx, Math.min(hx, x));
    y = Math.max(-hy, Math.min(hy, y));
    return { x, y };
  }
  // A stroke along X becomes a Y divider and vice versa; a tap removes the
  // nearest divider. Positions snap to whole millimetres.
  function strokeLine(stroke) {
    const dx = stroke.cur.x - stroke.start.x,
      dy = stroke.cur.y - stroke.start.y;
    if (Math.hypot(dx, dy) < 4) {
      let best = null;
      for (const [key, coord] of [
        ["dividers_x", "x"],
        ["dividers_y", "y"],
      ])
        for (const value of p[key] || []) {
          const distance = Math.abs(stroke.start[coord] - value);
          if (distance < Math.max(3, p.wall_thickness) && (!best || distance < best.distance))
            best = { key, value, distance };
        }
      return best
        ? {
            ...best,
            remove: true,
            label: "− " + (best.key === "dividers_x" ? "X " : "Y ") + best.value + " mm",
          }
        : null;
    }
    const key = Math.abs(dx) >= Math.abs(dy) ? "dividers_y" : "dividers_x",
      value = Math.round(key === "dividers_x" ? stroke.start.x : stroke.start.y);
    return {
      key,
      value,
      remove: false,
      label: "+ " + (key === "dividers_x" ? "X " : "Y ") + value + " mm",
    };
  }
  function commitStroke(stroke) {
    const tray = (typeof organizationReady !== "undefined" && organizationReady) ? trayPencilInfo() : null;
    if (tray) return trayStroke(stroke, tray);
    if ((typeof organizationReady !== "undefined" && organizationReady) && holderStroke(stroke, "box")) return;
    const line = strokeLine(stroke);
    if (!line) return;
    const values = p[line.key] || [];
    if (line.remove)
      setDividers(
        line.key,
        values.filter((v) => v !== line.value),
      );
    else if (!values.some((v) => Math.abs(v - line.value) < 0.5))
      setDividers(line.key, [...values, line.value]);
  }
  function drawPencilOverlay(ctx, r) {
    if (!pencil || !lastFrame) return;
    const shape = shapeParams(),
      color = theme === "light" ? "#b35c00" : "#ffcf77";
    const point = penStroke?.source === "view" ? penStroke.start : penHover;
    if (!point) return;
    const project = (x, y) =>
      projectWorldToScreen(
        x + point.origin[0],
        y + point.origin[1],
        point.origin[2],
        lastFrame.mvp,
        r.width,
        r.height,
      );
    ctx.save();
    ctx.lineWidth = 2;
    ctx.font = "600 12px system-ui, sans-serif";
    const line = penStroke?.source === "view" ? strokeLine(penStroke) : null;
    if (line) {
      const hx = shape.width_x / 2 - shape.wall_thickness,
        hy = shape.depth_y / 2 - shape.wall_thickness;
      const a =
          line.key === "dividers_x" ? project(line.value, -hy) : project(-hx, line.value),
        b =
          line.key === "dividers_x" ? project(line.value, hy) : project(hx, line.value);
      ctx.strokeStyle = line.remove ? "#ff5d5d" : color;
      ctx.setLineDash([8, 5]);
      if (a && b) {
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
        ctx.fillStyle = ctx.strokeStyle;
        ctx.fillText(line.label, (a.x + b.x) / 2 + 8, (a.y + b.y) / 2 - 8);
      }
    } else {
      const q = project(point.x, point.y);
      if (q) {
        ctx.strokeStyle = color;
        ctx.beginPath();
        ctx.moveTo(q.x - 9, q.y);
        ctx.lineTo(q.x + 9, q.y);
        ctx.moveTo(q.x, q.y - 9);
        ctx.lineTo(q.x, q.y + 9);
        ctx.stroke();
        ctx.fillStyle = color;
        ctx.fillText(
          "X " + Math.round(point.x) + " · Y " + Math.round(point.y) + " mm",
          q.x + 12,
          q.y - 10,
        );
      }
    }
    ctx.restore();
  }
  function drawPlan() {
    const canvas = $("plan"),
      c = canvas.getContext("2d"),
      w = canvas.width,
      h = canvas.height;
    c.clearRect(0, 0, w, h);
    const s = Math.min((w - 45) / p.width_x, (h - 45) / p.depth_y);
    const cx = w / 2,
      cy = h / 2;
    const rounded = (x, y, width, height, radius) => {
      c.beginPath();
      if (typeof c.roundRect === "function")
        c.roundRect(x, y, width, height, radius);
      else c.rect(x, y, width, height);
    };
    rounded(
      cx - (p.width_x * s) / 2,
      cy - (p.depth_y * s) / 2,
      p.width_x * s,
      p.depth_y * s,
      p.corner_radius * s,
    );
    c.fillStyle =
      theme === "dark" ? "rgba(0,168,150,.18)" : "rgba(0,137,123,.12)";
    c.fill();
    c.strokeStyle = theme === "dark" ? "#00bfa5" : "#00897b";
    c.lineWidth = 2;
    c.stroke();
    rounded(
      cx - (p.width_x / 2 - p.wall_thickness) * s,
      cy - (p.depth_y / 2 - p.wall_thickness) * s,
      (p.width_x - 2 * p.wall_thickness) * s,
      (p.depth_y - 2 * p.wall_thickness) * s,
      Math.max(0, p.corner_radius - p.wall_thickness) * s,
    );
    c.fillStyle = theme === "dark" ? "#17191e" : "#ffffff";
    c.fill();
    c.lineWidth = 1;
    c.stroke();
    c.strokeStyle = theme === "dark" ? "#36444f" : "#cad5dc";
    c.lineWidth = 1;
    c.beginPath();
    c.moveTo(10, cy);
    c.lineTo(w - 10, cy);
    c.moveTo(cx, 10);
    c.lineTo(cx, h - 10);
    c.stroke();
    c.fillStyle = "#8b9aa8";
    c.font = "13px Consolas";
    c.fillText("X →", w - 50, cy - 5);
    c.fillText("Y ↑", cx + 6, 18);
    p.dividers_x.forEach((x) => {
      c.strokeStyle = "#00a896";
      c.beginPath();
      c.moveTo(cx + x * s, cy - (p.depth_y * s) / 2);
      c.lineTo(cx + x * s, cy + (p.depth_y * s) / 2);
      c.stroke();
    });
    p.dividers_y.forEach((y) => {
      c.beginPath();
      c.moveTo(cx - (p.width_x * s) / 2, cy - y * s);
      c.lineTo(cx + (p.width_x * s) / 2, cy - y * s);
      c.stroke();
    });
    p.standoffs.forEach((q, i) => {
      c.fillStyle = "#00a896";
      c.beginPath();
      c.arc(
        cx + q.x * s,
        cy - q.y * s,
        (q.outer_diameter * s) / 2,
        0,
        Math.PI * 2,
      );
      c.fill();
      c.fillStyle = theme === "dark" ? "#16181d" : "#fff";
      c.beginPath();
      c.arc(
        cx + q.x * s,
        cy - q.y * s,
        (q.hole_diameter * s) / 2,
        0,
        Math.PI * 2,
      );
      c.fill();
      c.fillStyle = "#ffcf77";
      c.fillText(String(i + 1), cx + q.x * s + 8, cy - q.y * s - 8);
    });
    const stroke = penStroke?.source === "plan" ? strokeLine(penStroke) : null;
    if (stroke) {
      c.save();
      c.strokeStyle = stroke.remove ? "#ff5d5d" : "#ffcf77";
      c.lineWidth = 2;
      c.setLineDash([6, 4]);
      c.beginPath();
      if (stroke.key === "dividers_x") {
        c.moveTo(cx + stroke.value * s, cy - (p.depth_y * s) / 2);
        c.lineTo(cx + stroke.value * s, cy + (p.depth_y * s) / 2);
      } else {
        c.moveTo(cx - (p.width_x * s) / 2, cy - stroke.value * s);
        c.lineTo(cx + (p.width_x * s) / 2, cy - stroke.value * s);
      }
      c.stroke();
      c.restore();
      c.fillStyle = c.strokeStyle;
      c.fillText(stroke.label, 12, h - 10);
    }
  }
  $("plan").onpointerdown = (e) => {
    const r = $("plan").getBoundingClientRect(),
      x = ((e.clientX - r.left) * 500) / r.width,
      y = ((e.clientY - r.top) * 330) / r.height,
      s = Math.min(455 / p.width_x, 285 / p.depth_y);
    const i = p.standoffs.findIndex(
      (q) =>
        Math.hypot(x - (250 + q.x * s), y - (165 - q.y * s)) <
        Math.max(12, (q.outer_diameter * s) / 2),
    );
    if (i >= 0) {
      snapshot();
      drag = i;
      $("plan").setPointerCapture(e.pointerId);
    } else if (pencil) {
      const hit = planHit(e);
      if (hit) {
        penStroke = { start: hit, cur: hit, source: "plan" };
        $("plan").setPointerCapture(e.pointerId);
        drawPlan();
      }
    }
  };
  $("plan").onpointermove = (e) => {
    if (penStroke?.source === "plan") {
      const hit = planHit(e, true);
      if (hit) penStroke.cur = hit;
      drawPlan();
      return;
    }
    if (drag === null) return;
    requestPreview(false);
    const r = $("plan").getBoundingClientRect(),
      s = Math.min(455 / p.width_x, 285 / p.depth_y);
    p.standoffs[drag].x =
      Math.round(((((e.clientX - r.left) * 500) / r.width - 250) / s) * 10) /
      10;
    p.standoffs[drag].y =
      Math.round(((165 - ((e.clientY - r.top) * 330) / r.height) / s) * 10) /
      10;
    drawPlan();
  };
  $("plan").onpointerup = () => {
    if (penStroke?.source === "plan") {
      const stroke = penStroke;
      penStroke = null;
      commitStroke(stroke);
      drawPlan();
      return;
    }
    if (drag !== null) {
      drag = null;
      features();
      requestPreview();
    }
  };
  function busy(on) {
    document.querySelectorAll("[data-action]").forEach((b) => {
      if (b.dataset.action !== "open_folder") b.disabled = on;
    });
  }
  function manufacture(type, format) {
    p.export_target = $("target").value;
    p.lang = lang === "pt" ? "pt" : "en";
    busy(true);
    status(tr("generating"));
    if (!send({ type, format, params: p, export_target: p.export_target })) {
      busy(false);
      status(tr("noHost"));
    }
  }
  $("send").onclick = () => manufacture("send_to_plater", "3mf");
  $("stl").onclick = () => manufacture("export_file", "stl");
  $("mf").onclick = () => manufacture("export_file", "3mf");
  function receive(raw) {
    let m = raw?.data ?? raw;
    try {
      if (typeof m === "string") m = JSON.parse(m);
    } catch (_) {
      return;
    }
    if (!m || typeof m !== "object") return;
    if (typeof typoReceive === "function" && typoReceive(m)) return;
    if (typeof shapeReceive === "function" && shapeReceive(m)) return;
    if (typeof m.type === "string" && m.type.startsWith("tc_")) {
      // Threaded Container Designer replies never touch the box design state.
      if (window.TC_DESIGNER) window.TC_DESIGNER.receive(m);
      return;
    }
    if (typeof m.type === "string" && m.type.startsWith("fp_")) {
      // Functional Parts replies never touch the box design state.
      if (window.FP_DESIGNER) window.FP_DESIGNER.receive(m);
      return;
    }
    if (m.type === "support_result") {
      if (!m.ok) document.querySelectorAll('.project-support a').forEach(a => { if (a.getAttribute('href') === m.url) a.textContent = m.url; });
      return;
    }
    if (m.type === "language_changed") {
      const own = m.origin === INITIAL.mode && m.language_client_id === languageClientId;
      if (own && m.language_request_id < pendingLanguageRequest) return;
      if (own && m.language_request_id === pendingLanguageRequest) pendingLanguageRequest = 0;
      if (m.revision && m.revision < lastLanguageRevision) return;
      lastLanguageRevision = m.revision || lastLanguageRevision;
      selectLanguage(m.lang, false);
      return;
    }
    if (m.type === "randomize_result") {
      if (m.ok) setDesign(m.params);
      else status(localeMessage(m.message, lang), true);
      return;
    }
    if (m.type === "design_changed") {
      if (localDirty) return;
      p = clone(m.params);
      sync();
      requestPreview();
      return;
    }
    if (m.type === "init_state") {
      if (m.lang) selectLanguage(m.lang, false);
      if (m.host) {
        INITIAL.host = m.host;
        updatePrinter();
      }
      resolveHostTheme(m);
      if (m.user_presets) {
        INITIAL.user_presets = m.user_presets;
        presets();
      }
      return;
    }
    if (m.type === "presets_result") {
      INITIAL.user_presets = m.user_presets;
      presets();
      return;
    }
    if (m.type === "preview_result") {
      if (m.request_id && m.request_id !== latest) return;
      if (!m.ok) {
        if (Array.isArray(m.holders)) INITIAL.holders = m.holders;
        status(localeMessage(m.message, lang), true);
        return;
      }
      if (
        ["snap_latch", "rugged_box"].includes(m.params?.style) &&
        (!m.latch_motion?.clip_left || !m.latch_motion?.clip_right)
      ) {
        status(tr("latchMotionUnavailable"), true);
        return;
      }
      if (m.params?.style === "snap_latch") {
        try {
          for (const part of ["clip_left", "clip_right", "lid"])
            snapLatchTransform(part, 0, m.latch_motion);
        } catch (_) {
          status(tr("latchMotionUnavailable"), true);
          return;
        }
      }
      if (m.params?.style === "rugged_box") {
        try {
          validateRuggedMotion(m.params, m.hinge, m.latch_motion);
        } catch (_) {
          status(tr("latchMotionUnavailable"), true);
          return;
        }
      }
      localDirty = false;
      p = clone(m.params);
      p.lang = lang === "pt" ? "pt" : "en";
      p.theme = theme;
      meshParams = clone(m.params);
      INITIAL.hinge = m.hinge;
      INITIAL.print_bounds = m.print_bounds || null;
      INITIAL.latch_motion = m.latch_motion || null;
      INITIAL.drawer_motion = m.drawer_motion || null;
      INITIAL.drawer_report = m.drawer_report || null;
      if (typeof renderDrawerReport === "function") renderDrawerReport();
      INITIAL.mounting_report = m.mounting_report || null;
      if (typeof renderMountReport === "function") renderMountReport();
      INITIAL.preview_mode = m.preview_mode || "assembly";
      INITIAL.trays = m.trays || [];
      INITIAL.holders = m.holders || [];
      if (!m.geometry_key || m.geometry_key !== meshRevisionKey) {
        loadMeshes(m.meshes, false);
        meshRevisionKey = m.geometry_key || null;
      }
      $("volume").textContent = m.volume_cm3.toFixed(1);
      $("triangles").textContent =
        (m.meshes.reduce((s, x) => s + x.triangle_count, 0) / 1000).toFixed(0) +
        "k";
      lastInterfaceError = Math.max(...m.meshes.map((x) => x.interface_error_mm));
      updatePreviewText();
      status(tr("ready"), false, "ready");
      sync();
      if (typeof typoAfterPreview === "function") typoAfterPreview(m);
      return;
    }
    if (m.type === "action_result") {
      busy(false);
      status(m.message ? localeMessage(m.message, lang) : String(m.ok), !m.ok);
    }
  }
  window.addEventListener("message", receive);
  if (window.chrome?.webview)
    window.chrome.webview.addEventListener("message", receive);
  if (window.orca?.onMessage) window.orca.onMessage(receive);
  window.receiveBoxMessage = receive;
  // Canonical material, three-light shader, bed grid and CAD annotation styling
  // adapted from the MIT Orca Studio reference. Geometry always comes from Python.
  let gl = $("gl").getContext("webgl2", {
      antialias: true,
      alpha: false,
      depth: true,
    }),
    program = null,
    lineProg = null,
    bedBuffer = null,
    bedVertCount = 0,
    yaw = -0.75,
    pitch = 0.68,
    zoom = 1,
    orbit = null,
    material = "emerald_silk",
    wire = false,
    calipers = false,
    spin = false,
    cutAxis = "y",
    lastFrame = null;
  const TWO_PI = Math.PI * 2;
  const shaderUniformLocations = new Map();
  function uniformLocation(shader, name) {
    let locations = shaderUniformLocations.get(shader);
    if (!locations) {
      locations = new Map();
      shaderUniformLocations.set(shader, locations);
    }
    if (!locations.has(name))
      locations.set(name, gl.getUniformLocation(shader, name));
    return locations.get(name);
  }
  const MATERIAL_PRESETS = {
    emerald_silk: {
      base: [0.02, 0.72, 0.63],
      saucer: [0.14, 0.24, 0.25],
      rough: 0.22,
      metal: 0.3,
    },
    terracotta: {
      base: [0.79, 0.4, 0.28],
      saucer: [0.68, 0.34, 0.24],
      rough: 0.78,
      metal: 0.02,
    },
    matte_ceramic: {
      base: [0.91, 0.9, 0.87],
      saucer: [0.8, 0.78, 0.74],
      rough: 0.66,
      metal: 0.02,
    },
    copper_bronze: {
      base: [0.76, 0.48, 0.31],
      saucer: [0.36, 0.25, 0.2],
      rough: 0.26,
      metal: 0.72,
    },
    xray: {
      base: [0.04, 0.8, 0.72],
      saucer: [0.16, 0.48, 0.52],
      rough: 0.18,
      metal: 0.15,
    },
    heatmap: {
      base: [0.05, 0.76, 0.45],
      saucer: [0.05, 0.76, 0.45],
      rough: 0.55,
      metal: 0.05,
    },
  };
  function shader(type, source) {
    const s = gl.createShader(type);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
      throw Error(gl.getShaderInfoLog(s));
    return s;
  }
  function compileProgram(vs, fs) {
    const p = gl.createProgram();
    gl.attachShader(p, shader(gl.VERTEX_SHADER, vs));
    gl.attachShader(p, shader(gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS))
      throw Error(gl.getProgramInfoLog(p));
    return p;
  }
  function initializeGL() {
    if (!gl) {
      status(localeMessage("WebGL2 is unavailable.", lang), true);
      return;
    }
    program = compileProgram(
      `#version 300 es
 precision highp float;layout(location=0)in vec3 a_pos;layout(location=1)in vec3 a_nrm;layout(location=2)in float a_role;
 uniform mat4 u_mvp;uniform mat4 u_model;out vec3 v_pos;out vec3 v_localPos;out vec3 v_nrm;out float v_ovh;out float v_part;out float v_surfaceRole;
 void main(){vec4 w=u_model*vec4(a_pos,1.0);v_pos=w.xyz;v_localPos=a_pos;v_nrm=mat3(u_model)*a_nrm;v_ovh=degrees(asin(clamp(-normalize(v_nrm).z,0.0,1.0)));v_part=0.0;v_surfaceRole=a_role;gl_Position=u_mvp*w;}`,
      `#version 300 es
      precision highp float;
      in vec3 v_pos;
      in vec3 v_localPos;
      in vec3 v_nrm;
      in float v_ovh;
      in float v_part;
      in float v_surfaceRole;
      uniform vec3 u_eye;
      uniform mat4 u_model;
      uniform vec3 u_baseColor;
      uniform vec3 u_saucerColor;
      uniform float u_roughness;
      uniform float u_metallic;
      uniform float u_heatmap;
      uniform float u_xrayMode;
      uniform float u_clipMode;
      uniform float u_clipVal;
      uniform float u_passMode;
      uniform float u_lightTheme;
      out vec4 outColor;

      vec3 heatmapColor(float deg) {
        vec3 safeA = vec3(0.02, 0.76, 0.45);
        vec3 safeB = vec3(0.18, 0.85, 0.42);
        vec3 warn  = vec3(1.00, 0.68, 0.02);
        vec3 crit  = vec3(0.98, 0.20, 0.16);
        if (deg <= 42.0) return mix(safeA, safeB, clamp(deg / 42.0, 0.0, 1.0));
        if (deg <= 46.0) return mix(safeB, warn, (deg - 42.0) / 4.0);
        if (deg <= 55.0) return mix(warn, crit, (deg - 46.0) / 9.0);
        return crit;
      }

      void main() {
        // Derivatives precede clipping/discard so every fragment quad is defined.
        vec3 faceCross = cross(dFdx(v_localPos), dFdy(v_localPos));
        vec3 localFace = faceCross / max(length(faceCross), 1e-12);
        float clipRim = 0.0;
        if (u_clipMode > 0.5 && u_passMode < 0.5) {
          float dist = (u_clipMode < 1.5) ? (v_pos.y - u_clipVal) : (u_clipVal - v_pos.z);
          if (dist < 0.0) {
            discard;
          }
          if (dist < 1.45) {
            clipRim = 1.0 - (dist / 1.45);
          }
        } else if (u_clipMode > 0.5 && u_clipMode < 1.5 && u_passMode > 1.5) {
          if (v_pos.y < u_clipVal) discard;
        }

        // Special Pass 1: Solid Horizontal Z-Slice CAD Cross-Section Cap
        if (u_passMode > 0.5 && u_passMode < 1.5) {
          float hatch = sin((v_pos.x + v_pos.y) * 2.35);
          vec3 capA = vec3(1.00, 0.76, 0.20);
          vec3 capB = vec3(0.08, 0.92, 0.80);
          vec3 cCol = mix(capA, capB, hatch > 0.25 ? 0.65 : 0.12);
          outColor = vec4(cCol, u_xrayMode > 0.5 ? 0.90 : 1.0);
          return;
        }

        // Special Pass 2: Holographic Spiral Mode Top-Cap Indicator Disk
        if (u_passMode > 1.5) {
          float r = length(v_pos.xy);
          float rings = 0.5 + 0.5 * sin(r * 1.45);
          float diag = step(0.35, fract((v_pos.x - v_pos.y) * 0.14));
          vec3 holoCol = mix(vec3(1.00, 0.68, 0.18), vec3(0.10, 0.92, 0.82), rings * 0.65);
          float alpha = 0.18 + 0.20 * diag * rings;
          outColor = vec4(holoCol, alpha);
          return;
        }

        vec3 N = normalize(v_nrm);
        // Large analytic wall/floor triangles must retain their planar normal.
        // Test in the canonical part frame so a rotating lid keeps its creases.
        // Curved triangles retain the interpolated studio normal; no mesh copies.
        float axial = max(max(abs(localFace.x), abs(localFace.y)), abs(localFace.z));
        if (axial > 0.99995) {
          vec3 faceNormal = normalize(mat3(u_model) * localFace);
          if (dot(faceNormal, N) < 0.0) faceNormal = -faceNormal;
          N = faceNormal;
        }
        bool backFace = !gl_FrontFacing;
        if (backFace) N = -N;

        vec3 V = normalize(u_eye - v_pos);
        vec3 L1 = normalize(vec3(-0.52, -0.64, 0.56));
        vec3 L2 = normalize(vec3(0.68, -0.25, 0.42));
        vec3 L3 = normalize(vec3(0.05, 0.82, 0.35));
        float diff1 = max(dot(N, L1), 0.0);
        float diff2 = max(dot(N, L2), 0.0);
        float diff3 = max(dot(N, L3), 0.0);

        // Two-Pass Translucent X-Ray / Wall Caliper Shader
        if (u_xrayMode > 0.5) {
          float ndv = abs(dot(N, V));
          float fresnel = pow(1.0 - clamp(ndv, 0.0, 1.0), 2.15);
          vec3 Hx = normalize(L1 + V);
          float specX = pow(max(dot(N, Hx), 0.0), 54.0) * 0.45;

          vec3 xCol;
          float xAlpha;
          if (v_surfaceRole > 0.5 && v_surfaceRole < 1.5) {
            // Inner cavity wall, inner floor, and drainage holes -> warm glowing amber/coral!
            bool isFloorPlane = abs(N.z) > 0.68;
            vec3 innerBase = isFloorPlane ? vec3(1.00, 0.43, 0.18) : vec3(1.00, 0.58, 0.22);
            if (u_lightTheme > 0.5) innerBase *= 0.88;
            xCol = innerBase * (0.48 + 0.55 * diff1 + 0.25 * diff2)
                 + vec3(1.00, 0.84, 0.46) * (fresnel * 0.65 + specX * 0.5);
            xAlpha = isFloorPlane ? (0.52 + 0.28 * fresnel) : (0.35 + 0.42 * fresnel);
          } else if (v_surfaceRole >= 1.5) {
            // Top mouth lip / rim -> crisp luminous cyan-gold ring
            xCol = vec3(0.28, 0.96, 0.86) * (0.58 + 0.42 * diff1) + vec3(0.85) * specX;
            xAlpha = 0.62 + 0.28 * fresnel;
          } else {
            // Outer wall -> smoky emerald/cyan glass with Fresnel rim glow
            vec3 glassBase = (u_lightTheme > 0.5) ? vec3(0.00, 0.56, 0.52) : vec3(0.05, 0.82, 0.74);
            if (v_part > 0.5) glassBase = (u_lightTheme > 0.5) ? vec3(0.22, 0.42, 0.46) : vec3(0.18, 0.55, 0.58);
            xCol = glassBase * (0.40 + 0.52 * diff1 + 0.22 * diff2)
                 + vec3(0.46, 0.98, 0.92) * (fresnel * 0.78)
                 + vec3(1.0) * specX;
            xAlpha = 0.15 + 0.48 * fresnel + specX * 0.28;
          }

          if (backFace) xAlpha *= 0.76;
          if (clipRim > 0.01) {
            xCol = mix(xCol, vec3(1.00, 0.82, 0.24), clipRim * 0.88);
            xAlpha = max(xAlpha, 0.94 * clipRim);
          }
          outColor = vec4(clamp(xCol, 0.0, 1.0), clamp(xAlpha, 0.08, 0.95));
          return;
        }

        // Standard Opaque PBR-Lite Studio Shading
        vec3 albedo = v_part > 0.5 ? u_saucerColor : u_baseColor;
        if (u_heatmap > 0.5) {
          albedo = heatmapColor(v_ovh);
        } else if (u_clipMode > 0.5 && v_surfaceRole > 0.5 && v_surfaceRole < 1.5) {
          albedo = mix(albedo, vec3(0.98, 0.58, 0.24), 0.42);
        } else if (backFace && u_clipMode > 0.5) {
          albedo = mix(albedo, vec3(1.0, 0.72, 0.28), 0.45);
        }

        float layerWave = 0.985 + 0.015 * sin(v_pos.z * 31.4159);
        albedo *= layerWave;

        vec3 H1 = normalize(L1 + V);
        float shininess = mix(96.0, 14.0, u_roughness);
        float spec1 = pow(max(dot(N, H1), 0.0), shininess) * mix(0.28, 0.85, 1.0 - u_roughness);

        float hemi = 0.5 + 0.5 * N.z;
        vec3 ambient = mix(vec3(0.14, 0.16, 0.20), vec3(0.34, 0.37, 0.42), hemi);
        float rim = pow(1.0 - max(dot(N, V), 0.0), 3.2) * 0.22;

        vec3 specTint = mix(vec3(1.0), albedo, u_metallic);
        vec3 color = albedo * (ambient + 0.78 * diff1 + 0.32 * diff2 + 0.22 * diff3)
                   + specTint * spec1
                   + vec3(0.55, 0.85, 0.80) * rim;

        if (clipRim > 0.01) {
          color = mix(color, vec3(1.00, 0.80, 0.22), clipRim * 0.85);
        }

        color = pow(clamp(color, 0.0, 1.0), vec3(0.92));
        outColor = vec4(color, 1.0);
      }
    `,
    );
    lineProg = compileProgram(
      `#version 300 es
 precision highp float;layout(location=0)in vec3 a_pos;uniform mat4 u_mvp;void main(){gl_Position=u_mvp*vec4(a_pos,1.0);}`,
      `#version 300 es
 precision highp float;uniform vec4 u_color;out vec4 outColor;void main(){outColor=u_color;}`,
    );
    bedBuffer = gl.createBuffer();
    rebuildBedGeometry();
    gl.enable(gl.DEPTH_TEST);
  }
  function currentPrinter() {
    return (
      INITIAL.host || {
        bed_x: 220,
        bed_y: 220,
        max_z: 250,
        nozzle_mm: 0.4,
        line_width_mm: 0.42,
      }
    );
  }
  function rebuildBedGeometry() {
    if (!gl || !bedBuffer) return;
    const bx = Math.max(80, Number(currentPrinter().bed_x) || 220);
    const by = Math.max(80, Number(currentPrinter().bed_y) || 220);
    const hx = 0.5 * bx;
    const hy = 0.5 * by;
    const isCircular =
      String(currentPrinter().bed_shape || "").toLowerCase() === "circular";
    const verts = [];

    const step = bx > 320 || by > 320 ? 30 : 20;
    if (isCircular) {
      const rBed = Math.min(hx, hy);
      const rSq = rBed * rBed;
      for (
        let x = -Math.floor(rBed / step) * step;
        x <= rBed + 0.01;
        x += step
      ) {
        const spanY = Math.sqrt(Math.max(0.0, rSq - x * x));
        if (spanY > 1.0) verts.push(x, -spanY, -0.08, x, spanY, -0.08);
      }
      for (
        let y = -Math.floor(rBed / step) * step;
        y <= rBed + 0.01;
        y += step
      ) {
        const spanX = Math.sqrt(Math.max(0.0, rSq - y * y));
        if (spanX > 1.0) verts.push(-spanX, y, -0.08, spanX, y, -0.08);
      }
      const ringSegs = 72;
      for (let s = 0; s < ringSegs; s++) {
        const a0 = (TWO_PI * s) / ringSegs;
        const a1 = (TWO_PI * (s + 1)) / ringSegs;
        verts.push(
          rBed * Math.cos(a0),
          rBed * Math.sin(a0),
          0.02,
          rBed * Math.cos(a1),
          rBed * Math.sin(a1),
          0.02,
        );
      }
      verts.push(-16, -rBed - 4, 0.02, 16, -rBed - 4, 0.02);
    } else {
      for (let x = -Math.floor(hx / step) * step; x <= hx + 0.01; x += step) {
        verts.push(x, -hy, -0.08, x, hy, -0.08);
      }
      for (let y = -Math.floor(hy / step) * step; y <= hy + 0.01; y += step) {
        verts.push(-hx, y, -0.08, hx, y, -0.08);
      }
      verts.push(
        -hx,
        -hy,
        0.02,
        hx,
        -hy,
        0.02,
        hx,
        -hy,
        0.02,
        hx,
        hy,
        0.02,
        hx,
        hy,
        0.02,
        -hx,
        hy,
        0.02,
        -hx,
        hy,
        0.02,
        -hx,
        -hy,
        0.02,
      );
      verts.push(-18, -hy - 4, 0.02, 18, -hy - 4, 0.02);
    }

    const arr = new Float32Array(verts);
    bedVertCount = arr.length / 3;
    gl.bindBuffer(gl.ARRAY_BUFFER, bedBuffer);
    gl.bufferData(gl.ARRAY_BUFFER, arr, gl.STATIC_DRAW);
  }

  const I = () =>
    new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  function mult(a, b) {
    const c = new Float32Array(16);
    for (let col = 0; col < 4; col++)
      for (let row = 0; row < 4; row++)
        for (let k = 0; k < 4; k++)
          c[col * 4 + row] += a[k * 4 + row] * b[col * 4 + k];
    return c;
  }
  function translateM(x, y, z) {
    const m = I();
    m[12] = x;
    m[13] = y;
    m[14] = z;
    return m;
  }
  function rotateX(a) {
    const m = I();
    m[5] = Math.cos(a);
    m[6] = Math.sin(a);
    m[9] = -Math.sin(a);
    m[10] = Math.cos(a);
    return m;
  }
  function normalize(v) {
    const l = Math.hypot(...v) || 1;
    return v.map((x) => x / l);
  }
  function cross(a, b) {
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0],
    ];
  }
  function dot(a, b) {
    return a.reduce((s, x, i) => s + x * b[i], 0);
  }
  function openingFraction(value = Number($("open").value)) {
    const shape = typeof meshParams === "undefined" ? p : meshParams;
    return value / (shape.style === "clamshell_pip" ? 180 : 100);
  }
  function openingLabel() {
    const suffix = meshParams.style === "clamshell_pip" ? "°" : "%";
    $("openValue").textContent = Math.round(Number($("open").value)) + suffix;
    if (meshParams.style === "snap_latch") updateLatchMotionStatus();
    if (meshParams.style === "rugged_box") updateRuggedMotionStatus();
  }
  function configureOpening() {
    const nextStyle = meshParams.style;
    const isClamshell = nextStyle === "clamshell_pip";
    $("open").max = isClamshell ? "180" : "100";
    if (isClamshell && openingStyle !== nextStyle) $("open").value = "180";
    else if (["snap_latch", "rugged_box"].includes(nextStyle) && openingStyle !== nextStyle)
      $("open").value = "0";
    else if (
      !isClamshell &&
      !["snap_latch", "rugged_box"].includes(nextStyle) &&
      ["clamshell_pip", "snap_latch", "rugged_box"].includes(openingStyle)
    )
      $("open").value = "25";
    openingStyle = nextStyle;
    openingLabel();
  }
  function snapLatchTransform(part, opening, motion) {
    if (part !== "lid" && !part.startsWith("clip")) return I();
    const left = motion?.clip_left;
    const right = motion?.clip_right;
    if (!left || !right) throw Error("Missing latch motion metadata");
    for (const info of [left, right]) {
      if (!info.pivot || ![info.pivot.x, info.pivot.y, info.pivot.z, info.release_fraction, info.release_angle, info.lid_lift_mm].every(Number.isFinite) || info.release_fraction <= 0 || info.release_fraction >= 1 || info.release_angle <= 0 || info.lid_lift_mm <= 0)
        throw Error("Invalid latch motion metadata");
    }
    const phase = Math.max(0, Math.min(1, opening));
    const releaseFraction = Math.max(
      left.release_fraction,
      right.release_fraction,
    );
    if (part === "lid") {
      const liftPhase = Math.max(
        0,
        Math.min(1, (phase - releaseFraction) / (1 - releaseFraction)),
      );
      return translateM(0, 0, liftPhase * left.lid_lift_mm);
    }
    const info = motion[part];
    if (!info) throw Error("Unknown latch part: " + part);
    const angle =
      (Math.min(1, phase / info.release_fraction) *
        info.release_angle *
        Math.PI) /
      180;
    const pivot = info.pivot;
    return mult(
      translateM(pivot.x, pivot.y, pivot.z),
      mult(rotateX(angle), translateM(-pivot.x, -pivot.y, -pivot.z)),
    );
  }
  function updateLatchMotionStatus() {
    const label = $("latch-motion-phase");
    const info = INITIAL.latch_motion?.clip_left;
    label.hidden = !info;
    if (!info) return;
    const phase = openingFraction();
    const key =
      phase <= 0
        ? "latchesEngaged"
        : phase < info.release_fraction
          ? "releasingLatches"
          : phase < 1
            ? "liftingLid"
            : "lidRemoved";
    const message = tr(key);
    if (label.textContent !== message) label.textContent = message;
  }
  function updateRuggedMotionStatus() {
    const label = $("rugged-motion-phase");
    if (!label) return;
    const shape = typeof meshParams === "undefined" ? p : meshParams;
    label.hidden = shape.style !== "rugged_box" || INITIAL.preview_mode === "calibration";
    if (label.hidden) return;
    const phase = openingFraction();
    const message = tr(phase <= 0 ? "ruggedClosed" : phase < 0.25 ? "ruggedReleasing" : phase < 1 ? "ruggedOpening" : "ruggedOpen");
    if (label.textContent !== message) label.textContent = message;
  }
  function validateRuggedMotion(shape, hinge, motion) {
    const near = (actual, expected) => Number.isFinite(actual) && Math.abs(actual - expected) < 1e-5;
    if (hinge?.axis !== "x" || hinge?.open_sign !== -1 ||
        !near(hinge.y, shape.depth_y / 2 + 4.75) || !near(hinge.z, shape.height_z))
      throw Error("Invalid rear hinge snapshot");
    for (const [index, part] of ["clip_left", "clip_right"].entries()) {
      const info = motion?.[part];
      const cx = (index ? 1 : -1) * (shape.width_x / 2 - shape.corner_radius - 20.75);
      if (info?.attachment !== "lid" || info?.axis !== "x" || info?.open_sign !== -1 ||
          !near(info.release_fraction, 0.25) || !near(info.release_angle, 90) ||
          !near(info.pivot?.x, cx) || !near(info.pivot?.y, -shape.depth_y / 2 - 3) ||
          !near(info.pivot?.z, shape.height_z + shape.rugged_lid_height - 10))
        throw Error("Invalid lid-mounted latch snapshot");
    }
  }
  function partTransform(part, opening = openingFraction(), offset = null) {
    const shape = typeof meshParams === "undefined" ? p : meshParams;
    const base = offset || [0, 0, 0];
    const explode = (typeof organizationReady !== "undefined" && organizationReady) ? lidExplodeZ(part) : 0;
    const frame = translateM(base[0], base[1], base[2] + explode);
    if (INITIAL.preview_mode === "calibration") return frame;
    // Suspended trays lift straight out of the enclosure (and apart when exploded).
    if ((typeof organizationReady !== "undefined" && organizationReady) && part.startsWith("tray_"))
      return mult(frame, translateM(0, 0, trayOffsetZ(part)));
    if (INITIAL.drawer_motion) {
      // Drawer module: the opening slider slides each drawer along its rails
      // up to its real mechanical travel; the cabinet and stop keys stay put.
      const info = INITIAL.drawer_motion[part];
      if (!info) return frame;
      if (INITIAL.drawer_preview_index && info.index !== INITIAL.drawer_preview_index) return frame;
      const travel = Math.max(0, Math.min(1, opening)) * info.travel;
      return mult(frame, translateM(info.axis[0] * travel, info.axis[1] * travel, info.axis[2] * travel));
    }
    if (shape.style === "snap_latch")
      return mult(
        frame,
        snapLatchTransform(part, opening, INITIAL.latch_motion),
      );
    let model = I();
    if (shape.style === "rugged_box") {
      // Release each lid-mounted latch before opening the rear hinge.
      const phase = Math.max(0, Math.min(1, opening));
      const info = INITIAL.latch_motion?.[part];
      const releaseFraction = info?.release_fraction || 0.25;
      const h = INITIAL.hinge;
      if (!h) return frame;
      const lidAngle = (h.open_sign || -1) * Math.PI * Math.max(0, (phase - releaseFraction) / (1 - releaseFraction));
      const lidMotion = mult(translateM(0, h.y, h.z), mult(rotateX(lidAngle), translateM(0, -h.y, -h.z)));
      if (part.startsWith("clip") && info) {
        const q = info.pivot;
        const theta = (info.open_sign || -1) * info.release_angle * Math.PI / 180 * Math.min(1, phase / releaseFraction);
        const release = mult(translateM(q.x, q.y, q.z), mult(rotateX(theta), translateM(-q.x, -q.y, -q.z)));
        model = mult(lidMotion, release);
      } else if (part === "lid") model = lidMotion;
      return mult(frame, model);
    }
    if (part === "lid") {
      if (shape.style === "clamshell_pip") {
        const h = INITIAL.hinge || {
          y: shape.depth_y / 2 + 5,
          z: shape.height_z - 4,
        };
        model = mult(
          translateM(0, h.y, h.z),
          mult(rotateX(-opening * Math.PI), translateM(0, -h.y, -h.z)),
        );
      } else if (shape.style === "sliding_lid")
        model = translateM(0, -opening * (shape.depth_y + 10), 0);
      else model = translateM(0, 0, opening * 50);
    }
    return mult(frame, model);
  }
  function transformPoint(m, x, y, z) {
    return [
      m[0] * x + m[4] * y + m[8] * z + m[12],
      m[1] * x + m[5] * y + m[9] * z + m[13],
      m[2] * x + m[6] * y + m[10] * z + m[14],
    ];
  }
  function sceneBounds(opening = openingFraction()) {
    if (!meshes.length) return null;
    const lo = [Infinity, Infinity, Infinity],
      hi = [-Infinity, -Infinity, -Infinity];
    for (const mesh of meshes) {
      if (typeof pencil !== "undefined" && pencil && (typeof pencilHides === "function" ? pencilHides(mesh) : mesh.part !== "base" && meshes.some((m) => m.part === "base")))
        continue;
      if ((typeof organizationReady !== "undefined" && organizationReady) && trayHidden(mesh)) continue;
      const m = partTransform(mesh.part, opening, mesh.preview_offset),
        b = mesh.bounds;
      for (const x of [b.min[0], b.max[0]])
        for (const y of [b.min[1], b.max[1]])
          for (const z of [b.min[2], b.max[2]]) {
            const q = transformPoint(m, x, y, z);
            for (let a = 0; a < 3; a++) {
              lo[a] = Math.min(lo[a], q[a]);
              hi[a] = Math.max(hi[a], q[a]);
            }
          }
    }
    return {
      min: lo,
      max: hi,
      size: hi.map((x, i) => x - lo[i]),
      center: hi.map((x, i) => (x + lo[i]) / 2),
    };
  }
  function camera(aspect) {
    const b = sceneBounds() || {
        min: [-0.5, -0.5, -0.5],
        max: [0.5, 0.5, 0.5],
        center: [0, 0, 0],
        size: [1, 1, 1],
      },
      target = b.center;
    const radius = Math.max(0.1, Math.hypot(...b.size) / 2),
      fov = (38 * Math.PI) / 180,
      fitAngle = Math.min(fov, 2 * Math.atan(Math.tan(fov / 2) * aspect)),
      distance = ((radius / Math.sin(fitAngle / 2)) * 1.12) / zoom;
    const eye = [
        target[0] + distance * Math.cos(yaw) * Math.cos(pitch),
        target[1] + distance * Math.sin(yaw) * Math.cos(pitch),
        target[2] + distance * Math.sin(pitch),
      ],
      z = normalize(eye.map((x, i) => x - target[i])),
      x = normalize(cross([0, 0, 1], z)),
      y = cross(z, x),
      view = new Float32Array([
        x[0],
        y[0],
        z[0],
        0,
        x[1],
        y[1],
        z[1],
        0,
        x[2],
        y[2],
        z[2],
        0,
        -dot(x, eye),
        -dot(y, eye),
        -dot(z, eye),
        1,
      ]),
      near = Math.max(0.01, distance - radius * 1.7),
      far = Math.max(100, distance + radius * 3),
      f = 1 / Math.tan(fov / 2),
      projection = new Float32Array([
        f / aspect,
        0,
        0,
        0,
        0,
        f,
        0,
        0,
        0,
        0,
        (far + near) / (near - far),
        -1,
        0,
        0,
        (2 * far * near) / (near - far),
        0,
      ]);
    return {
      mvp: mult(projection, view),
      eye,
      bounds: b,
      distance,
      target,
      axes: { x, y, z, tanHalf: Math.tan(fov / 2), aspect },
    };
  }
  function decode(s, ctor) {
    if (typeof Uint8Array.fromBase64 === "function")
      return new ctor(Uint8Array.fromBase64(s).buffer);
    const b = atob(s),
      a = new Uint8Array(b.length);
    for (let i = 0; i < b.length; i++) a[i] = b.charCodeAt(i);
    return new ctor(a.buffer);
  }
  function loadMeshes(items, drawImmediately = true) {
    configureOpening();
    const calibration = INITIAL.preview_mode === "calibration";
    const fixedOpening =
      ["open_bin", "stackable_bin"].includes(meshParams.style) &&
      meshParams.drawer_system?.enabled !== true;
    $("open").disabled = calibration || fixedOpening;
    $("play").disabled = calibration || fixedOpening;
    if (calibration || fixedOpening) {
      playing = false;
      $("play").textContent = "▶";
    }
    if (!gl) return;
    const deletedBuffers = new Set();
    for (const m of meshes) {
      for (const b of [m.pb, m.nb, m.rb, m.ib, m.wireBuffer])
        if (b && !deletedBuffers.has(b)) {
          gl.deleteBuffer(b);
          deletedBuffers.add(b);
        }
      gl.deleteVertexArray(m.vao);
    }
    // Float32 values compare through their bits, including signed zero. These
    // candidates live only for this load; CPU normals are not kept in meshes.
    const normalBuffers = [], indexBuffers = [];
    const sameBits = (a, b) => {
      if (a.length !== b.length) return false;
      for (let i = 0; i < a.length; i++)
        if (a[i] !== b[i]) return false;
      return true;
    };
    meshes = items.map((item) => {
      const pos = decode(item.vertices, Float32Array),
        tri = decode(item.triangles, Uint32Array),
        norm = new Float32Array(pos.length),
        roles = new Float32Array(pos.length / 3);
      const lo = [Infinity, Infinity, Infinity],
        hi = [-Infinity, -Infinity, -Infinity];
      let maxDownwardRatio = 0;
      for (let i = 0; i < pos.length; i += 3)
        for (let a = 0; a < 3; a++) {
          lo[a] = Math.min(lo[a], pos[i + a]);
          hi[a] = Math.max(hi[a], pos[i + a]);
        }
      for (let i = 0; i < tri.length; i += 3) {
        const a = tri[i] * 3,
          b = tri[i + 1] * 3,
          c = tri[i + 2] * 3,
          ux = pos[b] - pos[a],
          uy = pos[b + 1] - pos[a + 1],
          uz = pos[b + 2] - pos[a + 2],
          vx = pos[c] - pos[a],
          vy = pos[c + 1] - pos[a + 1],
          vz = pos[c + 2] - pos[a + 2],
          nx = uy * vz - uz * vy,
          ny = uz * vx - ux * vz,
          nz = ux * vy - uy * vx;
        if (nz < 0 && Math.max(pos[a + 2], pos[b + 2], pos[c + 2]) > lo[2] + 0.02) {
          const l = Math.hypot(nx, ny, nz) || 1;
          maxDownwardRatio = Math.max(maxDownwardRatio, Math.min(1, -nz / l));
        }
        // Preserve the exact addition order without allocating an array per face.
        norm[a] += nx; norm[a + 1] += ny; norm[a + 2] += nz;
        norm[b] += nx; norm[b + 1] += ny; norm[b + 2] += nz;
        norm[c] += nx; norm[c + 1] += ny; norm[c + 2] += nz;
      }
      const maxOverhang = Math.asin(maxDownwardRatio) * 180 / Math.PI;
      for (let i = 0; i < norm.length; i += 3) {
        const l = Math.hypot(norm[i], norm[i + 1], norm[i + 2]) || 1;
        norm[i] /= l;
        norm[i + 1] /= l;
        norm[i + 2] /= l;
        const inner = norm[i] * pos[i] + norm[i + 1] * pos[i + 1] < 0,
          innerFloor =
            norm[i + 2] > 0.7 &&
            Math.abs(pos[i + 2] - meshParams.floor_thickness) < 0.03;
        roles[i / 3] =
          inner || innerFloor
            ? 1
            : pos[i + 2] > meshParams.height_z - 0.03 && norm[i + 2] > 0.6
              ? 2
              : 0;
      }
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      const upload = (loc, data, size, sharedBuffer = null) => {
        const b = sharedBuffer || gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        if (!sharedBuffer) gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
        gl.enableVertexAttribArray(loc);
        gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
        return b;
      };
      const normBits = new Uint32Array(norm.buffer, norm.byteOffset, norm.length),
        sharedNormal = normalBuffers.find(entry => sameBits(entry.bits, normBits)),
        sharedIndices = indexBuffers.find(entry => sameBits(entry.indices, tri));
      const pb = upload(0, pos, 3),
        nb = upload(1, norm, 3, sharedNormal?.buffer),
        rb = upload(2, roles, 1),
        ib = sharedIndices?.buffer || gl.createBuffer(),
        indices = sharedIndices?.indices || tri;
      if (!sharedNormal) normalBuffers.push({ bits: normBits, buffer: nb });
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
      if (!sharedIndices) {
        gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, indices, gl.STATIC_DRAW);
        indexBuffers.push({ indices, buffer: ib });
      }
      return {
        // Keep the decoded scene, without retaining its base64 transport strings.
        name: item.name,
        part: item.part,
        role: item.role,
        color: item.color,
        object_id: item.object_id,
        canonical_center: item.canonical_center,
        preview_offset: item.preview_offset,
        volume_cm3: item.volume_cm3,
        interface_error_mm: item.interface_error_mm,
        triangle_count: item.triangle_count,
        bounds: { min: lo, max: hi, size: hi.map((x, i) => x - lo[i]) },
        vao,
        pb,
        nb,
        rb,
        ib,
        count: tri.length,
        indices,
        maxOverhang,
        positions: pos,
      };
    });
    normalBuffers.length = 0;
    indexBuffers.length = 0;
    zoom = 1;
    if (drawImmediately) render();
  }
  function releaseWireBuffers() {
    const deletedBuffers = new Set();
    for (const m of meshes) {
      if (m.wireBuffer && !deletedBuffers.has(m.wireBuffer)) {
        gl.deleteBuffer(m.wireBuffer);
        deletedBuffers.add(m.wireBuffer);
      }
      m.wireBuffer = null;
      m.wireCount = 0;
    }
  }
  function drawLines(buffer, count, mvp, color) {
    gl.useProgram(lineProg);
    gl.uniformMatrix4fv(uniformLocation(lineProg, "u_mvp"), false, mvp);
    gl.uniform4fv(uniformLocation(lineProg, "u_color"), color);
    gl.bindVertexArray(null);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.LINES, 0, count);
  }
  function updateHud(b) {
    if (!b) return;
    if (meshParams.style === "snap_latch") updateLatchMotionStatus();
    // A lifted or exploded tray is a viewing pose, not a printed dimension.
    const posed =
      typeof organizationReady !== "undefined" &&
      organizationReady &&
      (trayView.lift > 0 || trayView.exploded);
    let fitBounds = b;
    if (posed) {
      const saved = { lift: trayView.lift, exploded: trayView.exploded };
      trayView.lift = 0;
      trayView.exploded = false;
      fitBounds = sceneBounds() || b;
      Object.assign(trayView, saved);
    }
    const h = currentPrinter(),
      printSize =
        meshParams.style === "clamshell_pip" && INITIAL.print_bounds?.size
          ? INITIAL.print_bounds.size
          : fitBounds.size,
      fits =
        printSize[0] <= h.bed_x &&
        printSize[1] <= h.bed_y &&
        printSize[2] <= h.max_z;
    $("hud-dims").textContent = b.size.map((x) => x.toFixed(1)).join("×");
    $("hud-wall-floor").textContent =
      `${p.wall_thickness.toFixed(1)} / ${p.floor_thickness.toFixed(1)} mm`;
    $("hud-clearance").textContent =
      Number(
        p.style === "clamshell_pip" ? p.pip_clearance : p.fit_clearance,
      ).toFixed(2) + " mm";
    $("hud-overhang").textContent =
      Math.max(0, ...meshes.map((m) => m.maxOverhang)).toFixed(1) + "°";
    $("hud-status-pill").textContent = fits ? "OK" : "⚠";
    $("hud-status-pill").className =
      "hud-status-pill " + (fits ? "ok" : "warn");
    $("bed-alert-banner").classList.toggle("visible", !fits);
    $("wall-perim-hint").textContent =
      `≈ ${Math.ceil(p.wall_thickness / (h.line_width_mm || 0.42))} ${localeText("walls of", "perímetros de")} ${(h.line_width_mm || 0.42).toFixed(2)} mm`;
  }
  function render() {
    if (!gl || !program) return;
    const cv = $("gl"),
      r = cv.getBoundingClientRect(),
      dpr = Math.min(devicePixelRatio || 1, 2),
      w = Math.max(1, Math.floor(r.width * dpr)),
      h = Math.max(1, Math.floor(r.height * dpr));
    if (cv.width !== w || cv.height !== h) {
      cv.width = w;
      cv.height = h;
    }
    gl.viewport(0, 0, w, h);
    gl.depthMask(true);
    gl.enable(gl.DEPTH_TEST);
    gl.disable(gl.CULL_FACE);
    gl.disable(gl.BLEND);
    if (theme === "light") gl.clearColor(0.84, 0.88, 0.92, 1);
    else gl.clearColor(0.095, 0.11, 0.138, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const cam = camera(w / h);
    lastFrame = { ...cam, cssW: r.width, cssH: r.height };
    drawLines(
      bedBuffer,
      bedVertCount,
      cam.mvp,
      theme === "light" ? [0.35, 0.45, 0.52, 0.45] : [0, 0.72, 0.62, 0.34],
    );
    const value = Number($("cut").value),
      b = cam.bounds,
      clipMode = value === 0 ? 0 : cutAxis === "y" ? 1 : 2,
      clipValue =
        cutAxis === "y"
          ? b.min[1] + b.size[1] * (1 - value / 100)
          : b.min[2] + b.size[2] * (1 - value / 100);
    const mat =
      MATERIAL_PRESETS[$("xray").checked ? "xray" : material] ||
      MATERIAL_PRESETS.emerald_silk;
    for (const m of meshes) {
      // While drawing dividers only the base is shown, so the floor is visible.
      if (typeof pencil !== "undefined" && pencil && (typeof pencilHides === "function" ? pencilHides(m) : m.part !== "base" && meshes.some((x) => x.part === "base")))
        continue;
      if ((typeof organizationReady !== "undefined" && organizationReady) && trayHidden(m)) continue;
      const model = partTransform(m.part, openingFraction(), m.preview_offset);
      gl.useProgram(program);
      gl.uniformMatrix4fv(
        uniformLocation(program, "u_mvp"),
        false,
        cam.mvp,
      );
      gl.uniformMatrix4fv(
        uniformLocation(program, "u_model"),
        false,
        model,
      );
      gl.uniform3fv(uniformLocation(program, "u_eye"), cam.eye);
      gl.uniform3fv(
        uniformLocation(program, "u_baseColor"),
        m.color && /^#[0-9a-f]{6}$/i.test(m.color)
          ? [1, 3, 5].map((i) => parseInt(m.color.slice(i, i + 2), 16) / 255)
          : m.part === "supports"
            ? [1.0, 0.7, 0.18]
            : m.part === "lid" || /^(tray_|box_insert_|mount_|label_)/.test(m.part)
              ? mat.saucer
              : mat.base,
      );
      if (m.role === "text_overlay" || m.role === "inlay") {
        gl.enable(gl.POLYGON_OFFSET_FILL);
        gl.polygonOffset(-1, -2);
      } else gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.uniform3fv(
        uniformLocation(program, "u_saucerColor"),
        mat.saucer,
      );
      for (const [key, v] of Object.entries({
        u_roughness: mat.rough,
        u_metallic: mat.metal,
        u_heatmap: material === "heatmap" && !$("xray").checked ? 1 : 0,
        u_xrayMode: $("xray").checked ? 1 : 0,
        u_clipMode: clipMode,
        u_clipVal: clipValue,
        u_passMode: 0,
        u_lightTheme: theme === "light" ? 1 : 0,
      }))
        gl.uniform1f(uniformLocation(program, key), v);
      gl.bindVertexArray(m.vao);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, m.ib);
      if ($("xray").checked) {
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);
        gl.enable(gl.CULL_FACE);
        gl.cullFace(gl.FRONT);
        gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0);
        gl.cullFace(gl.BACK);
        gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0);
        gl.disable(gl.CULL_FACE);
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      } else gl.drawElements(gl.TRIANGLES, m.count, gl.UNSIGNED_INT, 0);
      if (wire && clipMode === 0) {
        if (!m.wireBuffer) {
          const shared = meshes.find(other => other.indices === m.indices && other.wireBuffer);
          if (shared) {
            m.wireBuffer = shared.wireBuffer;
            m.wireCount = shared.wireCount;
          } else {
            const edges = new Uint32Array(m.indices.length * 2);
            for (let i = 0, k = 0; i < m.indices.length; i += 3) {
              const a = m.indices[i],
                b = m.indices[i + 1],
                c = m.indices[i + 2];
              edges[k++] = a; edges[k++] = b;
              edges[k++] = b; edges[k++] = c;
              edges[k++] = c; edges[k++] = a;
            }
            m.wireBuffer = gl.createBuffer();
            gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, m.wireBuffer);
            gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, edges, gl.STATIC_DRAW);
            m.wireCount = edges.length;
          }
        }
        gl.useProgram(lineProg);
        gl.uniformMatrix4fv(
          uniformLocation(lineProg, "u_mvp"),
          false,
          mult(cam.mvp, model),
        );
        gl.uniform4fv(
          uniformLocation(lineProg, "u_color"),
          [0, 0, 0, 0.32],
        );
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, m.wireBuffer);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.drawElements(gl.LINES, m.wireCount, gl.UNSIGNED_INT, 0);
        gl.disable(gl.BLEND);
      }
    }
    updateHud(sceneBounds());
    renderCalipers();
  }
  function projectWorldToScreen(wx, wy, wz, mvp, cssW, cssH) {
    const cx = mvp[0] * wx + mvp[4] * wy + mvp[8] * wz + mvp[12];
    const cy = mvp[1] * wx + mvp[5] * wy + mvp[9] * wz + mvp[13];
    const cz = mvp[2] * wx + mvp[6] * wy + mvp[10] * wz + mvp[14];
    const cw = mvp[3] * wx + mvp[7] * wy + mvp[11] * wz + mvp[15];
    if (cw <= 0.1) return null;
    const ndcX = cx / cw;
    const ndcY = cy / cw;
    return {
      x: (ndcX * 0.5 + 0.5) * cssW,
      y: (0.5 - ndcY * 0.5) * cssH,
      ndcZ: cz / cw,
    };
  }

  function drawCadArrowHead(ctx, tipX, tipY, dirX, dirY, len) {
    const nx = -dirY;
    const ny = dirX;
    const w = len * 0.44;
    ctx.beginPath();
    ctx.moveTo(tipX, tipY);
    ctx.lineTo(tipX - dirX * len + nx * w, tipY - dirY * len + ny * w);
    ctx.lineTo(tipX - dirX * len - nx * w, tipY - dirY * len - ny * w);
    ctx.closePath();
    ctx.fill();
  }

  function drawCadDoubleArrow(ctx, x1, y1, x2, y2, color, dashed) {
    const dx = x2 - x1;
    const dy = y2 - y1;
    const dist = Math.hypot(dx, dy);
    if (dist < 4.0) return;
    const ux = dx / dist;
    const uy = dy / dist;
    const arrowLen = Math.min(7.5, dist * 0.28);

    ctx.save();
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 1.65;
    if (dashed) ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
    ctx.setLineDash([]);
    drawCadArrowHead(ctx, x1, y1, -ux, -uy, arrowLen);
    drawCadArrowHead(ctx, x2, y2, ux, uy, arrowLen);
    ctx.restore();
  }

  function drawCadPill(
    ctx,
    cx,
    cy,
    text,
    borderColor,
    cssW,
    cssH,
    placedBoxes,
  ) {
    ctx.save();
    ctx.font = "700 10.8px 'Cascadia Code', Consolas, 'Segoe UI', monospace";
    const padX = 7;
    const boxH = 20;
    const tw = ctx.measureText(text).width;
    const boxW = tw + padX * 2;

    let x = Math.max(10, Math.min(cssW - boxW - 10, cx - boxW * 0.5));
    let y = Math.max(44, Math.min(cssH - boxH - 46, cy - boxH * 0.5));

    // Gentle vertical collision avoidance so pills never overlap each other
    if (Array.isArray(placedBoxes)) {
      for (let pass = 0; pass < 4; pass++) {
        let hit = false;
        for (let k = 0; k < placedBoxes.length; k++) {
          const b = placedBoxes[k];
          const overlapX = x < b.x + b.w + 4 && x + boxW + 4 > b.x;
          const overlapY = y < b.y + b.h + 3 && y + boxH + 3 > b.y;
          if (overlapX && overlapY) {
            y =
              y >= b.y
                ? Math.min(cssH - boxH - 46, b.y + b.h + 4)
                : Math.max(44, b.y - boxH - 4);
            hit = true;
          }
        }
        if (!hit) break;
      }
      placedBoxes.push({ x: x, y: y, w: boxW, h: boxH });
    }

    const r = 5;
    ctx.beginPath();
    if (typeof ctx.roundRect === "function") {
      ctx.roundRect(x, y, boxW, boxH, r);
    } else {
      ctx.rect(x, y, boxW, boxH);
    }
    ctx.fillStyle =
      theme === "light"
        ? "rgba(250, 252, 255, 0.94)"
        : "rgba(15, 18, 24, 0.90)";
    ctx.fill();
    ctx.lineWidth = 1.4;
    ctx.strokeStyle = borderColor;
    ctx.stroke();

    ctx.fillStyle = theme === "light" ? "#141a22" : "#f3f7fb";
    ctx.textBaseline = "middle";
    ctx.fillText(text, x + padX, y + boxH * 0.5 + 0.5);
    ctx.restore();
    return { cx: x + boxW * 0.5, cy: y + boxH * 0.5 };
  }

  function renderCalipers() {
    const cv = $("vp-caliper-canvas"),
      ctx = cv.getContext("2d"),
      r = cv.getBoundingClientRect(),
      dpr = Math.min(devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.floor(r.width * dpr)),
      height = Math.max(1, Math.floor(r.height * dpr));
    if (cv.width !== width) cv.width = width;
    if (cv.height !== height) cv.height = height;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, r.width, r.height);
    drawPencilOverlay(ctx, r);
    if (typeof drawTypographyOverlay === "function") drawTypographyOverlay(ctx, r);
    if (!calipers || !lastFrame || !meshes.length) return;
    const b = sceneBounds(),
      lo = b.min,
      hi = b.max,
      placed = [],
      color = theme === "light" ? "#007f74" : "#6cffe8";
    for (const [a, bpoint, text] of [
      [
        [lo[0], lo[1], lo[2]],
        [hi[0], lo[1], lo[2]],
        b.size[0].toFixed(2) + " mm",
      ],
      [
        [hi[0], lo[1], lo[2]],
        [hi[0], hi[1], lo[2]],
        b.size[1].toFixed(2) + " mm",
      ],
      [
        [lo[0], lo[1], lo[2]],
        [lo[0], lo[1], hi[2]],
        b.size[2].toFixed(2) + " mm",
      ],
    ]) {
      const aa = projectWorldToScreen(...a, lastFrame.mvp, r.width, r.height),
        bb = projectWorldToScreen(...bpoint, lastFrame.mvp, r.width, r.height);
      if (aa && bb) {
        drawCadDoubleArrow(ctx, aa.x, aa.y, bb.x, bb.y, color, false);
        drawCadPill(
          ctx,
          (aa.x + bb.x) / 2,
          (aa.y + bb.y) / 2,
          text,
          color,
          r.width,
          r.height,
          placed,
        );
      }
    }
  }

  // ---- Typography & Graphics Studio: text objects placed on part faces ----
  // Geometry comes from Python; this block edits p.design_objects, picks faces,
  // drags objects on their face plane and draws their outlines.
  const TYPO_PT = {
    "Wrapped around a curved surface.": "Contornando uma superfície curva.",
    "Projected onto a curved surface.": "Projetado sobre uma superfície curva.",
    "Part of the text falls off the edge of the surface here.": "Parte do texto sai da borda da superfície aqui.",
    "The text is longer than the way around this surface.": "O texto é mais longo que a volta completa desta superfície.",
    "The surface turns too sharply under the text. Make it smaller or move it.": "A superfície faz uma curva muito acentuada sob o texto. Diminua ou mova o texto.",
    "The text crosses a step, hole or edge in the surface here.": "O texto passa por um degrau, furo ou aresta da superfície aqui.",
    "Fonts": "Fontes",
    "Sans": "Sem serifa",
    "Mono": "Mono",
    "Decorative": "Decorativa",
    "Import font…": "Importar fonte…",
    "Typography & Graphics": "Tipografia e gráficos",
    "Add text": "Adicionar texto",
    "Click a face of the box to place the text. Esc cancels.": "Clique em uma face da caixa para colocar o texto. Esc cancela.",
    "Design objects": "Objetos de design",
    "No text yet. Click a face in the preview, then Add text.": "Nenhum texto ainda. Clique em uma face na prévia e depois em Adicionar texto.",
    "Embossed text": "Texto em relevo",
    "Engraved text": "Texto gravado",
    "Inlay text": "Texto embutido",
    "Content": "Conteúdo",
    "Font": "Fonte",
    "Style": "Estilo",
    "Automatic": "Automático",
    "Bold": "Negrito",
    "Italic": "Itálico",
    "Size": "Tamanho",
    "Letter height (mm)": "Altura das letras (mm)",
    "Font size (pt)": "Tamanho da fonte (pt)",
    "Operation": "Operação",
    "Emboss": "Relevo",
    "Engrave": "Gravar",
    "Inlay": "Embutir",
    "Height (mm)": "Altura (mm)",
    "Depth (mm)": "Profundidade (mm)",
    "Layout": "Layout",
    "Character spacing (mm)": "Espaçamento entre letras (mm)",
    "Line spacing": "Espaçamento entre linhas",
    "Alignment": "Alinhamento",
    "Left": "Esquerda",
    "Centre": "Centro",
    "Right": "Direita",
    "Rotation (°)": "Rotação (°)",
    "The raised shapes export as a second part (filament 2) of the same object.": "As formas em relevo são exportadas como segunda peça (filamento 2) do mesmo objeto.",
    "The raised shapes are merged into the part and print in the same filament.": "As formas em relevo são unidas à peça e impressas no mesmo filamento.",
    "Add shape": "Adicionar forma",
    "Click anywhere on the model to place the shape. Esc cancels.": "Clique em qualquer lugar do modelo para colocar a forma. Esc cancela.",
    "Shape": "Forma",
    "Circle": "Círculo",
    "Oval": "Oval",
    "Hexagon": "Hexágono",
    "Square": "Quadrado",
    "Rectangle": "Retângulo",
    "Triangle": "Triângulo",
    "Diamond": "Losango",
    "Star": "Estrela",
    "Imported shape": "Forma importada",
    "Grid": "Grade",
    "Staggered": "Intercalado",
    "Single": "Única",
    "Engraved shape": "Forma gravada",
    "Inlay shape": "Forma embutida",
    "Raised shape": "Forma em relevo",
    "Size (mm)": "Tamanho (mm)",
    "Width (mm)": "Largura (mm)",
    "Corner radius (mm)": "Raio do canto (mm)",
    "Points": "Pontas",
    "Keep proportions": "Manter proporções",
    "Shape angle (°)": "Ângulo da forma (°)",
    "Pattern": "Padrão",
    "Pattern width (mm)": "Largura do padrão (mm)",
    "Pattern height (mm)": "Altura do padrão (mm)",
    "Pattern area": "Área do padrão",
    "Gap between shapes (mm)": "Espaço entre formas (mm)",
    "Make the shapes holes in a plate (lattice)": "Fazer das formas furos numa placa (treliça)",
    "Nothing to place: the shape has no outline.": "Nada para colocar: a forma não tem contorno.",
    "The pattern would need more than {max} shapes. Make the shapes bigger or the area smaller.": "O padrão precisaria de mais de {max} formas. Aumente as formas ou diminua a área.",
    "No shape fits in the pattern area. Make the area bigger or the shapes smaller.": "Nenhuma forma cabe na área do padrão. Aumente a área ou diminua as formas.",
    "Direction": "Direção",
    "Horizontal": "Horizontal",
    "Vertical": "Vertical",
    "Position": "Posição",
    "Face": "Face",
    "Offset X (mm)": "Deslocamento X (mm)",
    "Offset Y (mm)": "Deslocamento Y (mm)",
    "Centre horizontally": "Centralizar na horizontal",
    "Centre vertically": "Centralizar na vertical",
    "Edge margin (mm)": "Margem da borda (mm)",
    "Align to left edge": "Alinhar à borda esquerda",
    "Align to right edge": "Alinhar à borda direita",
    "Align to top edge": "Alinhar à borda superior",
    "Align to bottom edge": "Alinhar à borda inferior",
    "Copy to face": "Copiar para a face",
    "Preview colour": "Cor da prévia",
    "Show": "Mostrar",
    "Hide": "Ocultar",
    "Duplicate": "Duplicar",
    "Delete": "Excluir",
    "Name": "Nome",
    "Base": "Base",
    "Lid": "Tampa",
    "Front": "Frente",
    "Back": "Trás",
    "Top": "Topo",
    "Bottom": "Fundo",
    "Angled face": "Face inclinada",
    "Choose a font": "Escolha uma fonte",
    "Search fonts": "Buscar fontes",
    "All": "Todas",
    "Sans serif": "Sem serifa",
    "Serif": "Serifada",
    "Monospace": "Monoespaçada",
    "Display": "Display",
    "Script": "Manuscrita",
    "Imported": "Importadas",
    "Loading fonts…": "Carregando fontes…",
    "No font matches.": "Nenhuma fonte encontrada.",
    "Import font file": "Importar arquivo de fonte",
    "Open fonts folder": "Abrir pasta de fontes",
    "Rescan": "Atualizar lista",
    "Close": "Fechar",
    "Bundled": "Incluída",
    "Font imported: {name}": "Fonte importada: {name}",
    "Fonts added: {count}": "Fontes adicionadas: {count}",
    "Adding fonts… {done} of {total}": "Adicionando fontes… {done} de {total}",
    "No font files (TTF, OTF, TTC) were found there.": "Nenhum arquivo de fonte (TTF, OTF, TTC) foi encontrado aí.",
    "Add a font folder…": "Adicionar pasta de fontes…",
    "To use fonts installed on this computer, add them here (for example your Fonts folder). OrcaSlicer does not let plugins read them directly.": "Para usar fontes instaladas neste computador, adicione-as aqui (por exemplo, a sua pasta Fontes). O OrcaSlicer não permite que plugins as leiam diretamente.",
    "Used depth: {depth} mm": "Profundidade usada: {depth} mm",
    "Engraving reduced to {depth} mm to keep {keep} mm of wall.": "Gravação reduzida para {depth} mm para manter {keep} mm de parede.",
    "Some strokes are thinner than the {width} mm line width and may not print.": "Alguns traços são mais finos que a largura de linha de {width} mm e podem não ser impressos.",
    "Missing in this font: {chars}": "Ausente nesta fonte: {chars}",
    "Not shown: this part is not in the current export target.": "Não exibido: esta peça não está no alvo de exportação atual.",
    "Nothing to place: the text has no visible outlines.": "Nada para colocar: o texto não tem contornos visíveis.",
    "There is no flat face facing that way on this part.": "Não há face plana voltada para esse lado nesta peça.",
    "The text anchor is not on a flat part of this face.": "O ponto de ancoragem do texto não está em uma parte plana desta face.",
    "The text must sit on one flat area. Move it away from edges, openings and other objects.": "O texto deve ficar em uma única área plana. Afaste-o das bordas, aberturas e outros objetos.",
    "Part of the box is in the way of the raised text here.": "Parte da caixa está no caminho do texto em relevo aqui.",
    "The wall here is only {thickness} mm thick, too thin to engrave.": "A parede aqui tem apenas {thickness} mm, fina demais para gravar.",
    "The text could not be merged into this face. Move or resize it slightly.": "Não foi possível integrar o texto nesta face. Mova ou redimensione um pouco.",
    "Could not triangulate the artwork outline.": "Não foi possível triangular o contorno da arte.",
    "The font could not be read: {reason}": "Não foi possível ler a fonte: {reason}",
    "Raised text on a face that prints on the bed needs supports or a different orientation.": "Texto em relevo numa face que fica sobre a mesa precisa de suportes ou de outra orientação.",
    "Drag text on the preview to move it.": "Arraste o texto na prévia para movê-lo.",
    "Inlays export as a second part (filament 2) of the same object.": "Embutidos são exportados como segunda peça (filamento 2) do mesmo objeto.",
    "Print in a second filament": "Imprimir em um segundo filamento",
    "The raised text exports as a second part (filament 2) of the same object.": "O texto em relevo é exportado como segunda peça (filamento 2) do mesmo objeto.",
    "The raised text is merged into the part and prints in the same filament.": "O texto em relevo é fundido à peça e imprime no mesmo filamento.",
  };
  const tt = (english) => localeText(english, TYPO_PT[english] || english, lang, "ui:typography");
  const ttf = (english, values) =>
    tt(english).replace(/\{(\w+)\}/g, (_, key) => String(values?.[key] ?? "{" + key + "}"));
  let typoSelected = null,
    typoPlacing = false,
    typoPlacingKind = "text",
    typoReports = {},
    typoPartCenters = {},
    typoFacePick = null,
    typoDrag = null,
    typoClickStart = null,
    typoFonts = null,
    typoFontFilter = { query: "", category: "all" },
    typoPreviewSerial = 0,
    typoLastFont = "Roboto";
  const typoPreviewCache = new Map();
  function typoObjects() {
    if (!Array.isArray(p.design_objects)) p.design_objects = [];
    return p.design_objects;
  }
  function typoFind(id) {
    return typoObjects().find((o) => o.id === id) || null;
  }
  function typoBasis(n) {
    const len = Math.hypot(n[0], n[1], n[2]) || 1,
      nn = [n[0] / len, n[1] / len, n[2] / len],
      up = Math.abs(nn[2]) < 0.95 ? [0, 0, 1] : [0, 1, 0],
      d = up[0] * nn[0] + up[1] * nn[1] + up[2] * nn[2];
    let v = [up[0] - d * nn[0], up[1] - d * nn[1], up[2] - d * nn[2]];
    const lv = Math.hypot(v[0], v[1], v[2]) || 1;
    v = v.map((x) => x / lv);
    const u = [
      v[1] * nn[2] - v[2] * nn[1],
      v[2] * nn[0] - v[0] * nn[2],
      v[0] * nn[1] - v[1] * nn[0],
    ];
    return { u, v, n: nn };
  }
  function typoSnapNormal(n) {
    const len = Math.hypot(n[0], n[1], n[2]) || 1;
    const out = n.map((x) => x / len);
    for (let a = 0; a < 3; a++)
      if (Math.abs(Math.abs(out[a]) - 1) < 2e-3) {
        const s = out[a] > 0 ? 1 : -1;
        return [0, 1, 2].map((k) => (k === a ? s : 0));
      }
    return out.map((x) => Math.round(x * 1e6) / 1e6);
  }
  function typoFaceName(part, n) {
    const names = { "0,-1,0": "Front", "0,1,0": "Back", "-1,0,0": "Left", "1,0,0": "Right", "0,0,1": "Top", "0,0,-1": "Bottom" };
    const key = n.map((x) => Math.round(x)).join(","),
      exact = n.every((x) => Math.abs(x - Math.round(x)) < 1e-6);
    const face = exact && names[key] ? tt(names[key]) : tt("Angled face");
    const partName = part === "lid" ? tt("Lid") : part === "base" ? tt("Base") : part;
    return partName + " · " + face;
  }
  function typoInvert(m) {
    // General 4x4 inverse (column-major), for part transforms.
    const inv = new Float64Array(16);
    inv[0] = m[5] * m[10] * m[15] - m[5] * m[11] * m[14] - m[9] * m[6] * m[15] + m[9] * m[7] * m[14] + m[13] * m[6] * m[11] - m[13] * m[7] * m[10];
    inv[4] = -m[4] * m[10] * m[15] + m[4] * m[11] * m[14] + m[8] * m[6] * m[15] - m[8] * m[7] * m[14] - m[12] * m[6] * m[11] + m[12] * m[7] * m[10];
    inv[8] = m[4] * m[9] * m[15] - m[4] * m[11] * m[13] - m[8] * m[5] * m[15] + m[8] * m[7] * m[13] + m[12] * m[5] * m[11] - m[12] * m[7] * m[9];
    inv[12] = -m[4] * m[9] * m[14] + m[4] * m[10] * m[13] + m[8] * m[5] * m[14] - m[8] * m[6] * m[13] - m[12] * m[5] * m[10] + m[12] * m[6] * m[9];
    inv[1] = -m[1] * m[10] * m[15] + m[1] * m[11] * m[14] + m[9] * m[2] * m[15] - m[9] * m[3] * m[14] - m[13] * m[2] * m[11] + m[13] * m[3] * m[10];
    inv[5] = m[0] * m[10] * m[15] - m[0] * m[11] * m[14] - m[8] * m[2] * m[15] + m[8] * m[3] * m[14] + m[12] * m[2] * m[11] - m[12] * m[3] * m[10];
    inv[9] = -m[0] * m[9] * m[15] + m[0] * m[11] * m[13] + m[8] * m[1] * m[15] - m[8] * m[3] * m[13] - m[12] * m[1] * m[11] + m[12] * m[3] * m[9];
    inv[13] = m[0] * m[9] * m[14] - m[0] * m[10] * m[13] - m[8] * m[1] * m[14] + m[8] * m[2] * m[13] + m[12] * m[1] * m[10] - m[12] * m[2] * m[9];
    inv[2] = m[1] * m[6] * m[15] - m[1] * m[7] * m[14] - m[5] * m[2] * m[15] + m[5] * m[3] * m[14] + m[13] * m[2] * m[7] - m[13] * m[3] * m[6];
    inv[6] = -m[0] * m[6] * m[15] + m[0] * m[7] * m[14] + m[4] * m[2] * m[15] - m[4] * m[3] * m[14] - m[12] * m[2] * m[7] + m[12] * m[3] * m[6];
    inv[10] = m[0] * m[5] * m[15] - m[0] * m[7] * m[13] - m[4] * m[1] * m[15] + m[4] * m[3] * m[13] + m[12] * m[1] * m[7] - m[12] * m[3] * m[5];
    inv[14] = -m[0] * m[5] * m[14] + m[0] * m[6] * m[13] + m[4] * m[1] * m[14] - m[4] * m[2] * m[13] - m[12] * m[1] * m[6] + m[12] * m[2] * m[5];
    inv[3] = -m[1] * m[6] * m[11] + m[1] * m[7] * m[10] + m[5] * m[2] * m[11] - m[5] * m[3] * m[10] - m[9] * m[2] * m[7] + m[9] * m[3] * m[6];
    inv[7] = m[0] * m[6] * m[11] - m[0] * m[7] * m[10] - m[4] * m[2] * m[11] + m[4] * m[3] * m[10] + m[8] * m[2] * m[7] - m[8] * m[3] * m[6];
    inv[11] = -m[0] * m[5] * m[11] + m[0] * m[7] * m[9] + m[4] * m[1] * m[11] - m[4] * m[3] * m[9] - m[8] * m[1] * m[7] + m[8] * m[3] * m[5];
    inv[15] = m[0] * m[5] * m[10] - m[0] * m[6] * m[9] - m[4] * m[1] * m[10] + m[4] * m[2] * m[9] + m[8] * m[1] * m[6] - m[8] * m[2] * m[5];
    let det = m[0] * inv[0] + m[1] * inv[4] + m[2] * inv[8] + m[3] * inv[12];
    if (!det) return null;
    det = 1 / det;
    for (let i = 0; i < 16; i++) inv[i] *= det;
    return inv;
  }
  function typoRay(e) {
    if (!lastFrame?.axes) return null;
    const r = $("gl").getBoundingClientRect(),
      nx = ((e.clientX - r.left) / r.width) * 2 - 1,
      ny = 1 - ((e.clientY - r.top) / r.height) * 2,
      a = lastFrame.axes,
      dir = [0, 1, 2].map(
        (i) => -a.z[i] + nx * a.tanHalf * a.aspect * a.x[i] + ny * a.tanHalf * a.y[i],
      );
    return { origin: lastFrame.eye.slice(), dir };
  }
  function typoLocalRay(ray, mesh) {
    const model = partTransform(mesh.part, openingFraction(), mesh.preview_offset),
      inv = typoInvert(model);
    if (!inv) return null;
    const o = transformPoint(inv, ...ray.origin),
      d = [0, 1, 2].map((i) => inv[i] * ray.dir[0] + inv[4 + i] * ray.dir[1] + inv[8 + i] * ray.dir[2]);
    return { origin: o, dir: d, model };
  }
  function typoVisibleMesh(m) {
    return !(typeof pencil !== "undefined" && pencil && m.part !== "base" && meshes.some((x) => x.part === "base"));
  }
  function typoPick(e, onlyPart = null) {
    const ray = typoRay(e);
    if (!ray) return null;
    let best = null;
    for (const m of meshes) {
      if (!typoVisibleMesh(m) || !m.positions || !m.indices) continue;
      if (onlyPart && (m.part !== onlyPart || m.role)) continue;
      const lr = typoLocalRay(ray, m);
      if (!lr) continue;
      const P = m.positions,
        I = m.indices,
        [ox, oy, oz] = lr.origin,
        [dx, dy, dz] = lr.dir;
      for (let k = 0; k < I.length; k += 3) {
        const a = I[k] * 3, b = I[k + 1] * 3, c = I[k + 2] * 3;
        const e1x = P[b] - P[a], e1y = P[b + 1] - P[a + 1], e1z = P[b + 2] - P[a + 2];
        const e2x = P[c] - P[a], e2y = P[c + 1] - P[a + 1], e2z = P[c + 2] - P[a + 2];
        const px = dy * e2z - dz * e2y, py = dz * e2x - dx * e2z, pz = dx * e2y - dy * e2x;
        const det = e1x * px + e1y * py + e1z * pz;
        if (Math.abs(det) < 1e-12) continue;
        const inv = 1 / det,
          tx = ox - P[a], ty = oy - P[a + 1], tz = oz - P[a + 2],
          uu = (tx * px + ty * py + tz * pz) * inv;
        if (uu < 0 || uu > 1) continue;
        const qx = ty * e1z - tz * e1y, qy = tz * e1x - tx * e1z, qz = tx * e1y - ty * e1x,
          vv = (dx * qx + dy * qy + dz * qz) * inv;
        if (vv < 0 || uu + vv > 1) continue;
        const t = (e2x * qx + e2y * qy + e2z * qz) * inv;
        if (t <= 1e-6 || (best && t >= best.t)) continue;
        let nx = e1y * e2z - e1z * e2y, ny = e1z * e2x - e1x * e2z, nz = e1x * e2y - e1y * e2x;
        const nl = Math.hypot(nx, ny, nz) || 1;
        best = {
          t, mesh: m,
          point: [ox + t * dx, oy + t * dy, oz + t * dz],
          normal: [nx / nl, ny / nl, nz / nl],
        };
      }
    }
    return best;
  }
  function typoPlaneFor(obj) {
    const rep = typoReports[obj.id];
    if (rep?.plane) return rep.plane;
    const center = typoPartCenters[obj.part];
    if (!center) return null;
    const b = typoBasis(obj.normal);
    return { origin: center, u: b.u, v: b.v, n: b.n, region: null, approximate: true };
  }
  function typoUvFromPick(hit) {
    const center = typoPartCenters[hit.mesh.part] || hit.mesh.canonical_center || [0, 0, 0];
    const n = typoSnapNormal(hit.normal), b = typoBasis(n);
    const rel = hit.point.map((x, i) => x - center[i]);
    const dot = (a, q) => a[0] * q[0] + a[1] * q[1] + a[2] * q[2];
    return {
      part: hit.mesh.part, normal: n, u: dot(rel, b.u), v: dot(rel, b.v), point: hit.point,
      anchor: hit.point.map((x) => Math.round(x * 1e4) / 1e4),
      anchor_normal: hit.normal.map((x) => Math.round(x * 1e6) / 1e6),
    };
  }
  // ---- curved placement (wrap around a cylinder / follow the surface) ----
  function typoSurface(obj) {
    return typoReports[obj.id]?.surface || null;
  }
  function typoSurfacePoint(sf, x, y) {
    if (sf.kind !== "cylinder") return [0, 1, 2].map((i) => sf.origin[i] + x * sf.u[i] + y * sf.v[i]);
    const [t, a] = sf.wrap === "x" ? [x, y] : [y, x],
      th = t / sf.radius, c = Math.cos(th), sn = Math.sin(th);
    return [0, 1, 2].map((i) => sf.center[i] + a * sf.axis[i] + sf.radius * (c * sf.n[i] + sn * sf.w[i]));
  }
  function typoSurfaceXY(sf, p) {
    const q = [0, 1, 2].map((i) => p[i] - (sf.kind === "cylinder" ? sf.center[i] : sf.origin[i])),
      dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    if (sf.kind !== "cylinder") return [dot(q, sf.u), dot(q, sf.v)];
    const a = dot(q, sf.axis),
      r = [0, 1, 2].map((i) => q[i] - a * sf.axis[i]),
      t = Math.atan2(dot(r, sf.w), dot(r, sf.n)) * sf.radius;
    return sf.wrap === "x" ? [t, a] : [a, t];
  }
  function typoPlaneUv(e, plane, part) {
    const ray = typoRay(e),
      mesh = meshes.find((m) => m.part === part && !m.role);
    if (!ray || !mesh) return null;
    const lr = typoLocalRay(ray, mesh);
    if (!lr) return null;
    const n = plane.n,
      denom = lr.dir[0] * n[0] + lr.dir[1] * n[1] + lr.dir[2] * n[2];
    if (Math.abs(denom) < 1e-9) return null;
    const t = ((plane.origin[0] - lr.origin[0]) * n[0] + (plane.origin[1] - lr.origin[1]) * n[1] + (plane.origin[2] - lr.origin[2]) * n[2]) / denom;
    if (t <= 0) return null;
    const q = [0, 1, 2].map((i) => lr.origin[i] + t * lr.dir[i] - plane.origin[i]);
    return [q[0] * plane.u[0] + q[1] * plane.u[1] + q[2] * plane.u[2], q[0] * plane.v[0] + q[1] * plane.v[1] + q[2] * plane.v[2]];
  }
  function typoOutlineBox(obj) {
    const loops = typoReports[obj.id]?.outline;
    if (!loops?.length) return [-4, -2, 4, 2];
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const loop of loops)
      for (const [x, y] of loop) {
        x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
      }
    return [x0, y0, x1, y1];
  }
  function typoHitObject(e) {
    // Topmost object whose outline box (on its own plane) contains the pointer.
    let picked;
    for (const obj of [...typoObjects()].reverse()) {
      if (!obj.visible) continue;
      const sf = typoSurface(obj);
      if (sf) {
        if (picked === undefined) picked = typoPick(e);
        if (!picked) continue;
        if (picked.mesh.object_id === obj.id) return { obj, curved: true };
        if (picked.mesh.part !== obj.part || picked.mesh.role) continue;
        const [x, y] = typoSurfaceXY(sf, picked.point), [x0, y0, x1, y1] = typoOutlineBox(obj), pad = 1.2;
        if (x >= x0 - pad && x <= x1 + pad && y >= y0 - pad && y <= y1 + pad) return { obj, curved: true };
        continue;
      }
      const plane = typoPlaneFor(obj);
      if (!plane || !meshes.some((m) => m.part === obj.part && typoVisibleMesh(m))) continue;
      const uv = typoPlaneUv(e, plane, obj.part);
      if (!uv) continue;
      const [x0, y0, x1, y1] = typoOutlineBox(obj),
        pad = 1.2,
        x = uv[0] - obj.u,
        y = uv[1] - obj.v;
      if (x >= x0 - pad && x <= x1 + pad && y >= y0 - pad && y <= y1 + pad) return { obj, plane, uv };
    }
    return null;
  }
  function typoCommit(delay = 0) {
    renderTypoPanel();
    renderCalipers();
    requestPreview(true, delay);
  }
  function typoAdd(at) {
    const id = "t" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
    const shape = typoPlacingKind === "shape";
    typoPlacingKind = "text";
    const obj = {
      id, kind: shape ? "shape" : "text", name: "", visible: true, text: shape ? "" : "TEXT",
      font_family: typoLastFont, font_style: "", bold: false, italic: false,
      size: 8, size_unit: "mm", depth: 0.6, operation: "emboss",
      tracking: 0, line_spacing: 1.2, align: "center", rotation: 0, direction: "horizontal",
      color: "#f2f2f2", part: at.part, normal: at.normal,
      u: Math.round(at.u * 100) / 100, v: Math.round(at.v * 100) / 100,
      anchor: at.anchor || null, anchor_normal: at.anchor_normal || null, separate: true,
    };
    if (shape) Object.assign(obj, { ...TYPO_SHAPE_DEFAULTS, size: 8, depth: 0.6 });
    snapshot();
    typoObjects().push(obj);
    typoSelected = id;
    typoPlacing = false;
    typoFacePick = null;
    $("gl").classList.remove("typo-placing");
    typoCommit(0);
    const area = shape ? null : $("typo-content");
    if (area) {
      area.focus();
      area.select();
    }
  }
  const TYPO_SHAPE_DEFAULTS = {
    shape: "circle", shape_height: 8, corner: 1, star_points: 5, shape_rotation: 0, keep_aspect: true,
    contours: null, pattern: "single", area_width: 40, area_height: 30, area_shape: "rect", gap: 2, invert: false,
  };
  function typoSet(id, patch, delay = 450, remember = true) {
    const obj = typoFind(id);
    if (!obj) return;
    if (remember) snapshot();
    Object.assign(obj, patch);
    if (patch.font_family) typoLastFont = patch.font_family;
    typoCommit(delay);
  }
  function typoStartPlacing(kind) {
    const wanted = kind === "shape" ? "shape" : "text";
    if (typoFacePick) {
      typoPlacingKind = wanted;
      typoAdd(typoFacePick);
      return;
    }
    typoPlacing = typoPlacing && typoPlacingKind === wanted ? false : true;
    typoPlacingKind = wanted;
    $("gl").classList.toggle("typo-placing", typoPlacing);
    if (typoPlacing) status(wanted === "shape" ? tt("Click anywhere on the model to place the shape. Esc cancels.") : tt("Click a face of the box to place the text. Esc cancels."));
    renderTypoPanel();
  }
  function typoPointerDown(e) {
    if (typeof pencil !== "undefined" && pencil) return false;
    typoClickStart = [e.clientX, e.clientY];
    if (typoPlacing) return false;
    const hit = typoHitObject(e);
    if (!hit) return false;
    if (typoSelected !== hit.obj.id) {
      typoSelected = hit.obj.id;
      renderTypoPanel();
    }
    typoDrag = hit.curved
      ? { id: hit.obj.id, curved: true, part: hit.obj.part, moved: false }
      : { id: hit.obj.id, start: hit.uv, origin: [hit.obj.u, hit.obj.v], plane: hit.plane, part: hit.obj.part, moved: false };
    $("gl").setPointerCapture(e.pointerId);
    renderCalipers();
    return true;
  }
  function typoPointerMove(e) {
    if (!typoDrag) return false;
    const obj = typoFind(typoDrag.id);
    if (typoDrag.curved) {
      // Follow the surface under the pointer: the text re-anchors there.
      const hit = obj && typoPick(e, typoDrag.part);
      if (!hit) return true;
      if (!typoDrag.moved) {
        snapshot();
        typoDrag.moved = true;
      }
      const at = typoUvFromPick(hit);
      Object.assign(obj, { normal: at.normal, u: Math.round(at.u * 100) / 100, v: Math.round(at.v * 100) / 100,
        anchor: at.anchor, anchor_normal: at.anchor_normal });
      typoDrag.point = hit.point;
      renderCalipers();
      return true;
    }
    const uv = obj && typoPlaneUv(e, typoDrag.plane, typoDrag.part);
    if (!uv) return true;
    let u = typoDrag.origin[0] + uv[0] - typoDrag.start[0],
      v = typoDrag.origin[1] + uv[1] - typoDrag.start[1];
    const region = typoDrag.plane.region,
      snap = 1.5;
    typoDrag.guides = [];
    if (region) {
      const cx = (region[0] + region[2]) / 2, cy = (region[1] + region[3]) / 2;
      if (Math.abs(u - cx) < snap) { u = cx; typoDrag.guides.push("v"); }
      if (Math.abs(v - cy) < snap) { v = cy; typoDrag.guides.push("h"); }
    }
    if (!typoDrag.moved && Math.hypot(u - obj.u, v - obj.v) > 0.05) {
      snapshot();
      typoDrag.moved = true;
    }
    obj.u = Math.round(u * 100) / 100;
    obj.v = Math.round(v * 100) / 100;
    const pl = typoDrag.plane;
    if (pl && !pl.approximate) {
      // Keep the surface anchor with the text, for the curved fallback.
      obj.anchor = [0, 1, 2].map((i) => Math.round((pl.origin[i] + obj.u * pl.u[i] + obj.v * pl.v[i]) * 1e4) / 1e4);
      obj.anchor_normal = pl.n.slice();
    }
    renderCalipers();
    typoSyncPositionFields(obj);
    return true;
  }
  function typoPointerUp(e) {
    if (typoDrag) {
      const moved = typoDrag.moved;
      typoDrag = null;
      if (moved) typoCommit(0);
      else renderCalipers();
      typoClickStart = null;
      return true;
    }
    const start = typoClickStart;
    typoClickStart = null;
    if (!start || Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 4) return false;
    if (typeof pencil !== "undefined" && pencil) return false;
    const hit = typoPick(e);
    if (!hit) {
      if (!typoPlacing && (typoFacePick || typoSelected)) {
        typoFacePick = null;
        renderCalipers();
      }
      return false;
    }
    if (hit.mesh.role && hit.mesh.object_id) {
      typoSelected = hit.mesh.object_id;
      typoFacePick = null;
      renderTypoPanel();
      renderCalipers();
      return true;
    }
    const at = typoUvFromPick(hit);
    if (typoPlacing) {
      typoAdd(at);
      return true;
    }
    typoFacePick = at;
    renderCalipers();
    renderTypoPanel();
    return true;
  }
  function drawTypographyOverlay(ctx, r) {
    if (!lastFrame || !meshes.length) return;
    const accent = theme === "light" ? "#0b7f72" : "#25e0c8";
    for (const obj of typoObjects()) {
      if (!obj.visible) continue;
      const mesh = meshes.find((m) => m.part === obj.part && !m.role);
      if (!mesh || !typoVisibleMesh(mesh)) continue;
      const plane = typoPlaneFor(obj);
      const rep = typoReports[obj.id];
      const sf = typoSurface(obj);
      if (!plane && !sf) continue;
      const model = partTransform(obj.part, openingFraction(), mesh.preview_offset),
        selected = obj.id === typoSelected,
        lift = 0.05;
      const project = (x, y) => {
        const q = sf
          ? typoSurfacePoint(sf, x, y).map((c, i) => c + lift * (sf.kind === "cylinder" ? 0 : sf.n[i]))
          : [0, 1, 2].map((i) => plane.origin[i] + (obj.u + x) * plane.u[i] + (obj.v + y) * plane.v[i] + lift * plane.n[i]);
        const w = transformPoint(model, q[0], q[1], q[2]);
        return projectWorldToScreen(w[0], w[1], w[2], lastFrame.mvp, r.width, r.height);
      };
      ctx.save();
      const failed = rep && !rep.ok;
      ctx.strokeStyle = failed ? "#ff5d5d" : selected ? accent : theme === "light" ? "rgba(30,40,50,0.35)" : "rgba(255,255,255,0.28)";
      ctx.lineWidth = selected ? 1.6 : 1;
      const moved = typoDrag && typoDrag.id === obj.id;
      if (rep?.outline && (failed || moved)) {
        for (const loop of rep.outline) {
          ctx.beginPath();
          let first = true;
          for (const [x, y] of loop) {
            const s = project(x, y);
            if (!s) { first = true; continue; }
            if (first) ctx.moveTo(s.x, s.y); else ctx.lineTo(s.x, s.y);
            first = false;
          }
          ctx.closePath();
          ctx.stroke();
        }
      }
      if (selected || failed) {
        const [x0, y0, x1, y1] = typoOutlineBox(obj), pad = 1.2;
        // Sample the box edges so it bends with curved surfaces.
        const ring = [[x0 - pad, y0 - pad], [x1 + pad, y0 - pad], [x1 + pad, y1 + pad], [x0 - pad, y1 + pad]],
          corners = [];
        for (let k = 0; k < 4; k++) {
          const [ax, ay] = ring[k], [bx, by] = ring[(k + 1) % 4];
          for (let j = 0; j < 12; j++) corners.push(project(ax + ((bx - ax) * j) / 12, ay + ((by - ay) * j) / 12));
        }
        if (corners.every(Boolean)) {
          ctx.setLineDash([5, 4]);
          ctx.beginPath();
          corners.forEach((c, i) => (i ? ctx.lineTo(c.x, c.y) : ctx.moveTo(c.x, c.y)));
          ctx.closePath();
          ctx.stroke();
          ctx.setLineDash([]);
        }
      }
      if (moved && typoDrag.curved && typoDrag.point) {
        const w = transformPoint(model, ...typoDrag.point),
          s = projectWorldToScreen(w[0], w[1], w[2], lastFrame.mvp, r.width, r.height);
        if (s) {
          ctx.strokeStyle = "#ffcf77";
          ctx.beginPath();
          ctx.arc(s.x, s.y, 6, 0, TWO_PI);
          ctx.stroke();
        }
      }
      if (moved && !typoDrag.curved && typoDrag.guides?.length && plane?.region) {
        const [rx0, ry0, rx1, ry1] = plane.region,
          cx = (rx0 + rx1) / 2 - obj.u, cy = (ry0 + ry1) / 2 - obj.v;
        ctx.strokeStyle = "#ffcf77";
        ctx.setLineDash([6, 4]);
        for (const g of typoDrag.guides) {
          const a = g === "v" ? project(cx, ry0 - obj.v) : project(rx0 - obj.u, cy),
            b = g === "v" ? project(cx, ry1 - obj.v) : project(rx1 - obj.u, cy);
          if (a && b) {
            ctx.beginPath();
            ctx.moveTo(a.x, a.y);
            ctx.lineTo(b.x, b.y);
            ctx.stroke();
          }
        }
        ctx.setLineDash([]);
      }
      ctx.restore();
    }
    if (typoFacePick) {
      const mesh = meshes.find((m) => m.part === typoFacePick.part && !m.role);
      if (mesh) {
        const w = transformPoint(partTransform(mesh.part, openingFraction(), mesh.preview_offset), ...typoFacePick.point),
          s = projectWorldToScreen(w[0], w[1], w[2], lastFrame.mvp, r.width, r.height);
        if (s) {
          ctx.save();
          ctx.strokeStyle = accent;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(s.x, s.y, 7, 0, TWO_PI);
          ctx.moveTo(s.x - 11, s.y); ctx.lineTo(s.x + 11, s.y);
          ctx.moveTo(s.x, s.y - 11); ctx.lineTo(s.x, s.y + 11);
          ctx.stroke();
          ctx.fillStyle = accent;
          ctx.font = "600 11px system-ui, sans-serif";
          ctx.fillText(typoFaceName(typoFacePick.part, typoFacePick.normal), s.x + 12, s.y - 10);
          ctx.restore();
        }
      }
    }
  }
  // ---- panel ----
  function typoEl(tag, cls, text) {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function typoNumberRow(label, value, min, max, step, onchange, id) {
    const row = typoEl("label", "ctrl-row");
    row.append(typoEl("span", "ctrl-label", label));
    const input = typoEl("input", "save-preset-input typo-num");
    input.type = "number";
    input.min = min; input.max = max; input.step = step;
    input.value = String(value);
    if (id) input.id = id;
    input.onchange = () => {
      const x = Number(input.value);
      if (Number.isFinite(x)) onchange(Math.min(max, Math.max(min, x)));
    };
    row.append(input);
    return row;
  }
  function typoSegment(options, value, onpick) {
    const wrap = typoEl("div", "typo-seg");
    for (const [key, label] of options) {
      const b = typoEl("button", "filter-chip" + (key === value ? " active" : ""), label);
      b.type = "button";
      b.onclick = () => onpick(key);
      wrap.append(b);
    }
    return wrap;
  }
  function typoMessage(code, message, values) {
    return ttf(message || code, values || {});
  }
  function typoSyncPositionFields(obj) {
    const u = $("typo-u"), v = $("typo-v");
    if (u && document.activeElement !== u) u.value = String(obj.u);
    if (v && document.activeElement !== v) v.value = String(obj.v);
  }
  function typoAlign(obj, how) {
    const plane = typoPlaneFor(obj),
      region = plane?.region;
    if (!region) return;
    const [x0, y0, x1, y1] = typoOutlineBox(obj),
      margin = Number($("typo-margin")?.value) || 3,
      patch = {};
    if (how === "ch") patch.u = (region[0] + region[2]) / 2 - (x0 + x1) / 2;
    if (how === "cv") patch.v = (region[1] + region[3]) / 2 - (y0 + y1) / 2;
    if (how === "l") patch.u = region[0] + margin - x0;
    if (how === "r") patch.u = region[2] - margin - x1;
    if (how === "b") patch.v = region[1] + margin - y0;
    if (how === "t") patch.v = region[3] - margin - y1;
    for (const k in patch) patch[k] = Math.round(patch[k] * 100) / 100;
    patch.anchor = null;
    typoSet(obj.id, patch, 0);
  }
  function typoTitle(obj) {
    if (obj.name) return obj.name.slice(0, 32);
    if (obj.kind === "shape") return tt(TYPO_SHAPE_NAMES[obj.shape] || "Shape") + (obj.pattern !== "single" ? " · " + tt(obj.pattern === "grid" ? "Grid" : "Staggered") : "");
    return (obj.text.split("\n")[0] || "—").slice(0, 32);
  }
  const TYPO_SHAPE_NAMES = { circle: "Circle", oval: "Oval", hexagon: "Hexagon", square: "Square", rectangle: "Rectangle", triangle: "Triangle", diamond: "Diamond", star: "Star", custom: "Imported shape" };
  function typoKindLabel(obj) {
    const kind = obj.kind === "shape"
      ? (obj.operation === "engrave" ? "Engraved shape" : obj.operation === "inlay" ? "Inlay shape" : "Raised shape")
      : obj.operation === "engrave" ? "Engraved text" : obj.operation === "inlay" ? "Inlay text" : "Embossed text";
    const rep = typoReports[obj.id];
    const depth = rep?.ok && rep.depth_used != null ? rep.depth_used : obj.depth;
    return tt(kind) + " · " + Number(depth).toFixed(1) + " mm";
  }
  function typoTextFields(obj, props, list) {
    const content = typoEl("label", "typo-block");
    content.append(typoEl("span", "ctrl-label", tt("Content")));
    const area = typoEl("textarea", "save-preset-input typo-text");
    area.id = "typo-content";
    area.rows = Math.min(4, Math.max(1, obj.text.split("\n").length));
    area.value = obj.text;
    area.maxLength = 500;
    let editing = false;
    area.oninput = () => {
      if (!editing) { snapshot(); editing = true; }
      obj.text = area.value;
      const head = list.querySelector(".typo-row.selected b");
      if (head) head.textContent = typoTitle(obj);
    };
    // Rebuild the geometry only once editing ends (blur, or Ctrl/Cmd+Enter),
    // never per keystroke: a preview blocks the host while it runs.
    let previewedText = obj.text;
    const applyText = () => {
      editing = false;
      if (obj.text === previewedText) return;
      previewedText = obj.text;
      requestPreview(true, 0);
    };
    area.onblur = applyText;
    area.onkeydown = (e) => {
      if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); applyText(); }
    };
    content.append(area);
    props.append(content);
    const fontRow = typoEl("div", "ctrl-row");
    fontRow.append(typoEl("span", "ctrl-label", tt("Font")));
    const fontButton = typoEl("button", "btn btn-soft typo-font-button", obj.font_family);
    fontButton.type = "button";
    fontButton.onclick = () => openFontBrowser();
    fontRow.append(fontButton);
    props.append(fontRow);
    const styleRow = typoEl("div", "ctrl-row");
    styleRow.append(typoEl("span", "ctrl-label", tt("Style")));
    const styleSel = typoEl("select", "vp-select");
    const fam = typoFonts?.find((f) => f.family === obj.font_family);
    const styles = [["", tt("Automatic")], ...((fam?.styles || []).map((s) => [s.style, s.style]))];
    for (const [value, label] of styles) {
      const o = typoEl("option", "", label);
      o.value = value;
      styleSel.append(o);
    }
    styleSel.value = obj.font_style || "";
    styleSel.onchange = () => typoSet(obj.id, { font_style: styleSel.value }, 0);
    const bold = typoEl("button", "filter-chip" + (obj.bold ? " active" : ""), "B");
    bold.type = "button"; bold.title = tt("Bold");
    bold.onclick = () => typoSet(obj.id, { bold: !obj.bold, font_style: "" }, 0);
    const italic = typoEl("button", "filter-chip" + (obj.italic ? " active" : ""), "I");
    italic.type = "button"; italic.title = tt("Italic"); italic.style.fontStyle = "italic";
    italic.onclick = () => typoSet(obj.id, { italic: !obj.italic, font_style: "" }, 0);
    const styleWrap = typoEl("span", "typo-inline");
    styleWrap.append(styleSel, bold, italic);
    styleRow.append(styleWrap);
    props.append(styleRow);
    const sizeRow = typoNumberRow(obj.size_unit === "pt" ? tt("Font size (pt)") : tt("Letter height (mm)"), obj.size,
      obj.size_unit === "pt" ? 3 : 1, obj.size_unit === "pt" ? 560 : 200, 0.5, (x) => typoSet(obj.id, { size: x }, 0));
    const unit = typoEl("select", "vp-select typo-unit");
    for (const u of ["mm", "pt"]) { const o = typoEl("option", "", u); o.value = u; unit.append(o); }
    unit.value = obj.size_unit;
    unit.onchange = () => {
      const toPt = unit.value === "pt";
      // Keep the letters about the same size when switching units.
      const size = toPt ? Math.round((obj.size / 0.7) / 0.3528 * 2) / 2 : Math.round(obj.size * 0.3528 * 0.7 * 10) / 10;
      typoSet(obj.id, { size_unit: unit.value, size }, 0);
    };
    sizeRow.append(unit);
    props.append(sizeRow);
  }
__SHAPES_SCRIPT__
  const typoArt = new Map(); // object id -> what the artwork control showed
  function typoShapeFields(obj, props) {
    const shapeRow = typoEl("div", "typo-block");
    shapeRow.append(typoEl("span", "ctrl-label", tt("Shape")));
    const picks = typoEl("div", "typo-shape-picks");
    const icons = { circle: "●", oval: "⬮", hexagon: "⬢", square: "■", rectangle: "▬", triangle: "▲", diamond: "◆", star: "★" };
    const kinds = Object.keys(icons).concat(obj.shape === "custom" ? ["custom"] : []);
    for (const k of kinds) {
      const b = typoEl("button", "filter-chip typo-shape-pick" + (obj.shape === k ? " active" : ""), icons[k] || "✦");
      b.type = "button";
      b.title = tt(TYPO_SHAPE_NAMES[k]);
      b.setAttribute("aria-label", tt(TYPO_SHAPE_NAMES[k]));
      b.dataset.shape = k;
      b.onclick = () => typoSet(obj.id, { shape: k }, 0);
      picks.append(b);
    }
    shapeRow.append(picks);
    const art = typoEl("div");
    const memo = typoArt.get(obj.id) || { state: {}, value: null };
    typoArt.set(obj.id, memo);
    if (obj.shape !== "custom") memo.value = null;
    else if (!memo.value || memo.value.contours !== obj.contours)
      memo.value = { ...(memo.value || {}), source: "file", name: obj.name, contours: obj.contours };
    shapeArtControl(art, memo.value, (value) => {
      if (!value || !typoFind(obj.id)) return;
      const first = obj.shape !== "custom";
      memo.value = value;
      typoSet(obj.id, { shape: "custom", contours: value.contours, name: value.name || "",
        ...(first ? { size: Math.max(obj.size, 15), shape_height: Math.max(obj.size, 15) } : {}) }, 0);
    }, shapeText, { resolve: true, compact: true, allowNone: false, state: memo.state });
    shapeRow.append(art);
    props.append(shapeRow);
    const square = ["circle", "hexagon", "square", "triangle", "star"].includes(obj.shape);
    props.append(typoNumberRow(square ? tt("Size (mm)") : tt("Width (mm)"), obj.size, 0.5, 200, 0.5, (x) => typoSet(obj.id, { size: x }, 0), "typo-shape-size"));
    if (!square) props.append(typoNumberRow(tt("Height (mm)"), obj.shape_height, 0.5, 200, 0.5, (x) => typoSet(obj.id, { shape_height: x }, 0)));
    if (obj.shape === "square" || obj.shape === "rectangle")
      props.append(typoNumberRow(tt("Corner radius (mm)"), obj.corner, 0, 100, 0.5, (x) => typoSet(obj.id, { corner: x }, 0)));
    if (obj.shape === "star") props.append(typoNumberRow(tt("Points"), obj.star_points, 3, 24, 1, (x) => typoSet(obj.id, { star_points: Math.round(x) }, 0)));
    if (obj.shape === "custom") {
      const keep = typoEl("label", "typo-inline");
      const cb = typoEl("input");
      cb.type = "checkbox";
      cb.checked = obj.keep_aspect !== false;
      cb.onchange = () => typoSet(obj.id, { keep_aspect: cb.checked }, 0);
      keep.append(cb, typoEl("span", "", tt("Keep proportions")));
      props.append(keep);
    }
    props.append(typoNumberRow(tt("Shape angle (°)"), obj.shape_rotation, -360, 360, 5, (x) => typoSet(obj.id, { shape_rotation: x }, 0)));
    const patRow = typoEl("div", "ctrl-row");
    patRow.append(typoEl("span", "ctrl-label", tt("Pattern")));
    patRow.append(typoSegment([["single", tt("Single")], ["grid", tt("Grid")], ["staggered", tt("Staggered")]], obj.pattern,
      (k) => typoSet(obj.id, { pattern: k }, 0)));
    props.append(patRow);
    if (obj.pattern !== "single") {
      props.append(typoNumberRow(tt("Pattern width (mm)"), obj.area_width, 1, 400, 1, (x) => typoSet(obj.id, { area_width: x }, 0), "typo-area-w"));
      props.append(typoNumberRow(tt("Pattern height (mm)"), obj.area_height, 1, 400, 1, (x) => typoSet(obj.id, { area_height: x }, 0), "typo-area-h"));
      const areaRow = typoEl("div", "ctrl-row");
      areaRow.append(typoEl("span", "ctrl-label", tt("Pattern area")));
      areaRow.append(typoSegment([["rect", tt("Rectangle")], ["ellipse", tt("Oval")]], obj.area_shape, (k) => typoSet(obj.id, { area_shape: k }, 0)));
      props.append(areaRow);
      props.append(typoNumberRow(tt("Gap between shapes (mm)"), obj.gap, 0.2, 100, 0.1, (x) => typoSet(obj.id, { gap: x }, 0), "typo-gap"));
      const inv = typoEl("label", "typo-inline");
      const cb = typoEl("input");
      cb.type = "checkbox";
      cb.id = "typo-invert";
      cb.checked = !!obj.invert;
      cb.onchange = () => typoSet(obj.id, { invert: cb.checked }, 0);
      inv.append(cb, typoEl("span", "", tt("Make the shapes holes in a plate (lattice)")));
      props.append(inv);
    }
    props.append(typoNumberRow(tt("Rotation (°)"), obj.rotation, -360, 360, 1, (x) => typoSet(obj.id, { rotation: x }, 0)));
  }
  function renderTypoPanel() {
    const list = $("typo-list"), props = $("typo-props");
    if (!list || !props) return;
    const objects = typoObjects();
    $("typo-count").textContent = String(objects.length);
    $("typo-add").classList.toggle("active", typoPlacing && typoPlacingKind === "text");
    $("typo-add").setAttribute("aria-pressed", typoPlacing && typoPlacingKind === "text" ? "true" : "false");
    if ($("typo-add-shape")) {
      $("typo-add-shape").classList.toggle("active", typoPlacing && typoPlacingKind === "shape");
      $("typo-add-shape").setAttribute("aria-pressed", typoPlacing && typoPlacingKind === "shape" ? "true" : "false");
    }
    for (const b of document.querySelectorAll("[data-typo-add]")) b.classList.toggle("active", typoPlacing);
    list.replaceChildren();
    if (!objects.length) list.append(typoEl("p", "helper-note", tt("No text yet. Click a face in the preview, then Add text.")));
    for (const obj of objects) {
      const row = typoEl("div", "typo-row" + (obj.id === typoSelected ? " selected" : "") + (obj.visible ? "" : " hidden-obj"));
      const rep = typoReports[obj.id];
      const eye = typoEl("button", "typo-icon", obj.visible ? "👁" : "◌");
      eye.type = "button";
      eye.title = obj.visible ? tt("Hide") : tt("Show");
      eye.onclick = (ev) => { ev.stopPropagation(); typoSet(obj.id, { visible: !obj.visible }, 0); };
      const label = typoEl("div", "typo-row-text");
      label.append(typoEl("b", "", typoTitle(obj)));
      label.append(typoEl("span", "", typoKindLabel(obj)));
      const state = typoEl("span", "typo-state", rep && !rep.ok ? "⚠" : "");
      if (rep && !rep.ok) state.title = typoMessage(rep.code, rep.message, rep.values);
      const dup = typoEl("button", "typo-icon", "⧉");
      dup.type = "button";
      dup.title = tt("Duplicate");
      dup.onclick = (ev) => {
        ev.stopPropagation();
        snapshot();
        const copy = { ...clone(obj), id: "t" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), v: Math.round((obj.v - (obj.size_unit === "pt" ? obj.size * 0.35 : obj.size) * 1.6) * 100) / 100 };
        objects.splice(objects.indexOf(obj) + 1, 0, copy);
        typoSelected = copy.id;
        typoCommit(0);
      };
      const del = typoEl("button", "typo-icon", "✕");
      del.type = "button";
      del.title = tt("Delete");
      del.onclick = (ev) => {
        ev.stopPropagation();
        snapshot();
        objects.splice(objects.indexOf(obj), 1);
        if (typoSelected === obj.id) typoSelected = null;
        typoCommit(0);
      };
      row.append(eye, label, state, dup, del);
      row.onclick = () => { typoSelected = obj.id; renderTypoPanel(); renderCalipers(); };
      list.append(row);
    }
    props.replaceChildren();
    const obj = typoFind(typoSelected);
    if (!obj) return;
    const rep = typoReports[obj.id];
    if (rep && !rep.ok) props.append(typoEl("p", "typo-error", typoMessage(rep.code, rep.message, rep.values)));
    if (!rep && !meshes.some((m) => m.part === obj.part)) props.append(typoEl("p", "helper-note", tt("Not shown: this part is not in the current export target.")));
    for (const w of rep?.warnings || []) {
      const text = w.code === "depth_capped" ? ttf("Engraving reduced to {depth} mm to keep {keep} mm of wall.", w.values)
        : w.code === "thin_strokes" ? ttf("Some strokes are thinner than the {width} mm line width and may not print.", w.values)
        : w.code === "missing_glyphs" ? ttf("Missing in this font: {chars}", w.values)
        : w.code === "bed_face" ? tt("Raised text on a face that prints on the bed needs supports or a different orientation.")
        : w.code;
      props.append(typoEl("p", "typo-warning", text));
    }
    if (obj.kind === "shape") typoShapeFields(obj, props);
    else typoTextFields(obj, props, list);
    const opRow = typoEl("div", "ctrl-row");
    opRow.append(typoEl("span", "ctrl-label", tt("Operation")));
    opRow.append(typoSegment([["emboss", tt("Emboss")], ["engrave", tt("Engrave")], ["inlay", tt("Inlay")]], obj.operation,
      (k) => typoSet(obj.id, { operation: k }, 0)));
    props.append(opRow);
    props.append(typoNumberRow(obj.operation === "emboss" ? tt("Height (mm)") : tt("Depth (mm)"), obj.depth, 0.2, 5, 0.1,
      (x) => typoSet(obj.id, { depth: x }, 0)));
    if (rep?.ok && rep.depth_used != null && Math.abs(rep.depth_used - obj.depth) > 1e-3)
      props.append(typoEl("p", "helper-note", ttf("Used depth: {depth} mm", { depth: rep.depth_used })));
    if (obj.operation === "inlay") props.append(typoEl("p", "helper-note", tt("Inlays export as a second part (filament 2) of the same object.")));
    if (obj.operation === "emboss") {
      const sepRow = typoEl("label", "typo-inline");
      const sep = typoEl("input");
      sep.type = "checkbox";
      sep.id = "typo-separate";
      sep.checked = obj.separate !== false;
      sep.onchange = () => typoSet(obj.id, { separate: sep.checked }, 0);
      sepRow.append(sep, typoEl("span", "", tt("Print in a second filament")));
      props.append(sepRow);
      const shapeObj = obj.kind === "shape";
      props.append(typoEl("p", "helper-note", obj.separate !== false
        ? (shapeObj ? tt("The raised shapes export as a second part (filament 2) of the same object.") : tt("The raised text exports as a second part (filament 2) of the same object."))
        : (shapeObj ? tt("The raised shapes are merged into the part and print in the same filament.") : tt("The raised text is merged into the part and prints in the same filament."))));
    }
    if (obj.kind !== "shape") {
      const layout = typoEl("details", "typo-details");
      layout.open = !!renderTypoPanel.layoutOpen;
      layout.ontoggle = () => (renderTypoPanel.layoutOpen = layout.open);
      layout.append(typoEl("summary", "", tt("Layout")));
      layout.append(typoNumberRow(tt("Character spacing (mm)"), obj.tracking, -5, 20, 0.1, (x) => typoSet(obj.id, { tracking: x }, 0)));
      layout.append(typoNumberRow(tt("Line spacing"), obj.line_spacing, 0.6, 3, 0.05, (x) => typoSet(obj.id, { line_spacing: x }, 0)));
      const alignRow = typoEl("div", "ctrl-row");
      alignRow.append(typoEl("span", "ctrl-label", tt("Alignment")));
      alignRow.append(typoSegment([["left", tt("Left")], ["center", tt("Centre")], ["right", tt("Right")]], obj.align, (k) => typoSet(obj.id, { align: k }, 0)));
      layout.append(alignRow);
      const rot = typoNumberRow(tt("Rotation (°)"), obj.rotation, -360, 360, 1, (x) => typoSet(obj.id, { rotation: x }, 0));
      for (const [label, delta] of [["⟲", 90], ["⟳", -90]]) {
        const b = typoEl("button", "btn btn-soft typo-mini", label);
        b.type = "button";
        b.onclick = (ev) => { ev.preventDefault(); typoSet(obj.id, { rotation: ((obj.rotation + delta + 540) % 360) - 180 }, 0); };
        rot.append(b);
      }
      layout.append(rot);
      const dirRow = typoEl("div", "ctrl-row");
      dirRow.append(typoEl("span", "ctrl-label", tt("Direction")));
      dirRow.append(typoSegment([["horizontal", tt("Horizontal")], ["vertical", tt("Vertical")]], obj.direction, (k) => typoSet(obj.id, { direction: k }, 0)));
      layout.append(dirRow);
      props.append(layout);
    }
    const pos = typoEl("details", "typo-details");
    pos.open = !!renderTypoPanel.positionOpen;
    pos.ontoggle = () => (renderTypoPanel.positionOpen = pos.open);
    pos.append(typoEl("summary", "", tt("Position")));
    const sfNow = typoSurface(obj);
    if (sfNow)
      pos.append(typoEl("p", "helper-note", (sfNow.kind === "cylinder" ? tt("Wrapped around a curved surface.") : tt("Projected onto a curved surface.")) + " " + tt("Drag text on the preview to move it.")));
    else
      pos.append(typoEl("p", "helper-note", tt("Face") + ": " + typoFaceName(obj.part, obj.normal) + " · " + tt("Drag text on the preview to move it.")));
    if (!sfNow) {
      pos.append(typoNumberRow(tt("Offset X (mm)"), obj.u, -400, 400, 0.5, (x) => typoSet(obj.id, { u: x, anchor: null }, 0), "typo-u"));
      pos.append(typoNumberRow(tt("Offset Y (mm)"), obj.v, -400, 400, 0.5, (x) => typoSet(obj.id, { v: x, anchor: null }, 0), "typo-v"));
    }
    const alignButtons = typoEl("div", "typo-align");
    for (const [how, glyph, label] of [["ch", "↔", "Centre horizontally"], ["cv", "↕", "Centre vertically"], ["l", "⇤", "Align to left edge"], ["r", "⇥", "Align to right edge"], ["t", "⤒", "Align to top edge"], ["b", "⤓", "Align to bottom edge"]]) {
      const b = typoEl("button", "btn btn-soft typo-mini", glyph);
      b.type = "button";
      b.title = tt(label);
      b.setAttribute("aria-label", tt(label));
      b.disabled = !!sfNow || !typoPlaneFor(obj)?.region;
      b.onclick = () => typoAlign(obj, how);
      alignButtons.append(b);
    }
    pos.append(alignButtons);
    const margin = typoNumberRow(tt("Edge margin (mm)"), 3, 0, 50, 0.5, () => {});
    margin.querySelector("input").id = "typo-margin";
    pos.append(margin);
    const copyRow = typoEl("div", "ctrl-row");
    copyRow.append(typoEl("span", "ctrl-label", tt("Copy to face")));
    const copySel = typoEl("select", "vp-select");
    const empty = typoEl("option", "", "—");
    empty.value = "";
    copySel.append(empty);
    const faces = [["0,-1,0", "Front"], ["0,1,0", "Back"], ["-1,0,0", "Left"], ["1,0,0", "Right"], ["0,0,1", "Top"], ["0,0,-1", "Bottom"]];
    const partsHere = [...new Set(meshes.filter((m) => !m.role).map((m) => m.part))].filter((x) => ["base", "lid"].includes(x));
    for (const part of partsHere.length ? partsHere : [obj.part])
      for (const [key, face] of faces) {
        const o = typoEl("option", "", (part === "lid" ? tt("Lid") : tt("Base")) + " · " + tt(face));
        o.value = part + "|" + key;
        copySel.append(o);
      }
    copySel.onchange = () => {
      if (!copySel.value) return;
      const [part, key] = copySel.value.split("|");
      snapshot();
      const copy = { ...clone(obj), id: "t" + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), part, normal: key.split(",").map(Number), u: 0, v: 0, anchor: null, anchor_normal: null };
      typoObjects().push(copy);
      typoSelected = copy.id;
      typoCommit(0);
    };
    copyRow.append(copySel);
    pos.append(copyRow);
    props.append(pos);
    const nameRow = typoEl("label", "ctrl-row");
    nameRow.append(typoEl("span", "ctrl-label", tt("Name")));
    const nameInput = typoEl("input", "save-preset-input");
    nameInput.maxLength = 80;
    nameInput.value = obj.name;
    nameInput.placeholder = obj.text.split("\n")[0];
    nameInput.onchange = () => typoSet(obj.id, { name: nameInput.value }, 0);
    nameRow.append(nameInput);
    props.append(nameRow);
    const colorRow = typoEl("label", "ctrl-row");
    colorRow.append(typoEl("span", "ctrl-label", tt("Preview colour")));
    const color = typoEl("input", "typo-color");
    color.type = "color";
    color.value = obj.color;
    color.onchange = () => typoSet(obj.id, { color: color.value }, 0);
    colorRow.append(color);
    props.append(colorRow);
  }
  // ---- font browser ----
  function typoCategoryOf(f) {
    return f.source === "imported" ? "imported" : f.category;
  }
  let typoFontPick = null; // {family, text, done}: another screen asked for a font
  function openFontBrowser(pick = null) {
    const modal = $("typo-font-browser");
    if (!modal) return;
    typoFontPick = pick;
    modal.hidden = false;
    $("typo-font-search").value = typoFontFilter.query;
    if (!typoFonts) {
      $("typo-font-list").replaceChildren(typoEl("p", "helper-note", tt("Loading fonts…")));
      send({ type: "list_fonts" });
    } else renderFontList();
    setTimeout(() => $("typo-font-search").focus(), 0);
  }
  function closeFontBrowser() {
    const modal = $("typo-font-browser");
    if (modal) modal.hidden = true;
  }
  function typoPreviewText() {
    const obj = typoFontPick || typoFind(typoSelected);
    return ((obj?.text || "").split("\n")[0] || "Aa Bb 123").slice(0, 40);
  }
  function renderFontList() {
    const listEl = $("typo-font-list");
    if (!listEl || !typoFonts) return;
    const q = typoFontFilter.query.trim().toLowerCase(),
      cat = typoFontFilter.category,
      pick = typoFontPick,
      obj = pick ? null : typoFind(typoSelected),
      current = pick ? pick.family : obj?.font_family,
      text = typoPreviewText();
    document.querySelectorAll("[data-typo-cat]").forEach((b) => b.classList.toggle("active", b.dataset.typoCat === cat));
    const shown = typoFonts.filter((f) => (cat === "all" || typoCategoryOf(f) === cat) && (!q || f.family.toLowerCase().includes(q)));
    listEl.replaceChildren();
    if (!shown.length) {
      listEl.append(typoEl("p", "helper-note", tt("No font matches.")));
      return;
    }
    const want = [];
    for (const f of shown.slice(0, 400)) {
      const row = typoEl("button", "typo-font-row" + (current === f.family ? " selected" : ""));
      row.type = "button";
      row.dataset.family = f.family;
      const head = typoEl("span", "typo-font-name", f.family);
      const meta = typoEl("span", "typo-font-meta", (f.source === "bundled" ? tt("Bundled") + " · " : f.source === "imported" ? tt("Imported") + " · " : "") + f.styles.length);
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("class", "typo-font-svg");
      svg.setAttribute("preserveAspectRatio", "xMinYMid meet");
      const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
      path.setAttribute("fill-rule", "nonzero");
      svg.append(path);
      const cached = typoPreviewCache.get(f.family + "|" + text);
      if (cached) typoApplyPreview(svg, cached);
      else want.push(f.family);
      const top = typoEl("span", "typo-font-head");
      top.append(head, meta);
      row.append(top, svg);
      row.onclick = () => {
        if (pick) pick.done(f.family);
        else if (obj) typoSet(obj.id, { font_family: f.family, font_style: "" }, 0);
        else return;
        closeFontBrowser();
      };
      listEl.append(row);
    }
    typoRequestPreviews(want, text);
  }
  function typoApplyPreview(svg, preview) {
    const path = svg.firstChild;
    path.setAttribute("d", preview.d || "");
    const b = preview.box || [0, -10, 10, 10];
    svg.setAttribute("viewBox", b.join(" "));
  }
  function typoRequestPreviews(families, text) {
    // Visible rows first, in small batches; Python draws the real glyphs.
    const queue = families.slice(0, 120);
    for (let i = 0; i < queue.length; i += 20)
      send({ type: "font_preview", families: queue.slice(i, i + 20), text, request_id: ++typoPreviewSerial });
  }
  let typoImportJob = null;
  function typoImportFonts(fileList) {
    // Read the files the person picked in the page and hand them over one by
    // one; Python only ever writes into its own fonts folder.
    const files = Array.from(fileList || []).filter((f) => /\.(ttf|otf|ttc|otc)$/i.test(f.name) && f.size > 0 && f.size <= 40 * 1024 * 1024).slice(0, 2000);
    if (!files.length) { status(ttf("No font files (TTF, OTF, TTC) were found there."), true); return; }
    if (files.length === 1 && !typoImportJob) {
      const reader = new FileReader();
      reader.onload = () => send({ type: "import_font", name: files[0].name, data: String(reader.result || "").split(",")[1] || "" });
      reader.readAsDataURL(files[0]);
      return;
    }
    typoImportJob = { files, next: 0, done: 0, ok: 0 };
    typoImportNext();
  }
  function typoImportNext() {
    const job = typoImportJob;
    if (!job) return;
    if (job.next >= job.files.length) return;
    const file = job.files[job.next++];
    status(ttf("Adding fonts… {done} of {total}", { done: job.next, total: job.files.length }));
    const reader = new FileReader();
    reader.onload = () => send({ type: "import_font", batch: true, name: file.name, data: String(reader.result || "").split(",")[1] || "" });
    reader.onerror = () => typoReceive({ type: "font_import_ack", ok: false, name: file.name });
    reader.readAsDataURL(file);
  }
  function typoReceive(m) {
    if (m.type === "font_import_ack") {
      const job = typoImportJob;
      if (!job) return true;
      job.done++;
      if (m.ok) job.ok++;
      if (job.done >= job.files.length) {
        job.finished = true;
        typoPreviewCache.clear();
        send({ type: "rescan_fonts" });
      } else typoImportNext();
      return true;
    }
    if (m.type === "fonts_result") {
      if (m.ok) {
        typoFonts = m.families || [];
        if (typoImportJob?.finished) {
          status(ttf("Fonts added: {count}", { count: typoImportJob.ok }));
          typoImportJob = null;
        } else if (m.imported) status(ttf("Font imported: {name}", { name: m.imported }));
        renderFontList();
        renderTypoPanel();
      } else status(localeMessage(m.message || "", lang), true);
      return true;
    }
    if (m.type === "font_preview_result") {
      for (const pv of m.previews || []) {
        typoPreviewCache.set(pv.family + "|" + m.text, pv);
        const row = document.querySelector('.typo-font-row[data-family="' + CSS.escape(pv.family) + '"] svg');
        if (row && m.text === typoPreviewText()) typoApplyPreview(row, pv);
      }
      if (typoPreviewCache.size > 1500) typoPreviewCache.clear();
      return true;
    }
    return false;
  }
  function typoAfterPreview(m) {
    typoReports = {};
    for (const r of m.design_reports || []) typoReports[r.id] = r;
    typoPartCenters = {};
    for (const mesh of m.meshes || []) if (!mesh.role && mesh.canonical_center) typoPartCenters[mesh.part] = mesh.canonical_center;
    if (typoSelected && !typoFind(typoSelected)) typoSelected = null;
    renderTypoPanel();
  }
  function setupTypography() {
    if (!$("typo-add")) return;
    $("typo-add").onclick = () => typoStartPlacing("text");
    if ($("typo-add-shape")) $("typo-add-shape").onclick = () => typoStartPlacing("shape");
    for (const b of document.querySelectorAll("[data-typo-add]")) b.onclick = () => typoStartPlacing("text");
    $("typo-font-close").onclick = closeFontBrowser;
    $("typo-font-browser").onclick = (e) => { if (e.target === $("typo-font-browser")) closeFontBrowser(); };
    $("typo-font-search").oninput = () => { typoFontFilter.query = $("typo-font-search").value; renderFontList(); };
    document.querySelectorAll("[data-typo-cat]").forEach((b) => (b.onclick = () => { typoFontFilter.category = b.dataset.typoCat; renderFontList(); }));
    $("typo-font-rescan").onclick = () => { typoPreviewCache.clear(); send({ type: "rescan_fonts" }); };
    $("typo-font-folder").onclick = () => send({ type: "open_fonts_folder" });
    $("typo-font-import").onclick = () => $("typo-font-file").click();
    $("typo-font-file").onchange = () => { typoImportFonts($("typo-font-file").files); $("typo-font-file").value = ""; };
    $("typo-font-add-folder").onclick = () => $("typo-font-dir").click();
    $("typo-font-dir").onchange = () => { typoImportFonts($("typo-font-dir").files); $("typo-font-dir").value = ""; };
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (!$("typo-font-browser").hidden) closeFontBrowser();
      else if (typoPlacing) { typoPlacing = false; $("gl").classList.remove("typo-placing"); renderTypoPanel(); }
      else if (typoFacePick) { typoFacePick = null; renderCalipers(); }
    });
    renderTypoPanel();
  }
  function typoTexts() {
    document.querySelectorAll("[data-typo-text]").forEach((e) => (e.textContent = tt(e.dataset.typoText)));
    document.querySelectorAll("[data-typo-placeholder]").forEach((e) => (e.placeholder = tt(e.dataset.typoPlaceholder)));
    renderTypoPanel();
  }
  setupTypography();

  $("gl").onpointerdown = (e) => {
    if (typoPointerDown(e)) return;
    if (pencil) {
      const hit = floorHit(e);
      if (hit) {
        penStroke = { start: hit, cur: hit, source: "view" };
        $("gl").setPointerCapture(e.pointerId);
        renderCalipers();
        return;
      }
    }
    orbit = [e.clientX, e.clientY];
    $("gl").setPointerCapture(e.pointerId);
  };
  $("gl").onpointermove = (e) => {
    if (typoPointerMove(e)) return;
    if (pencil && !orbit) {
      const hit = floorHit(e);
      penHover = hit;
      if (penStroke?.source === "view" && hit) penStroke.cur = hit;
      renderCalipers();
      return;
    }
    if (!orbit) return;
    yaw -= (e.clientX - orbit[0]) * 0.008;
    pitch = Math.max(
      0.08,
      Math.min(1.5, pitch + (e.clientY - orbit[1]) * 0.008),
    );
    orbit = [e.clientX, e.clientY];
    render();
  };
  $("gl").onpointerup = (e) => {
    orbit = null;
    if (typoPointerUp(e)) return;
    if (penStroke?.source === "view") {
      const stroke = penStroke;
      penStroke = null;
      commitStroke(stroke);
      renderCalipers();
    }
  };
  $("gl").onpointerleave = () => {
    if (!pencil) return;
    penHover = null;
    renderCalipers();
  };
  $("gl").onwheel = (e) => {
    e.preventDefault();
    zoom = Math.max(0.35, Math.min(4, zoom * Math.exp(-e.deltaY * 0.001)));
    render();
  };
  $("home").onclick = () => {
    zoom = 1;
    yaw = -0.75;
    pitch = 0.68;
    render();
  };
  $("open").oninput = () => {
    openingLabel();
    render();
  };
  $("xray").onchange = render;
  $("cut").oninput = render;
  $("play").onclick = () => {
    playing = !playing;
    $("play").textContent = playing ? "Ⅱ" : "▶";
    if (playing) requestAnimationFrame(tick);
  };
  function tick(t) {
    if (!playing) return;
    const extent = Number($("open").max) || 100;
    $("open").value = extent / 2 - (extent / 2) * Math.cos(t * 0.0007);
    openingLabel();
    render();
    requestAnimationFrame(tick);
  }
  window.addEventListener("resize", render);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      playing = false;
      $("play").textContent = "▶";
    }
  });
  Object.assign(texts.pt, {
    filterSnap: "Snap", filterRugged: "Rugged", filterSliding: "Sliding", filterScrew: "Screw", off: "Off",
    sec_presets: "Galeria de Modelos",
    btn_save_preset: "+ Salvar",
    cat_all: "Todos",
    cat_user: "Meus",
    shape: "Forma",
    features: "Recursos",
    manufacture: "Impressão",
    hud_title: "Inspeção da malha",
    hud_wall_floor: "Parede / Fundo",
    hud_mouth_hole: "Folga por lado",
    hud_dims: "Cena atual (mm)",
    hud_overhang: "Overhang da malha",
    hud_weight: "Volume sólido (cm³)",
    hud_Tris: "Triângulos",
    mat_emerald: "Seda Esmeralda Orca",
    mat_terracotta: "Cerâmica Terracota",
    mat_white: "Porcelana Branca Mate",
    mat_copper: "Bronze Cobre Escovado",
    mat_xray: "🔬 Raio-X / Parede (Translúcido)",
    mat_heatmap: "Mapa de Overhang (°)",
    vp_xray: "🔬 Raio-X / Parede",
    vp_calipers: "📏 Cotas mm",
    vp_heatmap: "🔥 Overhang",
    vp_wire: "⌗ Malha",
    cam_front: "Frente",
    cam_top: "Topo",
    cam_bottom: "Base",
    cam_fit: "Enquadrar",
    vp_cut_y: "✂ Corte Vertical (Perfil Y)",
    vp_cut_z: "💿 Fatia Horizontal Z",
    leg_outer: "Externa",
    leg_inner: "Cavidade & Fundo",
    btn_send_plater: "Enviar para a Mesa do OrcaSlicer",
    btn_exp_3mf: "Exportar .3MF",
    btn_exp_stl: "Exportar .STL",
    btn_exp_solidcraft: "SolidCraft (editável)",
    forkCredit: "Originalmente um fork do Orca Box Studio",
    btn_exp_fusion: "Fusion (editável)",
    btn_surprise: "Surpreenda-me",
  });
  Object.assign(texts.en, {
    filterSnap: "Snap-fit", filterRugged: "Rugged", filterSliding: "Sliding", filterScrew: "Screw", off: "Off",
    sec_presets: "Model Gallery",
    btn_save_preset: "+ Save",
    cat_all: "All",
    cat_user: "Mine",
    shape: "Shape",
    features: "Features",
    manufacture: "Print",
    hud_title: "Mesh inspection",
    hud_wall_floor: "Wall / Floor",
    hud_mouth_hole: "Clearance per side",
    hud_dims: "Current scene (mm)",
    hud_overhang: "Mesh overhang",
    hud_weight: "Solid volume (cm³)",
    hud_Tris: "Triangles",
    mat_emerald: "Orca Emerald Silk",
    mat_terracotta: "Terracotta Ceramic",
    mat_white: "Matte White Porcelain",
    mat_copper: "Brushed Copper Bronze",
    mat_xray: "🔬 X-Ray / Wall (Translucent)",
    mat_heatmap: "Overhang Map (°)",
    vp_xray: "🔬 X-Ray / Wall",
    vp_calipers: "📏 Calipers mm",
    vp_heatmap: "🔥 Overhang",
    vp_wire: "⌗ Mesh",
    cam_front: "Front",
    cam_top: "Top",
    cam_bottom: "Bottom",
    cam_fit: "Fit",
    vp_cut_y: "✂ Vertical Cut Y",
    vp_cut_z: "💿 Horizontal Slice Z",
    leg_outer: "Outer",
    leg_inner: "Cavity & Floor",
    btn_send_plater: "Send to OrcaSlicer Plater",
    btn_exp_3mf: "Export .3MF",
    btn_exp_stl: "Export .STL",
    btn_exp_solidcraft: "SolidCraft (editable)",
    forkCredit: "Originally a fork of Orca Box Studio",
    btn_exp_fusion: "Fusion (editable)",
    btn_surprise: "Surprise me",
  });
  let presetFilter = "all",
    activePreset = null;
  function presetSignature(params) {
    const ignored = new Set([
      "name",
      "lang",
      "theme",
      "export_target",
      "auto_configure_slicer",
    ]);
    return JSON.stringify(
      Object.fromEntries(
        Object.keys(params)
          .filter((k) => !ignored.has(k))
          // Optional sections the page fills in with empty defaults (no trays,
          // no drawers, no text) do not make a design differ from its preset.
          .filter((k) => !(k === "internal_organization" && params[k]?.enabled !== true))
          .filter((k) => !(k === "drawer_system" && params[k]?.enabled !== true))
          .filter((k) => !(k === "mounting" && (params[k]?.wall?.type || "none") === "none" && (params[k]?.labels?.type || "none") === "none"))
          .filter((k) => !(k === "design_objects" && !(params[k] || []).length))
          .sort()
          .map((k) => [k, params[k]]),
      ),
    );
  }
  function drawerGalleryItems() {
    return (INITIAL.drawer_gallery || []).map((x) => ({ ...x, drawer_gallery: true }));
  }
  function drawerGalleryRows(params) {
    const ds = params.drawer_system || {};
    if (Array.isArray(ds.layout) && ds.layout.length)
      return ds.layout.map((r) => ({ height: Number(r.height) || 1, columns: (r.columns || [1]).map((w) => Number(w) || 1) }));
    return Array.from({ length: Math.max(1, ds.rows || 1) }, () => ({ height: 1, columns: Array(Math.max(1, ds.columns || 1)).fill(1) }));
  }
  function drawerGallerySubtitle(params) {
    const n = drawerGalleryRows(params).reduce((sum, r) => sum + r.columns.length, 0);
    const count = n === 1
      ? localeText("1 drawer", "1 gaveta", null, "ui:drawers")
      : localeFormat("{n} drawers", "{n} gavetas", { n }, "ui:drawers");
    return `${params.width_x}×${params.depth_y}×${params.height_z} mm · ${count}`;
  }
  function drawerThumb(params) {
    // Front view of the cabinet with its drawer fronts and finger pulls.
    const w = params.width_x || 100, h = params.height_z || 60, d = params.depth_y || 80;
    const sx = Math.min(70 / w, 54 / h);
    const ww = w * sx, hh = h * sx, dd = Math.min(18, d * sx * 0.3);
    const ox = 56 - ww / 2 - dd / 2, oy = 82 - hh;
    const rows = drawerGalleryRows(params);
    const inset = 2.2, gap = 1.4;
    const totalH = rows.reduce((a, r) => a + r.height, 0);
    let y = oy + inset, out = "";
    for (const r of rows) {
      const rh = (hh - 2 * inset - gap * (rows.length - 1)) * (r.height / totalH);
      const totalW = r.columns.reduce((a, c) => a + c, 0);
      let x = ox + inset;
      for (const c of r.columns) {
        const cw = (ww - 2 * inset - gap * (r.columns.length - 1)) * (c / totalW);
        const pw = Math.min(cw * 0.45, 16), ph = Math.min(rh * 0.28, 4);
        out += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${cw.toFixed(1)}" height="${rh.toFixed(1)}" rx="1.2" fill="#00a896" fill-opacity=".55" stroke="#80ffea"/>`;
        out += `<rect x="${(x + cw / 2 - pw / 2).toFixed(1)}" y="${(y + rh * 0.32).toFixed(1)}" width="${pw.toFixed(1)}" height="${ph.toFixed(1)}" rx="${(ph / 2).toFixed(1)}" fill="#26363e" stroke="#ffcf77" stroke-width=".8"/>`;
        x += cw + gap;
      }
      y += rh + gap;
    }
    return `<svg viewBox="0 0 124 92" fill="none" aria-hidden="true"><path d="M${ox} ${oy}l${dd} ${-dd * 0.5}h${ww}l${-dd} ${dd * 0.5}Z" fill="#00a896" fill-opacity=".35" stroke="#55cfbb"/><path d="M${ox + ww} ${oy}l${dd} ${-dd * 0.5}v${hh}l${-dd} ${dd * 0.5}Z" class="drawer-thumb-front"/><rect x="${ox}" y="${oy}" width="${ww}" height="${hh}" class="drawer-thumb-front"/>${out}</svg>`;
  }
  function syncPresetSelection() {
    const all = [...(INITIAL.user_presets || []), ...drawerGalleryItems(), ...(INITIAL.presets || [])];
    const selected = all.find((item) => item.id === activePreset);
    const signature = presetSignature(p);
    if (!selected || presetSignature(selected.params) !== signature)
      activePreset =
        all.find((item) => presetSignature(item.params) === signature)?.id ||
        null;
    presets();
  }
  function presetThumb(params) {
    if (params.drawer_system?.enabled === true) return drawerThumb(params);
    if (params.style === "rugged_box") {
      // Domain thumbnail: deep lid, chamfered lower edge and two lid-mounted clips.
      return `<svg viewBox="0 0 124 92" fill="none" aria-hidden="true"><path d="M17 28l20 -10h61l-20 10Z" fill="#00a896" fill-opacity=".65" stroke="#80ffea"/><path d="M17 28v17h61V28M78 28l20 -10v17L78 45" fill="#008577" stroke="#55cfbb"/><path d="M17 45v25l6 8h55V45M78 45l20 -10v27L78 78" fill="#00796b" fill-opacity=".6" stroke="#55cfbb"/>${[30,61].map(x=>`<path d="M${x} 37v6l3 4 -3 4v12h8V51l-3 -4 3 -4v-6M${x+2} 55v6M${x+6} 55v6" fill="#ffb74d" stroke="#ffe0a3" stroke-width="1"/>`).join("")}</svg>`;
    }
    if (params.style === "clamshell_pip") {
      const shell = (x, y) =>
        `<path d="M${x} ${y}l16 -8h44l-16 8Z" fill="#00a896" fill-opacity=".55" stroke="#80ffea"/><path d="M${x} ${y}v14h44v-14M${x + 44} ${y}l16 -8v14l-16 8" fill="#00796b" fill-opacity=".45" stroke="#55cfbb"/>`;
      return `<svg viewBox="0 0 124 92" fill="none" aria-hidden="true">${shell(43, 24)}<path d="M37 44l17 -8M65 44l17 -8" stroke="#ffcf77" stroke-width="3"/>${shell(12, 51)}</svg>`;
    }

    const w = params.width_x || 90,
      d = params.depth_y || 65,
      h = params.height_z || 35,
      sx = Math.min(52 / w, 34 / d, 38 / h),
      ww = w * sx,
      dd = d * sx * 0.48,
      hh = h * sx,
      ox = 62 - ww / 2,
      oy = 70 - hh;
    const lid = ["open_bin", "stackable_bin"].includes(params.style)
      ? ""
      : `<path d="M${ox} ${oy - 8}l${dd} ${-dd * 0.5} ${ww} 0 ${-dd} ${dd * 0.5}Z" fill="#26363e" stroke="#ffcf77"/>`;
    const accessWidth = Math.min(
      ww * 0.85,
      (params.front_access_width || w * 0.6) * sx,
    );
    const accessDrop = Math.min(
      hh * 0.8,
      (params.front_access_drop || h * 0.35) * sx,
    );
    const details =
      params.style === "stackable_bin"
        ? `<path d="M${ox + (ww - accessWidth) / 2} ${oy - 1}v${accessDrop}h${accessWidth}v${-accessDrop}Z" fill="#172126" stroke="#80ffea"/><path d="M${ox + 2} ${oy + hh - 2}h${ww - 4}" stroke="#80ffea"/>`
        : params.style === "open_bin" && params.handles_enabled
          ? params.handle_faces === "front_back"
            ? `<rect x="${ox + ww * 0.28}" y="${oy + hh * 0.3}" width="${ww * 0.44}" height="5" rx="2.5" fill="#172126" stroke="#80ffea"/>`
            : `<path d="M${ox + ww + dd * 0.2} ${oy + hh * 0.25 - dd * 0.1}l${dd * 0.6} ${-dd * 0.3}v5l${-dd * 0.6} ${dd * 0.3}Z" fill="#172126" stroke="#80ffea"/>`
          : params.style === "snap_latch"
            ? [0.2, 0.7]
                .map(
                  (x) =>
                    `<rect x="${ox + ww * x}" y="${oy - 5}" width="${ww * 0.1}" height="12" rx="1" fill="#ffb74d" stroke="#ffe0a3"/>`,
                )
                .join("")
            : "";
    return `<svg viewBox="0 0 124 92" fill="none" aria-hidden="true"><path d="M${ox} ${oy}l${dd} ${-dd * 0.5} ${ww} 0 ${-dd} ${dd * 0.5}Z" fill="#00a896" fill-opacity=".6" stroke="#80ffea"/><path d="M${ox} ${oy}v${hh}h${ww}v${-hh}M${ox + ww} ${oy}l${dd} ${-dd * 0.5}v${hh}l${-dd} ${dd * 0.5}" fill="#00796b" fill-opacity=".4" stroke="#55cfbb"/>${lid}${details}</svg>`;
  }
  function functionalPartCards(grid) {
    for (const item of INITIAL.functional_parts || []) {
      const t = (text) => item.i18n?.[text]?.[document.documentElement.lang] || text;
      const card = document.createElement("div");
      card.className = "preset-card";
      card.dataset.partId = item.id;
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      card.innerHTML =
        '<div class="preset-thumb"><svg viewBox="0 0 48 48" fill="none" stroke="#55cfbb" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true">' +
        (item.icon || '<rect x="12" y="12" width="24" height="24" rx="4"/>') +
        '</svg></div><div class="preset-meta"><div class="preset-name"></div><div class="preset-sub"></div></div>';
      card.querySelector(".preset-name").textContent = t(item.name);
      card.querySelector(".preset-sub").textContent = t(item.family);
      card.onclick = () => window.FP_DESIGNER?.open(item.id);
      card.onkeydown = (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          card.onclick();
        }
      };
      grid.append(card);
    }
  }
  function presets() {
    const grid = $("presets");
    grid.replaceChildren();
    if (presetFilter === "parts") {
      functionalPartCards(grid);
      return;
    }
    const combined = [
      ...(INITIAL.user_presets || []).map((x) => ({ ...x, user: true })),
      ...drawerGalleryItems(),
      ...(INITIAL.presets || []),
    ];
    for (const item of combined) {
      const drawers = item.params.drawer_system?.enabled === true;
      if (presetFilter === "user" && !item.user) continue;
      if (presetFilter === "drawers" && !drawers) continue;
      if (
        !["all", "user", "drawers"].includes(presetFilter) &&
        (item.params.style !== presetFilter || drawers)
      )
        continue;
      const card = document.createElement("div");
      card.className =
        "preset-card" + (activePreset === item.id ? " active" : "");
      card.dataset.presetId = item.id;
      card.tabIndex = 0;
      card.setAttribute("role", "button");
      card.innerHTML =
        '<div class="preset-thumb">' +
        presetThumb(item.params) +
        '</div><div class="preset-meta"><div class="preset-name"></div><div class="preset-sub"></div></div>';
      card.querySelector(".preset-name").textContent = item.user
        ? item.name
        : item.drawer_gallery
          ? localeText(item.name_en, item.name_en, null, "ui:drawers")
          : localeText(item.name_en, item.name_pt);
      card.querySelector(".preset-sub").textContent = drawers
        ? drawerGallerySubtitle(item.params)
        : item.params.style === "rugged_box"
          ? `${item.params.width_x}×${item.params.depth_y} · ${item.params.height_z}+${item.params.rugged_lid_height} mm`
          : `${item.params.width_x}×${item.params.depth_y}×${item.params.height_z} mm`;
      const apply = () => {
        activePreset = item.id;
        setDesign(item.params);
        presets();
      };
      card.onclick = apply;
      card.onkeydown = (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          apply();
        }
      };
      if (item.user) {
        const del = document.createElement("button");
        del.className = "preset-del-btn";
        del.textContent = "×";
        del.title = tr("delete");
        del.onclick = (e) => {
          e.stopPropagation();
          send({ type: "delete_preset", preset_id: item.id });
        };
        card.append(del);
      }
      grid.append(card);
    }
  }
  function updatePrinter() {
    const h = currentPrinter();
    $("printer").textContent = h.printer_name || "OrcaSlicer";
    $("printer-pill-specs").textContent =
      `· ${h.bed_x}×${h.bed_y}×${h.max_z} mm · ${h.nozzle_mm}mm`;
    $("sync").classList.remove("syncing");
    if (gl && program) rebuildBedGeometry();
    render();
  }
  document.querySelectorAll("[data-cat]").forEach(
    (button) =>
      (button.onclick = () => {
        presetFilter = button.dataset.cat;
        document
          .querySelectorAll("[data-cat]")
          .forEach((x) => x.classList.toggle("active", x === button));
        presets();
      }),
  );
  $("btn-toggle-save-preset").onclick = () =>
    $("save-preset-bar").classList.toggle("open");
  $("savePreset").onclick = () =>
    send({
      type: "save_preset",
      params: p,
      name: $("inp-save-preset-name").value.trim() || p.name,
    });
  $("btn-randomize").onclick = () => {
    const bytes = new Uint32Array(1);
    if (window.crypto?.getRandomValues) window.crypto.getRandomValues(bytes);
    else bytes[0] = Date.now() >>> 0;
    status(tr("generating"));
    if (!send({ type: "randomize", seed: bytes[0], params: clone(p) }))
      status(tr("noHost"));
  };
  $("sync").onclick = () => {
    $("sync").classList.add("syncing");
    send({ type: "sync_printer" });
    setTimeout(() => $("sync").classList.remove("syncing"), 1200);
  };
  document.querySelectorAll("[data-tab]").forEach(
    (button) =>
      (button.onclick = () => {
        document.body.dataset.dockTab = button.dataset.tab;
        document
          .querySelectorAll("[data-tab]")
          .forEach((x) => x.classList.toggle("active", x === button));
        drawPlan();
        render();
      }),
  );
  document.querySelectorAll("[data-param-range]").forEach((range) => {
    let gesture = false;
    range.onpointerdown = () => {
      snapshot();
      gesture = true;
    };
    range.oninput = () => {
      requestPreview(false);
      if (!gesture) {
        snapshot();
        gesture = true;
      }
      p[range.dataset.paramRange] = Number(range.value);
      document.querySelector(
        '[data-p="' + range.dataset.paramRange + '"]',
      ).value = range.value;
      drawPlan();
    };
    range.onchange = () => {
      if (!gesture) snapshot();
      gesture = false;
      sync();
      requestPreview();
    };
  });
  document
    .querySelectorAll("[data-wall-preset]")
    .forEach(
      (button) =>
        (button.onclick = () =>
          change("wall_thickness", Number(button.dataset.wallPreset))),
    );
  document.querySelectorAll("[data-action]").forEach(
    (button) =>
      (button.onclick = () => {
        const a = button.dataset.action;
        if (a === "open_folder") send({ type: "open_exports_folder" });
        else
          manufacture(
            a === "send_to_plater" ? a : "export_file",
            { export_stl: "stl", export_solidcraft: "solidcraft", export_fusion: "fusion" }[a] || "3mf",
          );
      }),
  );
  function viewButtons() {
    for (const [id, on] of [
      ["xray", $("xray").checked],
      ["btn-vp-calipers", calipers],
      ["btn-vp-wire", wire],
      ["btn-vp-spin", spin],
      ["btn-vp-heatmap", material === "heatmap"],
    ])
      $(id).classList.toggle("active", !!on);
    $("xray-legend").classList.toggle("visible", !!$("xray").checked);
    $("heatmap-legend").classList.toggle(
      "visible",
      material === "heatmap" && !$("xray").checked,
    );
  }
  $("xray").onclick = () => {
    $("xray").checked = !$("xray").checked;
    viewButtons();
    render();
  };
  $("btn-vp-calipers").onclick = () => {
    calipers = !calipers;
    viewButtons();
    render();
  };
  $("btn-vp-wire").onclick = () => {
    wire = !wire;
    if (!wire) releaseWireBuffers();
    viewButtons();
    render();
  };
  $("sel-material").onchange = () => {
    const choice = $("sel-material").value;
    $("xray").checked = choice === "xray";
    if (choice !== "xray") material = choice;
    viewButtons();
    render();
  };
  $("btn-vp-heatmap").onclick = () => {
    material = material === "heatmap" ? "emerald_silk" : "heatmap";
    $("xray").checked = false;
    $("sel-material").value = material;
    viewButtons();
    render();
  };
  document.querySelectorAll("[data-cam]").forEach(
    (button) =>
      (button.onclick = () => {
        zoom = 1;
        switch (button.dataset.cam) {
          case "front":
            yaw = -Math.PI / 2;
            pitch = 0.02;
            break;
          case "top":
            yaw = -Math.PI / 2;
            pitch = Math.PI / 2 - 0.0001;
            break;
          case "bottom":
            yaw = -Math.PI / 2;
            pitch = -Math.PI / 2 + 0.0001;
            break;
          case "iso":
            yaw = -0.75;
            pitch = 0.68;
            break;
        }
        render();
      }),
  );
  $("btn-cut-mode-y").onclick = () => {
    cutAxis = "y";
    $("btn-cut-mode-y").classList.add("active");
    $("btn-cut-mode-z").classList.remove("active");
    render();
  };
  $("btn-cut-mode-z").onclick = () => {
    cutAxis = "z";
    $("btn-cut-mode-z").classList.add("active");
    $("btn-cut-mode-y").classList.remove("active");
    render();
  };
  $("cut").oninput = () => {
    $("lbl-cross-cut").textContent =
      $("cut").value === "0" ? tr("off") : $("cut").value + "%";
    render();
  };
  $("btn-cut-half").onclick = () => {
    $("cut").value = 50;
    $("cut").oninput();
  };
  $("btn-cut-off").onclick = () => {
    $("cut").value = 0;
    $("cut").oninput();
  };
  let scheduledAnimation = 0,
    lastAnimationTime = 0;
  function animate(t) {
    scheduledAnimation = 0;
    if (document.hidden) {
      playing = false;
      spin = false;
      return;
    }
    const dt = lastAnimationTime ? Math.min(t - lastAnimationTime, 50) : 16;
    lastAnimationTime = t;
    if (playing) {
      const extent = Number($("open").max) || 100;
      $("open").value = extent / 2 - (extent / 2) * Math.cos(t * 0.0007);
      openingLabel();
    }
    if (spin) yaw += dt * 0.00025;
    render();
    if (playing || spin) scheduledAnimation = requestAnimationFrame(animate);
  }
  function scheduleAnimation() {
    if (!scheduledAnimation)
      scheduledAnimation = requestAnimationFrame(animate);
  }
  $("play").onclick = () => {
    playing = !playing;
    $("play").textContent = playing ? "Ⅱ" : "▶";
    scheduleAnimation();
  };
  $("btn-vp-spin").onclick = () => {
    spin = !spin;
    viewButtons();
    scheduleAnimation();
  };
  window.OrcaBoxStudio = {
    handleHostMessage: receive,
    getState: () => clone(p),
    getSceneBounds: sceneBounds,
    fitCamera: () => {
      zoom = 1;
      render();
      return lastFrame
        ? {
            distance: lastFrame.distance,
            target: lastFrame.target,
            bounds: lastFrame.bounds,
          }
        : null;
    },
  };
  updatePrinter();
  viewButtons();

  if (INITIAL.mode === "dock") {
    document.body.dataset.mode = "dock";
    document.body.dataset.dockTab = "shape";
  }
  if (hostThemeExplicit === false) {
    const injectedTheme = detectInjectedOrcaTheme();
    if (injectedTheme) theme = injectedTheme;
  }
  configureOpening();
  try {
    initializeGL();
  } catch (e) {
    status(String(e), true);
  }
  translate();
  sync();
  if (INITIAL.host) updatePrinter();
  if (INITIAL.meshes) loadMeshes(INITIAL.meshes);
  else requestPreview();
  watchHostTheme();
})();
__TC_SCRIPT__
__FP_SCRIPT__
</script>
  </body>
</html>
"""


def get_studio_html(
    mode: str = "page", initial_context: dict[str, Any] | None = None
) -> str:
    ctx = copy.deepcopy(initial_context) if isinstance(initial_context, dict) else {}
    ctx["params"] = normalize_params(ctx.get("params"))
    ctx.setdefault("presets", BUILTIN_PRESETS)
    ctx["tray_defaults"] = TRAY_DEFAULTS
    ctx["holder_defaults"] = HOLDER_DEFAULTS
    ctx["holder_presets"] = HOLDER_PRESETS
    ctx["tray_divider_defaults"] = DIVIDER_DEFAULTS
    ctx["mode"] = "dock" if str(mode).strip().lower() == "dock" else "page"
    lang = normalize_language(ctx.get("lang") or ctx["params"].get("lang", "pt"))
    theme = (
        "light"
        if str(ctx.get("theme") or ctx["params"].get("theme", "dark")).lower()
        == "light"
        else "dark"
    )
    ctx.update(lang=lang, theme=theme)
    payload = (
        json.dumps(ctx, ensure_ascii=False, separators=(",", ":"))
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    return (
        # Static designer fragments first, so no user text is ever scanned.
        _BOX_HTML.replace("__TC_BUTTON__", get_threaded_button_html())
        .replace("__TC_DESIGNER__", get_threaded_designer_html())
        .replace("__TC_SCRIPT__", get_threaded_designer_script())
        .replace("__FP_BUTTON__", get_parts_button_html())
        .replace("__FP_DESIGNER__", get_parts_designer_html())
        .replace("__FP_SCRIPT__", get_parts_designer_script())
        .replace("__SHAPES_CSS__", get_shapes_css())
        .replace("__SHAPES_SCRIPT__", get_shapes_script())
        .replace("__MOUNT_CARD__", get_mounting_card_html())
        .replace("__MOUNT_CSS__", MOUNTING_CSS)
        .replace("__MOUNT_SCRIPT__", get_mounting_script())
        .replace("__INITIAL_LANG__", lang)
        .replace("__INITIAL_DIR__", next(m["direction"] for m in LANGUAGE_METADATA if m["code"] == lang))
        .replace("__INITIAL_THEME__", theme)
        .replace("__INITIAL_MODE__", ctx["mode"])
        .replace("__BOX_CONTEXT__", payload)
        .replace("__BOX_LANGUAGES__", json.dumps([[m["code"], m["native_name"], m["direction"]] for m in LANGUAGE_METADATA], ensure_ascii=False).replace("</", "<\\/"))
        .replace("__BOX_TRANSLATIONS__", json.dumps(TRANSLATIONS, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
        .replace("__BOX_LANGUAGE_OPTIONS__", "".join(f'<option value="{code}">{_box_locale_html_escape(name)}</option>' for code, name in zip(SUPPORTED_LANGUAGES, LANGUAGE_NAMES)))
    )
