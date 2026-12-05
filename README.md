# Coding Task Factory: Innodata AI Hackathon, Track 1

**Team Infinity Loopers**

`taskfactory` reads a local clone of **pallets/click** at a pinned release
commit. From it, the pipeline produces **validated, Harbor 0.25 feature-development task
packages** for evaluating AI coding agents. Every package carries:

* a requirement document,
* a reference patch,
* hidden feature tests plus SWE-bench style `fail_to_pass.json` / `pass_to_pass.json`,
* a Dockerfile that rebuilds the repo at the recorded commit,
* metadata, and the evidence that it passed every gate.

| | |
|---|---|
| Target repository | `pallets/click` (Python, pytest) |
| Base commit | tag `8.3.3` = `c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0` |
| Tasks shipped | 6 (5 required + 1 produced by the LLM proposal loop) in 6 distinct categories |
| Validation | nop = 0.0 and oracle = 1.0 for all 6; mutation scores 0.91–1.00 |

## Quick start (judges)

Requirements: Linux, macOS or Windows (Docker Desktop; see "Windows" below), **Docker running**, Python ≥ 3.11, git, internet
access (to pull `python:3.12-slim` and fetch click from GitHub).

```bash
git clone <this repo> task-factory && cd task-factory
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # harbor==0.25.*, pytest

# Whole pipeline: build -> validate in Docker -> package -> harbor nop/oracle -> report
python -m taskfactory all
```

This command:

1. clones click into `.cache/` and resolves `8.3.3` to its 40-character commit hash;
2. builds the task environment image from the **same Dockerfile** that is written into every task;
3. validates each spec in `specs/`:
   * the feature tests must fail at the base commit;
   * everything must pass with the reference patch, twice (flakiness check);
   * no existing test may regress;
   * the mutation score must be ≥ 0.6;
   * the feature must not already exist upstream;
4. writes Harbor packages to `tasks/`;
5. runs, for every task:
   ```bash
   harbor run -p tasks/<id> -a nop    -k 1 -o evidence/harbor/<id>/nop    --no-delete -y   # expect 0.0
   harbor run -p tasks/<id> -a oracle -k 1 -o evidence/harbor/<id>/oracle --no-delete -y   # expect 1.0
   ```
6. writes `evidence/REPORT.md`.

The exit code is 0 only if every gate passes.

Individual stages:

```bash
python -m taskfactory build                       # validate + package (Docker runner)
python -m taskfactory harbor                      # harbor nop/oracle on tasks/
python -m taskfactory report                      # evidence/REPORT.md
python -m taskfactory build --only click-duration-type
python -m taskfactory build --runner local --python /path/to/venv/bin/python   # no Docker
python -m pytest tests                            # unit tests of the factory itself
```

## Generating new tasks (LLM loop)

```bash
export ANTHROPIC_API_KEY=...          # or OPENAI_API_KEY / GEMINI_API_KEY
python -m taskfactory propose --provider anthropic --n 3
python -m taskfactory all
```

`propose` works in these steps:

1. Analyses the repository's public API with `ast`.
2. Asks the model for a feature in a category that isn't used yet, as strict JSON: instruction, search/replace source edits and a pytest file.
3. Applies the edits on a clean worktree and builds `solution.patch` with git.
4. Runs the same validator. A rejected proposal goes back to the model with the exact problems, for up to `--repair-rounds` (default 2).
5. Keeps only accepted specs.

To run the loop offline and deterministically with recorded model responses (this is how `click-path-extensions` was produced, including one automatic repair):

```bash
python -m taskfactory propose --provider replay --n 1 --specs /tmp/specs-copy --runner local
```

## Repository layout

```
taskfactory/            the pipeline (pure standard library; Docker + git + harbor CLIs)
  cli.py                commands: build | harbor | emulate | report | all | propose
  profiles.py           repo profile (click): image, install & test commands
  environment.py        Dockerfile generator (shared by validation and packages)
  repo.py               clone, commit resolution, worktrees, upstream novelty check
  validate.py           gates: static, novelty, base, solved x2, classification, mutation
  mutate.py             mutation operators on lines added by the reference patch
  variation.py          category / code-footprint / instruction-overlap checks
  package.py            Harbor 0.25 task writer (task.toml, test.sh, solve.sh, ...)
  harbor_check.py       harbor nop/oracle runner + no-Docker emulation
  propose.py            LLM proposal + automatic repair loop
  runtime/              tf_runner.py (in-container), tf_report.py (pytest plugin),
                        compute_reward.py (reward rules)
specs/                  6 task specs (instruction, tests, solution.patch, spec.toml)
fixtures/               recorded model responses for the replay provider
tasks/                  generated Harbor packages (sample outputs)
evidence/               REPORT.md, MANUAL_FIXES.md, JSON results, run logs
docs/TECHNICAL.md       design decisions, assumptions, models, variation strategy
tests/                  unit tests for the factory
```

## Task package format

```
tasks/<id>/
  instruction.md              the only file the evaluated agent sees
  task.toml                   [metadata] repo, base_commit (40 chars), license, category, ...
  environment/Dockerfile      python:3.12-slim + git fetch <base_commit> + pip install -e .
  solution/solve.sh           git apply /solution/solution.patch
  solution/solution.patch
  tests/test.sh               restore repo tests -> add hidden tests -> pytest -> reward
  tests/fail_to_pass.json     feature tests
  tests/pass_to_pass.json     regression tests (full existing suite)
  tests/feature/test_*.py     hidden feature tests
  tests/runtime/*.py          per-test result recorder + reward calculator
  validation/                 the factory's evidence for this task
```

The reward is computed in `tests/runtime/compute_reward.py`:

* if any pass_to_pass test fails, the reward is `0.0`;
* otherwise it is the fraction of fail_to_pass tests that pass (`1.0` when all pass);
* if pytest crashes before writing results, every test counts as failing.

## Honest notes

* The evidence in `evidence/` (`factory_validation.json`, `harbor_summary.json`,
  `REPORT.md`) comes from a real run of `python -m taskfactory all` on
  Windows 11 + Docker Desktop: the Docker runner for every factory gate, and the
  real `harbor run` for the nop/oracle matrix. Results from an earlier sandbox
  emulation (`python -m taskfactory emulate`, made without Docker Hub access) are
  kept in `evidence/harbor_emulation/` for reference.
* `harbor lint` reports `shared-verifier` for every task, by design. The
  verifier has to see the agent's modified `/app`. Against tampering, `test.sh`
  restores the repository's own tests from the base commit and copies in the
  hidden tests only at grading time.
* See `docs/TECHNICAL.md` for which model wrote what.

## Windows

* PowerShell: activate the venv with `.venv\Scripts\Activate.ps1`. If script
  execution is blocked, first run
  `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`.
* The verifier uses Harbor's default network policy (it inherits
  `[environment]`). Docker Desktop's WSL2 kernel lacks `CONFIG_NFT_FIB_INET`, so
  Harbor cannot switch a running container to `no-network`. See
  `evidence/MANUAL_FIXES.md`, row 9. The factory still validates every task
  with `docker run --network none`.
* The factory writes every generated file with LF line endings, and
  `.gitattributes` pins them (see `evidence/MANUAL_FIXES.md`, row 8).

## Publishing (team)

```bash
cd task-factory
git init -b main && git add -A && git commit -m "Coding Task Factory for pallets/click @ 8.3.3"
git tag click-8.3.3-tasks-v1
git remote add origin https://github.com/suji2826/task-factory.git
git push -u origin main --tags
```
