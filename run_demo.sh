#!/bin/bash
# End-to-end demo used in the walkthrough video.
set -euo pipefail
cd "$(dirname "$0")"
echo "== 1. unit tests of the factory";            python -m pytest -q tests
echo "== 2. build: validate in Docker + package";  python -m taskfactory build
echo "== 3. Harbor validation matrix";             python -m taskfactory harbor
echo "== 4. report";                               python -m taskfactory report
cat evidence/REPORT.md
