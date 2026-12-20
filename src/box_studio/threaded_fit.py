"""Thread-fit calibration kit and saved fits for the Threaded Container Designer.

The kit is one short threaded stub and a row of short caps that differ only in
radial clearance.  The male thread does not depend on the radial clearance, so
one stub tests every cap.  Each cap carries its index as a number of
horizontal grooves, so the caps can be told apart after printing.

Saved fits remember the clearances that worked for one printer, material,
thread profile and print orientation, in ``presets/thread_fits.json``.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import Any

from .thread_engine import PROFILES
from .threaded_geometry import tc_layout, validate_tc
from .threaded_schema import normalize_tc_params

FIT_ORIENTATIONS = ("upright", "on_side")
KIT_MIN_STEPS, KIT_MAX_STEPS = 3, 8
KIT_MARK_DEPTH = 0.5


def kit_clearances(center: float, steps: int, step: float) -> list[float]:
    steps = min(KIT_MAX_STEPS, max(KIT_MIN_STEPS, int(steps)))
    step = min(0.2, max(0.02, float(step)))
    values = [center + step * (i - (steps - 1) / 2) for i in range(steps)]
    shift = max(0.0, 0.05 - values[0])  # keep every cap free-running
    return [round(v + shift, 3) for v in values]


def fit_kit_designs(raw: dict[str, Any] | None, steps: int = 5,
                    step: float = 0.05) -> tuple[dict[str, Any], list[tuple[float, dict[str, Any]]]]:
    """(stub params, [(radial clearance, cap params), ...]) for the current thread.

    Raises ValueError (English) when no valid kit fits this thread.
    """
    p = normalize_tc_params(raw)
    lay = tc_layout(p)
    s = lay.spec
    t = copy.deepcopy(p["thread"])
    clearances = kit_clearances(t["radial_clearance"], steps, step)
    t["engagement"] = round(min(t["engagement"], 4 * s.pitch + t["lead_in"] + 1.0), 3)
    lid_wall = max(p["lid_wall"], 1.0 + KIT_MARK_DEPTH + 0.1)
    widest = s.female_bore_radius - t["radial_clearance"] + max(clearances) + lid_wall
    base = normalize_tc_params({
        "name": "Thread fit kit",
        "body_shape": "round",
        "outer_diameter": round(2 * widest, 3),
        "thread_diameter": s.major_diameter,  # fixed: the stub is identical for every cap
        "wall_thickness": p["wall_thickness"],
        "bottom_thickness": 1.2,
        "neck_wall": p["neck_wall"],
        "shoulder_gap": p["shoulder_gap"],
        "lid_wall": lid_wall,
        "lid_top_thickness": 1.2,
        "lid_height": round(t["engagement"] + 1.2, 3),
        "lid_top": "flat",
        "lid_grip": "smooth",
        "quality": p["quality"],
        "thread": t,
    })
    height = base["lid_height"] + base["shoulder_gap"] + 6.0
    for _ in range(40):
        base["height"] = round(height, 3)
        errors, _ = validate_tc(base)
        if "The container is too short for this cap and thread." not in errors:
            break
        height += 1.0
    errors, _ = validate_tc(base)
    if errors:
        raise ValueError("\n".join(errors))
    caps = []
    for index, radial in enumerate(clearances, start=1):
        cap = copy.deepcopy(base)
        cap["thread"]["radial_clearance"] = radial
        cap["lid_grip"] = "horizontal_grooves"
        cap["grip_count"] = index
        cap["grip_depth"] = KIT_MARK_DEPTH
        cap = normalize_tc_params(cap)
        errors, _ = validate_tc(cap)
        if errors:
            raise ValueError("\n".join(errors))
        caps.append((radial, cap))
    return base, caps


# ---------------------------------------------------------------------------
# Saved fits
# ---------------------------------------------------------------------------
def fits_path(presets_dir: Path) -> Path:
    return Path(presets_dir) / "thread_fits.json"


def _clean_fit(x: dict[str, Any]) -> dict[str, Any]:
    def num(key, default, lo, hi):
        try:
            v = float(x.get(key, default))
        except (TypeError, ValueError):
            v = default
        return round(min(hi, max(lo, v)), 3)

    return {
        "id": str(x["id"])[:80],
        "printer": str(x.get("printer", ""))[:120].strip(),
        "material": str(x.get("material", ""))[:120].strip(),
        "profile": x.get("profile") if x.get("profile") in PROFILES else "fdm_round",
        "orientation": x.get("orientation") if x.get("orientation") in FIT_ORIENTATIONS else "upright",
        "radial_clearance": num("radial_clearance", 0.25, 0.0, 1.5),
        "axial_clearance": num("axial_clearance", 0.2, 0.0, 1.5),
        "note": str(x.get("note", ""))[:200],
        "saved": str(x.get("saved", ""))[:40],
    }


def load_fits(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("Invalid saved fits file.")
    if not isinstance(data, list):
        raise ValueError("Invalid saved fits file.")
    return [_clean_fit(x) for x in data if isinstance(x, dict) and "id" in x]


def _persist(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=".fit_",
                                         suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(items, handle, ensure_ascii=False, indent=1)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink(missing_ok=True)


def fit_key(printer: str, material: str, profile: str, orientation: str) -> str:
    raw = "|".join((printer.strip().lower(), material.strip().lower(), profile, orientation))
    return re.sub(r"[^a-z0-9|._-]+", "-", raw)[:80]


def save_fit(path: Path, *, printer: str, material: str, orientation: str,
             thread: dict[str, Any], note: str = "") -> dict[str, Any]:
    """Store (or replace) the fit for this printer, material, profile and orientation."""
    if not str(printer).strip() or not str(material).strip():
        raise ValueError("Enter the printer and the material for this fit.")
    orientation = orientation if orientation in FIT_ORIENTATIONS else "upright"
    profile = thread.get("profile") if thread.get("profile") in PROFILES else "fdm_round"
    item = _clean_fit({
        "id": fit_key(printer, material, profile, orientation),
        "printer": printer, "material": material, "profile": profile, "orientation": orientation,
        "radial_clearance": thread.get("radial_clearance"), "axial_clearance": thread.get("axial_clearance"),
        "note": note, "saved": time.strftime("%Y-%m-%d"),
    })
    items = [x for x in load_fits(path) if x["id"] != item["id"]]
    _persist(path, items + [item])
    return item


def delete_fit(path: Path, fit_id: str) -> None:
    _persist(path, [x for x in load_fits(path) if x["id"] != fit_id])


def matching_fit(fits: list[dict[str, Any]], printer: str, material: str, profile: str,
                 orientation: str = "upright") -> dict[str, Any] | None:
    key = fit_key(printer, material, profile, orientation)
    return next((x for x in fits if x["id"] == key), None)
