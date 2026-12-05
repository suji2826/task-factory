"""Automatic mutation testing for generated tasks.

Mutants are generated only on lines *added* by the reference solution, so
they model "an almost-correct implementation of this feature". A good task's
feature tests should fail on (kill) most of them. Every mutant is
syntax-checked with ``compile`` before it is used.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass
from pathlib import Path

# (name, pattern, replacement); applied one occurrence at a time.
OPERATORS: list[tuple[str, str, str]] = [
    ("cmp <= -> <", r" <= ", " < "),
    ("cmp >= -> >", r" >= ", " > "),
    ("cmp < -> <=", r" < ", " <= "),
    ("cmp > -> >=", r" > ", " >= "),
    ("cmp == -> !=", r" == ", " != "),
    ("cmp != -> ==", r" != ", " == "),
    ("is None -> is not None", r" is None\b", " is not None"),
    ("is not None -> is None", r" is not None\b", " is None"),
    ("not in -> in", r" not in ", " in "),
    ("and -> or", r" and ", " or "),
    ("or -> and", r" or ", " and "),
    ("drop not", r"\bif not ", "if "),
    ("True -> False", r"\bTrue\b", "False"),
    ("False -> True", r"\bFalse\b", "True"),
    ("+1 -> +0", r"\+= 1\b", "+= 0"),
    ("max -> min", r"\bmax\(", "min("),
    ("break -> continue", r"\bbreak\b", "continue"),
    ("return value -> return None", r"\breturn (?!None\b)\S.*$", "return None"),
    ("string literal emptied", r'"[^"\\{}]{3,}"', '""'),
]

SKIP_LINE = re.compile(r"^\s*(#|\"\"\"|'''|def |class |@|from |import |:param|\.\.)")


@dataclass
class Mutant:
    id: str
    file: str
    line: int
    operator: str
    original: str
    replacement: str

    def to_json(self) -> dict:
        return self.__dict__.copy()


def added_lines(patch_text: str) -> dict[str, list[int]]:
    """Map file path -> line numbers (in the patched file) added by the patch."""
    result: dict[str, list[int]] = {}
    current = None
    new_line = 0
    for raw in patch_text.splitlines():
        if raw.startswith("+++ "):
            path = raw[4:].strip()
            current = path[2:] if path.startswith("b/") else path
            result.setdefault(current, [])
        elif raw.startswith("@@"):
            m = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
            new_line = int(m.group(1))
        elif current is None or raw.startswith("--- "):
            continue
        elif raw.startswith("+"):
            result[current].append(new_line)
            new_line += 1
        elif raw.startswith("-"):
            pass
        elif raw.startswith("\\"):
            pass
        else:
            new_line += 1
    return result


def _compiles(source: str, filename: str) -> bool:
    try:
        compile(source, filename, "exec")
        return True
    except SyntaxError:
        return False


def generate(solved_root: Path, patch_text: str, limit: int = 30, seed: int = 7) -> list[Mutant]:
    candidates: list[Mutant] = []
    for rel, line_numbers in added_lines(patch_text).items():
        if not rel.endswith(".py") or "/tests/" in f"/{rel}" or rel.startswith("tests/"):
            continue
        path = solved_root / rel
        source = path.read_text()
        lines = source.splitlines(keepends=True)
        in_docstring = False
        for idx, line in enumerate(lines, start=1):
            if line.count('"""') % 2 == 1:
                in_docstring = not in_docstring
                continue
            if in_docstring or idx not in line_numbers or SKIP_LINE.match(line):
                continue
            for name, pattern, repl in OPERATORS:
                for m in re.finditer(pattern, line):
                    mutated = line[: m.start()] + re.sub(pattern, repl, m.group(0)) + line[m.end():]
                    if not mutated.endswith("\n"):
                        mutated += "\n"
                    if mutated == line:
                        continue
                    new_source = "".join(lines[: idx - 1] + [mutated] + lines[idx:])
                    if not _compiles(new_source, rel):
                        continue
                    candidates.append(Mutant("", rel, idx, name, line.rstrip("\n"), mutated))
            # statement deletion: replace a complete one-line statement with `pass`
            stripped = line.strip()
            if stripped and not stripped.endswith((":", ",", "(", "[", "{", "\\")):
                indent = line[: len(line) - len(line.lstrip())]
                mutated = f"{indent}pass\n"
                new_source = "".join(lines[: idx - 1] + [mutated] + lines[idx:])
                if _compiles(new_source, rel) and not stripped.startswith(("return", "pass")):
                    candidates.append(Mutant("", rel, idx, "delete statement", stripped, mutated))

    # Deterministic sampling that keeps operator diversity.
    rng = random.Random(seed)
    rng.shuffle(candidates)
    by_op: dict[str, list[Mutant]] = {}
    for c in candidates:
        by_op.setdefault(c.operator, []).append(c)
    chosen: list[Mutant] = []
    while len(chosen) < limit and any(by_op.values()):
        for op in sorted(by_op):
            if by_op[op] and len(chosen) < limit:
                chosen.append(by_op[op].pop())
    chosen.sort(key=lambda m: (m.file, m.line, m.operator))
    for i, m in enumerate(chosen, start=1):
        m.id = f"M{i:02d}"
    return chosen
