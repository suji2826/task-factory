"""Validates one task spec inside the real task environment (Docker).

Pipeline per spec:
  static checks -> upstream novelty -> base run -> solved run (x2, flake check)
  -> classify fail_to_pass / pass_to_pass -> mutation testing -> verdict
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import mutate, repo
from .profiles import RepoProfile
from .util import log, read_json, run, write_json

RUNTIME = Path(__file__).parent / "runtime"
MIN_FAIL_TO_PASS = 3
MIN_MUTATION_SCORE = 0.6


@dataclass
class Spec:
    dir: Path
    meta: dict
    instruction: str
    patch_path: Path
    test_files: list[Path]

    @property
    def id(self) -> str:
        return self.meta["id"]

    @property
    def patch(self) -> str:
        return self.patch_path.read_text()


def load_spec(path: Path) -> Spec:
    meta = tomllib.loads((path / "spec.toml").read_text())
    return Spec(
        dir=path,
        meta=meta,
        instruction=(path / "instruction.md").read_text(),
        patch_path=path / "solution.patch",
        test_files=sorted((path / "tests").glob("test_*.py")),
    )


@dataclass
class Result:
    spec_id: str
    ok: bool = True
    problems: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    fail_to_pass: list[str] = field(default_factory=list)
    pass_to_pass: list[str] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    mutants: list[dict] = field(default_factory=list)

    def fail(self, msg: str) -> None:
        self.ok = False
        self.problems.append(msg)

    def to_json(self) -> dict:
        return {
            "spec_id": self.spec_id, "ok": self.ok, "problems": self.problems,
            "warnings": self.warnings, "stats": self.stats,
            "fail_to_pass_count": len(self.fail_to_pass),
            "pass_to_pass_count": len(self.pass_to_pass),
            "mutants": self.mutants,
        }


def static_checks(spec: Spec, profile: RepoProfile, worktree: Path, res: Result) -> None:
    for key in ("id", "title", "category"):
        if key not in spec.meta:
            res.fail(f"spec.toml missing '{key}'")
    if len(spec.instruction.split()) < 80:
        res.fail("instruction.md is too short to be a complete requirement (<80 words)")
    if not spec.test_files:
        res.fail("no feature test files (tests/test_*.py)")
    for line in spec.patch.splitlines():
        if line.startswith("+++ ") and f"/{profile.test_dir}/" in f"/{line[6:]}":
            res.fail("solution.patch must not modify tests; tests live in tests/")
    for tf in spec.test_files:
        if (worktree / profile.test_dir / tf.name).exists():
            res.fail(f"feature test {tf.name} would overwrite an existing repository test")
    ok, err = repo.check_patch_applies(worktree, spec.patch_path)
    if not ok:
        res.fail(f"solution.patch does not apply at base commit: {err.strip()[:300]}")


def novelty_check(spec: Spec, profile: RepoProfile, upstream: Path | None, res: Result) -> None:
    if upstream is None:
        res.warnings.append("upstream novelty check skipped (no network)")
        return
    found = {}
    for sym in spec.meta.get("new_symbols", []):
        hits = repo.symbol_in_upstream(upstream, profile, sym)
        if hits:
            found[sym] = hits[:5]
    res.stats["upstream_head"] = repo.upstream_head(upstream)
    if found:
        res.fail(f"feature already exists upstream: {found}")


class Runner:
    """Executes tf_runner.py phases either in Docker (default) or locally."""

    def __init__(self, kind: str, image: str | None, clone: Path, commit: str,
                 profile: RepoProfile, python: str = sys.executable):
        self.kind, self.image, self.clone, self.commit = kind, image, clone, commit
        self.profile, self.python = profile, python

    def phase(self, jobdir: Path, phase: str) -> None:
        if self.kind == "docker":
            cmd = ["docker", "run", "--rm", "--network", "none", "-v", f"{jobdir}:/tf",
                   self.image, "python", "/tf/runtime/tf_runner.py", phase]
            env = None
        else:
            # Fresh worktree at the base commit for every phase.
            app = repo.make_worktree(self.clone, self.commit, jobdir.parent / f"app-{phase}")
            env = dict(os.environ, TF_ROOT=str(jobdir), TF_APP=str(app),
                       PYTHONPATH=os.pathsep.join(str(app / p)
                                                  for p in self.profile.local_pythonpath))
            # `python` in the profile's test command must resolve to --python.
            env["PATH"] = os.path.dirname(os.path.abspath(self.python)) + os.pathsep + env["PATH"]
            cmd = [self.python, str(jobdir / "runtime" / "tf_runner.py"), phase]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600, env=env)
        if proc.returncode == 3:
            raise RuntimeError("solution.patch failed to apply in the environment:\n"
                               + (jobdir / "out" / "apply_error.txt").read_text())
        if proc.returncode != 0:
            raise RuntimeError(f"{self.kind} phase {phase} crashed:\n{proc.stderr[-3000:]}")


def validate(spec: Spec, profile: RepoProfile, runner: "Runner", clone: Path, commit: str,
             work: Path, upstream: Path | None, mutation_limit: int = 30) -> Result:
    res = Result(spec.id)
    log(f"[{spec.id}] static checks")
    wt = repo.make_worktree(clone, commit, work / "worktree")
    static_checks(spec, profile, wt, res)
    novelty_check(spec, profile, upstream, res)
    if not res.ok:
        return res

    jobdir = work / "job"
    shutil.rmtree(jobdir, ignore_errors=True)
    (jobdir / "tests").mkdir(parents=True)
    (jobdir / "out").mkdir()
    shutil.copytree(RUNTIME, jobdir / "runtime", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(spec.patch_path, jobdir / "solution.patch")
    for tf in spec.test_files:
        shutil.copy(tf, jobdir / "tests" / tf.name)
    write_json(jobdir / "job.json", {
        "test_dir": profile.test_dir,
        "test_cmd": profile.test_cmd,
        "feature_tests": [tf.name for tf in spec.test_files],
    })

    log(f"[{spec.id}] base run (feature tests must fail, existing tests must pass)")
    runner.phase(jobdir, "base")
    log(f"[{spec.id}] solved run x2 (everything must pass, deterministically)")
    runner.phase(jobdir, "solved")

    base = read_json(jobdir / "out" / "base.json")
    solved = read_json(jobdir / "out" / "solved.json")
    rerun = read_json(jobdir / "out" / "solved_rerun.json")
    feature_prefixes = tuple(f"{profile.test_dir}/{tf.name}::" for tf in spec.test_files)
    feature = sorted(t for t in solved if t.startswith(feature_prefixes))
    existing = sorted(t for t in base if not t.startswith(feature_prefixes))

    flaky = sorted(t for t in solved if solved.get(t) != rerun.get(t))
    if flaky:
        res.warnings.append(f"{len(flaky)} flaky test(s) excluded: {flaky[:5]}")

    base_broken = [t for t in existing if base[t] in ("failed", "error")]
    if base_broken:
        res.fail(f"base commit does not pass its own suite: {base_broken[:5]}")
    not_passing = [t for t in feature if solved[t] != "passed"]
    if not_passing:
        res.fail(f"feature tests fail with the reference solution: {not_passing[:5]}")
    regressions = [t for t in existing if base[t] == "passed" and solved.get(t) != "passed"]
    if regressions:
        res.fail(f"reference solution breaks existing tests: {regressions[:5]}")

    res.fail_to_pass = [t for t in feature
                        if base.get(t) != "passed" and solved[t] == "passed" and t not in flaky]
    guard_tests = [t for t in feature if base.get(t) == "passed" and t not in flaky]
    res.pass_to_pass = sorted(
        t for t in set(existing) | set(guard_tests)
        if base.get(t) == "passed" and solved.get(t) == "passed" and t not in flaky
    )
    if len(res.fail_to_pass) < MIN_FAIL_TO_PASS:
        res.fail(f"only {len(res.fail_to_pass)} fail_to_pass tests (min {MIN_FAIL_TO_PASS})")

    res.stats.update({
        "existing_tests_at_base": len(existing),
        "existing_passing_at_base": sum(base[t] == "passed" for t in existing),
        "feature_tests": len(feature),
        "feature_tests_passing_at_base_(guards)": len(guard_tests),
        "fail_to_pass": len(res.fail_to_pass),
        "pass_to_pass": len(res.pass_to_pass),
        "flaky": len(flaky),
        "solution_files": sorted(mutate.added_lines(spec.patch)),
        "solution_added_lines": sum(len(v) for v in mutate.added_lines(spec.patch).values()),
    })
    if not res.ok:
        return res

    # ---- mutation testing -------------------------------------------------
    repo.apply_patch(wt, spec.patch_path)
    mutants = mutate.generate(wt, spec.patch, limit=mutation_limit)
    if not mutants:
        res.warnings.append("no mutants could be generated")
    else:
        log(f"[{spec.id}] mutation testing: {len(mutants)} mutants")
        write_json(jobdir / "mutants.json", [m.to_json() for m in mutants])
        write_json(jobdir / "f2p.json", res.fail_to_pass)
        runner.phase(jobdir, "mutants")
        res.mutants = read_json(jobdir / "out" / "mutants.json")
        killed = sum(m["killed"] for m in res.mutants)
        score = killed / len(res.mutants)
        res.stats["mutants"] = len(res.mutants)
        res.stats["mutants_killed"] = killed
        res.stats["mutation_score"] = round(score, 3)
        if score < MIN_MUTATION_SCORE:
            res.fail(f"mutation score {score:.2f} below {MIN_MUTATION_SCORE}: "
                     "feature tests are too weak")
        survivors = [f"{m['id']} {m['file']}:{m['line']} ({m['operator']})"
                     for m in res.mutants if not m["killed"]]
        if survivors:
            res.warnings.append(f"surviving mutants (review for equivalence): {survivors}")

    # keep raw logs as evidence
    logs = work / "logs"
    logs.mkdir(exist_ok=True)
    for f in (jobdir / "out").glob("*"):
        shutil.copy(f, logs / f.name)
    return res
