# Editable CAD export (SolidCraft and Autodesk Fusion)

STL, 3MF and STEP files keep no design intent. The two editable exports rebuild
the box as a feature history driven by named user parameters, so you can change
the size, walls, corner radius, lid fit, dividers, standoffs and cutouts in the
CAD program and the model updates.

| Button | File | Open it in |
|---|---|---|
| SolidCraft (editable) | `<name>_solidcraft.json`, a SolidCraft command script | A new SolidCraft design: `solidcraft-cli run <file>`, or ask SolidCraft's assistant to run the command script. Edit values under Parameters. |
| Fusion (editable) | `<name>_fusion/` folder with `<name>_fusion.py` and a manifest | Fusion: Utilities > Add-Ins > Scripts and Add-Ins, `+` > Script from my computer, pick the folder, Run. Edit values under Modify > Change Parameters. |

Both files are written to the plugin export folder (the 📂 button).

## What is modelled

All styles share the same core features, each named in the timeline:

- `Base shell`, `Cavity`: outside size `box_width` × `box_depth` × `box_height`,
  `wall_t`, `floor_t`, `corner_r`.
- `Lid plate` + `Lid skirt` (`lid_t`, `lip_depth`, `skirt_t`, `fit_clearance`),
  or `Lid tray` + `Lid cavity` (`lid_tray_h`) for the Rugged box. Open and
  stackable bins have no lid.
- Dividers (`divider_x1`, `divider_y1`, ...), standoffs (`standoff1_x`, `_y`,
  `_h`, `_d`, `_hole_d`, `_hole_depth`), corner screw bosses (`screw_d`,
  `boss_d`, `boss_inset`), wall cutouts (`cutout1_u`, `_z`, `_w`, `_h`),
  open-bin handles (`handle_w`, `handle_h`, `handle_top`), the gasket channel
  (`gasket_w`, `gasket_d`) and the stacking foot (`stack_foot`,
  `stack_clearance`).

The base and lid of the screw-corner box and the base of an open bin match the
printed meshes to within 0.01 % of their volume (checked in SolidCraft).

## What is not modelled

Mechanisms that only exist as analytic meshes are left out and listed in the
export's notes: the lip-snap bead and groove, snap-latch levers, sliding-lid
rails, clamshell hinge knuckles, the Rugged SnapLock hinges, latches, ribs and
seal, and the moulded ramps of the stackable front opening. Hex cutouts keep
their outline proportions.

## Notes

- Derived corner radii are clamped at 0.2 mm (`max(...)`), so thinning a wall
  does not break the sketches.
- In Fusion, a position parameter is a distance from the centre: the side is
  fixed when the file is written. Moving a divider to the other side of the
  centre needs a new export.
- The Fusion script is written against the public Fusion API but has not been
  run inside Fusion by the test suite; the SolidCraft script is replayed by the
  author in SolidCraft.
