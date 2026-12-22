# Functional parts

The "Functional parts" screen (header button, or the Parts chip in the model gallery) holds
standalone parts. One screen serves all of them: the form, checks, 3D preview, STL/3MF export,
"Send to OrcaSlicer" and saved designs are generated from part definitions.

| File | Role |
| --- | --- |
| `parts_core.py` | the definition contract: `fp_item`, `fp_msg`, `fp_pose`, `fp_texts`, normalizing |
| `parts_solid.py` | `FpSolid`, the exact solid modeller (closed meshes of a few thousand triangles) |
| `parts_library.py` | list of all parts, translations and custom control scripts |
| `parts_ui.py`, `parts_controller.py` | the screen and its `fp_*` messages; no change needed per part |
| `parts_hardware.py`, `parts_hardware_i18n.py` | brackets, hooks, under-desk mounts, hinges, latches and knobs; a good example of a part module |
| `parts_jigs.py`, `parts_jigs_i18n.py` | workshop jigs: drill guide, corner clamp, clamping square, center finders, sanding block |
| `parts_frames.py`, `parts_frames_i18n.py` | photo frame; `_toothed` makes a splined pin or hole |
| `parts_replacement.py`, `parts_replacement_i18n.py` | furniture feet, leg caps, tube and hole plugs, battery covers; `_section` gives matching offset outlines |
| `parts_kitchen.py`, `parts_coasters.py`, `parts_kitchen_i18n.py` | bag clip, spice racks, soap dish, toothbrush and razor holders, coasters; `_tilted` makes sloped floors |
| `parts_electronics.py`, `parts_electronics_i18n.py` | electronics project boxes. A new board is one row in `PB_BOARDS` (size, holes, connectors); `box_openings` is a custom control that edits a list |
| `parts_macbook.py`, `parts_macbook_i18n.py` | MacBook dock, riser, adjustable stand and wedges. A new model is one row in `MACBOOKS`; `_Panel` makes left and right side parts with dovetail slots |
| `parts_macmini.py`, `parts_macmini_i18n.py` | Mac mini desk case, tower, desk/wall mount and rack shelf. A new model is one row in `MACMINI_MODELS`; `_mm_tiles` keeps walls with hundreds of openings fast |
| `parts_pipes.py`, `parts_pipes_i18n.py` | clips, straps, clamps, joints, connectors and end holders for pipes and rods |
| `parts_signs.py`, `parts_signs_i18n.py` | signboards and nameboards: board shapes, borders, backgrounds, text and artwork on the face, and wall, desk or garden mounting |

## Adding a part

1. Write `parts_<family>.py` with a list of definitions (see the docstring of `parts_core.py`) and
   `parts_<family>_i18n.py` with their translations.
2. Import both in `parts_library.py`, and list them in `MODULE_ORDER` before `parts_library.py`.
3. Run `python -m pytest tests/test_functional_parts.py`. It builds every part with its defaults,
   presets and random sizes, and checks that every text and message is translated.

Module-level names share one namespace in the single-file build: give public names a unique prefix.
Do not import a name with a leading underscore from another module; the build may rename it. The field
and screw helpers of `parts_hardware.py` are exported as `hw_num`, `hw_choice`, `hw_screw_hole` and so on.

Field types: `number`, `integer`, `toggle`, `select` (`options`: `[value, label]` pairs), `text` and
`custom`. `show_if` is `{key: value}` or `{key: [values]}`. A field's `fills` (`{option:
{other_key: value}}`) sets other fields when it changes. `wide: True`
puts a `text` or `select` on its own full-width line. A `custom` field names a `control`; add
JavaScript to `FP_CONTROL_SCRIPTS` that sets `FP_CONTROLS.<control> = (host, value, onChange, api)
=> {...}`. Its value is any JSON (`max_bytes`, 400 KB by default). `api.T(text)` translates.
`actions` add buttons whose Python function receives the part's params and the current box design
and returns values to set.

`tests/test_hardware_parts.py` moves hinges and bolts through their range and checks that nothing
collides. Its `collide` works on any two placed items, so reuse it for parts that fit together.
