## User Input

> Perform the authorized behavior-preserving architectural refactor of the Blender add-on: separate pure core from bpy integration, preserve the cave_geometry facade and public contracts plus existing dirty user changes, add focused tests/docs, and validate existing tests, compilation, and Blender smoke if available; do not package or install. Workspace: D:\BlendProceduralDungeons
> BRANCH: modernize/python-20261218210218
> Rulebook: none found.

**Project started**: 2026-12-18T21:03:24Z

## Tasks

### Phase: Plan & Requirements
- ✅ t1 [pm] Capture public/generation/UI/saved-file compatibility contract and compatibility notes (21:08Z→21:12Z, 4m)
- ✅ t2 [architect] Analyze current architecture and identify pure-core / bpy boundaries (21:13Z→21:15Z, 2m)

### Phase: Implementation
- ✅ t6 [tester] Add focused regression tests for the compatibility contract [deps: t1] (21:13Z→21:16Z, 3m; 6 passed, 4 skipped; Blender unavailable)
- ⏳ t3 [backend] Separate pure core from bpy integration; preserve facade, add focused tests and docs [deps: t1, t2, t6]

### Phase: Validation
- ⏳ t4 [architect] Run compile and Blender smoke verification when available [deps: t3]
- ⏳ t5 [tester] Run existing tests and verify requested behavior-preservation evidence [deps: t4]
