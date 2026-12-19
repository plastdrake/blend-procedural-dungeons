# Cave Crafter

Cave Crafter is a Blender extension for creating walkable procedural cave
systems with winding passages, branches, loops, chambers, sloped routes, and
rocky interior surfaces.

## Requirements

- Blender 4.2 or newer. Development and Blender integration checks use Blender
  5.2.

## Installation

1. Download or build the extension ZIP.
2. In Blender, open **Edit → Preferences → Get Extensions**, open the menu in
   the upper-right, and select **Install from Disk**.
3. Choose the ZIP and enable Cave Crafter if Blender prompts you.
4. Open the **Cave Crafter** tab in the 3D Viewport's **N-panel**.
5. Select **Procedural** or **Guide Based**, adjust the settings, and choose
   **Generate Cave System**.

To build the ZIP from the repository root:

```text
blender --command extension build
```

## Generator controls

### Layout

- **Layout Mode** switches between a seeded procedural layout and guide-based
  authoring.
- **Seed** makes procedural layouts repeatable.
- **Segments** and **Segment Length** control the route's length and detail.
- **Turn Angle** limits the direction change between route segments.
- **Tunnel Width** and **Tunnel Height** set passage dimensions. Tight bends
  narrow automatically where needed to reduce wall folds.
- **Side Passages**, **Branch Length**, and **Loops** add connected routes.
- **Close Main Route** joins the main passage's endpoints.
- **Chambers**, their minimum and maximum dimensions, and **Chamber Length**
  control procedural rooms and their transitions into passages.
- **Vertical Relief** controls elevation changes. **Maximum Slope** limits
  passage grade.

### Surface detail

- **Rockiness** adds geometric relief to passage and chamber walls and
  ceilings. Its broad, warped rock forms are layered with finer ridged detail.
  Relief fades near joins and entrances. Higher **Rockiness Sharpness**
  emphasizes fractures; **Rock Noise Scale** changes the size of rock forms.
- **Rock Surface Smoothing** softens surface detail while preserving broad
  chamber shape distortion. Set it to zero to retain all generated detail.
- **Corridor Distortion** adds outward bulges to passage walls and ceilings.
  Values through 5 retain the previous mapping; 100 allows up to 20 times the
  previous maximum and may cause self-intersections. **Distortion Scale**
  controls the bulges' world-space size. Distortion fades near joins and open
  ends.
- **Floor Unevenness** controls walkable floor variation separately from wall
  and ceiling relief.
- **Mesh Resolution** sets the voxel-union size. Smaller values preserve more
  detail and take longer to generate; larger values produce coarser meshes
  more quickly.

If relief produces intersecting surfaces, Cave Crafter retries up to three
deterministic noise patterns and applies localized smoothing and remeshing
before reporting an unresolved intersection.

### Chamber guide controls

Each **Chamber Volume** guide has its own **Width**, **Length**, **Height**,
**Rock Noise Scale**, **Distortion Amount**, and **Shape Distortion Scale**.
The shape scale sets the world-space size of broad protrusions and recesses.
Distortion Amount ranges from 0 to 100; values through 5 retain the previous
mapping, while 100 allows up to 20 times the previous maximum. Displacement
scales with Shape Distortion Scale rather than chamber dimensions, so extreme
settings may self-intersect. Chamber floors retain only subtle relief.

## Guide-based authoring

1. Choose **Guide Based** and add a **Main Path** guide.
2. Select the curve and edit its Bezier points to shape the route.
3. Place the 3D cursor at a main-path junction before adding a **Side Passage**.
   Move its first curve point to the junction and shape the branch; the
   endpoint snaps to the nearest point on the main path.
4. Add a **Loop** guide and place both endpoints near the main path to connect
   two passages.
5. Add **Chamber Volume** guides where rooms are needed. Select a volume, set
   its dimensions in the Cave Crafter panel, and rotate it to change
   orientation. Passage endpoints inside a chamber are sealed by the chamber;
   to continue through it, extend the spline beyond the volume or add another
   spline.
6. Set passage dimensions, surface controls, and mesh resolution, then generate
   the cave. Open guide endpoints remain entrances.

Passages and chambers are voxel-unioned to remove internal walls and clean
joins. Entrance caps are removed after the union, and final surface normals
face inward toward the player-visible cave interior. Crossings and near
contacts are connected automatically; near-parallel overlaps outside valid
junctions are rejected.

## Development

The route and mesh algorithms are kept independent of Blender's API in
`cave_domain.py`, `cave_paths.py`, `cave_meshes.py`, and `cave_volumes.py`.
Blender integration and UI code is in `cave_guides.py`, `cave_operators.py`,
`cave_properties.py`, `cave_panels.py`, and `cave_registration.py`.

Run the Python regression suite with:

```text
python -m unittest discover -s tests
```

Blender integration checks are also available in `tests/` and run with Blender
in background mode.

## License

GPL-3.0-or-later. See the SPDX license identifier in `blender_manifest.toml`.
