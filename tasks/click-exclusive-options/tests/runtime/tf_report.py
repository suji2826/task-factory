"""Minimal pytest plugin: records one outcome per test node id.

Activated with ``-p tf_report`` (the directory containing this file must be on
PYTHONPATH). Writes JSON to the path in the TF_REPORT environment variable:

    {"tests/test_x.py::test_a": "passed", ...}

Outcomes: passed, failed, skipped, xfailed, xpassed, error.
No third-party dependencies, so it runs in any environment with pytest.
"""

import json
import os

_results = {}


def _set(nodeid, outcome):
    # A failure in any phase wins over an earlier pass.
    if _results.get(nodeid) in ("failed", "error"):
        return
    _results[nodeid] = outcome


def pytest_runtest_logreport(report):
    xfail = hasattr(report, "wasxfail")
    if report.when == "call":
        if xfail:
            _set(report.nodeid, "xpassed" if report.passed else "xfailed")
        elif report.passed:
            _set(report.nodeid, "passed")
        elif report.failed:
            _set(report.nodeid, "failed")
        else:
            _set(report.nodeid, "skipped")
    elif report.failed:
        _set(report.nodeid, "error")
    elif report.skipped and report.when == "setup":
        _set(report.nodeid, "xfailed" if xfail else "skipped")


def pytest_collectreport(report):
    if report.failed:
        _set(report.nodeid or "<collection>", "error")


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("TF_REPORT")
    if path:
        with open(path, "w") as f:
            json.dump(_results, f, indent=0, sort_keys=True)
