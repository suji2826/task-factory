"""Runs inside the task environment container (network disabled).

The factory mounts a job directory at /tf containing:
    job.json        {"test_dir": "tests", "test_cmd": "...", "feature_tests": [...]}
    tests/          feature test files
    solution.patch  reference implementation
    mutants.json    (mutants phase) [{"id", "file", "line", "replacement"}]
    f2p.json        (mutants phase) feature test ids that must catch mutants
    runtime/        this file + tf_report.py

usage: python /tf/runtime/tf_runner.py base|solved|mutants
(TF_ROOT / TF_APP override /tf and /app for the factory's local runner.)
Results are written to /tf/out/<phase>*.json.
"""

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

# Defaults match the Docker layout; the factory's local runner overrides them.
TF = Path(os.environ.get("TF_ROOT", "/tf"))
APP = Path(os.environ.get("TF_APP", "/app"))
OUT = TF / "out"


def sh(cmd, **kw):
    return subprocess.run(cmd, cwd=APP, capture_output=True, text=True, **kw)


def install_feature_tests(job):
    dest = APP / job["test_dir"]
    for name in job["feature_tests"]:
        shutil.copy(TF / "tests" / name, dest / name)


def apply_solution():
    proc = sh(["git", "apply", "--whitespace=nowarn", str(TF / "solution.patch")])
    if proc.returncode != 0:
        (OUT / "apply_error.txt").write_text(proc.stdout + proc.stderr)
        sys.exit(3)


def run_suite(job, report_name, extra_args=(), timeout=1800):
    env = dict(os.environ)
    env["TF_REPORT"] = str(OUT / report_name)
    env["PYTHONPATH"] = str(TF / "runtime") + os.pathsep + env.get("PYTHONPATH", "")
    cmd = shlex.split(job["test_cmd"]) + ["-p", "tf_report", *extra_args]
    proc = subprocess.run(
        cmd, cwd=APP, env=env, capture_output=True, text=True, timeout=timeout
    )
    (OUT / (report_name + ".log")).write_text(proc.stdout[-20000:] + proc.stderr[-5000:])
    return proc.returncode


def phase_mutants(job):
    mutants = json.loads((TF / "mutants.json").read_text())
    f2p = json.loads((TF / "f2p.json").read_text())
    results = []
    for m in mutants:
        path = APP / m["file"]
        original = path.read_text()
        lines = original.splitlines(keepends=True)
        lines[m["line"] - 1] = m["replacement"]
        path.write_text("".join(lines))
        try:
            env = dict(os.environ)
            env["PYTHONPATH"] = str(TF / "runtime") + os.pathsep + env.get("PYTHONPATH", "")
            env["TF_REPORT"] = str(OUT / "_mutant_run.json")
            cmd = shlex.split(job["test_cmd"]) + ["-x", "-p", "tf_report", *f2p]
            try:
                proc = subprocess.run(cmd, cwd=APP, env=env, capture_output=True,
                                      text=True, timeout=120)
                killed = proc.returncode != 0
                status = "killed" if killed else "survived"
            except subprocess.TimeoutExpired:
                killed, status = True, "killed (timeout)"
        finally:
            path.write_text(original)
        results.append({**m, "status": status, "killed": killed})
    (OUT / "mutants.json").write_text(json.dumps(results, indent=2))


def main():
    phase = sys.argv[1]
    OUT.mkdir(exist_ok=True)
    job = json.loads((TF / "job.json").read_text())

    if phase == "base":
        install_feature_tests(job)
        run_suite(job, "base.json")
    elif phase == "solved":
        apply_solution()
        install_feature_tests(job)
        run_suite(job, "solved.json")
        run_suite(job, "solved_rerun.json")  # flakiness check
    elif phase == "mutants":
        apply_solution()
        install_feature_tests(job)
        phase_mutants(job)
    else:
        sys.exit(f"unknown phase {phase}")


if __name__ == "__main__":
    main()
