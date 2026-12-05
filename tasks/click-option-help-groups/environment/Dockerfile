FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    GIT_TERMINAL_PROMPT=0

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Check out pallets/click at the recorded base commit (no upstream changes after it).
WORKDIR /app
RUN git init -q . \
    && git remote add origin https://github.com/pallets/click.git \
    && git fetch -q --depth 1 origin c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0 \
    && git checkout -q FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "c06d2d0a6aee6bcc50bd8257be2a4a592f4e75d0" \
    && git config --global user.email "task@factory.local" \
    && git config --global user.name "task-factory"

RUN pip install --no-cache-dir -e . "pytest==8.4.2"

# Sanity check: the untouched repository must import cleanly.
RUN python -c "import click"
