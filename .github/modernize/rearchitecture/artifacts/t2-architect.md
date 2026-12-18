# t2 — Current Architecture and Pure-Core / `bpy` Boundary

## Finding

The add-on already has a meaningful two-module boundary: `cave_geometry.py`
contains the deterministic, standard-library-only generation code, while
`__init__.py` owns Blender integration. The safest behavior-preserving
architecture is to retain that boundary. If implementation extracts a distinct
internal core module, `cave_geometry` must remain the compatibility façade and
the current direct and package-relative import paths must keep working.

## Current Module Responsibilities

| Module | Current responsibility | Evidence |
|---|---|---|
| `cave_geometry.py` | Defines `Station`; generates route stations and mesh vertex/face lists. Imports only `math`, `random`, and `typing`; uses function-local seeded RNGs and returns plain Python values. | `cave_geometry.py:1-5,8-11,23-76,79-159` |
| `__init__.py` | Blender adapter and add-on entry point: property definitions, operator/panel classes, registration, scene property wiring, and generation side effects. | `__init__.py:3-6,9-74,77-130,133-179` |
| `tests/test_cave_geometry.py` | Headless tests for repeatability, open ends/flat floor, and chamber endpoint/widening behavior. No Blender adapter, UI, datablock, or file-round-trip coverage is present in this suite. | `tests/test_cave_geometry.py:1-39` |

The operator is the only observed path joining the modules. It translates
`context.scene.cavecrafter_settings` into generator arguments
(`__init__.py:83-99`), then converts returned vertices/faces into Blender data
and performs material, collection, object, custom-property, selection, report,
and result operations (`__init__.py:101-130`). The panel and property
registration lifecycle are entirely on the Blender side.

## Boundary Contract for Implementation

1. **Pure core:** accept ordinary Python values and return ordinary Python
   values. It must not import or call `bpy`, read Blender context, create
   datablocks, register classes, or mutate scene/selection state.
2. **Blender adapter:** own all `bpy` imports and types, persistent
   `PropertyGroup` definitions, operator/panel identifiers, registration and
   unregistration, and Blender object/material/collection/mesh operations.
   The operator remains the adapter from saved scene settings to the pure
   generation API.
3. **Public facade:** preserve the imports, names, signatures, annotations,
   defaults, return shapes, and validation behavior specified in
   `t1-pm.md#public-python-api`. If code moves to an internal module,
   `cave_geometry.py` re-exports the existing `Station`,
   `generate_stations`, and `build_cave_mesh`; it must support the existing
   direct `import cave_geometry` callers as well as the add-on's package-relative
   import path. Avoid maintaining two independent implementations.
4. **No Blender values across the seam:** pass scalar settings into the core;
   return stations and mesh arrays out. Construct Blender meshes/materials and
   manage collection links, object properties, selection, active object, and
   operator reporting only in the adapter.
5. **Compatibility is broader than generator output:** property identifiers
   and definitions are serialized scene data. Keep the scene property and
   settings schema in place; keep the UI/operator behavior and generated
   datablock side effects identified in `t1-pm.md` intact.

The existing core already satisfies the no-`bpy` dependency boundary. Avoid
adding an abstraction layer solely to rename or wrap the generator. If a
separate internal module is needed by the refactor, preserve the current facade
and verify both import modes instead of requiring consumers to change imports.

## Focused Regression Work Informed by the Boundary

The three current tests cover only generation behavior. The tester should use
the obligations already defined by `t1-pm.md#focused-regression-coverage`:

- Keep the generation baseline, repeatability/topology, and error-contract
  cases in the pure-Python tier. Add public import/signature assertions there.
- Exercise registration, property/UI metadata, operator side effects, and
  saved-file round-trip in Blender; these behaviors cannot be established by
  the pure geometry tests.
- For any core extraction, confirm importing and calling the public facade
  does not require Blender, and confirm the Blender package entry point still
  imports it correctly.

No tests or production source were changed as part of this architecture task.
Blender runtime availability is not re-probed here; the upstream compatibility
contract records the current environment's Blender check as unavailable.

## Upstream Artifacts Consumed

- `.github/modernize/rearchitecture/artifacts/t1-pm.md` — compatibility surface
  and focused regression obligations that the architecture boundary must
  preserve.
- `.github/modernize/rearchitecture/artifacts/project-profile.yaml` — confirms
  the small Python add-on scope and existing public facade.
- `.github/modernize/rearchitecture/plan.md` — confirms the intended
  behavior-preserving core/adapter split and compatibility guardrails.

## Evidence Mapping

- `t1-pm.md#public-python-api` → public facade/import constraint above.
- `t1-pm.md#blender-ui-and-settings` and
  `t1-pm.md#generated-blender-data-and-saved-file-compatibility` → adapter
  responsibilities and persisted/UI side-effect preservation above.
- `t1-pm.md#focused-regression-coverage` → regression tier guidance above.
- `project-profile.yaml::project.scope_path/structure` → module map and
  standard-library pure-core observation.
