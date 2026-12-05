# Hack2skill submission form: copy-paste text

## Prototype Brief (895/1024 chars)

taskfactory is an automated Coding Task Factory for pallets/click (base: tag 8.3.3 = c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0). An LLM proposes a new feature in an unused category as JSON: requirement, source edits and pytest tests. The factory builds the patch with git, then runs 7 automatic gates in the task's own Docker image with no network: static checks, an upstream-novelty check, a base run (new tests must fail), a solved run x2 (all pass, no flaky tests), derived fail_to_pass/pass_to_pass lists, mutation testing (score >= 0.6) and a variation check. Rejected proposals go back to the model for repair. Accepted specs become Harbor 0.25 packages. Output: 6 tasks in 6 categories (Duration type, exclusive options, help groups, command aliases, prompt attempt limit, Path extensions); nop = 0.0 and oracle = 1.0 for all with the real `harbor run` (Windows 11 + Docker Desktop); mutation scores 0.91-1.00; 9 failures documented (7 caught by the factory gates, 2 portability fixes found running on Windows).

## Technology Stack being used (718/1024 chars)

Pipeline: Python 3.11+ (standard library only), git worktrees, Docker, Harbor 0.25 CLI (harbor run nop/oracle, harbor lint). Target: pallets/click 8.3.3 on python:3.12-slim, pytest 8.4.2. Testing: a custom pytest plugin for per-test outcomes, SWE-bench style fail_to_pass/pass_to_pass lists, and a reward script implementing the official rule. Quality: line-level mutation testing (19 operators + statement deletion), Jaccard-based variation checks, an upstream novelty check against click main. Models: Claude Opus 5.5 (Anthropic) designed the specs and wrote the factory. The propose stage calls the Anthropic, OpenAI or Gemini APIs (keys from env vars), plus an offline replay provider. No third-party code reused.

## GitHub Public Repository Link

https://github.com/suji2826/task-factory   (create it, then push; see README "Publishing")

## Demo Video Link

Upload the walkthrough (script below) to YouTube as Unlisted or to Google Drive ("Anyone with the link"), then paste the link.

## Solution deck

Export the Slides deck as PDF (under 5 MB) and upload it.

---

# Demo video script (about 4 minutes)

Record the screen on a laptop with Docker running. Speak over each step.

| Time | Show on screen | Say |
|---|---|---|
| 0:00–0:20 | Deck cover slide | "We are Infinity Loopers. For Track 1 we built a factory, not a set of hand-written tasks. It turns pallets/click at release 8.3.3 into verified Harbor tasks." |
| 0:20–0:45 | Deck process-flow slide | "An LLM proposes a feature as JSON. Seven automatic gates validate it in the task's own Docker image. Rejections go back to the model for repair." |
| 0:45–1:00 | Terminal: `pip install -r requirements.txt`, then `python -m pytest -q tests` | "The factory has its own unit tests: reward rules, mutation operators, variation checks." |
| 1:00–2:15 | Terminal: `python -m taskfactory build` (let it run; cut the wait) | "It resolves the tag to the 40-character commit and builds the environment image. For each spec: new tests must fail at base, everything must pass twice with the reference patch, and no existing test may regress. Then mutation testing: we break the reference patch on purpose and the tests must catch it. Six of six accepted, six distinct categories." |
| 2:15–3:00 | Terminal: `python -m taskfactory harbor` | "This is the official validation matrix: harbor run with the nop agent must give 0.0, and with the oracle 1.0. Every task matches." |
| 3:00–3:30 | Open `tasks/click-duration-type/`: instruction.md, task.toml (base_commit), tests/test.sh, fail_to_pass.json | "Here is one package. The agent only sees instruction.md. The tests stay hidden and are restored at grading time so they can't be edited away." |
| 3:30–3:50 | `evidence/REPORT.md` and `MANUAL_FIXES.md` | "The gates caught seven real problems, including a bug in our own reference solution. Each one is documented." |
| 3:50–4:10 | Terminal: `python -m taskfactory propose --provider replay --n 1 --specs /tmp/specs-copy --runner local` | "And this is the loop that keeps producing tasks. The first proposal broke an existing click test, was rejected, and was repaired automatically." |
| 4:10–4:20 | Deck deliverables slide | "Everything is in the repo: run python -m taskfactory all. Thank you." |

Before recording, run `python -m taskfactory all` once, so the Docker image is cached and the build is fast on camera.
