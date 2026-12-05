"""Checks that the produced tasks are substantively different.

Three independent signals, all computed from the task artefacts:
  1. category: every task must have a distinct feature category;
  2. code footprint: Jaccard overlap of the (file, enclosing symbol) pairs the
     reference patches touch;
  3. requirement text: Jaccard overlap of instruction word 3-grams
     (catches "same task, reworded").
"""

from __future__ import annotations

import itertools
import re

FOOTPRINT_LIMIT = 0.5
TEXT_LIMIT = 0.25


def footprint(patch_text: str) -> set[str]:
    touched: set[str] = set()
    current = None
    for line in patch_text.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("@@") and current:
            ctx = line.split("@@")[-1].strip()
            m = re.search(r"(?:def|class)\s+(\w+)", ctx)
            touched.add(f"{current}::{m.group(1) if m else '<module>'}")
        elif line.startswith("+") and not line.startswith("+++") and current:
            m = re.match(r"\+\s*(?:def|class)\s+(\w+)", line)
            if m:
                touched.add(f"{current}::{m.group(1)}")
    return touched


def shingles(text: str, n: int = 3) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z_]+", text.lower())
    return {tuple(words[i:i + n]) for i in range(len(words) - n + 1)}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def analyse(tasks: list[dict]) -> dict:
    """tasks: [{"id", "category", "patch", "instruction"}]"""
    pairs = []
    ok = True
    cats = [t["category"] for t in tasks]
    dup_cats = sorted({c for c in cats if cats.count(c) > 1})
    if dup_cats:
        ok = False
    for a, b in itertools.combinations(tasks, 2):
        fp = jaccard(footprint(a["patch"]), footprint(b["patch"]))
        tx = jaccard(shingles(a["instruction"]), shingles(b["instruction"]))
        pair_ok = fp <= FOOTPRINT_LIMIT and tx <= TEXT_LIMIT
        ok = ok and pair_ok
        pairs.append({"a": a["id"], "b": b["id"], "footprint_jaccard": round(fp, 3),
                      "instruction_jaccard": round(tx, 3), "ok": pair_ok})
    return {
        "ok": ok,
        "distinct_categories": len(set(cats)),
        "duplicate_categories": dup_cats,
        "limits": {"footprint_jaccard": FOOTPRINT_LIMIT, "instruction_jaccard": TEXT_LIMIT},
        "footprints": {t["id"]: sorted(footprint(t["patch"])) for t in tasks},
        "pairs": pairs,
    }
