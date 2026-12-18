## [t2] Mapped pure generation and Blender integration boundary
- Codebase/domain discoveries: `cave_geometry.py` is already standard-library-only; `__init__.py` owns settings, UI/registration, and every observed Blender data/selection side effect.
- Wrong assumptions and corrections: the plan calls for a core/adapter split, but the code already has this boundary; if extracting further, retain `cave_geometry` as the public facade rather than moving caller contracts.
- Worktree recheck: `tests/test_compatibility_contract.py` appeared as an untracked file after the initial status check; it was not inspected or modified. Preserve and coordinate before any later source/test edits.
- Debugging dead-ends and what actually worked: context, decisions, and architect log/inbox were absent; used the existing board, plan, PM contract artifact, project profile, and source files.
- Techniques/patterns worth reusing: map adapter settings at the operator call, keep plain Python values across the boundary, and validate direct facade imports separately from Blender package registration.
- Learnings consumed: []
