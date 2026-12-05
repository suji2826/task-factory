# Technical explanation

## 1. Goal and approach

We treat task creation as a **manufacturing line with quality gates**, not as
hand-writing tasks. A *spec* goes in: requirement text, reference patch,
feature tests and metadata. It either becomes a Harbor package, or it is
rejected with a machine-readable reason. Specs come from an LLM proposal
stage (`taskfactory propose`) that repairs itself using the validator's
feedback. Every gate is automatic. Where a person changed a spec, the change
and the gate that forced it are logged in `evidence/MANUAL_FIXES.md`.

```
 repo @ base commit ──► analyse API (ast) ──► LLM proposal (JSON) ──► apply edits ─► git diff
                                                    ▲                                   │
                                                    └──── repair feedback ◄──── REJECT ─┤
                                                                                        ▼
   static ─► novelty (upstream) ─► base run ─► solved run x2 ─► classify F2P/P2P ─► mutation
                                                                                        │
                                       Harbor package ◄── variation check ◄── ACCEPT ◄──┘
                                              │
                                 harbor nop (0.0) / oracle (1.0)
```

## 2. Repository and commit choice

* **pallets/click**, release tag **8.3.3** = commit
  `c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0`. The annotated tag object has a
  different hash (`b062b893…`). `repo.resolve_commit` peels tags (`ref^{commit}`)
  so that the real commit hash goes into `task.toml`.
* At that commit, 1436 tests pass, 23 are skipped and 1 is xfailed in about 4 s
  (30,000 stress tests are deselected by click's own config). The fast suite
  lets us run the full regression suite in every validation phase and in every
  Harbor verification.
* Why click: it is pure Python, has no build step, and has a rich, stable
  public API (types, options, groups, help formatting, prompts). That API
  leaves room for many independent features.

## 3. Gates (taskfactory/validate.py)

| Gate | Rule | Why |
|---|---|---|
| Static | spec has id/title/category; instruction ≥ 80 words; patch does not touch `tests/`; feature test files are new; patch applies at the base commit | Keeps the reference implementation separate from the tests; catches broken patches cheaply |
| Novelty | each `new_symbols` entry is searched for in a fresh shallow clone of upstream `main` | "Generated features must not exist upstream" |
| Base run | full suite + feature tests at the base commit; no existing test may fail | The base commit must be green; feature tests must detect the missing feature |
| Solved run ×2 | reference patch applied; every feature test passes; no existing test regresses; any test whose outcome differs between the two runs is excluded and reported | Oracle must score 1.0, deterministically |
| Classification | F2P = feature tests failing at base and passing when solved; P2P = every test passing in both, including feature "guard" tests that already pass at base; F2P ≥ 3 | SWE-bench style lists, derived automatically, never hand-written |
| Mutation | up to 30 mutants of lines **added** by the reference patch (19 operators + statement deletion; each mutant compiled before use); F2P tests run with `-x`; score ≥ 0.6 | Shows the tests detect *almost-correct* implementations, not just missing ones |
| Variation | distinct `category`; pairwise Jaccard of patch footprint (file::function) ≤ 0.5; pairwise Jaccard of instruction word 3-grams ≤ 0.25 | "Substantively different" checked by numbers, not rewording |

All test execution happens in `runtime/tf_runner.py`:

* **Docker runner (default):** the runner executes in the task's environment
  image with `--network none`. The image is built from the exact Dockerfile
  that ships in each package, so validation and grading run in the same
  environment.
* **Local runner:** the same script runs against a fresh git worktree, for
  machines without Docker.

Per-test outcomes are recorded by a dependency-free pytest plugin
(`runtime/tf_report.py`). The same plugin is shipped inside every task.

## 4. Harbor interface (taskfactory/package.py)

* `task.toml` uses schema 1.4. `[metadata]` holds `repo`, `repo_url`,
  `base_commit` (40 chars), `base_ref`, `license` (BSD-3-Clause), language,
  test runner, category, F2P/P2P counts, mutation score and provenance.
* `environment/Dockerfile` runs `git fetch --depth 1 origin <sha>`, then
  asserts `git rev-parse HEAD == <sha>`. It then installs
  `pip install -e . pytest==8.4.2` and smoke-tests the import.
* Network: tests need no network and no credentials. The factory proves
  this by running every validation phase with `docker run --network none`.
  `task.toml` deliberately sets no `[verifier] network_mode` override, so the
  verifier inherits `[environment]`'s `public` policy. Switching from a public
  agent phase to a no-network verifier needs Harbor's runtime egress control,
  which requires `CONFIG_NFT_FIB_INET` in the Docker host kernel. Docker
  Desktop's WSL2/VM kernels lack it, and Harbor then refuses the task before
  it runs (see `evidence/MANUAL_FIXES.md`, row 9).
* `tests/test.sh`:
  1. restores `tests/` from the base commit, so the agent cannot weaken
     existing tests;
  2. copies the hidden feature tests into `tests/`;
  3. runs the full suite once;
  4. calls `compute_reward.py`, which applies the official rule (any P2P
     failure gives 0.0, otherwise the share of F2P passing) and writes
     `/logs/verifier/reward.txt` plus `reward_details.json`.
* `solution/solve.sh` runs `git apply /solution/solution.patch`.
* Verifier mode is `shared`, because the verifier must grade the agent's
  edited `/app`. `harbor lint` flags this (`shared-verifier`); the
  tamper-resistance comes from step 1 of `test.sh` above.

## 5. Task variation strategy

Each task targets a different *subsystem and interaction* of click, so an
agent has to understand different code paths. Rewording one feature is not
enough.

| Task | Category | Subsystem touched | Kind of rule |
|---|---|---|---|
| click-duration-type | param-type | `types.py` new `ParamType` | grammar parsing + inclusive bounds |
| click-exclusive-options | cross-parameter-validation | `Command.parse_args`, `Option` | cross-parameter constraint using `ParameterSource` |
| click-option-help-groups | help-formatting | `Command.format_options` | output layout / ordering rules |
| click-command-aliases | command-dispatch | `Group.get_command`, `resolve_command`, `format_commands` | name resolution + precedence |
| click-prompt-max-attempts | interactive-input | `termui.prompt`, `Option.prompt_for_value` | stateful interaction loop + abort flow |
| click-path-extensions | filesystem-validation | `types.Path.convert` | check ordering relative to existing checks |

`evidence/variation.json` holds the numeric check. The largest code-footprint
overlap is 0.4 (two tasks both add a keyword to `Option.__init__`). The
largest instruction overlap is 0.05.

## 6. Models and tools used (declared)

| Tool / model | Used for |
|---|---|
| **Claude Opus 5.5** (Anthropic), in an interactive agent session | Designed the 5 core feature specs (instruction, reference patch, tests), wrote the factory code, and authored the two recorded proposal responses in `fixtures/` (in exactly the JSON schema `propose` expects) |
| `taskfactory propose` (Anthropic / OpenAI / Gemini APIs via urllib) | Automated generation of further specs, with validator-driven repair |
| Harbor 0.25.0 | Task format, `harbor run` nop/oracle checks, `harbor lint` |
| Docker, git, pytest 8.4.2 | Environment, patches, tests |

No other code was reused. The pipeline uses only the Python standard library,
plus the `git`, `docker` and `harbor` command-line tools.

## 7. Assumptions and limitations

* The tasks are Python-only: the repo profile is click. Adding zod or jsoncpp
  needs a new `RepoProfile` (install and test commands). The test result
  recorder would need a vitest/ctest equivalent.
* Mutation testing is line-level and syntactic. Equivalent mutants are
  possible; each survivor is analysed in `MANUAL_FIXES.md`.
* The novelty check works on symbol names. A feature implemented upstream
  under a different name would need a semantic check (future work: ask the
  model to compare against upstream docs).
* The base image is pinned by tag (`python:3.12-slim`), not by digest
  (`harbor lint --select ALL` reports `unpinned-image`).
