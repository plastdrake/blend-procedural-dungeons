# t6 — Compatibility Regression Coverage

## Summary

Added `tests/test_compatibility_contract.py` with public API and deterministic
generation checks plus Blender-gated registration, UI, generation side-effect,
operator-report, and saved-file round-trip tests. The tests follow the existing
`unittest` runner and require no new packages.

## Concise Compatibility Notes

- Keep `Station`, `generate_stations`, and `build_cave_mesh` importable from
  `cave_geometry` with matching signature, annotations, defaults, and errors.
- The fixed seed case remains a baseline of 65 stations, 1,235 vertices, and
  1,216 faces, protected by canonical coordinate/topology fingerprints.
- Preserve Blender operator/panel IDs, scene setting identifiers and metadata,
  panel draw order, generated datablock names/material/selection behavior, and
  the `.blend` round trip for all nine settings.
- Blender checks are implemented but were not executed here; skipped checks do
  not constitute runtime evidence of UI or saved-file compatibility.

## Focused Tests Added

- `test_public_imports_and_signatures`, `test_fixed_seed_baseline_counts_and_fingerprints`,
  and `test_validation_errors_keep_their_messages` cover the Python API and
  generation contract without Blender.
- Blender-only tests cover registration/property/UI metadata and draw order,
  generation side effects and operator result, the success report, and
  non-default settings plus generated data across save/reopen.

## Test Results

- Command: `python -m unittest discover -s tests -v`
- Passed: 6 (3 existing tests and 3 new pure-Python tests)
- Failed: 0
- Skipped: 4 (all Blender-only contract tests; `blender` was not found on PATH)
- Additional check: `python -m py_compile tests/test_compatibility_contract.py` — passed.
- Failure details: none.

## Upstream Artifacts Consumed

- `.github/modernize/rearchitecture/artifacts/t1-pm.md` — compatibility
  contract, proof obligations, and baseline fingerprints.

## Evidence Mapping

- `t1-pm.md#Public Python API` and `#Generation Behavior` → API/signature,
  error-message, count, and fingerprint tests in
  `tests/test_compatibility_contract.py`; pure-Python checks passed.
- `t1-pm.md#Blender UI and Settings` and `#Focused Regression Coverage`
  (`COMP-UI-01`, `COMP-BLEND-01`) → Blender-gated registration, UI, and
  generated-data tests; authored but unverified because Blender is unavailable.
- `t1-pm.md#Generated Blender Data and Saved-File Compatibility` and
  `#Focused Regression Coverage` (`COMP-FILE-01`) → Blender-gated save/reopen
  test; authored but unverified because Blender is unavailable.

## Validation Verdict

integration: UNVERIFIED — pure Python tests passed; Blender registration, UI, and generated-data checks were skipped because Blender is unavailable.
e2e: UNVERIFIED — the Blender UI-to-generation-to-saved-file flow is covered by a test but was not run.
overall: NEEDS_SIGNOFF — API/generation contract passed; Blender runtime and `.blend` round-trip compatibility remain unverified.
