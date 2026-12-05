from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

_START = time.time()


def log(msg: str) -> None:
    print(f"[{time.time() - _START:7.1f}s] {msg}", file=sys.stderr, flush=True)


def run(cmd: list[str], cwd: Path | None = None, timeout: int = 900, check: bool = True,
        input: str | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, input=input
    )
    if check and proc.returncode != 0:
        raise RuntimeError(
            f"command failed ({proc.returncode}): {' '.join(cmd)}\n"
            f"--- stdout ---\n{proc.stdout[-4000:]}\n--- stderr ---\n{proc.stderr[-4000:]}"
        )
    return proc


def write_text(path: Path, text: str) -> None:
    """Write text with LF line endings on every host OS.

    Path.write_text() translates "\\n" to os.linesep, so on Windows it produced
    CRLF test.sh/solve.sh/Dockerfile files that fail in the Linux containers
    (bash: $'\\r': command not found). Generated artefacts must be byte-identical
    regardless of where the factory runs.
    """
    path.write_text(text, encoding="utf-8", newline="\n")


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(data, indent=2, sort_keys=False) + "\n")


def read_json(path: Path):
    return json.loads(path.read_text())
