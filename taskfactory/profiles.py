"""Repository profiles: everything the factory needs to know about a target repo.

Only pallets/click is fully wired up (it is the repository this submission
targets), but the profile abstraction keeps the pipeline language-agnostic:
a profile says how to build the environment image and how to run tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RepoProfile:
    name: str                 # short key used on the CLI
    github: str               # owner/repo
    language: str
    license: str
    source_dir: str           # where library source lives (for analysis/mutation)
    test_dir: str             # where feature tests are placed
    base_image: str
    system_packages: tuple[str, ...]
    install_cmd: str          # run inside /app after checkout
    test_cmd: str             # runs the full suite; extra pytest args are appended
    test_runner: str
    # Local runner (no Docker): directories put on PYTHONPATH so the worktree's
    # copy of the library is imported instead of any installed one.
    local_pythonpath: tuple[str, ...] = ("src",)
    import_check: str = "import click"
    extra: dict = field(default_factory=dict)


CLICK = RepoProfile(
    name="click",
    github="pallets/click",
    language="python",
    license="BSD-3-Clause",
    source_dir="src/click",
    test_dir="tests",
    base_image="python:3.12-slim",
    system_packages=("git",),
    # pytest 8.4.2: click 8.3.3's suite runs with filterwarnings=error and
    # pytest 9.1+ emits a PytestRemovedIn10Warning during collection.
    install_cmd='pip install --no-cache-dir -e . "pytest==8.4.2"',
    test_cmd="python -m pytest -p no:cacheprovider -q",
    test_runner="pytest",
)

PROFILES = {CLICK.name: CLICK}


def get_profile(name: str) -> RepoProfile:
    try:
        return PROFILES[name]
    except KeyError:
        raise SystemExit(f"Unknown repo profile {name!r}. Known: {sorted(PROFILES)}")
