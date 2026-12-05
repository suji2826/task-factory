"""Unit tests for the factory itself (no Docker, no network): python -m pytest tests"""

import json
import subprocess
import sys
from pathlib import Path

from taskfactory import mutate, variation

ROOT = Path(__file__).resolve().parent.parent
REWARD = ROOT / "taskfactory" / "runtime" / "compute_reward.py"

PATCH = """diff --git a/src/pkg/mod.py b/src/pkg/mod.py
--- a/src/pkg/mod.py
+++ b/src/pkg/mod.py
@@ -1,3 +1,6 @@ def f(x):
 def f(x):
-    return x
+    if x > 1 and x is not None:
+        return x + 1
+    return 0
+
 VALUE = 1
"""


def _reward(tmp_path, results, f2p, p2p):
    for name, data in (("r.json", results), ("f.json", f2p), ("p.json", p2p)):
        (tmp_path / name).write_text(json.dumps(data))
    subprocess.run([sys.executable, str(REWARD), str(tmp_path / "r.json"),
                    str(tmp_path / "f.json"), str(tmp_path / "p.json"), str(tmp_path)],
                   check=True, capture_output=True)
    return float((tmp_path / "reward.txt").read_text())


def test_reward_all_pass(tmp_path):
    assert _reward(tmp_path, {"a": "passed", "b": "passed", "c": "passed"}, ["a", "b"], ["c"]) == 1.0


def test_reward_partial(tmp_path):
    assert _reward(tmp_path, {"a": "passed", "b": "failed", "c": "passed"}, ["a", "b"], ["c"]) == 0.5


def test_reward_regression_zeroes(tmp_path):
    assert _reward(tmp_path, {"a": "passed", "b": "passed", "c": "failed"}, ["a", "b"], ["c"]) == 0.0


def test_reward_missing_results_counts_as_failure(tmp_path):
    assert _reward(tmp_path, {"c": "passed"}, ["a"], ["c"]) == 0.0
    (tmp_path / "r.json").unlink()
    subprocess.run([sys.executable, str(REWARD), str(tmp_path / "r.json"),
                    str(tmp_path / "f.json"), str(tmp_path / "p.json"), str(tmp_path)], check=True)
    assert float((tmp_path / "reward.txt").read_text()) == 0.0


def test_added_lines():
    assert mutate.added_lines(PATCH) == {"src/pkg/mod.py": [2, 3, 4, 5]}


def test_mutants_compile_and_cover_operators(tmp_path):
    src = tmp_path / "src" / "pkg"
    src.mkdir(parents=True)
    (src / "mod.py").write_text("def f(x):\n    if x > 1 and x is not None:\n"
                                "        return x + 1\n    return 0\n\nVALUE = 1\n")
    mutants = mutate.generate(tmp_path, PATCH)
    ops = {m.operator for m in mutants}
    assert {"cmp > -> >=", "and -> or", "is not None -> is None"} <= ops
    for m in mutants:
        lines = (src / "mod.py").read_text().splitlines(keepends=True)
        lines[m.line - 1] = m.replacement
        compile("".join(lines), "mod.py", "exec")


def test_variation_flags_duplicates():
    t = {"id": "a", "category": "x", "patch": PATCH, "instruction": "add a new option to the command line tool"}
    u = dict(t, id="b")
    result = variation.analyse([t, u])
    assert not result["ok"]
    assert result["duplicate_categories"] == ["x"]


def test_shipped_specs_are_distinct():
    import tomllib
    cats = [tomllib.loads(p.read_text())["category"] for p in (ROOT / "specs").glob("*/spec.toml")]
    assert len(cats) >= 5 and len(cats) == len(set(cats))


def test_packaged_files_use_lf_line_endings(tmp_path):
    """Packages run in Linux containers: no CRLF even when built on Windows."""
    from taskfactory import package
    from taskfactory.profiles import CLICK
    from taskfactory.validate import Result, load_spec

    spec = load_spec(ROOT / "specs" / "click-duration-type")
    res = Result(spec.id, fail_to_pass=["tests/a.py::t"], pass_to_pass=["tests/b.py::t"])
    dest = package.write_task(spec, res, CLICK, "0" * 40, "8.3.3", tmp_path, "test")
    files = [p for p in dest.rglob("*") if p.is_file()]
    assert any(p.name == "test.sh" for p in files)
    crlf = [str(p.relative_to(dest)) for p in files if b"\r" in p.read_bytes()]
    assert crlf == []
