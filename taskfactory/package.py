"""Writes a validated spec as a Harbor 0.25 task package.

<task>/
  instruction.md            the only file the evaluated agent sees
  task.toml                 Harbor config + repo/commit/licence metadata
  environment/Dockerfile    repo checked out at base_commit, deps installed
  solution/solve.sh         oracle: applies solution.patch
  solution/solution.patch   reference implementation
  tests/test.sh             verifier entry point -> /logs/verifier/reward.txt
  tests/fail_to_pass.json   feature tests (SWE-bench style)
  tests/pass_to_pass.json   regression tests (SWE-bench style)
  tests/feature/*.py        hidden feature tests
  tests/runtime/*.py        result recorder + reward calculator
  validation/               evidence produced by the factory (not used by Harbor)
"""

from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

from .environment import dockerfile
from .profiles import RepoProfile
from .util import write_json, write_text
from .validate import RUNTIME, Result, Spec

ORG = "infinity-loopers"


def _toml_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def task_toml(spec: Spec, profile: RepoProfile, commit: str, tag: str, res: Result,
              factory_version: str) -> str:
    # No [verifier] network_mode override: the verifier inherits [environment]'s
    # policy. A "public" agent phase followed by a "no-network" verifier needs
    # Harbor's runtime egress control (nftables CONFIG_NFT_FIB_INET in the Docker
    # host kernel). Docker Desktop's WSL2/VM kernels lack it, and Harbor then
    # refuses the task before it runs (reward None). The tests' independence
    # from the network is proven instead by the factory's own validation, which
    # runs every phase with `docker run --network none`.
    m = spec.meta
    kw = ", ".join(_toml_str(k) for k in
                   ["feature-development", profile.name, profile.language, m["category"]])
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    stats = res.stats
    return f"""schema_version = "1.4"
artifacts = []

[task]
name = {_toml_str(f"{ORG}/{spec.id}")}
version = "1.0.0"
description = {_toml_str(m["title"])}
authors = []
keywords = [{kw}]

[metadata]
repo = {_toml_str(profile.github)}
repo_url = {_toml_str(f"https://github.com/{profile.github}")}
base_commit = {_toml_str(commit)}
base_ref = {_toml_str(tag)}
license = {_toml_str(profile.license)}
language = {_toml_str(profile.language)}
test_runner = {_toml_str(profile.test_runner)}
task_type = "feature-development"
category = {_toml_str(m["category"])}
interaction = {_toml_str(m.get("interaction", ""))}
difficulty = {_toml_str(m.get("difficulty", "medium"))}
fail_to_pass_count = {stats.get("fail_to_pass", 0)}
pass_to_pass_count = {stats.get("pass_to_pass", 0)}
mutation_score = {stats.get("mutation_score", 0.0)}
generated_by = {_toml_str(m.get("generated_by", "taskfactory"))}
factory_version = {_toml_str(factory_version)}
generated_at = {_toml_str(now)}

[verifier]
timeout_sec = 900.0
environment_mode = "shared"
collect = []

[verifier.env]

[agent]
timeout_sec = 3600.0

[environment]
network_mode = "public"
build_timeout_sec = 1200.0
os = "linux"
cpus = 1
memory_mb = 2048
mcp_servers = []

[environment.env]

[solution.env]
"""


def test_sh(spec: Spec, profile: RepoProfile, commit: str) -> str:
    return f"""#!/bin/bash
# Verifier for {spec.id}. Runs in /app after the agent (or the oracle) has finished.
# Reward: 0.0 if any pass_to_pass test fails; else share of fail_to_pass tests passing.
set -uo pipefail
mkdir -p /logs/verifier
cd /app

# 1. Restore the repository's own tests so they cannot be edited away.
git checkout -q {commit} -- {profile.test_dir}/ || echo "warning: could not restore {profile.test_dir}/"

# 2. Install the hidden feature tests.
cp /tests/feature/test_*.py /app/{profile.test_dir}/

# 3. Run the whole suite once, recording one outcome per test id.
PYTHONPATH="/tests/runtime${{PYTHONPATH:+:$PYTHONPATH}}" TF_REPORT=/logs/verifier/results.json \\
  {profile.test_cmd} -p tf_report > /logs/verifier/pytest.log 2>&1
echo "pytest exit code: $?" >> /logs/verifier/pytest.log

# 4. Score against the SWE-bench style lists.
python /tests/runtime/compute_reward.py /logs/verifier/results.json \\
  /tests/fail_to_pass.json /tests/pass_to_pass.json /logs/verifier
"""


SOLVE_SH = """#!/bin/bash
# Oracle: apply the reference implementation to the repository.
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch
git status --short
"""


def write_task(spec: Spec, res: Result, profile: RepoProfile, commit: str, tag: str,
               out_root: Path, factory_version: str, logs_dir: Path | None = None) -> Path:
    dest = out_root / spec.id
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "environment").mkdir(parents=True)
    (dest / "solution").mkdir()
    (dest / "tests" / "feature").mkdir(parents=True)
    (dest / "tests" / "runtime").mkdir()

    write_text(dest / "instruction.md", spec.instruction)
    write_text(dest / "task.toml", task_toml(spec, profile, commit, tag, res, factory_version))
    write_text(dest / "environment" / "Dockerfile", dockerfile(profile, commit))

    shutil.copy(spec.patch_path, dest / "solution" / "solution.patch")
    write_text(dest / "solution" / "solve.sh", SOLVE_SH)

    for tf in spec.test_files:
        shutil.copy(tf, dest / "tests" / "feature" / tf.name)
    for f in ("tf_report.py", "compute_reward.py"):
        shutil.copy(RUNTIME / f, dest / "tests" / "runtime" / f)
    write_text(dest / "tests" / "test.sh", test_sh(spec, profile, commit))
    write_json(dest / "tests" / "fail_to_pass.json", res.fail_to_pass)
    write_json(dest / "tests" / "pass_to_pass.json", res.pass_to_pass)

    for script in (dest / "solution" / "solve.sh", dest / "tests" / "test.sh"):
        script.chmod(0o755)

    val = dest / "validation"
    val.mkdir()
    write_json(val / "factory_validation.json", res.to_json())
    if logs_dir and logs_dir.exists():
        for f in sorted(logs_dir.glob("*.log")):
            shutil.copy(f, val / f.name)
    return dest
