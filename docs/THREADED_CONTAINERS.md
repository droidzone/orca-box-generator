# Threaded Container Designer

Open **Threaded containers** in the Box Studio header. The designer builds a
container and a matching screw cap as two separate printable parts with closed (manifold) meshes.
It has its own parameters, presets (`threaded_designs.json`) and messages, so box
styles, box presets and the prebuilt preset meshes are unchanged.

## Thread engine (`thread_engine.py`)

* Profiles: rounded FDM (90°, rounded crest and root), metric ISO (60°, ISO 68-1
  basic profile), trapezoidal (30°, ISO 2904), buttress (3° load flank facing up,
  45° back flank), square (0.5° flanks) and custom (two flank angles, depth,
  crest share, corner rounding).
* Parameters: diameter, pitch, depth, flank angles, starts (1–8), right/left
  hand, engagement length, radial clearance, axial clearance, lead-in chamfer,
  runout.
* Helical phase: `u = (z − z0)/P − hand · starts · θ / 2π`. Lead = starts × pitch.
  A radius field `r(θ, z)` built from it is a true helicoid; the mesh samples the
  profile breakpoints along every helix, so flank corners are exact and the
  only tessellation error is the angular chord (≈0.001 mm on a 60 mm jar).
* The cap thread is **not** a scaled copy. It is the male profile dilated by
  the axial clearance (flank gap on both flanks) and offset by the radial
  clearance. With the default “balanced” crest the male crest equals the female
  ridge that remains after both axial clearances.
* Runout fades the thread over the configured angle at its closed end; the
  container's open end has a lead-in chamfer, the cap mouth a 45° lead-in.

## Geometry (`threaded_geometry.py`)

Container and cap are solids of revolution assembled from one closed meridian
loop each (bottom, wall, shoulder, threaded neck, rim, neck bore, 45° inner
shoulder, cavity, floor / ceiling, threaded bore, mouth, skirt, top). Joins share
one angular grid, so every part is closed and consistently oriented by
construction (no boolean merge). The canonical cap pose is the seated pose (cap
ceiling on the container rim), which is also the assembly export pose.

Print pose: the cap turns top-down with a proper half-turn about X. A mirror
would reverse the thread hand, so it is never used.

## Body shapes, cap tops and grips (`threaded_shapes.py`)

* Bodies: round, square and rectangular with rounded corners, and regular
  polygons (5–12 sides, a flat facing the front) with rounded corners. Sizes are
  outer or inner (inner = outer minus twice the wall). The cavity is the outer
  outline offset inward by the wall, so the wall is the same thickness all
  round, corners included. The threaded neck stays round; a ruled cone joins
  the cavity to the neck bore, and the outer shoulder is flat.
* Cap tops: flat, domed (a spherical cap of the chosen height on a short flat
  landing) and recessed (a pocket with a margin and a chamfered edge).
* Grips: smooth, straight knurl, diamond knurl (two opposite-hand knurls, the
  lower surface kept), vertical ribs, horizontal grooves and a custom pattern
  (count, depth, raised or cut, rounded/triangular/square profile, helix angle,
  width share). Patterns fade out over 0.8 mm at both ends so the cap edges stay
  clean. Cut patterns must leave at least 1 mm of cap wall; removing more than
  40% of the wall is a warning.

## Seals (`threaded_seal.py`)

* Seal types: none, a bought O-ring (shown in the preview, never exported) or a
  printed flat gasket (exported as its own part, to print in a flexible
  material).
* Positions: **rim**, a face seal in a groove cut up into the cap ceiling and
  pressed by the container rim; **shoulder**, a groove cut down into the
  container shoulder and pressed by the cap skirt across the gap under the cap.
* Parameters: O-ring cord or gasket thickness, target compression (default
  25%), groove width and depth (0 = automatic). Automatic depth gives the target
  compression; automatic O-ring width is 1.35 × cord. A printed gasket is made
  narrower than its groove (0.3 mm fit gap, and at most 90% fill when squeezed,
  because a flexible gasket keeps its volume and spreads).
* Checks: compression (error at ≤5% or ≥50%, warning outside 10–40%), groove
  fill when closed (error over 100%, warning over 90%), O-ring wider than its
  groove, groove wider than the rim or cap wall, at least 0.8 mm of cap top above
  a rim groove (recess included), and for a shoulder groove at least 0.8 mm to
  the thread, the outer wall and the cavity (checked against the cavity at its
  widest angle).
* The summary gives the groove diameters, width × depth, compression, fill, the
  O-ring to fit (inner diameter × cord) or the gasket's ID/OD × thickness.
* A sealed design is reported as **closed with a seal, not verified
  watertight**. The numbers follow common static-seal practice; they are not a
  leak test.

## Thread fit (`threaded_fit.py`)

* **Fit test kit**: one short stub with the design's thread and 3–8 short caps
  whose radial clearance steps around the current value (default 5 caps,
  0.05 mm steps). The male thread does not depend on the radial clearance, so
  one stub tests every cap. Cap *n* carries *n* horizontal grooves, so the
  caps can be told apart after printing. The kit is one print-layout 3MF
  (`Fit stub`, `Fit cap 1 (0.15 mm)`, ...), exported or sent to OrcaSlicer.
  The axial clearance stays as designed.
* **Saved fits**: the current radial and axial clearances saved per printer,
  material, thread profile and print orientation (upright or on its side) in
  `presets/thread_fits.json`. Saving again for the same four keys replaces the
  entry. The printer and material fields start from OrcaSlicer's current
  presets. *Apply* sets the profile and both clearances.

## Internal organization (`threaded_org.py`)

Separate printed parts that go into the jar, following the Internal
Organization module's rules: each is its own named part (`Tray_01`,
`Divider_Insert`, `Desiccant_Cup`, `Desiccant_Lid`, `Pour_Insert`), a closed
shell, never merged with the container. The box module's rectangular trays
don't apply to a round cavity, so these are round, and everything that goes in
must pass through the neck: the neck opening minus the clearance (default
0.5 mm) sets the largest size.

* **Stacking trays** (0–8): round cups with a centre lifting post; each rests on
  the rim of the one below.
* **Divider insert**: a star of 2–8 walls (2 = one wall across). It stands in the
  top tray when there are trays, otherwise on the jar floor.
* **Desiccant cup**: a cup with vertical air slots and a press-fit lid
  (plug 0.1 mm under the cup bore).
* **Pour insert**: a disk clamped between the rim and the cap, with a locating
  ring in the neck, and a pour opening, shaker holes, or both. The cap then seats
  one insert thickness higher (screwed, not just lifted); the check keeps at
  least two pitches of engagement and refuses a rim seal together with it.
* **Measuring scale**: raised ticks (0.5 mm, 0.8 mm tall) at the front of the
  container wall at equal volume steps, long ticks every *n* steps. Heights come
  from the cavity volume profile (body, ruled cone and neck), so the ticks are
  right for square and polygon bodies too. There are no printed numbers yet.
* Checks: the opening is large enough, the stack fits the inside height, walls
  and floors at least 0.8 mm, room for the divider hub, desiccant cup size.
* Export: the print layout and the assembly include the parts; the export
  target **Internal parts only** exports just them. Lids and pour inserts print
  flat side down.

## Cap text

The cap top can carry a line of text, made by the Typography Studio engine
(same fonts, including downloaded ones). Settings: text, font, bold, size,
depth, rotation and style (**engraved** or **raised**).

* Engraved is the default: the cap prints top-down, so engraved text keeps the
  top flat on the bed. Raised text gives a warning for that reason.
* The text must fit the flat part of the top: inside the edge chamfer on a flat
  cap, inside the recess on a recessed cap, and on the small flat centre of a
  domed cap. Text that does not fit is reported and the plain cap is exported.

## Validation

Thread depth, pitch-to-diameter, lead steepness, starts, clearances,
engagement (configured and effective), container/neck/cap walls, bottom and cap
top, neck wider than body, opening size, container too short (lid collision with
the shoulder), and an analytic interference scan along the whole screw path.
Every mesh is checked for closed/oriented/single-shell topology before preview,
and every exported file is read back and checked again.

Closure is reported as **mechanically closed**. Watertightness is never claimed;
it needs a physical test.

## Preview

Assembled and exploded views, cross-section (cut faces shaded), zoom to the
thread section, a turns slider and an open/close animation that rotates and lifts
the cap by exactly one lead per turn, and an axial-section plot of both profiles
with zoom.

## Export

* Separate binary STL per part (print pose).
* Multi-object 3MF print layout (named parts, arranged on the bed).
* Positioned assembly 3MF: one object with two named `normal_part` volumes at the
  mated pose, so mating faces are never merged.
* Send to OrcaSlicer uses the print layout 3MF.

## Roadmap

Phase 2 (done): square, rectangular and polygon bodies with a round threaded
neck, domed and recessed tops, knurled/ribbed/grooved grips. Phase 3 (done): O-ring and
gasket grooves, thread-fit calibration kit and saved clearances per
printer/material/profile/orientation. Phase 4: internal organization (done), cap text (done), OrcaSlicer import check.
