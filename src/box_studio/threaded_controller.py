"""Bridge between the studio page and the Threaded Container Designer.

All messages of this designer start with ``tc_`` and are answered with
``tc_*`` messages, so the box studio's own flows and state are untouched.
"""

from __future__ import annotations

import base64
import copy
import hashlib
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
from .threaded_export import verify_tc_export, write_tc_assembly_3mf
from .threaded_geometry import (
    collect_tc_meshes,
    generate_tc_part,
    orient_tc_for_print,
    tc_mesh_report,
    tc_summary,
    validate_tc,
)
from .threaded_fit import delete_fit, fit_kit_designs, fits_path, load_fits, save_fit
from .threaded_schema import TC_DEFAULTS, normalize_tc_params


def _tc_preset(pid: str, label: str, **kw: Any) -> dict[str, Any]:
    thread = kw.pop("thread", {})
    raw = {**kw, "thread": thread}
    return {"id": pid, "name": label, "params": normalize_tc_params(raw)}


TC_BUILTIN_PRESETS = [
    _tc_preset("jar_60", "Everyday jar 60 mm", name="Everyday jar"),
    _tc_preset("spice_45", "Spice jar 45 mm", name="Spice jar", outer_diameter=45, height=80,
               lid_height=13, thread={"pitch": 2.5, "engagement": 9}),
    _tc_preset("wide_90", "Wide-mouth canister 90 mm", name="Wide-mouth canister", outer_diameter=90,
               height=110, lid_height=20, wall_thickness=2.4, thread={"pitch": 4, "engagement": 16}),
    _tc_preset("quick_turn", "Quick-turn 3-start jar", name="Quick-turn jar", outer_diameter=70,
               height=75, lid_height=16, thread={"pitch": 3, "starts": 3, "engagement": 12,
                                                 "runout_deg": 60}),
    _tc_preset("square_ribbed", "Square jar, ribbed cap", name="Square jar", body_shape="rounded_square",
               width=64, corner_radius=10, height=80, lid_height=16, lid_grip="vertical_ribs"),
    _tc_preset("hex_knurled", "Hexagonal jar, knurled cap", name="Hexagonal jar", body_shape="polygon",
               outer_diameter=62, polygon_sides=6, corner_radius=4, height=75, lid_height=16,
               lid_grip="diamond_knurl"),
    _tc_preset("rect_canister", "Rectangular canister, recessed cap", name="Rectangular canister",
               body_shape="rectangle", width=70, length=95, corner_radius=12, height=100,
               lid_height=19, lid_top="recessed", recess_margin=6, lid_grip="straight_knurl",
               thread={"pitch": 3.5, "engagement": 15}),
    _tc_preset("pill_metric", "Pill tube M30 x 2", name="Pill tube", outer_diameter=36, height=60,
               lid_height=12, thread_diameter=30, neck_wall=1.6, lid_wall=1.6,
               thread={"profile": "iso_metric", "pitch": 2, "engagement": 8,
                       "radial_clearance": 0.25, "axial_clearance": 0.15}),
]

_PLACEMENT_KEYS = ("name", "export_target", "auto_configure_slicer")


def tc_geometry_key(p: dict[str, Any]) -> str:
    return json.dumps({k: v for k, v in p.items() if k not in _PLACEMENT_KEYS}, sort_keys=True)


def _store_path(controller) -> Path:
    return controller.get_presets_dir() / "threaded_designs.json"


def load_tc_user_presets(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("Invalid preset file.")
    if not isinstance(data, list):
        raise ValueError("Invalid preset file.")
    return [
        {"id": str(x["id"]), "name": str(x.get("name", "Preset"))[:80],
         "params": normalize_tc_params(x.get("params"))}
        for x in data if isinstance(x, dict) and "id" in x
    ]


def _persist(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".tc_",
                                         suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(items, handle, ensure_ascii=False, indent=1)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink(missing_ok=True)


def save_tc_user_preset(path: Path, name: str, params: dict[str, Any], preset_id: str | None = None):
    p = normalize_tc_params(params)
    errors, _ = validate_tc(p)
    if errors:
        raise ValueError("\n".join(errors))
    items = load_tc_user_presets(path)
    slug = re.sub(r"[^a-z0-9_-]+", "-", str(name).lower()).strip("-")[:50] or "design"
    pid = preset_id or slug
    if preset_id is None:
        i = 2
        while any(x["id"] == pid for x in items):
            pid = f"{slug}-{i}"
            i += 1
    item = {"id": pid, "name": str(name).strip()[:80] or "Design", "params": p}
    _persist(path, [x for x in items if x["id"] != pid] + [item])
    return item


def delete_tc_user_preset(path: Path, preset_id: str) -> None:
    items = load_tc_user_presets(path)
    _persist(path, [x for x in items if x["id"] != preset_id])


class ThreadedDesigner:
    """Per-controller state: current design, geometry cache use, workers."""

    def __init__(self, controller):
        self.controller = controller
        self.params = normalize_tc_params()
        self._lock = threading.RLock()
        self._serial = 0

    # Geometry --------------------------------------------------------------------
    def _part(self, p: dict[str, Any], part: str):
        key = ("tc_part", tc_geometry_key(p), part)

        def compute():
            mesh = generate_tc_part(p, part, False)
            report = tc_mesh_report(mesh)
            if not report["manifold"]:
                raise ValueError(f"{part}: invalid surface topology; choose fine quality or adjust geometry.")
            return mesh

        return self.controller._cached_geometry(key, compute)

    def meshes(self, p: dict[str, Any], target: str, assembled: bool):
        def factory(raw, part, print_pose=False):
            mesh = self._part(raw, part)
            return orient_tc_for_print(mesh, part) if print_pose else mesh

        return collect_tc_meshes(p, target, assembled=assembled, mesh_factory=factory)

    def preview_payload(self, p: dict[str, Any]) -> dict[str, Any]:
        errors, warnings = validate_tc(p)
        if errors:
            return {"type": "tc_preview_result", "ok": False, "params": p,
                    "errors": errors, "warnings": warnings, "message": "\n".join(errors)}
        items = self.meshes(p, "container_and_lid", assembled=True)
        encoded = []
        for name, mesh in items:
            encoded.append({
                "name": name,
                "part": mesh.part,
                "vertices": base64.b64encode(np.ascontiguousarray(mesh.vertices, dtype="<f4")).decode("ascii"),
                "triangles": base64.b64encode(np.ascontiguousarray(mesh.triangles, dtype="<u4")).decode("ascii"),
                "bounds": mesh.bounds_mm,
                "volume_cm3": mesh.volume_cm3,
                "triangle_count": int(len(mesh.triangles)),
                "chord_error_mm": mesh.interface_error_mm,
            })
        return {
            "type": "tc_preview_result",
            "ok": True,
            "params": p,
            "errors": [],
            "warnings": warnings,
            "summary": tc_summary(p),
            "meshes": encoded,
            "geometry_key": hashlib.sha256(tc_geometry_key(p).encode("utf-8")).hexdigest(),
        }

    # Messages ----------------------------------------------------------------------
    def _fits_path(self) -> Path:
        return fits_path(self.controller.get_presets_dir())

    def _fits(self) -> list[dict[str, Any]]:
        try:
            return load_fits(self._fits_path())
        except ValueError:
            return []

    @staticmethod
    def _font_families() -> list[str]:
        try:
            from .typography import font_registry  # late import: fonts load on first use

            return sorted({f["family"] for f in font_registry().families()}, key=str.lower)
        except Exception:  # the cap text still works with the bundled font
            return ["Roboto"]

    def init_state(self) -> dict[str, Any]:
        try:
            user = load_tc_user_presets(_store_path(self.controller))
        except ValueError:
            user = []
        try:
            host = self.controller.read_full_host_config_snapshot()
        except Exception:  # the page still works without host details
            host = {}
        return {"type": "tc_init_state", "params": copy.deepcopy(self.params),
                "defaults": copy.deepcopy(TC_DEFAULTS), "presets": TC_BUILTIN_PRESETS,
                "user_presets": user, "fits": self._fits(),
                "font_families": self._font_families(),
                "printer_name": str(host.get("printer_name") or ""),
                "filament_name": str(host.get("filament_name") or "")}

    def handle(self, msg: dict[str, Any], send_fn: Callable[[dict], Any]) -> None:
        action = msg.get("type", "")
        if action == "tc_init":
            send_fn(self.init_state())
            return
        p = normalize_tc_params(msg.get("params") or self.params)
        if action == "tc_preview":
            with self._lock:
                self.params = p
                self._serial += 1
                serial = self._serial
            request_id = msg.get("request_id")

            def work():
                try:
                    payload = self.preview_payload(p)
                except Exception as exc:  # reported to the page, never raised into the host
                    payload = {"type": "tc_preview_result", "ok": False, "message": str(exc),
                               "errors": [str(exc)], "warnings": []}
                with self._lock:
                    if serial != self._serial:
                        return
                send_fn({**payload, "request_id": request_id})

            self._spawn(work, "OrcaBoxStudio-TcPreview")
            return
        if action in ("tc_export", "tc_send_to_plater"):
            host_config = self.controller.read_full_host_config_snapshot()
            self._spawn(lambda: self.export(p, msg, host_config, send_fn), "OrcaBoxStudio-TcExport")
            return
        if action == "tc_fit_kit":
            host_config = self.controller.read_full_host_config_snapshot()
            self._spawn(lambda: self.export_fit_kit(p, msg, host_config, send_fn), "OrcaBoxStudio-TcFitKit")
            return
        if action in ("tc_save_fit", "tc_delete_fit"):
            fpath = self._fits_path()
            if action == "tc_save_fit":
                save_fit(fpath, printer=str(msg.get("printer", "")), material=str(msg.get("material", "")),
                         orientation=str(msg.get("orientation", "upright")), thread=p["thread"],
                         note=str(msg.get("note", "")))
            else:
                delete_fit(fpath, str(msg.get("fit_id", "")))
            send_fn({"type": "tc_fits_result", "ok": True, "fits": load_fits(fpath)})
            return
        path = _store_path(self.controller)
        if action == "tc_save_preset":
            save_tc_user_preset(path, msg.get("name") or p["name"], p, msg.get("preset_id"))
        elif action == "tc_delete_preset":
            delete_tc_user_preset(path, str(msg.get("preset_id", "")))
        else:
            raise ValueError("Unknown threaded designer message.")
        send_fn({"type": "tc_presets_result", "ok": True, "user_presets": load_tc_user_presets(path)})

    def export_fit_kit(self, p, msg, host_config, send_fn):
        """One stub and stepped caps in one print-layout 3MF (or sent to the plater)."""
        from . import plugin_main as host  # late import: plugin_main imports this module

        action = msg["type"]
        try:
            stub, caps = fit_kit_designs(p, int(msg.get("steps", 5)), float(msg.get("step", 0.05)))
            items = [("Fit stub", orient_tc_for_print(self._part(stub, "container"), "container"))]
            kit = []
            for index, (radial, cap) in enumerate(caps, start=1):
                name = f"Fit cap {index} ({radial:.2f} mm)"
                items.append((name, orient_tc_for_print(self._part(cap, "lid"), "lid")))
                kit.append({"index": index, "grooves": index, "radial_clearance": radial})
            folder = self.controller.get_export_dir()
            path = folder / ("thread_fit_kit_" + str(time.time_ns()) + ".3mf")
            write_orca_3mf(path, items, params={"name": "Thread fit kit"}, host_config=host_config)
            paths = [str(path)]
            integrity = verify_tc_export(paths, [name for name, _ in items])
            if msg.get("send_to_plater"):
                ok, info, _ = host._dispatch_files_to_plater(paths)
                if not ok:
                    raise RuntimeError(info + "\nFiles remain in the plugin export folder.")
                text = "Import request sent to Plater."
            else:
                text = "Files exported."
            send_fn({"type": "tc_action_result", "action": action, "ok": True, "paths": paths,
                     "message": text, "integrity": integrity, "kit": kit})
        except Exception as exc:
            send_fn({"type": "tc_action_result", "action": action, "ok": False, "paths": [],
                     "message": str(exc)})

    def _spawn(self, fn, name):
        worker = threading.Thread(target=fn, name=name, daemon=True)
        self.controller._last_worker = worker
        worker.start()

    def export(self, p, msg, host_config, send_fn):
        from . import plugin_main as host  # late import: plugin_main imports this module

        action = msg["type"]
        target = msg.get("export_target", p["export_target"])
        try:
            errors, _ = validate_tc(p)
            if errors:
                raise ValueError("\n".join(errors))
            fmt = "3mf" if action == "tc_send_to_plater" else str(msg.get("format", "3mf")).lower()
            if fmt not in ("stl", "3mf"):
                raise ValueError("Choose STL or 3MF.")
            if target == "assembly" and fmt != "3mf":
                raise ValueError("The positioned assembly is exported as 3MF.")
            folder = self.controller.get_export_dir()
            stem = host._slugify_filename(p["name"], "container") + "_" + str(time.time_ns())
            items = self.meshes(p, target, assembled=(target == "assembly"))
            max_z = host_config.get("max_z", 250)
            if any(m.bounds_mm["size"][2] > max_z for _, m in items):
                raise ValueError("A part exceeds the printer height.")
            if fmt == "3mf":
                path = folder / (stem + ".3mf")
                if target == "assembly":
                    write_tc_assembly_3mf(path, items, p, host_config)
                else:
                    write_orca_3mf(path, items, params={"name": p["name"]}, host_config=host_config)
                paths = [str(path)]
            else:
                paths = []
                for name, mesh in items:
                    path = folder / (stem + "_" + host._slugify_filename(name, "part") + ".stl")
                    write_binary_stl(path, mesh, header_name="OrcaBoxStudio:" + name)
                    paths.append(str(path))
            integrity = verify_tc_export(paths, [name for name, _ in items])
            configured = False
            if action == "tc_send_to_plater":
                ok, info, _ = host._dispatch_files_to_plater(paths)
                if not ok:
                    raise RuntimeError(info + "\nFiles remain in the plugin export folder.")
                if p["auto_configure_slicer"]:
                    time.sleep(0.25)
                    config = self.controller._apply_process_presets({
                        "spiral_mode": "0",
                        "wall_loops": "4",
                        "top_shell_layers": "5",
                        "bottom_shell_layers": "5",
                        "sparse_infill_density": "20%",
                    })
                    configured = bool(config.get("applied"))
                text = "Import request sent to Plater."
            else:
                text = "Files exported."
            send_fn({"type": "tc_action_result", "action": action, "ok": True, "paths": paths,
                     "message": text, "integrity": integrity, "slicer_configured": configured})
        except Exception as exc:
            send_fn({"type": "tc_action_result", "action": action, "ok": False, "paths": [],
                     "message": str(exc)})
