"""Runs the official validation matrix on built task packages.

  nop    : harbor run -p <task> -a nop    -k 1 -o <out> --no-delete -y   -> expect 0.0
  oracle : harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y   -> expect 1.0

`emulate_all` replays the same matrix without Docker/Harbor by running the
task's own solution/solve.sh and tests/test.sh with Harbor's container paths
(/app, /tests, /solution, /logs/verifier) mapped onto a fresh git worktree.
It needs root (to create those paths) and exists for machines where Docker
image pulls are unavailable; the real `harbor` check is authoritative.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

from . import repo
from .util import log

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def _rewards_from(out_dir: Path) -> list[float | None]:
    rewards: list[float | None] = []
    for result in sorted(out_dir.rglob("result.json")):
        try:
            data = json.loads(result.read_text())
        except ValueError:
            continue
        if "verifier_result" not in data and "trial_name" not in data:
            continue  # job-level result
        vr = data.get("verifier_result") or {}
        r = (vr.get("rewards") or {}).get("reward")
        rewards.append(None if r is None else float(r))
    return rewards


def check_task(task: Path, out_root: Path, harbor_bin: str) -> dict:
    row = {"task": task.name, "mode": "harbor", "ok": True}
    for agent, expected in EXPECTED.items():
        out = out_root / task.name / agent
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        cmd = [harbor_bin, "run", "-p", str(task), "-a", agent, "-k", "1",
               "-o", str(out), "--no-delete", "-y"]
        log(f"[{task.name}] {' '.join(cmd)}")
        t0 = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
        (out / "harbor_stdout.log").write_text(proc.stdout + "\n" + proc.stderr)
        rewards = _rewards_from(out)
        reward = rewards[0] if rewards else None
        ok = reward is not None and abs(reward - expected) < 1e-9
        row[agent] = {"reward": reward, "expected": expected, "ok": ok,
                      "seconds": round(time.time() - t0, 1), "exit_code": proc.returncode}
        row["ok"] = row["ok"] and ok
        log(f"[{task.name}] {agent}: reward={reward} expected={expected} "
            f"{'OK' if ok else 'MISMATCH'}")
    return row


def check_all(tasks: list[Path], out_root: Path, harbor_bin: str) -> list[dict]:
    return [check_task(t, out_root, harbor_bin) for t in tasks]


# --------------------------------------------------------------------------
# Harbor emulation (no Docker)
# --------------------------------------------------------------------------

HARBOR_PATHS = ("/app", "/tests", "/solution", "/logs")


def _reset_paths() -> None:
    for p in HARBOR_PATHS:
        path = Path(p)
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.exists():
            shutil.rmtree(path)


def emulate_task(task: Path, clone: Path, python: str, out_root: Path,
                 pythonpath: tuple[str, ...]) -> dict:
    meta = tomllib.loads((task / "task.toml").read_text())["metadata"]
    commit = meta["base_commit"]
    row = {"task": task.name, "mode": "harbor-emulation", "ok": True}
    for agent, expected in EXPECTED.items():
        _reset_paths()
        wt = repo.make_worktree(clone, commit, out_root / "_worktrees" / f"{task.name}-{agent}")
        os.symlink(wt, "/app")
        shutil.copytree(task / "tests", "/tests")
        Path("/logs/verifier").mkdir(parents=True)
        env = dict(os.environ)
        env["PATH"] = os.path.dirname(os.path.abspath(python)) + os.pathsep + env["PATH"]
        env["PYTHONPATH"] = os.pathsep.join(f"/app/{p}" for p in pythonpath)
        logs = []
        if agent == "oracle":
            shutil.copytree(task / "solution", "/solution")
            p = subprocess.run(["bash", "/solution/solve.sh"], capture_output=True,
                               text=True, env=env, cwd="/app")
            logs.append(f"$ solve.sh (exit {p.returncode})\n{p.stdout}{p.stderr}")
        p = subprocess.run(["bash", "/tests/test.sh"], capture_output=True, text=True,
                           env=env, cwd="/app", timeout=1800)
        logs.append(f"$ test.sh (exit {p.returncode})\n{p.stdout}{p.stderr}")
        reward_file = Path("/logs/verifier/reward.txt")
        reward = float(reward_file.read_text()) if reward_file.exists() else None
        dest = out_root / task.name / agent
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree("/logs/verifier", dest)
        (dest / "emulation.log").write_text("\n".join(logs))
        ok = reward is not None and abs(reward - expected) < 1e-9
        row[agent] = {"reward": reward, "expected": expected, "ok": ok}
        row["ok"] = row["ok"] and ok
        log(f"[{task.name}] emulated {agent}: reward={reward} expected={expected} "
            f"{'OK' if ok else 'MISMATCH'}")
    _reset_paths()
    return row
