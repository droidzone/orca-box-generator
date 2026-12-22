"""Bridge between the studio page and the Functional Parts designer (fp_* messages)."""

from __future__ import annotations

import base64
import copy
import dataclasses
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .exporters import write_binary_stl, write_orca_3mf
from .parts_core import fp_normalize, fp_plain
from .parts_library import FP_BY_ID, fp_catalog, fp_public_parts
from .threaded_export import _welded_report, read_3mf_objects, read_binary_stl


def fp_run_check(definition: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    result = definition["check"](params) or {}
    return {"errors": list(result.get("errors", [])), "warnings": list(result.get("warnings", [])),
            "facts": [list(x) for x in result.get("facts", [])]}


def fp_build_checked(definition: dict[str, Any], params: dict[str, Any]) -> list[dict[str, Any]]:
    """Build and refuse anything that is not a clean solid."""
    items = definition["build"](params)
    if not items:
        raise ValueError("Nothing to export.")
    for item in items:
        if item["reference"]:
            continue
        report = _welded_report(item["mesh"].vertices, item["mesh"].triangles)
        if not (report["closed"] and report["oriented"] and report["volume_cm3"] > 0
                and report["components"] == item["shells"]):
            raise ValueError("This combination of sizes does not give a clean solid. Change one of the sizes slightly.")
    return items


def verify_fp_export(paths: list[str], expected: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Read the files back: every shell closed, oriented and with positive volume."""
    shells = []
    for path in paths:
        if path.lower().endswith(".stl"):
            entries = [{"name": Path(path).name, "mesh": read_binary_stl(path)}]
        else:
            entries = [{"name": e["name"], "mesh": (e["vertices"], e["triangles"])}
                       for e in read_3mf_objects(path) if "vertices" in e]
        for entry in entries:
            report = _welded_report(*entry["mesh"])
            if not (report["closed"] and report["oriented"] and report["volume_cm3"] > 0):
                raise ValueError("Export integrity check failed for: {parts}".replace("{parts}", str(entry["name"])))
            shells.append({"name": entry["name"], "components": report["components"],
                           "volume_cm3": report["volume_cm3"], "triangles": report["triangles"]})
    if len(shells) != len(expected):
        raise ValueError("Exported part count does not match the design.")
    return shells


def fp_export_items(items: list[dict[str, Any]]) -> list[tuple[str, Any]]:
    out = []
    for item in items:
        if item["reference"]:
            continue
        for index in range(item["count"]):
            # "fp_" lets the 3MF writer spread many parts over several plates.
            mesh = dataclasses.replace(item["mesh"], part="fp_part")
            if item["inlays"]:
                mesh.inlays = item["inlays"]
            name = item["name"] if item["count"] == 1 else f"{item['name']} {index + 1}"
            out.append((name, mesh))
    return out


def _designs_path(controller) -> Path:
    return controller.get_presets_dir() / "functional_parts.json"


def load_fp_designs(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("Invalid preset file.")
    if not isinstance(data, list):
        raise ValueError("Invalid preset file.")
    # Designs of parts this version does not know are kept in the file, not listed.
    return [x for x in data if isinstance(x, dict) and "id" in x and "part" in x]


def _write_designs(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".fp_",
                                         suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(items, handle, ensure_ascii=False, indent=1)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class FunctionalPartsDesigner:
    def __init__(self, controller):
        self.controller = controller
        self._lock = threading.RLock()
        self._store_lock = threading.Lock()
        self._serial = 0

    def _definition(self, msg: dict[str, Any]) -> dict[str, Any]:
        definition = FP_BY_ID.get(str(msg.get("part", "")))
        if definition is None:
            raise ValueError("Unknown part.")
        return definition

    def _items(self, definition, params):
        key = ("fp", definition["id"], json.dumps(params, sort_keys=True))
        cached = self.controller._cached_geometry(
            key, lambda: [(item, item["mesh"]) for item in fp_build_checked(definition, params)])
        return [item for item, _ in cached]

    def _user_designs(self) -> list[dict[str, Any]]:
        out = []
        for x in load_fp_designs(_designs_path(self.controller)):
            definition = FP_BY_ID.get(x["part"])
            if definition:
                out.append({"id": str(x["id"]), "name": str(x.get("name", ""))[:80], "part": x["part"],
                            "params": fp_normalize(definition, x.get("params"))})
        return out

    def init_state(self) -> dict[str, Any]:
        try:
            designs = self._user_designs()
        except ValueError:
            designs = []
        return {"type": "fp_init_state", "parts": fp_public_parts(), "designs": designs, "i18n": fp_catalog()}

    @staticmethod
    def _encode(mesh) -> dict[str, Any]:
        return {
            "vertices": base64.b64encode(np.ascontiguousarray(mesh.vertices, dtype="<f4")).decode("ascii"),
            "triangles": base64.b64encode(np.ascontiguousarray(mesh.triangles, dtype="<u4")).decode("ascii"),
            "bounds": mesh.bounds_mm,
        }

    def preview_payload(self, definition, params) -> dict[str, Any]:
        check = fp_run_check(definition, params)
        base = {"type": "fp_preview_result", "part": definition["id"], "params": params, **check}
        if check["errors"]:
            return {**base, "ok": False, "meshes": []}
        meshes = []
        volume = 0.0
        for item in self._items(definition, params):
            poses = item["assembled"]
            if poses is None:
                poses = [np.eye(4)]
            elif np.ndim(poses) == 2:
                poses = [poses]
            row = {"name": item["name"], "count": item["count"], "reference": item["reference"],
                   "motion": item["motion"], "color": item["color"], "moved": item["assembled"] is not None,
                   # WebGL order: column major
                   "poses": [np.asarray(m, dtype=float).T.reshape(-1).tolist() for m in poses]}
            meshes.append({**row, **self._encode(item["mesh"])})
            for _, inlay in item["inlays"]:
                meshes.append({**row, "inlay": True, "color": None, **self._encode(inlay)})
            if not item["reference"]:
                volume += item["count"] * (item["mesh"].volume_cm3 + sum(m.volume_cm3 for _, m in item["inlays"]))
        return {**base, "ok": True, "meshes": meshes, "volume_cm3": volume}

    def _spawn(self, fn, name):
        worker = threading.Thread(target=fn, name=name, daemon=True)
        self.controller._last_worker = worker
        worker.start()

    def handle(self, msg: dict[str, Any], send_fn: Callable[[dict], Any]) -> None:
        action = msg.get("type", "")
        if action == "fp_init":
            send_fn(self.init_state())
            return
        if action == "fp_delete_design":
            with self._store_lock:
                path = _designs_path(self.controller)
                _write_designs(path, [x for x in load_fp_designs(path) if x["id"] != msg.get("design_id")])
            send_fn({"type": "fp_designs_result", "ok": True, "designs": self._user_designs(), "deleted": True})
            return
        definition = self._definition(msg)
        params = fp_normalize(definition, msg.get("params"))
        if action == "fp_preview":
            with self._lock:
                self._serial += 1
                serial = self._serial
            request_id = msg.get("request_id")

            def work():
                try:
                    payload = self.preview_payload(definition, params)
                except Exception as exc:  # reported to the page, never raised into the host
                    payload = {"type": "fp_preview_result", "part": definition["id"], "ok": False,
                               "params": params, "errors": [str(exc)], "warnings": [], "facts": [], "meshes": []}
                with self._lock:
                    if serial != self._serial:
                        return
                send_fn({**payload, "request_id": request_id})

            self._spawn(work, "OrcaBoxStudio-FpPreview")
        elif action in ("fp_export", "fp_send_to_plater"):
            host_config = self.controller.read_full_host_config_snapshot()
            self._spawn(lambda: self.export(definition, params, msg, host_config, send_fn), "OrcaBoxStudio-FpExport")
        elif action == "fp_save_design":
            name = str(msg.get("name", "")).strip()[:80] or definition["name"]
            with self._store_lock:
                path = _designs_path(self.controller)
                stored = load_fp_designs(path)
                slug = re.sub(r"[^a-z0-9_-]+", "-", name.lower()).strip("-")[:50] or "design"
                ids, pid, i = {x["id"] for x in stored}, slug, 2
                while pid in ids:
                    pid, i = f"{slug}-{i}", i + 1
                _write_designs(path, [*stored, {"id": pid, "name": name, "part": definition["id"], "params": params}])
            send_fn({"type": "fp_designs_result", "ok": True, "designs": self._user_designs()})
        elif action == "fp_action":
            run = next((a["run"] for a in definition.get("actions", ()) if a["id"] == msg.get("action_id")), None)
            if run is None:
                raise ValueError("Unknown functional parts message.")
            updates = run(copy.deepcopy(params), self.controller.current_params()) or {}
            send_fn({"type": "fp_action_values", "part": definition["id"],
                     "params": fp_normalize(definition, {**params, **updates})})
        else:
            raise ValueError("Unknown functional parts message.")

    def export(self, definition, params, msg, host_config, send_fn):
        from . import plugin_main as host  # late import: plugin_main imports this module

        action = msg["type"]
        try:
            check = fp_run_check(definition, params)
            if check["errors"]:
                raise ValueError("\n".join(fp_plain(e) for e in check["errors"]))
            fmt = "3mf" if action == "fp_send_to_plater" else str(msg.get("format", "3mf")).lower()
            if fmt not in ("stl", "3mf"):
                raise ValueError("Choose STL or 3MF.")
            built = [x for x in self._items(definition, params) if not x["reference"]]
            folder = self.controller.get_export_dir()
            stem = host._slugify_filename(definition["name"], "part") + "_" + str(time.time_ns())
            expected = []
            if fmt == "3mf":
                items = fp_export_items(built)
                path = folder / (stem + ".3mf")
                write_orca_3mf(path, items, params={"name": definition["name"]}, host_config=host_config)
                paths = [str(path)]
                expected = [n for n, m in items for _ in range(1 + len(getattr(m, "inlays", None) or ()))]
            else:
                paths = []
                for item in built:  # one file per different part; copies are made in the slicer
                    for name, mesh in [(item["name"], item["mesh"]), *item["inlays"]]:
                        path = folder / f"{stem}_{len(paths) + 1}_{host._slugify_filename(name, 'part')}.stl"
                        write_binary_stl(path, mesh, header_name="OrcaBoxStudio:" + name)
                        paths.append(str(path))
                        expected.append(name)
            integrity = verify_fp_export(paths, expected)
            configured = False
            text = "Files exported."
            if action == "fp_send_to_plater":
                ok, info, _ = host._dispatch_files_to_plater(paths)
                if not ok:
                    raise RuntimeError(info + "\nFiles remain in the plugin export folder.")
                if msg.get("auto_configure", True) and definition.get("slicer"):
                    time.sleep(0.25)
                    configured = bool(self.controller._apply_process_presets(dict(definition["slicer"])).get("applied"))
                text = "Import request sent to Plater."
            send_fn({"type": "fp_action_result", "action": action, "ok": True, "paths": paths, "message": text,
                     "integrity": integrity, "slicer_configured": configured})
        except Exception as exc:
            send_fn({"type": "fp_action_result", "action": action, "ok": False, "paths": [], "message": str(exc)})

