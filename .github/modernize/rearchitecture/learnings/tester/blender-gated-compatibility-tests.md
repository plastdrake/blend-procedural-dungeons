# Blender-Gated Compatibility Tests

When a Blender add-on's system-Python suite must remain runnable without `bpy`, separate pure contract tests from Blender-runtime checks in a single `unittest` module and skip only the Blender-dependent test class when `bpy` is unavailable.

## What Happened

In Cave Crafter task t6, the standard `unittest` runner was available but the Blender executable was not. Pure API/generation tests ran locally, while UI registration, generated datablocks, and `.blend` save/reopen checks were authored behind a `bpy` availability gate. This preserves one canonical test command without disguising unexecuted Blender checks as passing runtime evidence.

## Takeaway

Use the existing test framework for both test layers. Run pure checks with `python -m unittest discover -s tests -v`; when Blender is available, run the integration module with Blender's bundled Python and separately record whether those runtime checks actually executed.

## History
- 2026-12-18 (Cave Crafter/t6): initial
