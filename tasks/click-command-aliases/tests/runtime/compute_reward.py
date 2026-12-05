"""Computes the task reward from a tf_report JSON file.

Rules (from the hackathon spec):
  * any pass_to_pass (regression) test not passing  -> reward 0.0
  * all fail_to_pass (feature) tests passing         -> reward 1.0
  * otherwise                                        -> share of passing feature tests
A test that is missing from the report counts as not passing.

usage: compute_reward.py <results.json> <fail_to_pass.json> <pass_to_pass.json> <out_dir>
Writes <out_dir>/reward.txt and <out_dir>/reward_details.json.
"""

import json
import sys
from pathlib import Path


def main() -> int:
    results_path, f2p_path, p2p_path, out_dir = sys.argv[1:5]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    f2p = json.loads(Path(f2p_path).read_text())
    p2p = json.loads(Path(p2p_path).read_text())

    try:
        results = json.loads(Path(results_path).read_text())
    except (OSError, ValueError) as exc:  # pytest crashed before writing results
        print(f"no test results: {exc}", file=sys.stderr)
        results = {}

    f2p_passed = [t for t in f2p if results.get(t) == "passed"]
    p2p_failed = [t for t in p2p if results.get(t) != "passed"]

    if p2p_failed:
        reward = 0.0
    elif not f2p:
        reward = 0.0
    else:
        reward = round(len(f2p_passed) / len(f2p), 4)

    details = {
        "reward": reward,
        "fail_to_pass_total": len(f2p),
        "fail_to_pass_passed": len(f2p_passed),
        "fail_to_pass_failing": [t for t in f2p if t not in f2p_passed],
        "pass_to_pass_total": len(p2p),
        "pass_to_pass_failed": p2p_failed[:200],
        "pass_to_pass_failed_count": len(p2p_failed),
    }
    (out / "reward.txt").write_text(f"{reward}\n")
    (out / "reward_details.json").write_text(json.dumps(details, indent=2) + "\n")
    print(json.dumps({k: v for k, v in details.items() if not isinstance(v, list)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
