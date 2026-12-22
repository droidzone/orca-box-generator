# GeekSlicer, originally a fork of Orca Box Studio

**GeekSlicer** was originally a fork of the **Orca Box Studio** plugin. The plugin shows this credit, with a link to the original project, under the export buttons and in its OrcaSlicer description.

The plugin ID (`orca-box-studio`), the `orca_box_generator` file and folder names and the `box_studio` Python package keep their original names. OrcaSlicer finds the installed plugin, its saved presets, imported fonts and settings by that folder name.

## Attribution

- Original project: [victorFernande/orca-box-generator](https://github.com/victorFernande/orca-box-generator)
- Original author field: **Orca Box Studio**
- License: [MIT](../LICENSE), including the original copyright notice
- Fork: [droidzone/orca-box-generator](https://github.com/droidzone/orca-box-generator)
- Fork maintainer: Joel G Mathew

The original plugin, geometry, language packs, packaging and OrcaSlicer integration remain the work of the upstream project. This fork keeps that attribution in `pyproject.toml`, the plugin metadata and the MIT license.

## Fork features

These changes are specific to this fork. They sit on top of upstream **1.4.5**.

### Rugged box dividers, editor and pencil tool

The Rugged · SnapLock base can take X/Y compartment dividers. They use the wall thickness, run from the floor to 1 mm below the V rim, follow the inner chamfer and meet the straight walls clear of the rounded corners.

The divider card adds:

- **+/−** steppers for equal compartments along X and Y
- chips for the current divider positions
- a **Draw** pencil on the divider card and the 3D preview: drag across the floor to place a divider, tap a divider to remove it, Esc to stop drawing

A stroke along X adds a Y divider; a stroke along Y adds an X divider.

See [RUGGED_SNAPLOCK.md](RUGGED_SNAPLOCK.md) and the English and Portuguese manuals.

### Editable CAD export for SolidCraft and Autodesk Fusion

**SolidCraft (editable)** writes a command script. **Fusion (editable)** writes a script folder. Both rebuild the box from named user parameters so size, walls, corner radius, lid fit, dividers, standoffs and cutouts can be changed in the CAD program.

Mesh-only mechanisms are left out of those scripts and listed in the export notes. Details: [EDITABLE_CAD.md](EDITABLE_CAD.md).

### Translated notifications and errors

Notifications, validation messages and export errors use English source text. Each of the ten language packs translates those lines, including placeholders such as part numbers and limits.

### Local build helper

`./build.sh` with no arguments lists the available flags. `--build` increments the plugin patch version, then builds the standalone bundles and the reviewable wheel. `--install` also copies the plugin into the local OrcaSlicer folder. `--test` runs the unit tests after the build.

## What this fork does not change

The eight enclosure styles, offline ten-language UI, STL/3MF export, fit kit, prepared preset meshes and OrcaCloud wheel format remain the upstream design. Historical validation notes and CI links in this repository still refer to the original project unless a later fork note says otherwise.
