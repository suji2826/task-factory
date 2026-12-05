"""Turns the JSON evidence into evidence/REPORT.md."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .util import write_text


def _load(path: Path):
    return json.loads(path.read_text()) if path.exists() else None


def write(evidence: Path) -> Path:
    fv = _load(evidence / "factory_validation.json")
    var = _load(evidence / "variation.json")
    harbor = _load(evidence / "harbor_summary.json")
    emu = _load(evidence / "harbor_emulation_summary.json")
    lines = ["# Validation report", ""]
    lines.append(f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M UTC} by `python -m taskfactory report`.")
    lines.append("")
    if fv:
        lines += [f"Repository: `{fv['repo']}` at `{fv['base_ref']}` = `{fv['base_commit']}`", ""]
        lines += ["## 1. Factory validation (per task)", "",
                  "| Task | Verdict | fail_to_pass | pass_to_pass | guard tests | flaky | mutants killed | mutation score |",
                  "|---|---|---|---|---|---|---|---|"]
        for r in fv["results"]:
            s = r["stats"]
            lines.append(
                f"| {r['spec_id']} | {'ACCEPTED' if r['ok'] else 'REJECTED'} | "
                f"{s.get('fail_to_pass', '-')} | {s.get('pass_to_pass', '-')} | "
                f"{s.get('feature_tests_passing_at_base_(guards)', '-')} | {s.get('flaky', '-')} | "
                f"{s.get('mutants_killed', '-')}/{s.get('mutants', '-')} | {s.get('mutation_score', '-')} |")
        lines.append("")
        lines.append("*fail_to_pass*: new tests that fail at the base commit and pass with the "
                     "reference patch. *pass_to_pass*: all tests that pass both before and after "
                     "(existing suite + feature 'guard' tests). Mutants are automatic small "
                     "breakages of the reference patch; a killed mutant was detected by the feature tests.")
        lines.append("")
        lines += ["## 2. Validation matrix (nop / oracle)", ""]
        for title, rows in (("Harbor 0.25 (`harbor run`)", harbor),
                            ("Harbor emulation (task's own solve.sh/test.sh, no Docker)", emu)):
            if not rows:
                continue
            lines += [f"### {title}", "", "| Task | nop reward (expect 0.0) | oracle reward (expect 1.0) | Result |",
                      "|---|---|---|---|"]
            for row in rows:
                lines.append(f"| {row['task']} | {row['nop']['reward']} | {row['oracle']['reward']} | "
                             f"{'PASS' if row['ok'] else 'FAIL'} |")
            lines.append("")
        lines += ["## 3. Surviving mutants", ""]
        any_surv = False
        for r in fv["results"]:
            for m in r.get("mutants", []):
                if not m["killed"]:
                    any_surv = True
                    lines.append(f"- **{r['spec_id']}** {m['id']} `{m['file']}:{m['line']}` "
                                 f"({m['operator']}): `{m['original'].strip()}`")
        if not any_surv:
            lines.append("None.")
        lines += ["", "See `evidence/MANUAL_FIXES.md` for the equivalence analysis of each survivor.", ""]
    if var:
        lines += ["## 4. Task variation", "",
                  f"Distinct categories: **{var['distinct_categories']}**; overall: "
                  f"**{'PASS' if var['ok'] else 'FAIL'}** (limits: code-footprint Jaccard <= "
                  f"{var['limits']['footprint_jaccard']}, instruction 3-gram Jaccard <= "
                  f"{var['limits']['instruction_jaccard']}).", "",
                  "| Task A | Task B | footprint overlap | instruction overlap |", "|---|---|---|---|"]
        for p in var["pairs"]:
            lines.append(f"| {p['a']} | {p['b']} | {p['footprint_jaccard']} | {p['instruction_jaccard']} |")
        lines.append("")
    out = evidence / "REPORT.md"
    write_text(out, "\n".join(lines) + "\n")
    return out
