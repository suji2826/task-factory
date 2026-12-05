# Validation report

Generated 2026-12-05 15:00 UTC by `python -m taskfactory report`.

Repository: `pallets/click` at `8.3.3` = `c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0`

## 1. Factory validation (per task)

| Task | Verdict | fail_to_pass | pass_to_pass | guard tests | flaky | mutants killed | mutation score |
|---|---|---|---|---|---|---|---|
| click-command-aliases | ACCEPTED | 12 | 1436 | 0 | 0 | 15/16 | 0.938 |
| click-duration-type | ACCEPTED | 29 | 1436 | 0 | 0 | 28/28 | 1.0 |
| click-exclusive-options | ACCEPTED | 14 | 1436 | 0 | 0 | 21/23 | 0.913 |
| click-option-help-groups | ACCEPTED | 7 | 1437 | 1 | 0 | 9/9 | 1.0 |
| click-path-extensions | ACCEPTED | 17 | 1437 | 1 | 0 | 11/12 | 0.917 |
| click-prompt-max-attempts | ACCEPTED | 13 | 1437 | 1 | 0 | 23/23 | 1.0 |

*fail_to_pass*: new tests that fail at the base commit and pass with the reference patch. *pass_to_pass*: all tests that pass both before and after (existing suite + feature 'guard' tests). Mutants are automatic small breakages of the reference patch; a killed mutant was detected by the feature tests.

## 2. Validation matrix (nop / oracle)

### Harbor 0.25 (`harbor run`)

| Task | nop reward (expect 0.0) | oracle reward (expect 1.0) | Result |
|---|---|---|---|
| click-command-aliases | 0.0 | 1.0 | PASS |
| click-duration-type | 0.0 | 1.0 | PASS |
| click-exclusive-options | 0.0 | 1.0 | PASS |
| click-option-help-groups | 0.0 | 1.0 | PASS |
| click-path-extensions | 0.0 | 1.0 | PASS |
| click-prompt-max-attempts | 0.0 | 1.0 | PASS |

### Harbor emulation (task's own solve.sh/test.sh, no Docker)

| Task | nop reward (expect 0.0) | oracle reward (expect 1.0) | Result |
|---|---|---|---|
| click-command-aliases | 0.0 | 1.0 | PASS |
| click-duration-type | 0.0 | 1.0 | PASS |
| click-exclusive-options | 0.0 | 1.0 | PASS |
| click-option-help-groups | 0.0 | 1.0 | PASS |
| click-path-extensions | 0.0 | 1.0 | PASS |
| click-prompt-max-attempts | 0.0 | 1.0 | PASS |

## 3. Surviving mutants

- **click-command-aliases** M11 `src/click/core.py:1981` (and -> or): `if cmd is not None and cmd_name not in self.commands:`
- **click-exclusive-options** M11 `src/click/core.py:1268` (or -> and): `if other is param or other.name is None:`
- **click-exclusive-options** M12 `src/click/core.py:1269` (delete statement): `continue`
- **click-path-extensions** M06 `src/click/types.py:975` (delete statement): `assert self.allowed_extensions is not None`

See `evidence/MANUAL_FIXES.md` for the equivalence analysis of each survivor.

## 4. Task variation

Distinct categories: **6**; overall: **PASS** (limits: code-footprint Jaccard <= 0.5, instruction 3-gram Jaccard <= 0.25).

| Task A | Task B | footprint overlap | instruction overlap |
|---|---|---|---|
| click-command-aliases | click-duration-type | 0.0 | 0.013 |
| click-command-aliases | click-exclusive-options | 0.167 | 0.029 |
| click-command-aliases | click-option-help-groups | 0.333 | 0.026 |
| click-command-aliases | click-path-extensions | 0.0 | 0.03 |
| click-command-aliases | click-prompt-max-attempts | 0.0 | 0.018 |
| click-duration-type | click-exclusive-options | 0.0 | 0.013 |
| click-duration-type | click-option-help-groups | 0.0 | 0.014 |
| click-duration-type | click-path-extensions | 0.0 | 0.021 |
| click-duration-type | click-prompt-max-attempts | 0.0 | 0.016 |
| click-exclusive-options | click-option-help-groups | 0.4 | 0.047 |
| click-exclusive-options | click-path-extensions | 0.0 | 0.03 |
| click-exclusive-options | click-prompt-max-attempts | 0.125 | 0.017 |
| click-option-help-groups | click-path-extensions | 0.0 | 0.021 |
| click-option-help-groups | click-prompt-max-attempts | 0.2 | 0.016 |
| click-path-extensions | click-prompt-max-attempts | 0.0 | 0.019 |

