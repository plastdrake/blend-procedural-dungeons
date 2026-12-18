# Pure Core and Blender Boundary

For Cave Crafter, keep pure generation importable through `cave_geometry` and confine `bpy` to the add-on adapter.

## What Happened
In plastdrake/blend-procedural-dungeons task t2, source inspection showed `cave_geometry.py` already uses only the Python standard library and returns plain station/mesh data, while `__init__.py` owns Blender properties, UI, registration, and datablock/selection side effects. A deeper extraction must preserve `cave_geometry` as the import facade.

## Takeaway
Pass scalar settings into pure generation and return plain Python values. Keep Blender context and datablock operations on the adapter side; preserve both direct `import cave_geometry` usage and the add-on's package-relative import.

## History
- 2026-12-18 (Cave Crafter/t2): initial
