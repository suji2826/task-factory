"""Builds the task environment Dockerfile and the validation image.

The *same* Dockerfile text is written into every task package's
``environment/`` folder and used by the factory for validation, so what the
factory validates is exactly what Harbor will run.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

from .profiles import RepoProfile
from .util import log, run, write_text


def dockerfile(profile: RepoProfile, commit: str) -> str:
    pkgs = " ".join(profile.system_packages)
    return f"""FROM {profile.base_image}

ENV PYTHONDONTWRITEBYTECODE=1 \\
    PIP_DISABLE_PIP_VERSION_CHECK=1 \\
    GIT_TERMINAL_PROMPT=0

RUN apt-get update \\
    && apt-get install -y --no-install-recommends {pkgs} ca-certificates \\
    && rm -rf /var/lib/apt/lists/*

# Check out {profile.github} at the recorded base commit (no upstream changes after it).
WORKDIR /app
RUN git init -q . \\
    && git remote add origin https://github.com/{profile.github}.git \\
    && git fetch -q --depth 1 origin {commit} \\
    && git checkout -q FETCH_HEAD \\
    && test "$(git rev-parse HEAD)" = "{commit}" \\
    && git config --global user.email "task@factory.local" \\
    && git config --global user.name "task-factory"

RUN {profile.install_cmd}

# Sanity check: the untouched repository must import cleanly.
RUN python -c "{profile.import_check}"
"""


def image_tag(profile: RepoProfile, commit: str) -> str:
    digest = hashlib.sha256(dockerfile(profile, commit).encode()).hexdigest()[:10]
    return f"taskfactory/{profile.name}:{commit[:12]}-{digest}"


def ensure_image(profile: RepoProfile, commit: str, build_dir: Path) -> str:
    tag = image_tag(profile, commit)
    probe = subprocess.run(
        ["docker", "image", "inspect", tag], capture_output=True, text=True
    )
    if probe.returncode == 0:
        log(f"environment image {tag} already built")
        return tag

    build_dir.mkdir(parents=True, exist_ok=True)
    write_text(build_dir / "Dockerfile", dockerfile(profile, commit))
    log(f"building environment image {tag} ...")
    run(["docker", "build", "-q", "-t", tag, str(build_dir)], timeout=1800)
    return tag
