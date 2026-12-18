# Modernization Plan: Cave Crafter Architecture Refactor

**Project**: Cave Crafter Blender extension

## Technical Framework

- **Language**: Python 3.9.13 available in the planning environment
- **Framework**: Blender Python API (`bpy`); add-on manifest declares Blender 4.2+
- **Build Tool**: None detected; existing tests use Python `unittest`
- **Key Components**: `__init__.py`, `cave_geometry.py`, `tests/test_cave_geometry.py`

## Overview

Separate the add-on's pure domain and geometry work from Blender integration,
UI/property registration, and generation orchestration while preserving current
features and externally observable behavior. Keep `cave_geometry` as a
compatibility facade that re-exports its existing public API. The work proceeds
in five sequential increments, each with focused tests before advancing.

## Scope and Compatibility Guardrails

- Preserve existing generation behavior, deterministic seeded output, public
  imports and call signatures, and error behavior.
- Preserve Blender operator/panel identifiers, scene property name, serialized
  property names and values, defaults, ranges, and UI labels.
- Preserve generated mesh topology and shading, object/collection/material
  names and properties, selection/active-object behavior, and operator result.
- Do not silently alter behavior to accommodate a preferred architecture. If
  implementation requires a behavior or saved-file compatibility change, stop
  that change and report the concrete options and impact for user approval.
- Do not package, install, or commit the add-on.
- Recheck the branch/worktree immediately before any source edits. At planning
  time branch `modernize/python-20261218210218` has no modified tracked files.
  The existing untracked `board.md` and `artifacts/project-profile.yaml` under
  this scenario are preserved user/workflow data and must not be overwritten,
  removed, or reset.

## Validation Strategy

Run focused regression tests after every stage; run the full `unittest`
discovery and Python compilation checks at completion. Run a Blender 5.2
background smoke test when that executable is available, checking add-on
registration, generation, and saved-file compatibility. The planning
environment has Python 3.9.13; the three existing unit tests pass. `pytest` and
the Blender executable are not currently available, so use `unittest` and
record the Blender smoke check as unavailable unless the execution environment
provides Blender 5.2. These environment limitations do not block the plan:
Blender smoke is conditional and the existing Python test runner is usable.

## Execution Readiness

**Status**: Ready

**Blocking decisions**:
- None. Scope, five-stage sequence, preservation requirements, and validation
  expectations are explicit. Any newly discovered behavior-changing decision
  is an execution stop-and-report condition, not implied approval.

## Open Questions & Questionnaire

No blocking choices are needed for this behavior-preserving refactor. Cloud,
deployment, infrastructure, and security-remediation questionnaire items are
outside the requested scope and are not included.
