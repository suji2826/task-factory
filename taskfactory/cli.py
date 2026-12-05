"""taskfactory command line.

  python -m taskfactory build    validate specs and emit Harbor task packages
  python -m taskfactory propose  ask an LLM for new specs, then build them
  python -m taskfactory harbor   run Harbor nop/oracle checks on built tasks
  python -m taskfactory all      build + harbor + report (what the demo runs)
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from . import __version__, environment, harbor_check, package, report, repo, variation
from .profiles import get_profile
from .util import log, read_json, write_json
from .validate import Runner, load_spec, validate

ROOT = Path(__file__).resolve().parent.parent


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--profile", default="click", help="target repository profile")
    p.add_argument("--repo", type=Path, help="local clone of the target repository")
    p.add_argument("--commit", default="8.3.3", help="base tag/branch/sha (resolved to 40-char sha)")
    p.add_argument("--specs", type=Path, default=ROOT / "specs")
    p.add_argument("--out", type=Path, default=ROOT / "tasks")
    p.add_argument("--evidence", type=Path, default=ROOT / "evidence")
    p.add_argument("--cache", type=Path, default=ROOT / ".cache")
    p.add_argument("--only", nargs="*", help="only these spec ids")
    p.add_argument("--mutants", type=int, default=30, help="max mutants per task")
    p.add_argument("--no-upstream-check", action="store_true")
    p.add_argument("--runner", choices=["docker", "local"], default="docker",
                   help="docker (default): validate inside the task image; local: git "
                        "worktrees + --python (for machines without Docker)")
    p.add_argument("--python", default=sys.executable,
                   help="interpreter with the repo's test deps (local runner only)")


def cmd_build(args) -> int:
    profile = get_profile(args.profile)
    args.cache.mkdir(parents=True, exist_ok=True)
    clone = repo.ensure_clone(profile, args.repo, args.cache)
    commit = repo.resolve_commit(clone, args.commit)
    tag = repo.describe(clone, commit)
    log(f"target {profile.github} @ {tag} = {commit}")

    if args.runner == "docker":
        image = environment.ensure_image(profile, commit, args.cache / "env-build")
    else:
        image = None
        log(f"local runner: tests run on git worktrees with {args.python}")
    runner = Runner(args.runner, image, clone, commit, profile, args.python)
    upstream = None if args.no_upstream_check else repo.upstream_source(profile, args.cache)

    spec_dirs = sorted(p for p in args.specs.iterdir() if (p / "spec.toml").exists())
    if args.only:
        spec_dirs = [p for p in spec_dirs if p.name in args.only]
    if not spec_dirs:
        log("no specs found")
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    args.evidence.mkdir(parents=True, exist_ok=True)
    results = []
    built = []
    for sd in spec_dirs:
        spec = load_spec(sd)
        work = args.cache / "work" / spec.id
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        try:
            res = validate(spec, profile, runner, clone, commit, work, upstream, args.mutants)
        except Exception as exc:  # keep the factory running; record the failure
            from .validate import Result
            res = Result(spec.id)
            res.fail(f"validation crashed: {exc}")
        results.append(res.to_json())
        status = "ACCEPTED" if res.ok else "REJECTED"
        log(f"[{spec.id}] {status} f2p={res.stats.get('fail_to_pass')} "
            f"p2p={res.stats.get('pass_to_pass')} mutation={res.stats.get('mutation_score')}")
        for p in res.problems:
            log(f"[{spec.id}]   problem: {p}")
        if res.ok:
            dest = package.write_task(spec, res, profile, commit, tag, args.out,
                                      __version__, work / "logs")
            built.append({"id": spec.id, "category": spec.meta["category"],
                          "patch": spec.patch, "instruction": spec.instruction, "dir": str(dest)})

    var = variation.analyse(built)
    write_json(args.evidence / "factory_validation.json", {
        "repo": profile.github, "base_commit": commit, "base_ref": tag,
        "factory_version": __version__, "results": results,
    })
    write_json(args.evidence / "variation.json", var)
    log(f"variation check: {'PASS' if var['ok'] else 'FAIL'} "
        f"({var['distinct_categories']} distinct categories)")
    log(f"{len(built)}/{len(spec_dirs)} specs accepted -> {args.out}")
    return 0 if len(built) == len(spec_dirs) and var["ok"] else 2


def cmd_harbor(args) -> int:
    tasks = sorted(p for p in args.out.iterdir() if (p / "task.toml").exists())
    if args.only:
        tasks = [t for t in tasks if t.name in args.only]
    summary = harbor_check.check_all(tasks, args.evidence / "harbor", args.harbor_bin)
    write_json(args.evidence / "harbor_summary.json", summary)
    return 0 if all(s["ok"] for s in summary) else 2


def cmd_emulate(args) -> int:
    profile = get_profile(args.profile)
    clone = repo.ensure_clone(profile, args.repo, args.cache)
    tasks = sorted(p for p in args.out.iterdir() if (p / "task.toml").exists())
    if args.only:
        tasks = [t for t in tasks if t.name in args.only]
    out = args.evidence / "harbor_emulation"
    rows = [harbor_check.emulate_task(t, clone, args.python, out, profile.local_pythonpath)
            for t in tasks]
    shutil.rmtree(out / "_worktrees", ignore_errors=True)
    write_json(args.evidence / "harbor_emulation_summary.json", rows)
    return 0 if all(r["ok"] for r in rows) else 2


def cmd_report(args) -> int:
    path = report.write(args.evidence)
    log(f"report written to {path}")
    return 0


def cmd_all(args) -> int:
    rc = cmd_build(args)
    if rc == 0 and not args.skip_harbor:
        rc = cmd_harbor(args)
    cmd_report(args)
    return rc


def cmd_propose(args) -> int:
    from . import propose
    profile = get_profile(args.profile)
    clone = repo.ensure_clone(profile, args.repo, args.cache)
    commit = repo.resolve_commit(clone, args.commit)
    image = None
    if args.runner == "docker":
        image = environment.ensure_image(profile, commit, args.cache / "env-build")
    new_dirs = propose.propose(profile, clone, commit, args.specs, args.n,
                               args.provider, args.model, args.cache, args.repair_rounds,
                               args.runner, args.python, image)
    log(f"proposed {len(new_dirs)} new spec(s): {[d.name for d in new_dirs]}")
    return 0 if new_dirs else 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="taskfactory", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("build", help="validate specs and write Harbor tasks")
    _common(p)
    p.set_defaults(fn=cmd_build)

    p = sub.add_parser("harbor", help="run harbor nop + oracle checks on built tasks")
    _common(p)
    p.add_argument("--harbor-bin", default="harbor")
    p.set_defaults(fn=cmd_harbor)

    p = sub.add_parser("emulate", help="replay nop/oracle via the tasks' own solve.sh/"
                       "test.sh without Docker (needs root; harbor is authoritative)")
    _common(p)
    p.set_defaults(fn=cmd_emulate)

    p = sub.add_parser("report", help="summarise evidence into evidence/REPORT.md")
    _common(p)
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("all", help="build + harbor checks + report")
    _common(p)
    p.add_argument("--harbor-bin", default="harbor")
    p.add_argument("--skip-harbor", action="store_true")
    p.set_defaults(fn=cmd_all)

    p = sub.add_parser("propose", help="generate new specs with an LLM (then run build)")
    _common(p)
    p.add_argument("--n", type=int, default=1)
    p.add_argument("--provider", default="anthropic",
                   choices=["anthropic", "openai", "gemini", "replay"])
    p.add_argument("--model", default=None)
    p.add_argument("--repair-rounds", type=int, default=2)
    p.set_defaults(fn=cmd_propose)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
