"""Host-side git operations: local clone, base-commit verification, worktrees,
and the "feature must not exist upstream" check."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from .profiles import RepoProfile
from .util import log, run

FULL_SHA = re.compile(r"^[0-9a-f]{40}$")


def ensure_clone(profile: RepoProfile, repo_path: Path | None, cache: Path) -> Path:
    """Return a local clone. Uses --repo if given, otherwise clones into the cache."""
    if repo_path is not None:
        if not (repo_path / ".git").exists():
            raise SystemExit(f"{repo_path} is not a git repository")
        return repo_path
    dest = cache / f"{profile.name}-clone"
    if not (dest / ".git").exists():
        log(f"cloning https://github.com/{profile.github} into {dest}")
        cache.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "-q", f"https://github.com/{profile.github}.git", str(dest)],
            timeout=600)
    return dest


def resolve_commit(clone: Path, ref: str) -> str:
    """Resolve a tag/branch/sha to the full 40-char *commit* hash (tags are peeled)."""
    sha = run(["git", "rev-parse", f"{ref}^{{commit}}"], cwd=clone).stdout.strip()
    if not FULL_SHA.match(sha):
        raise SystemExit(f"could not resolve {ref!r} to a commit")
    return sha


def describe(clone: Path, sha: str) -> str:
    proc = run(["git", "describe", "--tags", "--exact-match", sha], cwd=clone, check=False)
    return proc.stdout.strip() or sha[:12]


def make_worktree(clone: Path, sha: str, dest: Path) -> Path:
    if dest.exists():
        run(["git", "worktree", "remove", "--force", str(dest)], cwd=clone, check=False)
        shutil.rmtree(dest, ignore_errors=True)
    run(["git", "worktree", "prune"], cwd=clone)
    run(["git", "worktree", "add", "-q", "--detach", str(dest), sha], cwd=clone)
    return dest


def apply_patch(worktree: Path, patch: Path) -> None:
    run(["git", "apply", "--whitespace=nowarn", str(patch)], cwd=worktree)


def check_patch_applies(worktree: Path, patch: Path) -> tuple[bool, str]:
    proc = run(["git", "apply", "--check", "--whitespace=nowarn", str(patch)],
               cwd=worktree, check=False)
    return proc.returncode == 0, proc.stderr


def upstream_source(profile: RepoProfile, cache: Path, refresh: bool = False) -> Path | None:
    """Shallow clone of upstream default branch (best effort; None if offline)."""
    dest = cache / f"{profile.name}-upstream"
    if refresh and dest.exists():
        shutil.rmtree(dest)
    if not dest.exists():
        proc = run(["git", "clone", "-q", "--depth", "1",
                    f"https://github.com/{profile.github}.git", str(dest)],
                   check=False, timeout=600)
        if proc.returncode != 0:
            log("upstream clone failed (offline?) - novelty check skipped")
            return None
    return dest


def symbol_in_upstream(upstream: Path, profile: RepoProfile, symbol: str) -> list[str]:
    """Return 'file:line' hits of a new public symbol in upstream library source."""
    hits = []
    pattern = re.compile(rf"\b{re.escape(symbol)}\b")
    for path in sorted((upstream / profile.source_dir).rglob("*.py")):
        for no, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            code = line.split("#", 1)[0]
            if pattern.search(code):
                hits.append(f"{path.relative_to(upstream)}:{no}")
    return hits


def upstream_head(upstream: Path) -> str:
    return run(["git", "rev-parse", "HEAD"], cwd=upstream).stdout.strip()
