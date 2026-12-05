#!/bin/bash
# Verifier for click-prompt-max-attempts. Runs in /app after the agent (or the oracle) has finished.
# Reward: 0.0 if any pass_to_pass test fails; else share of fail_to_pass tests passing.
set -uo pipefail
mkdir -p /logs/verifier
cd /app

# 1. Restore the repository's own tests so they cannot be edited away.
git checkout -q c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0 -- tests/ || echo "warning: could not restore tests/"

# 2. Install the hidden feature tests.
cp /tests/feature/test_*.py /app/tests/

# 3. Run the whole suite once, recording one outcome per test id.
PYTHONPATH="/tests/runtime${PYTHONPATH:+:$PYTHONPATH}" TF_REPORT=/logs/verifier/results.json \
  python -m pytest -p no:cacheprovider -q -p tf_report > /logs/verifier/pytest.log 2>&1
echo "pytest exit code: $?" >> /logs/verifier/pytest.log

# 4. Score against the SWE-bench style lists.
python /tests/runtime/compute_reward.py /logs/verifier/results.json \
  /tests/fail_to_pass.json /tests/pass_to_pass.json /logs/verifier
