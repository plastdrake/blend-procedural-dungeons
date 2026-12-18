# t1 — Cave Crafter Compatibility Contract

## Scope Baseline

Record the existing externally observable compatibility surface before the
architecture refactor. This contract covers the `cave_geometry` Python API,
generated cave behavior, Blender UI/operator behavior, and data expected to
remain usable in saved `.blend` files. It does not authorize behavior or
support-policy changes.

### Public Python API

The existing import surface is:

```python
from cave_geometry import Station, generate_stations, build_cave_mesh
```

`Station` exposes the tuple fields `x`, `y`, and `scale`.

| Callable | Current signature and defaults (Python 3.9.13) | Observable result |
|---|---|---|
| `generate_stations` | `(segments: int, segment_length: float, seed: int, turn_angle_degrees: float, chamber_count: int, chamber_scale: float, samples_per_segment: int = 8) -> List[cave_geometry.Station]` | Ordered `Station` sequence; for a valid route, `segments * samples_per_segment + 1` stations, including route endpoints. |
| `build_cave_mesh` | `(stations: List[cave_geometry.Station], tunnel_width: float, tunnel_height: float, roughness: float, seed: int, arch_segments: int = 16) -> Tuple[List[Tuple[float, float, float]], List[Tuple[int, int, int, int]]]` | `(vertices, faces)` lists; each vertex is an `(x, y, z)` triple and each face is a four-index tuple. |

Preserve these import names, parameter names/order, annotations, defaults,
result shapes, and validation behavior. Existing callers may import the module
directly as `cave_geometry`; the add-on entry point also imports the same
functions through its package-relative path.

### Generation Behavior

- The same inputs and seed produce repeatable station and mesh results.
- A fixed baseline case (`segments=8`, `segment_length=4.0`, `seed=37`,
  `turn_angle_degrees=30.0`, `chamber_count=2`, `chamber_scale=2.0`,
  `tunnel_width=4.0`, `tunnel_height=3.0`, `roughness=0.4`) produces 65
  stations, 1,235 vertices, and 1,216 faces with the current defaults.
- Canonical SHA-256 fingerprints of that case, using 12-decimal rounded
  coordinates and compact JSON serialization (station `x/y/scale`, then mesh
  vertices and faces), are:
  - Stations: `072f6f2fcd4a7b2ce031635b10710c2fddb3a2b835d41bcbe29011f2d8c6a483`
  - Mesh: `f3fe44c1db78979d919d15686fe4dc9d3fb4a7ebf081c537e82d248c535da8a1`
- Generated passages have open ends and a flat floor at `z=0`; chamber
  widening does not change the first or last station scale.
- Preserve current error conditions and message text:
  - `segments < 1` or `samples_per_segment < 1`:
    `ValueError("The route must contain at least one segment and sample.")`
  - Non-positive `tunnel_width` or `tunnel_height`:
    `ValueError("Tunnel width and height must be positive.")`
  - `arch_segments < 4`:
    `ValueError("The cave arch needs at least four segments.")`

### Blender UI and Settings

| Surface | Current contract |
|---|---|
| Operator | `mesh.cavecrafter_generate`; label **Generate Cave System**; description **Create a winding cave passage with wider chambers**; options `REGISTER`, `UNDO`; success report **Cave system generated**; result `FINISHED`. |
| Panel | `CAVECRAFTER_PT_panel`; title/category **Cave Crafter**; 3D View sidebar (`VIEW_3D`, `UI`). |
| Scene property | `Scene.cavecrafter_settings` (`PointerProperty` to the settings group). |
| Draw order | Seed; Passage group (Segments, Segment Length, Turn Angle, Tunnel Width, Tunnel Height); Chambers and Rock group (Chambers, Chamber Scale, Rockiness); Generate Cave System operator. |

The saved setting names, labels, types, defaults, ranges, and distance subtypes
are part of the compatibility surface:

| Stored name | UI label | Type | Default | Minimum | Maximum | Other |
|---|---|---:|---:|---:|---:|---|
| `seed` | Seed | integer | 1 | 0 | — | Repeatable random seed |
| `segments` | Segments | integer | 12 | 3 | 64 | |
| `segment_length` | Segment Length | float | 5.0 | 1.0 | 20.0 | Distance |
| `turn_angle` | Turn Angle | float | 35.0 | 0.0 | 90.0 | |
| `tunnel_width` | Tunnel Width | float | 4.0 | 1.5 | 12.0 | Distance |
| `tunnel_height` | Tunnel Height | float | 3.0 | 1.5 | 10.0 | Distance |
| `chamber_count` | Chambers | integer | 3 | 0 | 20 | |
| `chamber_scale` | Chamber Scale | float | 2.2 | 1.2 | 4.0 | |
| `roughness` | Rockiness | float | 0.45 | 0.0 | 1.0 | |

Preserve the visible descriptions as well as the table values; scripted or saved
scenes can depend on the serialized setting identifiers independently of UI
labels.

### Generated Blender Data and Saved-File Compatibility

Generation currently creates and links a **Cave System** collection, a
**Cave System** object, a **Cave System Mesh** mesh, and a **Cave Rock**
material. The mesh polygons are smooth-shaded. The material uses diffuse color
`(0.18, 0.16, 0.13, 1.0)`, roughness `0.92`, and matching Principled BSDF base
color/roughness when nodes are enabled.

The generated object carries custom properties `cavecrafter_generated=True`
and `seed=<selected seed>`. It becomes the active selected object, and the
previously selected objects are deselected. Preserve these names, links,
properties, shading/material values, and selection behavior. Existing generated
data is not replaced as part of the current operation.

Treat the scene setting property and all nine setting names above as saved
`.blend` data contracts. A compatibility test must save a scene with
non-default settings and a generated cave, reopen it, and verify those settings
and generated data remain available with their values intact. The saved-file
round trip was not executed in this environment because Blender is unavailable.

## Focused Regression Coverage

These are the proof obligations for focused tests; they are not permission to
change production source from the PM role.

| ID | Test case | Required assertions |
|---|---|---|
| COMP-API-01 | Public import/signature | Import all three public symbols through `cave_geometry`; verify `Station` fields and callable parameter names, order, annotations, and default values. |
| COMP-GEN-01 | Fixed seeded baseline | Generate the fixed case above; assert station/vertex/face counts and canonical fingerprints. A refactor must not silently change the seeded result. |
| COMP-GEN-02 | Repeatability and topology | Run the same case twice; compare stations, vertices, and faces. Verify open ends, floor `z=0`, and chamber-scale endpoints. |
| COMP-GEN-03 | Validation errors | Exercise the three invalid-input conditions above and assert both exception type and message. |
| COMP-UI-01 | Blender registration/UI contract | In Blender, register and unregister the add-on; verify operator/panel identifiers, scene property, property identifiers/defaults/ranges, visible labels/order, operator flags/report/result. |
| COMP-BLEND-01 | Generation side effects | Generate with known settings; verify collection/object/mesh/material names and links, smooth polygons, material values, custom properties, deselection of prior objects, and active/selected result. |
| COMP-FILE-01 | Saved `.blend` round trip | Save non-default values and generated output, reopen the file, and verify all nine setting values, scene property access, generated object/collection/mesh/material, custom properties, and stored seed. |

The existing unit tests already cover repeated seeded output, open ends/flat
floor, and chamber widening. Focused additions should complement them with the
API/error contract and the Blender integration/saved-file obligations rather
than duplicate those checks.

## Acceptance Criteria

- The public API and pure generation regression cases pass with the captured
  contract unchanged.
- Blender registration, UI/property, and generated-data regression cases pass
  when Blender is available.
- The save/reopen regression case confirms all nine settings and generated
  data remain available; if Blender is unavailable, report this as unverified
  rather than claiming saved-file compatibility was runtime-proven.
- Existing unit tests remain green alongside the focused additions.

## Concise Compatibility Notes

- Keep the three `cave_geometry` exports callable with unchanged signatures,
  defaults, result shapes, deterministic outputs, and errors.
- Keep Blender operator/panel IDs, scene and setting identifiers, property
  values, generated datablock names/properties, and selection semantics stable.
- Preserve existing `.blend` settings and generated data; verify this with a
  save/reopen test before claiming runtime compatibility.
- `blender_manifest.toml` declares Blender 4.2.0 as its minimum, while
  `README.md` lists Blender 5.2 under Requirements and says the manifest
  supports 4.2+. This pre-existing support-message mismatch is unresolved;
  do not silently edit either claim as part of a behavior-preserving refactor.

## Test Results

- Command: `python -m unittest discover -s tests -v`
- Passed: 3
- Failed: 0
- Skipped: 0
- Blender runtime/saved-file validation: not run; `blender` was not found on
  `PATH` (`BLENDER_NOT_FOUND`).

## Upstream Artifacts Consumed

- none — no dependency artifacts provided

## Evidence Mapping

- none — no dependency artifacts provided

## Evidence Sources

- Current `cave_geometry.py`, `__init__.py`, `tests/test_cave_geometry.py`,
  `blender_manifest.toml`, `README.md`, and the scenario's `plan.md` were
  inspected to establish the baseline. The characterization fingerprints and
  signatures were captured with Python 3.9.13.
- `project-profile.yaml` identifies this as the small Python Blender add-on
  scope. Existing scenario files, including `board.md` and `project-profile.yaml`,
  were left untouched.
