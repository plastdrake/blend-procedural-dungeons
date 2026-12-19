# Cave Crafter

Cave Crafter is a Blender extension for generating walkable procedural cave
systems with winding passages, side branches, reconnecting loops, chambers,
sloped routes, and organically shaped rocky walls and ceilings.

## Requirements

- Blender 5.2 (the extension manifest supports Blender 4.2 and newer)

## Architecture

The add-on keeps cave data and mesh algorithms independent of Blender's API:

- `cave_domain.py` defines shared route and mesh value types.
- `cave_paths.py`, `cave_meshes.py`, and `cave_volumes.py` implement route,
  tunnel/system, and room/boulder geometry.
- `cave_guides.py`, `cave_operators.py`, `cave_properties.py`, and
  `cave_panels.py` adapt Blender guides, generation, settings, and UI.
- `cave_registration.py` is the add-on composition root. `__init__.py` remains
  the Blender entry point, while `cave_geometry.py` re-exports the former
  pure-geometry import surface for compatibility.

Blender-dependent modules call inward to the pure geometry modules; those core
modules do not import `bpy`. Run `python -m unittest discover -s tests` for the
headless regression suite. Blender integration checks are in `tests/` and run
with Blender 5.2 in background mode.

## Install in Blender

1. Download or build the extension ZIP.
2. In Blender, open **Edit → Preferences → Get Extensions**, open the menu in
   the top-right, and choose **Install from Disk**.
3. Select the ZIP, install Cave Crafter, and enable it if prompted.
4. In the 3D Viewport, open the **N-panel** and choose the **Cave Crafter** tab.
5. Choose **Procedural** or **Guide Based**, adjust the settings, and click
   **Generate Cave System**.

To build the ZIP from this directory, run:

```text
blender --command extension build
```

## Generator controls

- **Seed** makes the layout repeatable.
- **Segments** and **Segment Length** control the passage's route and length.
- **Tunnel Width** and **Tunnel Height** set the passage dimensions. Sections
  automatically narrow at tight bends when needed to prevent the tunnel walls
  from folding through themselves.
- **Side Passages** and **Branch Length** add connected branches.
- **Loops** add alternate routes that reconnect at two points along the main
  passage. Loop locations depend on the layout seed and available space.
- **Close Main Route** joins the main passage's ends into one continuous loop.
- **Chambers**, their minimum/maximum width and height, and **Chamber Length**
  control chamber sizes independently and blend them gradually into the route.
- **Vertical Relief** lets the route rise and descend around its starting
  elevation. **Maximum Slope** limits the route grade; higher settings create
  steep, difficult climbs.
- **Rockiness** controls multi-scale rock color and bump detail on walls,
  ceilings, passage joins, and room volumes. This surface detail is shader-based
  so it does not fold the merged cave geometry; view it in Material Preview or
  a render. Set it to zero for smooth shading or raise it for stronger detail.
- **Rock Noise Scale** sets the shared world-space size of rock features on
  tunnel and room walls. Increase it for broader features in large rooms;
  each room's own scale blends into the shared tunnel scale at its boundary.
- **Rockiness Sharpness** changes the texture's fine detail and contrast.
  Lower values create softer transitions; higher values make the rock texture
  crisper.
- **Corridor Distortion** controls the amount of outward-only irregularity on
  passage walls and ceilings, creating localized bulges that can affect one
  side more than the rest of the corridor. **Distortion Scale** controls the
  world-space size of the features: larger values create broader, taller
  bulges within the geometry safety limit, while smaller values create
  tighter, subtler ones. Higher distortion amounts create bulges in more
  places; their height remains bounded to prevent folds. The side-to-side
  features stay narrower so they do not inflate the whole tunnel like a
  balloon. Set distortion to zero for a consistent corridor profile.
- **Floor Unevenness** adds subtle, adjustable relief across the walking
  surface and room floors, separately from the wall and ceiling rock detail.
- **Turn Angle** controls how sharply the route can change direction.
- **Layout Mode** switches between seeded procedural generation and guide-based
  authoring. Guide mode uses editable curves and dimensioned room volumes in
  the **Cave Guides** collection.
- **Mesh Resolution** sets the voxel size used to union passages and room
  volumes and clean passage junctions. Smaller values preserve more surface
  detail and create higher polygon counts, but take longer; larger values
  create coarser, lower-poly meshes and finish faster.

## Guide-based authoring

1. Select **Guide Based**, then create a **Main Path** guide.
2. Select the curve and use Tab/Edit Mode to move, add, or remove Bezier points.
   The cave follows its world-space curve.
3. Place the 3D cursor at a junction on the main path, then add a **Side
   Passage**. Move its first curve point to the junction and shape the route.
   The guide endpoint snaps to the nearest point on the main path.
4. Add a **Loop** guide and place both endpoints near the main path to reconnect
   two passages.
5. Add **Chamber Volume** guides wherever you want rooms: at a path end, along
   a path, or to either side. Set the selected volume's absolute **Width**,
   **Length**, and **Height** in the Cave Crafter panel, and rotate it to change
   its orientation. When a room intersects a passage or another room, the
   shared interior is merged and internal walls are removed.
   If a spline ends inside a room, that end is sealed by the room volume rather
   than extended through to the room's far side. To continue through a room,
   make the spline cross and exit the volume, or add another spline there.
   Each room volume also has its own **Rock Noise Scale** and **Shape
   Distortion** controls. The noise scale controls physical rock feature size
   independently of room dimensions; shape distortion increases visible
   surface irregularity without changing the room outline or specified
   dimensions.
6. Transverse crossings and near-contacts where tunnel envelopes overlap are
   connected automatically; chamber volumes can also join nearby passages,
   including parallel ones. Near-parallel overlaps outside junctions or
   volumes are rejected.
7. Set passage dimensions, rock controls, and the mesh resolution, then
   generate the cave. Open guide endpoints are preserved as cave entrances.

Side passages and loops meet the main tunnel at wall portals. The generator
places branch entrances on the tunnel wall and bridges the portal boundaries
into the cave surface. A voxel union then cleans up those joins, removes
zero-area faces, locally smooths connection zones, and reopens external
entrances. Sharp-edge markings are suppressed around joins. Portal detection
follows mesh topology, including small openings created by narrow tunnels.
Nearby routes are rejected when they would intersect. Rock relief fades around
passage openings, and portal bridges are kept smooth to avoid jagged
protrusions into the connected passages. The generation report shows how many
requested connections were placed.

## License

This project is licensed under GPL-3.0-or-later. See the SPDX license
identifier in `blender_manifest.toml`.
