"""Every functional part and its translations, in picker order.

To add parts: import the module's definitions and texts here, and list the module
in MODULE_ORDER (scripts/build_and_install.py) before parts_library.py.
"""

from __future__ import annotations

from typing import Any

from .customfit_ui import FIT_EDITOR_SCRIPT
from .parts_coasters import COASTER_PARTS
from .parts_core import FP_LANGUAGES, fp_public_definition
from .parts_customfit import CUSTOM_FIT_PARTS
from .parts_desk import DESK_PARTS
from .parts_desk_i18n import DESK_TEXTS
from .parts_electronics import ELECTRONICS_PARTS, OPENINGS_CONTROL_SCRIPT
from .parts_electronics_i18n import ELECTRONICS_TEXTS
from .parts_frames import FRAME_PARTS
from .parts_frames_i18n import FRAME_TEXTS
from .parts_gears import GEAR_PARTS
from .parts_gears_i18n import GEAR_TEXTS
from .parts_hardware import HARDWARE_PARTS
from .parts_hardware_i18n import HARDWARE_TEXTS
from .parts_jigs import JIG_PARTS
from .parts_jigs_i18n import JIG_TEXTS
from .parts_kitchen import KITCHEN_PARTS
from .parts_kitchen_i18n import KITCHEN_TEXTS
from .parts_macbook import MACBOOK_PARTS
from .parts_macbook_i18n import MACBOOK_TEXTS
from .parts_macmini import MACMINI_PARTS
from .parts_macmini_i18n import MACMINI_TEXTS
from .parts_replacement import REPLACEMENT_PARTS
from .parts_replacement_i18n import REPLACEMENT_TEXTS
from .parts_pipes import PIPE_PARTS
from .parts_pipes_i18n import PIPE_TEXTS
from .parts_spacers import SPACER_PARTS
from .parts_spacers_i18n import SPACER_TEXTS
from .parts_shapes import SHAPE_PARTS
from .parts_shapes_i18n import SHAPE_TEXTS
from .parts_signs import SIGN_PARTS
from .parts_signs_i18n import SIGN_TEXTS
from .parts_tools import TOOL_PARTS
from .parts_tools_i18n import TOOL_TEXTS
from .parts_stands import STAND_PARTS
from .parts_stands_i18n import STAND_TEXTS
from .shapes_ui import SHAPE_CONTROL_SCRIPT

FP_PARTS: list[dict[str, Any]] = [
    *HARDWARE_PARTS,
    *TOOL_PARTS,
    *JIG_PARTS,
    *CUSTOM_FIT_PARTS,
    *DESK_PARTS,
    *STAND_PARTS,
    *MACBOOK_PARTS,
    *FRAME_PARTS,
    *ELECTRONICS_PARTS,
    *MACMINI_PARTS,
    *PIPE_PARTS,
    *SPACER_PARTS,
    *REPLACEMENT_PARTS,
    *SHAPE_PARTS,
    *SIGN_PARTS,
    *GEAR_PARTS,
    *KITCHEN_PARTS,
    *COASTER_PARTS,
]
FP_TEXTS: dict[str, dict[str, str]] = {}
for _fp_texts in (MACMINI_TEXTS, MACBOOK_TEXTS, ELECTRONICS_TEXTS, SIGN_TEXTS, PIPE_TEXTS, KITCHEN_TEXTS, REPLACEMENT_TEXTS, JIG_TEXTS,
                  GEAR_TEXTS, FRAME_TEXTS, STAND_TEXTS, SHAPE_TEXTS, SPACER_TEXTS, HARDWARE_TEXTS, DESK_TEXTS, TOOL_TEXTS):
    FP_TEXTS.update(_fp_texts)

# Scripts registering controls for "custom" fields:
#   FP_CONTROLS.my_control = (host, value, onChange, api) => { ... };
FP_CONTROL_SCRIPTS: list[str] = [SHAPE_CONTROL_SCRIPT, FIT_EDITOR_SCRIPT, OPENINGS_CONTROL_SCRIPT]

FP_BY_ID = {d["id"]: d for d in FP_PARTS}


def fp_catalog(lang: str | None = None) -> dict[str, dict[str, str]]:
    """{language: {English: translation}} for the page."""
    return {code: {text: row[code] for text, row in FP_TEXTS.items() if row.get(code)}
            for code in FP_LANGUAGES if lang in (None, code)}


def fp_gallery() -> list[dict[str, Any]]:
    """Cards of the box studio's model gallery."""
    out = []
    for d in FP_PARTS:
        row = {k: d.get(k) for k in ("id", "family", "name", "icon")}
        row["i18n"] = {t: FP_TEXTS[t] for t in (d["name"], d["family"]) if t in FP_TEXTS}
        out.append(row)
    return out


def fp_public_parts() -> list[dict[str, Any]]:
    return [fp_public_definition(d) for d in FP_PARTS]
