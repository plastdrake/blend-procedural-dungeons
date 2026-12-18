## [t6] Added focused compatibility regression coverage
- Codebase/domain discoveries: The existing test runner is `unittest`; pure geometry tests can run in system Python, while UI, datablock, registration, and saved-file contracts require Blender's `bpy` runtime.
- Wrong assumptions and corrections: Initial task scope appeared to cover only Python generation. The PM artifact also makes Blender registration, UI metadata/draw order, operator result/report, generated datablocks, and saved `.blend` persistence explicit proof obligations.
- Debugging dead-ends and what actually worked: Blender is not on PATH, so the four Blender integration checks are implemented as runtime-gated tests and skip cleanly under system Python; the three pure contract tests execute normally.
- Techniques/patterns worth reusing: Keep the deterministic fingerprint and API contract checks in the existing `unittest` suite; isolate Blender-only checks in the same discoverable module with a clear runtime skip, and report unverified runtime behavior distinctly from passing tests.
- Learnings consumed: [(none)]
