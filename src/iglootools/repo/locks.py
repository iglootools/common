"""
Regenerate a project's lock files: mise.lock, uv.lock and pnpm-lock.yaml.

Each lock is regenerated in place, by its own tool, with the guards the shared Renovate
lock regenerator applies on CI, so a lock made on a laptop is the one CI would make:

- `mise lock` runs without MISE_PYTHON_VERSION, which it honours, so an interpreter
  chosen through the environment is not locked in place of the committed pin
  (mise.md › Check `mise.lock` in a scratch copy).
- uv and pnpm run by the path `mise which` gives, not through `mise exec`, which would
  start the project's `[deps]` auto-sync and install what locking does not need.
- uv locks on mise's Python, never one it downloads (python-tooling.md).
- pnpm writes only its lock (`--lockfile-only`), installing nothing.
"""

import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

DEPENDENCY_LOCKS = ".mise/locks"
"""Where mise locks an npm tool's dependency tree, which mise.lock pins by digest."""


class Lock(StrEnum):
    """A lock file a project can have, by the tool that writes it."""

    MISE = "mise"
    UV = "uv"
    PNPM = "pnpm"


@dataclass(frozen=True)
class LockFiles:
    """What a lock is made from, and the files that regenerating it may change."""

    manifest: str
    written: tuple[str, ...]


FILES = {
    Lock.MISE: LockFiles("mise.toml", ("mise.lock", DEPENDENCY_LOCKS)),
    Lock.UV: LockFiles("pyproject.toml", ("uv.lock",)),
    Lock.PNPM: LockFiles("package.json", ("pnpm-lock.yaml",)),
}


def lock_command(lock: Lock, tool: str, extra: Sequence[str] = ()) -> list[str]:
    """Return the command regenerating *lock* with the *tool* binary, plus *extra*."""
    match lock:
        case Lock.MISE | Lock.UV:
            return [tool, "lock", *extra]
        case Lock.PNPM:
            return [tool, "install", "--lockfile-only", *extra]


def lock_environment(
    lock: Lock,
    environ: Mapping[str, str],
    python: str | None = None,
) -> dict[str, str]:
    """
    Return the environment to regenerate *lock* in, from *environ*.

    *python* is mise's interpreter, which uv locks on when *environ* names none, as it
    does outside a mise task.
    """
    env = dict(environ)
    match lock:
        case Lock.MISE:
            env.pop("MISE_PYTHON_VERSION", None)
        case Lock.UV:
            if python is not None:
                env.setdefault("UV_PYTHON", python)
            env["UV_PYTHON_DOWNLOADS"] = "never"
        case Lock.PNPM:
            pass  # pnpm takes nothing from the environment that changes its lock
    return env


_STATUS_COLUMNS = len("XY ")
"""What precedes the path on a `git status --porcelain` line."""


def changed_files(porcelain: str) -> list[str]:
    """Return the paths `git status --porcelain` lists, untracked ones included."""
    return [
        line[_STATUS_COLUMNS:].strip()
        for line in porcelain.splitlines()
        if len(line) > _STATUS_COLUMNS
    ]


def run_in(command: Sequence[str], directory: Path, env: Mapping[str, str]) -> int:
    """Run *command* in *directory*, output to the terminal; return its exit status."""
    return subprocess.run(command, cwd=directory, env=env, check=False).returncode
